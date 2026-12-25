"""Asked by voice (actions/dev_agent.py): one coding agent, one screen, and FRIDAY says what really happened."""
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from actions import dev_agent as da
from code_chat import engine, hub
from core import confirm
from tests.test_code_chat import Brain, call


class Voice(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dir = self.root / "proje"
        self.dir.mkdir()
        self.brain, self.said, self.shown = Brain([]), [], []
        self.player = SimpleNamespace(code_chat=lambda *a: self.shown.append(a))
        for p in (mock.patch.object(engine, "data_dir", lambda: self.root / "kod"), mock.patch.object(engine.Session, "_pool", lambda _s: [self.brain]),
                  mock.patch.object(da, "PROJECTS_DIR", self.root / "projeler"), mock.patch("memory.continuity.project_start", return_value=7),
                  mock.patch("memory.continuity.project_update"), mock.patch("core.sync_hub.deliver_to_voice"), mock.patch("core.sync_hub.call_when_done"),
                  mock.patch("core.full_authority.enabled", return_value=False)):
            started = p.start()
            self.addCleanup(p.stop)
            if getattr(p, "attribute", "") == "project_update":
                self.journal = started
        self.addCleanup(self.empty)
        da._job.clear()

    @staticmethod
    def empty():
        hub.stop_all()
        for s in list(hub._live.values()):
            hub.forget(s.id)
        da._job.clear()

    def ask(self, **p):
        return da.dev_agent(p, player=self.player, speak=self.said.append)

    def until(self, ready, seconds=15):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not ready():
            time.sleep(0.01)
        self.assertTrue(ready())

    def test_a_job_is_written_into_the_screen_and_told_when_it_ends(self):
        self.brain.turns = [("", [call("write_file", path="a.txt", content="x")], None), ("Dosyayı yazdım.", [], None)]
        self.assertTrue(self.ask(mode="improve", folder=str(self.dir), description="a dosyası yaz").startswith("[STARTED]"))
        self.until(lambda: self.said)
        self.assertEqual(self.shown[0][0], "open")
        self.assertIsNotNone(hub.get(self.shown[0][1]["session"]))
        self.assertIn("[DEV_AGENT_DONE] proje: bitti. Dosyayı yazdım.", self.said[0])
        self.assertEqual(da.snapshot()["files"], ["a.txt"])
        self.assertIn("a.txt", self.ask(mode="status"))
        self.assertEqual(self.journal.call_args.kwargs["status"], "bitti")

    def test_the_next_wish_goes_on_in_the_same_conversation(self):
        self.brain.turns = [("Tamam.", [], None), ("Yine tamam.", [], None)]
        for n, folder in ((1, str(self.dir)), (2, "")):
            self.ask(mode="improve", folder=folder, description=f"istek {n}")
            self.until(lambda n=n: len(self.said) == n)
        self.assertEqual([h["text"] for h in self.brain.seen[1]], ["istek 1", "Tamam.", "istek 2"])

    def test_a_new_project_gets_its_own_folder(self):
        self.brain.turns = [("Tamam.", [], None)] * 2
        for n in (1, 2):
            self.ask(mode="build", description="Hesap makinesi yap")
            self.until(lambda n=n: len(self.said) == n)
            Path(da.snapshot()["path"], "x").write_text("dolu")
        self.assertEqual(sorted(p.name for p in (self.root / "projeler").iterdir()), ["hesap_makinesi_yap", "hesap_makinesi_yap_2"])

    def test_a_failure_is_not_called_done(self):
        self.brain.turns = [RuntimeError("bağlantı yok")]
        self.ask(mode="improve", folder=str(self.dir), description="yap")
        self.until(lambda: self.said)
        self.assertIn("başarısız", self.said[0])
        with self.assertRaises(RuntimeError):
            self.brain.turns = [RuntimeError("bağlantı yok")]
            da.work_and_wait(self.dir, "yap")

    def test_a_spoken_yes_or_no_answers_the_agent(self):
        (self.dir / "t.py").write_text("print(6*7)")
        for word, want in ((True, "ok"), (False, "no")):
            with self.subTest(word):
                self.said.clear()
                self.brain.turns = [("", [call("run", command="python t.py")], None), ("Bitti.", [], None)]
                confirm.bind(lambda _t, _d, token: None, lambda: None)
                self.addCleanup(confirm.bind, None, None)
                self.ask(mode="improve", folder=str(self.dir), description="çalıştır")
                self.until(lambda: confirm.waiting() is not None)
                time.sleep(0.6)
                confirm.press(word, confirm.waiting()[0])
                self.until(lambda: any("DONE" in x for x in self.said))
                self.assertIn("[DEV_AGENT_ASK]", self.said[0])
                self.assertEqual([i["status"] for i in hub.for_folder(self.dir).items if i["kind"] == "tool"][-1], want)

    def test_stop_reaches_it_and_says_so_only_when_something_ran(self):
        self.assertIn("yok", self.ask(mode="stop"))
        (self.dir / "t.py").write_text("import time; time.sleep(30)")
        self.brain.turns = [("", [call("run", command="python t.py")], None)]
        with mock.patch("core.full_authority.enabled", return_value=True):
            self.ask(mode="improve", folder=str(self.dir), description="çalıştır")
        self.until(lambda: da.busy())
        time.sleep(0.5)
        self.assertIn("ŞU AN", da.status_text())
        from plugins import job_control, work_status
        self.assertIn("proje", job_control.run({"action": "list"}))
        self.assertIn("ŞU AN", "\n".join(work_status._background()))
        self.assertIn("Kod Ajanı", job_control.run({"action": "cancel", "which": "kod"}))
        self.until(lambda: self.said)
        self.assertIn("iptal edildi", self.said[0])
        self.assertEqual(hub.for_folder(self.dir).mode, engine.EDITS)             # full power was for that job only

    def test_two_folders_are_not_worked_on_at_once_by_voice(self):
        with mock.patch.object(da, "busy", return_value="başka"):
            self.assertIn("başka", self.ask(mode="improve", folder=str(self.dir), description="yap"))
        self.assertFalse(self.said)

    def test_home_is_never_handed_over(self):
        self.assertIn("proje klasörü", self.ask(mode="improve", folder=str(Path.home()), description="yap"))

    def test_resume(self):
        rows = [{"id": 1, "title": "Alpha", "folder": str(self.dir), "kind": "improve", "instruction": "a"},
                {"id": 2, "title": "Beta", "folder": str(self.root / "yok"), "kind": "improve", "instruction": "b"}]
        with mock.patch("memory.continuity.projects", return_value=rows):
            self.assertIn("Hangi", self.ask(mode="resume"))
            self.assertIn("bulamadım", self.ask(mode="resume", project_name="Gamma"))
            self.assertIn("erişemiyorum", self.ask(mode="resume", project_name="Beta"))
            self.brain.turns = [("Tamamladım.", [], None)]
            self.assertTrue(self.ask(mode="resume", project_name="#1").startswith("[STARTED]"))
        self.until(lambda: self.said)
        self.assertIn("kalanı tamamla", self.brain.seen[0][0]["text"])
        with mock.patch("memory.continuity.projects", return_value=[]):
            self.assertIn("yok", self.ask(mode="resume"))

    def test_status_does_not_invent_work(self):
        with mock.patch("memory.continuity.projects", return_value=[]):
            self.assertEqual(da.status_text(), "Kayıtlı bir kodlama işi yok.")
        with mock.patch("memory.continuity.projects", return_value=[{"title": "Eski", "status": "çalışıyor", "note": ""}]):
            self.assertIn("Şu an çalışan kodlama işi yok", da.status_text())


if __name__ == "__main__":
    unittest.main()

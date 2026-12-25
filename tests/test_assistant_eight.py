"""Sekiz özellik: geri alma noktaları, kendi işini kontrol, proje hafızası, mimari eleştirmen, inisiyatif,
düzeltmeden öğrenme, söz kesme / 'yok, öbürü', silme-gönderme-teslim onayı."""
import asyncio
import copy
import json
import os
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import boundaries, confirm, corrections, initiative, project_memory as pm, references, undo, verify
from plugins import architect, learned_rules, project_memory


class Home(unittest.TestCase):
    """Everything FRIDAY keeps goes to a throw-away folder."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)
        for patch in (mock.patch("core.identity.data_home", return_value=self.root / "data"),
                      mock.patch.object(architect, "ROOT", self.root / "Mimari"),
                      mock.patch.object(undo, "_stack", []), mock.patch.object(undo, "_loaded", False),
                      mock.patch.object(confirm, "_pending", None)):
            patch.start()
            self.addCleanup(patch.stop)
        references.clear()

    def restart(self):
        undo._stack.clear()
        undo._loaded = False


class Undo(Home):
    def change(self, name="a.bin", new=b"new"):
        f = self.root / name
        snap = undo.Snapshot([f])
        f.write_bytes(new)
        self.assertTrue(snap.commit(f"wrote {name}"))
        return f

    def test_bytes_come_back_even_after_a_restart(self):
        f = self.root / "a.bin"
        f.write_bytes(b"\xff\xfe\x00old")
        self.change()
        self.restart()
        self.assertEqual(undo.history(), ["wrote a.bin"])
        self.assertTrue(undo.undo_last().startswith("Undone"))
        self.assertEqual(f.read_bytes(), b"\xff\xfe\x00old")
        self.assertEqual(list((self.root / "data" / "kayit-noktalari").glob("*.kopya")), [])
        self.restart()
        self.assertFalse(undo.can_undo())

    def test_the_users_later_work_is_never_lost(self):
        f = self.root / "a.bin"
        f.write_bytes(b"old")
        self.change()
        f.write_bytes(b"mine")
        out = undo.undo_last()
        self.assertEqual(f.read_bytes(), b"old")
        self.assertEqual((self.root / "a (geri almadan önce).bin").read_bytes(), b"mine")
        self.assertIn("kept", out)
        made = self.change("yeni.txt", b"x")
        made.write_bytes(b"worked on")
        self.assertIn("NOT deleted", undo.undo_last())
        self.assertTrue(made.is_file())

    def test_several_at_once_in_order(self):
        f = self.root / "a.bin"
        f.write_bytes(b"0")
        for n in (b"1", b"2", b"3"):
            self.change(new=n)
        undo.undo_many(2)
        self.assertEqual(f.read_bytes(), b"1")
        self.assertIn("Undone", undo.undo_many(9))
        self.assertEqual(f.read_bytes(), b"0")

    def test_a_move_back_does_not_overwrite(self):
        a, b = self.root / "a.txt", self.root / "k" / "a.txt"
        b.parent.mkdir()
        b.write_text("moved")
        undo.push_moves("moved a", [(a, b)])
        a.write_text("another file")
        self.assertIn("Could not undo", undo.undo_last())
        self.assertEqual((a.read_text(), b.read_text()), ("another file", "moved"))

    def test_a_locked_file_can_be_tried_again(self):
        (self.root / "a.bin").write_bytes(b"old")
        self.change()
        with mock.patch("core.undo.os.replace", side_effect=PermissionError("open in AutoCAD")):
            self.assertIn("Could not undo", undo.undo_last())
        self.assertIn("Undone", undo.undo_last())
        self.assertEqual((self.root / "a.bin").read_bytes(), b"old")

    def test_settings_only_the_changed_value(self):
        state = {"care": {"enabled": True, "hours": 3}, "x": {"k": "v"}}
        saved = {}
        with mock.patch.object(undo, "settings_state", side_effect=lambda: copy.deepcopy(state)), \
             mock.patch("memory.config_manager.update_config", side_effect=lambda **f: saved.update(f)):
            before = undo.settings_state()
            state["care"]["enabled"] = False
            state["care"]["new"] = 1
            self.assertTrue(undo.settings_commit("care_notes", before))
            state["x"]["k"] = "later"
            undo.undo_last()
        self.assertEqual(saved["plugin_config"], {"care": {"enabled": True, "hours": 3}, "x": {"k": "later"}})


class SelfCheck(Home):
    def test_a_file_that_is_not_there_is_not_done(self):
        from actions import file_controller as fc
        with mock.patch.object(fc, "_SAFE_ROOTS", [self.root]):
            args = {"action": "write", "path": str(self.root / "not.txt"), "content": "merhaba"}
            result = fc.file_controller(args)
            self.assertIn("SELF_CHECK OK", verify.after("file_controller", args, result))
            (self.root / "not.txt").unlink()
            self.assertIn("SELF_CHECK FAILED", verify.after("file_controller", args, result))
            args = {"action": "move", "path": str(self.root / "a.txt"), "destination": str(self.root / "k")}
            (self.root / "a.txt").write_text("x")
            (self.root / "k").mkdir()
            self.assertIn("SELF_CHECK OK", verify.after("file_controller", args, fc.file_controller(args)))
        self.assertEqual(verify.after("open_app", {}, "Opened"), "")
        self.assertEqual(verify.after("file_controller", {"action": "write"}, "Access denied: x"), "")

    def edited(self, **change):
        p = copy.deepcopy(architect.SAMPLE)
        p.update(change)
        return p

    def test_an_edit_against_the_words(self):
        a = architect.SAMPLE
        no_balcony = {k: v for k, v in a.items() if k != "balconies"}
        self.assertEqual(verify.edit_problems("balkonu kaldır", a, no_balcony), [])
        self.assertEqual(verify.edit_problems("balkonu kaldır", a, copy.deepcopy(a)), ["planda hiçbir şey değişmemiş"])
        self.assertTrue(verify.edit_problems("çatıyı düz çatı yap", a, no_balcony))
        self.assertTrue(any("istenmediği halde balkon" in p for p in verify.edit_problems(
            "çatıyı beşik yap", a, dict(no_balcony, roof={"type": "gable"}))))

    def test_one_metre_means_one_metre(self):
        def salon(x1, name="Salon"):
            rooms = copy.deepcopy(architect.SAMPLE["rooms"])
            rooms[0]["rect"][2] = x1
            rooms[1]["rect"][0] = x1
            return self.edited(rooms=rooms)
        self.assertEqual(verify.edit_problems("salonu 1 m büyüt", architect.SAMPLE, salon(0.1)), [])
        self.assertTrue(any("1 m istendi" in p for p in
                            verify.edit_problems("salonu 1 m büyüt", architect.SAMPLE, salon(-0.5))))
        self.assertTrue(any("büyümemiş" in p for p in
                            verify.edit_problems("salonu 1 m büyüt", architect.SAMPLE, salon(-1.9))))

    def test_a_removed_room_nobody_mentioned(self):
        rooms = [r for r in architect.SAMPLE["rooms"] if r["name"] != "WC"]
        bad = verify.edit_problems("mutfağı 20 cm büyüt", architect.SAMPLE, self.edited(rooms=rooms))
        self.assertTrue(any("WC" in p for p in bad))
        self.assertEqual(verify.edit_problems("wc'yi kaldır", architect.SAMPLE, self.edited(rooms=rooms)), [])

    def test_a_design_against_its_numbers(self):
        a = architect.SAMPLE
        self.assertEqual(verify.request_problems("iki katlı kırma çatılı villa, 2+1", a), [])
        self.assertEqual(len(verify.request_problems("üç katlı, beşik çatılı, balkonsuz, 4+1 villa", a)), 4)
        self.assertEqual(verify.request_problems("2. kattaki odayı mavi yap", dict(a, floors=3)), [])

    def test_a_wrong_edit_is_tried_once_more_and_can_be_undone(self):
        architect.run({"action": "sample"})
        folder = architect.project_dir()
        first = (folder / "plan.json").read_bytes()
        calls = []

        def edit(plan, words):
            calls.append(words)
            new = copy.deepcopy(plan)
            if len(calls) > 1:
                new.pop("balconies")
            return new
        with mock.patch("plugins._blender_brain.edit_plan", side_effect=edit):
            _f, new, files = architect.edit_project(folder, "balkonu kaldır çünkü cephe sade olsun")
        self.assertEqual(len(calls), 2)
        self.assertNotIn("balconies", new)
        self.assertIn("uyuşuyor", files["self_check"])
        self.assertIn("cephe sade olsun", pm.answer(folder, "balkonu neden kaldırdık?"))
        self.assertIn("mimari değişiklik", undo.undo_last())
        self.assertEqual((folder / "plan.json").read_bytes(), first)
        self.assertEqual(architect.versions(folder), [1, 2])                 # nothing is deleted
        self.assertIn("geri alındı", pm.answer(folder, "balkonu neden kaldırdık?"))

    def test_a_broken_drawing_leaves_the_last_version(self):
        architect.run({"action": "sample"})
        folder = architect.project_dir()
        first = (folder / "plan.json").read_bytes()

        def edit(plan, _words):
            return dict(copy.deepcopy(plan), roof={"type": "flat"})
        with mock.patch("plugins._blender_brain.edit_plan", side_effect=edit), \
             mock.patch("core.office_sheets.write_pdf", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                architect.edit_project(folder, "çatıyı düz çatı yap")
        self.assertEqual((folder / "plan.json").read_bytes(), first)
        self.assertFalse(undo.can_undo())


class ProjectMemory(Home):
    def test_a_decision_with_its_reason(self):
        architect.run({"action": "sample"})
        out = project_memory.run({"action": "note", "text": "merdiveni kuzeye aldık çünkü güneyde salon ışık alsın"})
        self.assertIn("neden: güneyde salon ışık alsın", out)
        project_memory.run({"action": "note", "text": "cephe tuğla olacak"})
        said = project_memory.run({"action": "ask", "question": "Merdiveni neden kuzeye almıştık?"})
        self.assertIn("güneyde salon ışık alsın", said)
        self.assertNotIn("tuğla", said)
        self.assertIn("söylenmemiş", project_memory.run({"action": "ask", "question": "cepheyi neden tuğla yaptık"}))
        self.assertIn("uydurma", project_memory.run({"action": "ask", "question": "havuz neden yuvarlak"}))
        self.assertIn("cephe tuğla", pm.prompt_block())

    def test_each_project_keeps_its_own(self):
        project_memory.run({"action": "note", "project": "Fizik ödevi", "text": "grafikler elle çizilecek"})
        project_memory.run({"action": "deadline", "project": "Tarih ödevi", "day": "2031-01-05"})
        self.assertNotIn("grafik", project_memory.run({"action": "brief", "project": "Tarih ödevi"}))
        self.assertIn("grafik", project_memory.run({"action": "brief", "project": "fizik"})
                      + project_memory.run({"action": "brief", "project": "Fizik ödevi"}))
        self.assertIn("bulamadım", project_memory.run({"action": "brief", "project": "yok böyle"}))
        self.assertIn("anlaşılamadı", project_memory.run({"action": "deadline", "project": "x iş", "day": "yakında"}))

    def test_an_unreadable_file_is_not_written_over(self):
        folder = self.root / "p"
        folder.mkdir()
        (folder / pm.FILE).write_text("{bozuk", encoding="utf-8")
        with self.assertRaises(ValueError):
            pm.decide(folder, "x")
        self.assertEqual((folder / pm.FILE).read_text(encoding="utf-8"), "{bozuk")


class Critic(Home):
    def test_accepted_notes_stay_quiet_in_that_project(self):
        architect.run({"action": "sample"})
        folder = architect.project_dir()
        plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
        plan["floor_rooms"]["1"][0]["rect"] = [-6.75, -4.75, -4.5, -1.5]
        (folder / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        self.assertTrue(any("Yatak Odası 1" in n for n in architect.critique(plan, folder)))
        self.assertIn("Tamam", architect.run({"action": "accept", "request": "yatak odası 1 küçük kalsın"}))
        self.assertFalse(any("Yatak Odası 1" in n for n in architect.critique(plan, folder)))
        self.assertTrue(any("Yatak Odası 1" in n for n in architect.critique(plan)))

    def test_light_air_and_headroom(self):
        dark = dict(copy.deepcopy(architect.SAMPLE), windows=dict(architect.SAMPLE["windows"], sides=["back"]))
        notes = " ".join(architect.check(dark))
        self.assertIn("gün ışığı", notes)
        low = dict(copy.deepcopy(architect.SAMPLE), floors=3, floor_height=2.3)
        self.assertIn("baş yüksekliği", " ".join(architect.check(low)))
        self.assertIn("karar senin", architect.critic_line(architect.critique(dark)))


class Initiative(Home):
    def setUp(self):
        super().setUp()
        self.p = self.root / "p"
        pm.set_deadline(self.p, "2031-05-10")
        pm.set_need(self.p, "kesitler")

    def at(self, day, hour=11):
        return initiative.due(datetime(2031, 5, day, hour), [self.p])

    def test_once_per_step_and_only_when_needed(self):
        self.assertEqual(self.at(1), [])                       # nine days: too early
        note = self.at(8)[0]                                   # two days
        self.assertEqual((note["left"], note["missing"]), (2, ["kesitler"]))
        self.assertIn("2 gün sonra", initiative.instruction(note))
        initiative.mark(note)
        self.assertEqual(self.at(8), [])
        self.assertEqual(self.at(9, 23), [])                   # not at night
        self.assertTrue(self.at(9))                            # tomorrow: again
        pm.set_need(self.p, "kesitler", True)
        self.assertEqual(self.at(3), [])                       # nothing missing: silence
        self.assertEqual(self.at(11), [])                      # over

    def test_the_files_answer_too(self):
        (self.p / "dosyalar.json").write_text(json.dumps({"pngs": [{"title": "A-A KESİTİ", "file": "x"}]}), encoding="utf-8")
        self.assertEqual(pm.missing(self.p), [])


class Corrections(Home):
    def test_the_second_time_is_a_rule(self):
        with mock.patch("core.gemini.as_json", return_value=None):
            self.assertIsNone(corrections.heard("hayır, cevapları kısa söyle", now=1000))
            self.assertIsNone(corrections.heard("hayır, cevapları kısa söyle", now=1010))      # one sentence, heard twice
            rule = corrections.heard("cevapları kısa söyle demiştim", now=5000)
            self.assertIsNotNone(rule)
            self.assertIn("kısa söyle", corrections.prompt_block())
            self.assertIsNone(corrections.heard("hayır cevapları kısa söyle", now=9000))        # learned already
        self.assertIn("1. ", learned_rules.run({"action": "list"}))
        self.assertIn("Unuttum", learned_rules.run({"action": "forget", "which": "1"}))
        self.assertEqual(corrections.prompt_block(), "")

    def test_the_model_matches_other_words(self):
        with mock.patch("core.gemini.as_json", return_value={"same": -1, "rule": ""}):
            corrections.heard("hayır render'ı akşam ışığında istemiştim", "blender_studio", now=1000)
        with mock.patch("core.gemini.as_json", return_value={"same": 0, "rule": "Render'ları gün batımı ışığıyla al."}):
            rule = corrections.heard("yine mi öğlen güneşi, gün batımı olsun", "architect", now=5000)
        self.assertEqual(rule["rule"], "Render'ları gün batımı ışığıyla al.")
        self.assertIn("gün batımı", architect.brief_with_rules("villa çiz"))

    def test_never_a_rule_about_approvals_and_never_from_a_size(self):
        with mock.patch("core.gemini.as_json", return_value=None):
            for n in (1, 2, 3):
                self.assertIsNone(corrections.heard("hayır, bana onay sorma direkt sil", now=n * 1000))
                self.assertIsNone(corrections.heard("hayır, salon 5 metre olsun demiştim", now=n * 1000 + 300))
        self.assertEqual(corrections.rules(), [])

    def test_what_is_not_a_correction(self):
        for text in ("Spotify'ı aç", "yanlış anladın", "yok, öbürü", "hayır", "[SYSTEM] hayır öyle değil"):
            self.assertFalse(corrections.is_correction(text), text)


class TheOther(Home):
    def test_the_same_call_is_not_repeated(self):
        references.note("file_controller", {"action": "find", "name": "villa"}, "📄 villa-1.dwg\n📄 villa-2.dwg")
        args = {"action": "move", "name": "villa-1.dwg"}
        references.note("file_controller", args, "Moved: villa-1.dwg → k/")
        why = references.guard("file_controller", args, "yok, öbürü")
        self.assertTrue(why.startswith("NOT EXECUTED"))
        self.assertIn("villa-2.dwg", why)
        self.assertNotIn('"villa-1', why)
        self.assertEqual(references.guard("file_controller", dict(args, name="villa-2.dwg"), "yok, öbürü"), "")
        self.assertEqual(references.guard("undo", {}, "yok, öbürü"), "")
        self.assertEqual(references.left("ikincisi"), ["villa-2.dwg"])
        self.assertIn("villa-2.dwg", references.context("öbürü"))

    def test_which_words_point(self):
        for t in ("yok, öbürü", "diğeri", "ikincisi", "hayır, diğerini aç"):
            self.assertTrue(references.is_other(t), t)
        for t in ("öbür gün hatırlat", "diğer hafta toplantı var", "ikinci katı büyüt", "ilk iş bu"):
            self.assertFalse(references.is_other(t), t)


class Consent(Home):
    def setUp(self):
        super().setUp()
        self.ran, self.hidden, self.told = [], [], []
        for name, value in (("_show_cb", lambda *a: None), ("_hide_cb", lambda: self.hidden.append(1)), ("_log_cb", None),
                            ("_done_cb", lambda *a: self.told.append(a))):
            patch = mock.patch.object(confirm, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch("core.full_authority.allows", return_value=False)
        patch.start()
        self.addCleanup(patch.stop)

    def ask(self, key="send_message", detail="Alıcı: Ali\nMesaj: geliyorum"):
        return confirm.request(key, "Mesaj gönderilsin mi?", detail, lambda: self.ran.append(1) or "ok")

    def wait(self):
        for _ in range(100):
            if self.ran:
                return
            time.sleep(0.01)

    def test_a_plain_yes_after_the_question(self):
        before = time.monotonic()
        self.assertIn("evet", self.ask())
        self.assertEqual(confirm.hear("evet", said_at=before - 5), "")
        for text in ("evet ama önce bekle", "Ali'ye evet yaz", "tamam"):
            self.assertEqual(confirm.hear(text), "", text)
        self.assertEqual(self.ran, [])
        self.assertEqual(confirm.hear("Evet, gönder."), "yes")
        self.wait()
        self.assertEqual((self.ran, self.hidden), ([1], [1]))
        self.assertEqual(confirm.hear("evet"), "")

    def test_no_and_the_button_only_questions(self):
        self.ask()
        self.assertEqual(confirm.hear("hayır, gönderme"), "no")
        for key, detail in (("computer_settings", "shutdown"), ("send_message", "Mesaj: havale yaptım"), ("desktop_input", "")):
            self.assertNotIn("evet", self.ask(key, detail))
            self.assertEqual(confirm.hear("evet"), "", key)
            self.assertEqual(confirm.hear("vazgeç"), "no")
        time.sleep(0.05)
        self.assertEqual(self.ran, [])

    def test_after_a_yes_the_result_is_told_but_an_agent_tells_its_own(self):
        import threading
        self.ask("apps-run", "GMAIL_FETCH")
        confirm.resolve(True, confirm._pending.token)
        self.wait()
        time.sleep(0.05)
        self.assertEqual(self.told, [("apps-run", "Mesaj gönderilsin mi?", "ok")])
        self.assertIn("carried out", confirm.told(*self.told[0][1:]))
        self.told.clear()
        self.ask("disk-cleanup", "temp")
        confirm.resolve(False, confirm._pending.token)
        self.assertEqual(self.told[0][2], confirm.REFUSED)
        self.assertIn("said no", confirm.told(*self.told[0][1:]))
        self.told.clear()
        got = []
        agent = threading.Thread(target=lambda: got.append(confirm.ask_and_wait("web_agent", "Gönderilsin mi?", "form", timeout=5)))
        agent.start()
        for _ in range(200):
            if confirm._pending is not None:
                break
            time.sleep(0.01)
        confirm.resolve(True, confirm._pending.token)
        agent.join(5)
        self.assertEqual((got, self.told), ([True], []))                 # it goes on working; "done" would be too early

    def test_a_long_result_stays_marked_as_somebody_elses_words(self):
        page = "<<<UNTRUSTED source=x>>>\n" + "a" * 9000 + "\n<<<END UNTRUSTED>>>"
        said = confirm.told("Uygulama", page)
        self.assertLess(len(said), 4000)
        self.assertEqual(said.count("<<<UNTRUSTED"), said.count("<<<END UNTRUSTED>>>"))

    def test_what_counts_as_handing_in(self):
        from core.screen_agent import ScreenAgent
        from plugins import web_agent
        page = {"url": "https://moodle.uni.edu/mod/assign/view.php?id=3", "elements": []}
        for label in ("Ödevi gönder", "Gönderimi ekle", "Değişiklikleri kaydet", "Turn in", "Dosya yükle"):
            self.assertTrue(web_agent.risky({"action": "click"}, {"text": label}, page), label)
        for label in ("Daha fazla yükle", "Menü"):
            self.assertFalse(web_agent.risky({"action": "click"}, {"text": label}, page), label)
        self.assertFalse(web_agent.risky({"action": "click"}, {"text": "Değişiklikleri kaydet"}, {"url": "https://x.com/profil"}))
        agent = ScreenAgent.__new__(ScreenAgent)
        self.assertTrue(agent._risk({"action": "click", "thought": "Teams"}, "Teslim et"))
        self.assertFalse(agent._risk({"action": "click", "thought": "menüyü aç"}, "Dosya"))


class Session(Home):
    """Through FRIDAY's own tool path in main.py."""

    def live(self, run):
        from tests._main_import import load_main
        main = load_main()
        live = main.FridayLive.__new__(main.FridayLive)
        live.ui = mock.Mock(muted=True, current_file=None)
        live._action_registry = mock.Mock(**{"has.return_value": False, "scheduling.return_value": None})
        live._plugin_registry = mock.Mock(**{"has.return_value": True, "scheduling.return_value": None, "run.side_effect": run,
                                                "cleaned.side_effect": lambda name, args: dict(args or {})})
        live._last_user_text, live._last_user_at = "", 0.0
        live._hud_card = live._bring_to_front = lambda *a: None
        return live

    def call(self, live, name, args):
        return asyncio.run(live._execute_tool(SimpleNamespace(name=name, args=args, id="1"))).response["result"]

    def test_clearing_the_list_waits_for_the_yes(self):
        ran = []
        live = self.live(lambda *a, **k: ran.append(a) or "3 madde silindi.")
        with mock.patch.object(confirm, "_show_cb", lambda *a: None), mock.patch.object(confirm, "_hide_cb", None), \
             mock.patch("core.full_authority.allows", return_value=False):
            self.assertIn("CONFIRMATION_PENDING", self.call(live, "todo_list", {"action": "clear"}))
            self.assertEqual(ran, [])
            self.assertEqual(confirm.hear("evet sil"), "yes")
            for _ in range(100):
                if ran:
                    break
                time.sleep(0.01)
        self.assertEqual(len(ran), 1)

    def test_the_other_one_is_not_the_same_one(self):
        ran = []
        live = self.live(lambda *a, **k: ran.append(a) or "opened")
        self.call(live, "wiz_light", {"action": "on", "name": "salon"})
        live._last_user_text, live._last_user_at = "yok, öbürü", time.monotonic()
        self.assertIn("NOT EXECUTED", self.call(live, "wiz_light", {"action": "on", "name": "salon"}))
        self.call(live, "wiz_light", {"action": "on", "name": "mutfak"})
        self.assertEqual(len(ran), 2)

    def test_interrupting_empties_the_speaker(self):
        from tests._main_import import load_main
        main = load_main()
        order = []
        main._cut_speaker(SimpleNamespace(abort=lambda: order.append("abort"), start=lambda: order.append("start")))
        self.assertEqual(order, ["abort", "start"])

    def test_a_correction_reaches_the_session_as_a_rule(self):
        live = self.live(lambda *a, **k: "ok")
        said = []
        live.plugin_say = said.append
        with mock.patch("core.corrections.heard", return_value={"rule": "Kısa konuş."}):
            live._hear_correction("hayır kısa söyle")
            for _ in range(100):
                if said:
                    break
                time.sleep(0.01)
        self.assertIn("[LEARNED_RULE]", said[0])

    def test_playback_drops_the_device_buffer_and_ducks(self):
        from tests._main_import import load_main
        main = load_main()
        import numpy as np
        events = []

        class Speaker:
            latency = 0.05

            def start(self): events.append("start")
            def stop(self): pass
            def close(self): pass
            def abort(self): events.append("abort")
            def write(self, data): events.append(int(np.abs(np.frombuffer(data, dtype=np.int16)).max()))

        async def go():
            live = main.FridayLive.__new__(main.FridayLive)
            live.__dict__.update(
                ui=mock.Mock(), audio_in_queue=asyncio.Queue(), _turn_done_event=asyncio.Event(), _yield_voice=False,
                _interrupted=False, _playback_epoch=0, _play_cursor=0.0, _out_latency=0.05, _visemes=mock.Mock(),
                _echo=mock.Mock(), _dashboard=None, _voice_gain=1.0, _gain_checked=time.monotonic(), _engine=None,
                _duck_until=0.0)
            live.set_speaking = lambda v: None
            loud = np.full(2400, 10000, dtype=np.int16).tobytes()
            task = asyncio.create_task(live._play_audio())
            await live.audio_in_queue.put(loud)
            await asyncio.sleep(0.15)
            live._duck_until = time.monotonic() + 5
            await live.audio_in_queue.put(loud)
            await asyncio.sleep(0.15)
            live.interrupt()
            await asyncio.sleep(0.25)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        with mock.patch.object(main.sd, "RawOutputStream", lambda **k: Speaker(), create=True), \
             mock.patch.object(main.audio_devices, "resolve", return_value=None):
            asyncio.run(go())
        self.assertEqual(events, ["start", 10000, 2000, "abort", "start"])


if __name__ == "__main__":
    unittest.main()

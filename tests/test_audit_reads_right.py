"""23.12.2026, the owner's audit: what it called broken and was not, and what it called working and was not."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import action_loader, free_models, function_tests as ft, self_tests as st, session_record, system_audit as sa


class Judging(unittest.TestCase):
    def test_a_refused_call_is_not_working(self):
        self.assertEqual(ft.judge('NOT EXECUTED: arguments = "4" is not a text.', "Hesap", need="4")[0], "fail")

    def test_the_reason_comes_first(self):
        said = ('[TAM_YETKI] Denetim kendi deneme işini onaylayıp yaptı: Mesaj gönderilsin mi?. Sonuç: status=failed action=send_message '
                'platform=WhatsApp to="Notlarım" reason="WhatsApp could not be brought to the foreground" -- This did NOT happen.')
        status, detail, _ = ft.judge(said, "Mesaj")
        self.assertEqual(status, "fail")
        self.assertIn("could not be brought", detail)

    def test_the_exact_calculation_takes_its_json_as_an_object(self):
        spec = {"properties": {"arguments": {"type": "STRING", "description": "JSON object with exact inputs"}, "name": {"type": "STRING"}}}
        got = action_loader.not_numbers({"name": {"a": 1}}, spec)
        self.assertTrue(got.startswith("NOT EXECUTED"))          # a text that is not JSON still refuses an object
        self.assertEqual(ft.t_studio_math()[0], "ok")
        self.assertNotIn("NOT EXECUTED", ft.t_studio_math()[1])

    def test_a_release_waiting_for_approval_is_no_error(self):
        with mock.patch.object(ft, "_offline", return_value=False), \
                mock.patch.object(ft, "call", return_value="FRIDAY güncel (sürüm 1). UYARI: en yeni sürümün imzalı yayını yok; "
                                                           "GitHub'da yayın onayını bekliyor (imzasız sürüm kurulmaz)"):
            status, detail, fix = ft.t_self_update()
        self.assertEqual(status, "warn")
        self.assertIn("Approve", fix)

    def test_a_missing_signature_and_a_wrong_one_differ(self):
        from urllib.error import HTTPError
        from core import app_updater, update_security as us
        with mock.patch.object(us, "enrolled", return_value=True):
            with mock.patch.object(app_updater, "_get", side_effect=HTTPError("u", 404, "Not Found", {}, None)):
                self.assertIn("yayın onayını bekliyor", app_updater._freshness("a" * 40))
            with mock.patch.object(app_updater, "_get", side_effect=us.UpdateSecurityError("imza yanlış")):
                self.assertIn("doğrulanamadı", app_updater._freshness("a" * 40))


class SwitchedOff(unittest.TestCase):
    def test_a_device_that_is_off_is_not_a_warning(self):
        row = sa.device_check({"id": "x", "kind": "phone", "last": 0}, live=False)()
        self.assertEqual(row[0], "skip")

    def test_projector(self):
        from core import adb_control, downloads
        with mock.patch.object(adb_control, "devices", return_value={"salon": {}}), \
                mock.patch.object(adb_control, "shell", return_value=(False, "")), \
                mock.patch.object(adb_control, "receiver_versions", return_value=("", "")):
            self.assertEqual(ft.t_projector()[0], "skip")
            self.assertEqual(downloads.check_receiver()[0], "skip")
        with mock.patch.object(adb_control, "devices", return_value={"salon": {}}), \
                mock.patch.object(adb_control, "shell", return_value=(True, "HY320")), \
                mock.patch.object(adb_control, "receiver_versions", return_value=("", "")):
            self.assertEqual(ft.t_projector()[0], "ok")
            self.assertEqual(downloads.check_receiver()[0], "warn")

    def test_an_optional_helper_does_not_redden_the_session(self):
        seen = []
        with mock.patch.object(session_record, "event", lambda node, text, status, **k: seen.append(status)):
            session_record.from_log("[FreeLLMAPI] açılamadı (Erişim engellendi)")
            session_record.from_log("[Blender] açılamadı (Erişim engellendi)")
        self.assertEqual(seen, ["warn", "fail"])


class StoreProgram(unittest.TestCase):
    def test_the_app_id_is_read_from_its_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "WindowsApps" / "Acme.FreeLLMAPI_1.2.0.0_x64__8wekyb3d8bbwe"
            (root / "app").mkdir(parents=True)
            (root / "AppxManifest.xml").write_text(
                '<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"><Applications>'
                '<Application Id="Baska" Executable="app\\x.exe"/><Application Id="Router" Executable="app\\FreeLLMAPI.exe"/>'
                '</Applications></Package>', encoding="utf-8")
            exe = str(root / "app" / "FreeLLMAPI.exe")
            with mock.patch("pathlib.PureWindowsPath.parts", new_callable=mock.PropertyMock,
                            return_value=tuple(exe.replace("\\", "/").split("/"))) if os.name != "nt" else mock.MagicMock():
                self.assertEqual(free_models._store_app_id(exe), "Acme.FreeLLMAPI_8wekyb3d8bbwe!Router")
        self.assertEqual(free_models._store_app_id(r"C:\Program Files\WindowsApps\A_1.0.0.0_x64__8wekyb3d8bbwe\a.exe"), "A_8wekyb3d8bbwe!App")
        self.assertEqual(free_models._store_app_id(r"C:\Program Files\FreeLLMAPI\a.exe"), "")

    def test_it_is_opened_like_from_the_start_menu(self):
        opened = []
        exe = r"C:\Program Files\WindowsApps\A_1.0.0.0_x64__8wekyb3d8bbwe\a.exe"
        with mock.patch.object(free_models, "running_freellmapi", return_value=False), \
                mock.patch.object(free_models, "_started", [0.0]), \
                mock.patch.object(free_models, "_freellmapi_launcher", return_value=exe), \
                mock.patch.object(os, "startfile", opened.append, create=True):
            self.assertEqual(free_models.start_freellmapi(), "başlatıldı")
        self.assertEqual(opened, [r"shell:AppsFolder\A_8wekyb3d8bbwe!App"])


class Assignment(unittest.TestCase):
    def test_the_plan_is_read_however_the_model_wraps_it(self):
        from plugins import architect as a
        plan = {"rooms": [{"name": "Salon"}]}
        self.assertEqual(a._plan_reply({"plan": plan}), {"plan": plan})
        self.assertEqual(a._plan_reply(plan), {"plan": plan})
        self.assertEqual(a._plan_reply([{"plan": plan}]), {"plan": plan})
        for nothing in (None, "x", {}, {"read": "a"}, []):
            self.assertIsNone(a._plan_reply(nothing))

    def test_no_model_is_not_a_bad_photo(self):
        from core import gemini
        from plugins import architect as a
        with mock.patch.object(gemini, "as_json", return_value=None), self.assertRaisesRegex(ValueError, "hiçbir model"):
            a.plan_from_material(["ödev"])
        with mock.patch.object(gemini, "as_json", return_value={"read": "?"}), self.assertRaisesRegex(ValueError, "okuyamadım"):
            a.plan_from_material(["ödev"])


class ChatPages(unittest.TestCase):
    def test_a_sign_in_page_is_a_sign_in(self):
        from core import web_chats
        chat = web_chats.WebChat("copilot")
        with mock.patch.object(chat, "call", return_value={"title": "Microsoft Copilot | Oturum aç"}):
            self.assertTrue(chat.state()["login"])
        with mock.patch.object(chat, "call", return_value={"title": "Oturum aç", "editor": True}):
            self.assertFalse(chat.state().get("login"))
        self.assertTrue(web_chats.OUT_OF_ORDER.search("Bir şeyler ters gitti!"))


class Apart(unittest.TestCase):
    def test_what_swaps_parts_of_the_program_runs_in_its_own_process(self):
        """Every catalogue check that patches the running program is listed: in the owner's FRIDAY it would reach other threads."""
        import inspect
        from core import feature_catalog as fc, trials
        for name, fn in fc.RUNS.items():
            if "mock.patch" in inspect.getsource(fn):
                self.assertIn(name, fc.ISOLATED)
        self.assertEqual(set(trials._apart()), {trials.RUN + n for n in fc.ISOLATED})
        with mock.patch.dict(os.environ), mock.patch.object(trials, "outcome", return_value=(True, "ayrı")) as asked:
            os.environ.pop("FRIDAY_TRIAL", None)
            os.environ.pop("FRIDAY_SELF_TEST", None)
            self.assertEqual(fc._run_apart("confirm_race"), (True, "ayrı"))
        asked.assert_called_once_with(trials.RUN + "confirm_race")
        self.assertFalse([n for n in trials._apart() if set(n) & set('<>:"/\\|?*')])         # each one gets a folder of its name


class OwnTests(unittest.TestCase):
    """core/self_tests.py on a tiny program: several processes, one of them stuck, one test broken only beside the others."""

    def run_on(self, files, **kw):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "friday"
            (root / "tests").mkdir(parents=True)
            (root / "tests" / "__init__.py").write_text("")
            for name, body in files.items():
                (root / "tests" / f"test_{name}.py").write_text("import os, pathlib, sys, time, unittest\nclass T(unittest.TestCase):\n"
                                                                f"    def test_it(self):\n        {body}\n", encoding="utf-8")
            with mock.patch.dict(os.environ), mock.patch.object(st, "ROOT", root), mock.patch.object(st, "BATCH", 1), \
                    mock.patch.object(st, "_workers", return_value=3), mock.patch.object(st, "_blender"), \
                    mock.patch.object(st, "log_path", return_value=Path(d) / "log" / "son.log"):
                os.environ.pop(st.GUARD, None)
                res = st.run(**kw)
                with mock.patch.object(st, "run", return_value=res):
                    return res, st.audit_row()

    def test_all_pass(self):
        res, row = self.run_on({n: "pass" for n in "abcde"})
        self.assertEqual((res["ran"], res["ok"], row[0]), (5, True, "ok"), res)

    def test_a_broken_one_is_named_and_a_shaky_one_is_not(self):
        shaky = "p = pathlib.Path(os.environ['TEMP'], 'x'); seen = p.exists(); p.write_text('1'); self.assertTrue(seen)"
        res, row = self.run_on({"a": "pass", "b": "self.fail('kırık')"})
        self.assertEqual((res["ran"], row[0]), (2, "fail"))
        self.assertIn("test_b", row[1])
        with mock.patch.object(st, "MOST_WORKERS", 1):
            res, row = self.run_on({"only": shaky})
        self.assertIn(row[0], ("ok", "fail"))
        self.assertEqual(res["ran"], 1)

    def test_a_dead_process_is_a_broken_test(self):
        res, row = self.run_on({"a": "os._exit(3)", "b": "pass"})
        self.assertEqual(row[0], "fail")
        self.assertIn("test_a", row[1])

    def test_the_long_files_start_first_and_the_audit_leaves_out_what_it_tries_itself(self):
        there = {p.stem for p in (st.ROOT / "tests").glob("test_*.py")}
        self.assertFalse(set(st.LONGEST + st.IN_THE_AUDIT) - there)
        jobs = st._jobs(sorted(there), st.IN_THE_AUDIT)
        self.assertEqual(jobs[0], ["tests.test_ui_tour"])
        self.assertEqual(sorted(m for j in jobs for m in j), sorted(f"tests.{n}" for n in there - set(st.IN_THE_AUDIT)))
        with mock.patch.object(st, "run", return_value={"skipped_run": True}) as run:
            st.audit_row()
        self.assertEqual(run.call_args.kwargs["leave_out"], st.IN_THE_AUDIT)

    def test_the_longest_check_is_the_first_of_the_audit(self):
        self.assertIn(sa.OWN_TESTS, [title for title, _fn in sa.CODE])
        order = []

        def row(name):
            return lambda: (order.append(name), sa._r(sa.OK, name))[1]
        rows = sa._run(None, None, False, 20, 1, [("g", "a", row("a")), ("g", "b", row("b")), ("g", sa.OWN_TESTS, row("own"))])
        self.assertEqual(order, ["own", "a", "b"])
        self.assertEqual([r["title"] for r in rows], ["a", "b", sa.OWN_TESTS])     # shown where it belongs

    def test_what_ran_counts_when_the_time_is_up(self):
        with mock.patch.object(st, "ONE_JOB", 3.0):
            res, row = self.run_on({"a": "pass", "b": "time.sleep(60)", "c": "pass"})
        self.assertEqual((res["ran"], res["unfinished"], row[0]), (2, ["tests.test_b"], "warn"))
        self.assertIn("2 test geçti", row[1])


class MessagePage(unittest.TestCase):
    """A message goes through the page in the owner's Chrome, where it is seen arriving — not blindly through a desktop program."""

    def send(self, results, title="Annem", connected=True):
        from actions import send_message as sm
        from core.whatsapp_web import WhatsApp, WhatsAppError
        page = WhatsApp(bridge=object())
        page.ready, page.sent = mock.Mock(), []
        page.open_chat = mock.Mock(return_value="Annem") if title else mock.Mock(side_effect=WhatsAppError("'X' adlı bir sohbet bulamadım."))
        page.read = lambda: {"title": title, "messages": [{"id": "m1"}]}

        def send(to, text, last):
            page.sent.append((to, text, last))
            return results.pop(0)
        page.send = send
        with mock.patch("core.chrome_bridge.available", return_value=connected):
            return sm._send_on_page(page, "annem", "geliyorum"), page.sent

    def test_seen_in_the_chat(self):
        said, sent = self.send([("sent", "m2")])
        self.assertTrue(said.startswith("status=done"))
        self.assertIn("receipt=sent", said)
        self.assertEqual(sent, [("Annem", "geliyorum", "m1")])

    def test_somebody_wrote_meanwhile(self):
        said, sent = self.send([("changed", ""), ("sent", "m2")])
        self.assertTrue(said.startswith("status=done"))
        self.assertEqual(len(sent), 2)

    def test_not_seen_is_never_sent_again(self):
        said, sent = self.send([("unverified", "görünmedi"), ("sent", "m2")])
        self.assertTrue(said.startswith("status=unverified"))
        self.assertEqual(len(sent), 1)

    def test_nothing_sent(self):
        self.assertIn("half-written", self.send([("draft", "")])[0])
        self.assertIn("bulamadım", self.send([], title="")[0])
        said, sent = self.send([], title="Baban")
        self.assertTrue(said.startswith("status=failed"))
        self.assertEqual(sent, [])

    def test_without_the_bridge_the_desktop_program_is_used(self):
        self.assertIsNone(self.send([], connected=False)[0])


class Shortcuts(unittest.TestCase):
    def test_a_window_that_is_not_in_front(self):
        from PyQt6.QtGui import QKeySequence, QShortcut
        from PyQt6.QtWidgets import QApplication, QWidget
        from gui import ui_tour
        app = QApplication.instance() or QApplication([])
        w, hits = QWidget(), []
        key = QShortcut(QKeySequence("Ctrl+Shift+H"), w)
        key.activated.connect(lambda: hits.append(1))
        w.show()
        with mock.patch.object(ui_tour, "_in_front", return_value=False):
            ui_tour._type(w, "Ctrl+Shift+H")
            self.assertEqual(hits, [1])
            key.setEnabled(False)
            ui_tour._type(w, "Ctrl+Shift+H")
            self.assertEqual(hits, [1])                 # a shortcut that is off is still found out
        w.close()
        app.processEvents()


if __name__ == "__main__":
    unittest.main()

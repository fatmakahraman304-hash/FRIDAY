"""The audit's real-effect jobs: real, but only on the user's own things, and undone."""
import os
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import function_tests as ft
from core import function_tests_real as fr


class Message(unittest.TestCase):
    def test_without_own_chat_nothing_is_sent(self):
        with mock.patch.object(fr, "_settings", return_value={}), mock.patch.object(fr, "call") as call:
            status, _detail, fix = fr.t_message()
        self.assertEqual(status, fr.SKIP)
        self.assertIn("kendime mesaj", fix)
        call.assert_not_called()

    def test_only_the_users_own_chat_receives_it(self):
        with mock.patch.object(fr, "_settings", return_value={"self_contact": "Murat (Ben)", "self_platform": "WhatsApp"}), \
                mock.patch.object(fr, "call", return_value="status=done action=send_message verified=True") as call:
            self.assertEqual(fr.t_message()[0], fr.OK)
        args = call.call_args[0][1]
        self.assertEqual(args["receiver"], "Murat (Ben)")
        self.assertIn("denetimi", args["message_text"])

    def test_self_check_saves_the_own_chat(self):
        from plugins import self_check
        from memory import config_manager as cm
        with mock.patch.object(cm, "save_plugin_config") as save:
            out = self_check.run({"self_contact": "Murat", "self_platform": "Telegram"})
        save.assert_called_once_with("system_audit", {"self_contact": "Murat", "self_platform": "Telegram"})
        self.assertIn("kendi sohbetine", out)


class Composio(unittest.TestCase):
    def test_read_only_tool_choice(self):
        tools = [{"slug": "GMAIL_SEND_EMAIL", "inputs": ""},
                 {"slug": "GMAIL_FETCH_MESSAGE_BY_ID", "inputs": "message_id*:string"},
                 {"slug": "GMAIL_DELETE_DRAFT", "inputs": ""},
                 {"slug": "GMAIL_FETCH_EMAILS", "inputs": "max_results:integer"}]
        self.assertEqual(fr._read_only_tool(tools)["slug"], "GMAIL_FETCH_EMAILS")
        self.assertIsNone(fr._read_only_tool(tools[:3]))

    def fake(self, connected):
        c = mock.Mock()
        c.is_configured.return_value = True
        c.check.return_value = (True, "ok")
        c._cached_connections.return_value = set()
        c.toolkits.return_value = [{"slug": s, "name": s, "connected": s in connected}
                                   for s in ("gmail", "notion", "googledrive")]
        c.search.return_value = {"tools": [{"slug": "GMAIL_SEND_EMAIL", "toolkit": "gmail", "inputs": ""},
                                           {"slug": "GMAIL_FETCH_EMAILS", "toolkit": "gmail", "inputs": ""}]}
        c.execute.return_value = {"ok": True, "data": {}, "error": ""}
        return c

    def test_every_known_app_gets_a_row_and_connected_ones_are_really_used(self):
        fake = self.fake({"gmail"})
        with mock.patch.dict("sys.modules", {"core.composio": fake}), \
                mock.patch("core.composio", fake, create=True), mock.patch.object(fr, "_offline", return_value=False):
            items = fr.composio_items()
            rows = {t: fn() for t, _a, fn in items}
        self.assertEqual(rows["Composio bağlantısı"][0], fr.OK)
        self.assertEqual(rows["Uygulama: Gmail"][0], fr.OK)
        fake.execute.assert_any_call("GMAIL_FETCH_EMAILS", {})
        self.assertNotIn("GMAIL_SEND_EMAIL", str(fake.execute.call_args_list))
        self.assertEqual(rows["Uygulama: Notion"][0], fr.SKIP)
        self.assertIn("bağla", rows["Uygulama: Notion"][2])
        for app in ("Google Takvim", "Google Dokümanlar", "Google E-Tablolar"):
            self.assertIn(f"Uygulama: {app}", rows)
        self.assertIn("150+ uygulama kataloğu", rows)

    def test_without_key_one_honest_row(self):
        fake = mock.Mock()
        fake.is_configured.return_value = False
        with mock.patch.dict("sys.modules", {"core.composio": fake}), mock.patch("core.composio", fake, create=True):
            items = fr.composio_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0][2]()[0], fr.SKIP)


class Undo(unittest.TestCase):
    def test_delete_confirms_only_its_own_file(self):
        from core import confirm
        target = Path.home() / ".friday-denetim-x" / "deneme2.txt"
        other = confirm._Pending(token="t", key="delete-file", title="", detail="C:/başka/dosya.txt", run=lambda: "",
                                 at=0)
        with mock.patch.object(ft, "call", return_value="[CONFIRMATION_PENDING] ..."), \
                mock.patch.object(confirm, "_pending", other), mock.patch.object(confirm, "resolve") as resolve:
            status = ft._delete_through_confirmation(target)
        self.assertEqual(status[0], ft.FAIL)
        resolve.assert_not_called()

    def test_reminder_only_on_windows(self):
        with mock.patch.object(fr, "WINDOWS", False):
            self.assertEqual(fr.t_reminder()[0], fr.SKIP)

    def test_long_jobs_wait_for_the_internet(self):
        with mock.patch.object(fr, "_offline", return_value=True):
            for fn in (fr.t_dev_build, fr.t_learn_skill, fr.t_image, fr.t_flight, fr.t_prototype):
                self.assertEqual(fn()[0], fr.SKIP, fn.__name__)


class Voice(unittest.TestCase):
    def test_heard_and_answered_from_this_runs_record(self):
        texts = ["FRIDAY açılıyor", "Açılış tamamlandı · FRIDAY dinliyor",
                 "FRIDAY'la konuştun: hava nasıl", "FRIDAY yanıtladı: Güneşli"]
        with mock.patch.object(fr, "_this_run_texts", return_value=texts):
            self.assertEqual(fr.t_voice_session()[0], fr.OK)
            self.assertEqual(fr.t_voice_heard()[0], fr.OK)
        with mock.patch.object(fr, "_this_run_texts", return_value=texts[:2]):
            self.assertEqual(fr.t_voice_heard()[0], fr.WARN)
        with mock.patch.object(fr, "_this_run_texts", return_value=texts[:3]):
            self.assertEqual(fr.t_voice_heard()[0], fr.FAIL)
        with mock.patch.object(fr, "_this_run_texts", return_value=["FRIDAY açılıyor"]):
            self.assertEqual(fr.t_voice_session()[0], fr.FAIL)

    def test_roundtrip_needs_the_desktop(self):
        with mock.patch.dict(ft._player, {"ui": None}):
            self.assertEqual(fr.t_voice_roundtrip()[0], fr.SKIP)


class Catalogue(unittest.TestCase):
    def test_titles_unique_across_all_jobs(self):
        titles = [t for t, _a, _f in ft.tests()]
        self.assertEqual(len(titles), len(set(titles)))
        self.assertGreaterEqual(len(titles), 100)


if __name__ == "__main__":
    unittest.main()

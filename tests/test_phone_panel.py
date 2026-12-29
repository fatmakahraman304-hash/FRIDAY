"""What the phone's own screens may and may not get from this computer (core/phone_panel.py, core/phone_line.py, core/sync_hub.py)."""
import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import full_authority, phone_line, phone_panel as pp, phone_screen, sync_hub


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


class Files(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        home = Path(self.d.name)
        (home / "gelen").mkdir()
        for target, value in (("core.phone_panel._room", lambda: home), ("core.sync_hub._received_dir", lambda: home / "gelen"), ("core.sync_hub._show", mock.Mock())):
            p = mock.patch(target, value)
            p.start()
            self.addCleanup(p.stop)
        pp._coming.clear()

    def put(self, n, of, data, **more):
        return pp.handle("file.put", {"id": "x", "name": "../../ödev.pdf", "n": n, "of": of, "data": b64(data), **more})

    def test_a_file_arrives_whole_and_stays_in_its_folder(self):
        self.assertEqual(self.put(0, 2, b"bir")["got"], {"next": 1})
        self.assertEqual(self.put(0, 2, b"bir")["got"], {"next": 1})                # said twice: written once
        got = self.put(1, 2, b"iki")["got"]
        path = Path(got["path"])
        self.assertEqual((path.read_bytes(), path.parent.name), (b"biriki", "gelen"))
        self.put(0, 1, b"yeni")
        self.assertEqual(path.read_bytes(), b"biriki")                               # nothing there is written over
        self.assertEqual(len(list(path.parent.iterdir())), 2)

    def test_a_missing_or_broken_piece_is_told(self):
        self.assertIn("başı", self.put(1, 2, b"x")["why"])
        self.put(0, 3, b"x")
        self.assertIn("parçası", self.put(2, 3, b"x")["why"])
        self.assertIn("bozuk", pp.handle("file.put", {"id": "y", "name": "a", "n": 0, "of": 1, "data": "%%"})["why"])
        with mock.patch.object(pp, "FILE_MOST", 2):
            self.assertIn("büyük", pp.handle("file.put", {"id": "z", "name": "a", "n": 0, "of": 1, "data": b64(b"123")})["why"])


class Code(unittest.TestCase):
    def setUp(self):
        from code_chat import engine
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.top = Path(self.d.name).resolve()
        self.folder = self.top / "site"
        self.folder.mkdir()
        self.s = engine.Session(self.folder, None, self.top / "store")
        (self.top / "gizli.txt").write_text("dışarıda", encoding="utf-8")
        for target, value in (("core.phone_panel._session", lambda _a: self.s), ("core.phone_panel._room", lambda: self.top)):
            p = mock.patch(target, value)
            p.start()
            self.addCleanup(p.stop)

    def test_only_what_is_in_the_project_comes_out(self):
        (self.folder / ".env").write_text("ANAHTAR=1", encoding="utf-8")
        (self.folder / "a.txt").write_text("a", encoding="utf-8")
        self.assertTrue(pp.handle("code.file", {"id": "1", "path": "a.txt"})["ok"])
        for path in ("../gizli.txt", str(self.top / "gizli.txt"), ".env", "", "yok.txt"):
            self.assertFalse(pp.handle("code.file", {"id": "1", "path": path})["ok"], path)

    def test_a_page_carries_its_own_parts_and_nothing_from_outside(self):
        (self.folder / "s.css").write_text("body{background:url(b.png)}", encoding="utf-8")
        (self.folder / "b.png").write_bytes(b"PNG")
        (self.folder / "index.html").write_text('<link href="s.css"><img src="../gizli.txt"><script src="https://x.test/a.js"></script>', encoding="utf-8")
        got = pp.handle("code.page", {"id": "1", "path": "index.html"})
        html = got["path"].read_text(encoding="utf-8")
        css = base64.b64decode(html.split("data:text/css;base64,")[1].split('"')[0]).decode()
        self.assertIn(b64(b"PNG"), css)
        self.assertIn('src="../gizli.txt"', html)
        self.assertNotIn(b64("dışarıda".encode()), html)
        self.assertIn('src="https://x.test/a.js"', html)

    def test_the_same_conversation_is_not_sent_twice(self):
        self.s._item("assistant", text="merhaba")
        first = pp.handle("code.open", {"id": "1"})["got"]
        self.assertEqual(first["items"][0]["text"], "merhaba")
        self.assertTrue(pp.handle("code.open", {"id": "1", "mark": first["mark"]})["got"]["same"])
        self.s._item("assistant", text="bitti")
        self.assertEqual(len(pp.handle("code.open", {"id": "1", "mark": first["mark"]})["got"]["items"]), 2)


class Asked(unittest.TestCase):
    def test_what_is_not_there_is_refused(self):
        for op in ("os.system", "screen.tap", "", "_code_send"):
            self.assertFalse(pp.handle(op, {})["ok"], op)
        self.assertFalse(pp.handle("hello", None)["ok"])
        with self.assertRaises(ValueError):
            with mock.patch.object(phone_screen, "_gui", mock.Mock()):
                phone_screen.touch("key", {"name": "ctrl+alt+del"})

    def test_a_film_needs_its_audience_and_a_privacy(self):
        self.assertIn("Çocuklar", pp.handle("yt.make", {"topic": "volkan"})["why"])
        self.assertIn("Kimler", pp.handle("yt.upload", {"key": "x"})["why"])

    def test_a_press_is_the_yes_only_when_the_phone_says_so(self):
        with mock.patch.object(full_authority, "phone_said") as said:
            pp.handle("hello", {})
            said.assert_not_called()
            pp.handle("hello", {}, own=True)
            said.assert_called_once()

    def test_the_box_answers_in_json(self):
        sent = {}
        with mock.patch.object(sync_hub, "_reply", lambda cid, text: sent.update({cid: json.loads(text)})), mock.patch.object(sync_hub, "_queue_to") as out:
            sync_hub._phone_asks("a", {"kind": "panel", "op": "hello"})
            sync_hub._phone_asks("b", {"kind": "line", "offer": "çöp"})
            with mock.patch.object(pp, "by_mail", return_value=({"ok": True, "got": {}}, {"data": "AA", "mime": "image/jpeg"})):
                sync_hub._phone_asks("c", {"kind": "panel", "op": "screen.still", "reply_to": "tel"})
        self.assertEqual(sent["a"], {"ok": True, "got": {"v": 1}})
        self.assertFalse(sent["b"]["ok"])
        self.assertEqual(out.call_args[0], ("tel", {"kind": "panel", "of": "c", "data": "AA", "mime": "image/jpeg"}))
        self.assertIsNone(phone_line._line["proc"])                                  # nonsense starts nothing

    def test_a_poke_is_heard_only_by_the_one_it_is_for(self):
        with mock.patch.object(sync_hub, "_update_owner"), mock.patch.dict(sync_hub._state, {"presence": {}}):
            sync_hub._state.pop("poke", None)
            sync_hub._presence_seen({"v": 1, "id": "tel", "poke": "baska"})
            self.assertNotIn("poke", sync_hub._state)
            sync_hub._presence_seen({"v": 1, "id": "tel", "poke": sync_hub.device_id()})
            self.assertTrue(sync_hub._state.pop("poke"))


if __name__ == "__main__":
    unittest.main()

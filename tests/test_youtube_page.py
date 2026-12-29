"""The YouTube screen in the real window: a topic becomes a film on it, is watched and sent only by the owner's press; and what a model draws is only shapes."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import youtube_channel as yc, youtube_draw as yd, youtube_film as yf, youtube_sound as snd
from plugins import youtube_studio as ys

GOOD = '<svg viewBox="0 0 9 9"><defs><linearGradient id="s"><stop offset="0" stop-color="#fff"/></linearGradient></defs><g><rect width="9" height="9" fill="url(#s)"/><circle r="3"/><path d="M0,0 L3,3"/></g></svg>'


class Drawing(unittest.TestCase):
    def test_only_shapes_come_through(self):
        bad = GOOD.replace("<g>", '<g onclick="alert(1)" style="fill:url(http://x);stroke:#abc"><foreignObject><b/></foreignObject><image href="file:///c:/x"/><use href="#s"/><animate/><style>*{}</style><text>x</text>')
        flat = json.dumps(yd.clean(bad, "p"))
        for word in ("onclick", "http", "foreign", "image", "use", "animate", "style", "text", "file:"):
            self.assertNotIn(word, flat)
        self.assertIn('"stroke": "#abc"', flat)
        self.assertIn("url(#p-s)", flat)
        self.assertIn('"id": "p-s"', flat)

    def test_what_is_no_drawing_is_refused(self):
        for svg in ("sorry", "<svg></svg>", '<!DOCTYPE x [<!ENTITY a "b">]>' + GOOD, GOOD.replace("<g>", "<g>&a;"), "<svg><g></svg>", "<svg>" + "<circle r='1'/>" * 900 + "</svg>"):
            if svg.startswith("<!DOCTYPE"):
                yd.clean(svg, "p")                               # the declaration stands outside and is not read
                continue
            with self.assertRaises(yd.DrawError):
                yd.clean(svg, "p")

    def test_the_script_may_only_use_what_is_drawn(self):
        raw = {"cast": [{"id": "ali", "kind": "person", "person": {"hair": "curly", "skin": "red", "glasses": True, "hat": "bomb"}}], "drawings": [{"id": "Eski Pazar", "kind": "place", "what": "a market"}, {"id": "bos", "kind": "thing", "what": "unused"}],
               "scenes": [{"kind": "stage", "place": "eski pazar", "actors": [{"id": "ali"}], "things": [{"name": "inek"}, {"name": "at"}], "bubble": "Bir iki üç dört beş altı"}]}
        film = yf.fit(raw, "anlatim", drawn=["inek"])
        sc = film["scenes"][0]
        self.assertEqual((sc["place"], [t["name"] for t in sc["things"]], sc["bubble"]), ("eski-pazar", ["inek"], "Bir iki üç dört beş"))
        self.assertEqual(sorted(d["id"] for d in film["drawings"]), ["eski-pazar", "inek"])
        self.assertEqual(film["cast"][0]["person"], {"hair": "curly", "glasses": True, "beard": False, "hat": ""})
        yf._without(film, {})
        self.assertIn(film["scenes"][0]["place"], yf.PLACES)
        self.assertEqual(film["scenes"][0]["things"], [])


class Screen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from gui.youtube_page import YoutubePage
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.on = True
        for p in (mock.patch.object(ys, "_path", lambda: self.dir / "y.json"), mock.patch.object(yf, "HOME", self.dir / "YouTube"), mock.patch.object(yc, "connected", lambda: self.on), mock.patch.object(yc, "channel_name", lambda: "Deneme")):
            p.start()
            self.addCleanup(p.stop)
        ys._job.update(state="idle", note="", stage="", folder="", kind="", topic="")
        ys._steps.clear()
        self.page = YoutubePage()
        self.addCleanup(self.page.deleteLater)
        self.addCleanup(self.page.hide)
        self.page.resize(1500, 950)
        self.page.show()

    def wait(self, cond, seconds=10):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            if cond():
                return True
            time.sleep(0.01)
        return False

    def film(self, a):
        d = self.dir / f"film{len(ys._book()['films'])}"
        d.mkdir()
        (d / "video.mp4").write_bytes(b"x")
        (d / "film.json").write_text(json.dumps({"scenes": [{"lines": [{"name": "Pofi", "text": "Merhaba dünya"}]}]}), "utf-8")
        f = {"folder": str(d), "title": a["topic"], "description": "Açıklama", "tags": ["etiket"], "category": "1", "format": a["format"], "tall": True, "kids": a["kids"], "realistic": False, "at": 1.0, "id": "", "privacy": "", "sent": 0.0, "views": 0}
        ys._change(lambda b: b["films"].append(f))
        ys._job["folder"] = str(d)
        return f

    def test_from_the_topic_to_the_channel(self):
        p, made, sent = self.page, [], []

        def make(_pl, a, *_x, **_k):
            made.append(a)
            ys._card(None, "senaryo yazılıyor")
            return self.film(a)
        p._create()
        self.assertIn("konuyu yaz", p.job_note.text())
        p.topic.setPlainText("Dinozorlar nasıl yok oldu?")
        p.voice.setCurrentIndex(1)
        p.tone.set_value("dramatik")
        with mock.patch.object(ys, "_make", make), mock.patch.object(ys, "_engine_first", lambda *_a: ""), mock.patch.object(yc, "upload", lambda _f, **k: sent.append(k) or "VID"), \
                mock.patch.object(yc, "state", lambda _v: {"privacy": "unlisted", "upload": "uploaded", "why": ""}), mock.patch.object(yc, "cover"):
            p.make_btn.click()
            self.assertTrue(self.wait(lambda: not p.result.isHidden()))
            self.assertEqual((made[0]["voice"], made[0]["tone"], made[0]["drawn"], made[0]["captions"], made[0]["kids"], made[0]["shorts"]), ("Charon", "dramatik", True, "big", True, True))
            self.assertIn("Pofi: Merhaba dünya", p.script.toPlainText())
            self.assertEqual(sent, [])                                   # nothing goes out by itself
            p.privacy.setCurrentIndex(1)
            self.assertTrue(self.wait(lambda: p.upload_btn.isEnabled()))
            p.upload_btn.click()
            self.assertTrue(self.wait(lambda: "youtu.be/VID" in p.upload_note.text()))
        self.assertEqual((sent[0]["privacy"], sent[0]["kids"]), ("unlisted", True))
        p._tick()
        self.assertFalse(p.upload_btn.isEnabled())
        p.go(1)
        self.assertEqual(p.films.count(), 1)

    def test_without_a_channel_it_cannot_be_sent(self):
        self.on = False
        f = self.film({"topic": "x", "format": "anlatim", "kids": False})
        self.page.show_film(f["folder"])
        self.page._tick()
        self.assertFalse(self.page.upload_btn.isEnabled())
        self.assertIn("Kurulum", self.page.upload_note.text())
        self.assertIn("Kurulum", ys.send(f["folder"], "public"))

    def test_a_childrens_format_cannot_be_called_grown_up(self):
        p = self.page
        p.format.setCurrentIndex(p.format.findData("anlatim"))
        p.kids.set_value(False)
        self.assertFalse(p.wishes()["kids"])
        p.format.setCurrentIndex(p.format.findData("cocuk_dizi"))
        self.assertTrue(p.wishes()["kids"])
        self.assertFalse(p.kids.isEnabled())
        self.assertLess(p.wishes()["seconds"], 60)
        p.shape.set_value(False)
        p._seconds_changed()
        p.seconds.setValue(96)
        self.assertEqual(p.wishes()["seconds"], 480)

    def test_friday_does_not_listen_to_the_film(self):
        import sys
        import types
        with mock.patch.dict(sys.modules, {"sounddevice": sys.modules.get("sounddevice") or types.ModuleType("sounddevice")}):
            source = (Path(yf.__file__).parent.parent / "main.py").read_text("utf-8")
        self.assertIn('"core.youtube_sound"), "on_air"', source)
        snd.on_air.set()
        self.addCleanup(snd.on_air.clear)
        self.page.player.stop()

    def test_it_fits_a_small_window(self):
        for w, h in ((820, 580), (1200, 700), (1900, 1050)):
            self.page.resize(w, h)
            self.wait(lambda: False, 0.1)
            for i in range(4):
                self.page.go(i)
                self.wait(lambda: False, 0.05)
                self.assertLessEqual(self.page.minimumSizeHint().width(), w)


if __name__ == "__main__":
    unittest.main()

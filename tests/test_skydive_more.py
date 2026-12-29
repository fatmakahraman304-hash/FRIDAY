"""Skydive: keys together, drawing by command, programs that are not there, jokes, and the picture on the card."""
import io
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from core import reflex, skydive as sky, skydive_card as cards, skydive_picture as pics, skydive_play as play, skydive_programs as programs
from tests.test_skydive_live import Case


def jpeg(color="white", size=(300, 200)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG")
    return buf.getvalue()


class Pad:
    def __init__(self):
        self.down, self.most, self.log = set(), 0, []

    def together(self, keys, seconds, wait):
        self.down |= set(keys)
        self.most = max(self.most, len(self.down))
        self.log.append((tuple(keys), seconds))
        wait(seconds)
        self.down.clear()


class Together(Case):
    def test_many_keys_at_once_and_one_after_another(self):
        pad = Pad()
        d = self.desk(["Tuval"], {"actions": [{"action": "keys_together", "keys": ["w", "d", "space"], "seconds": 0.05},]},
                      {"actions": [{"action": "keys_together", "steps": [{"keys": ["a"], "seconds": 0.02}, {"keys": ["s", "f"], "seconds": 0.02}]}]},
                      {"actions": [{"action": "keys_together", "keys": ["all"], "seconds": 0.02}]}, {"actions": [{"action": "done"}]}, game_hands=lambda: pad)
        d.s.tell("w d ve boşluğa birlikte bas, sonra sırayla, sonra hepsine")
        self.assertTrue(d.until(lambda: len(pad.log) == 4 and not d.s.busy, 8), pad.log)
        self.assertEqual(pad.log[0], (("w", "d", "space"), 0.05))
        self.assertEqual(pad.most, len(reflex.KEYS))
        for bad in ("alt", "ctrl+w", ["win"], "enter", []):
            with self.assertRaises(ValueError):
                reflex.keys_of(bad)


class Programs(Case):
    def test_they_are_known_by_what_he_calls_them(self):
        for said, name in (("autocad", "AutoCAD"), ("oto kadi", "AutoCAD"), ("3ds max", "3ds Max"), ("d5 render i", "D5 Render"), ("rhino yu", "Rhino"), ("sketchup i", "SketchUp")):
            self.assertEqual(sky._app(said), name, said)
        self.assertEqual(sky.quick("lumionu aç"), [{"action": "open_app", "text": "Lumion"}])
        self.assertEqual(sky._app("elma"), "")

    def test_one_that_is_not_there_is_said_at_once(self):
        here = lambda: {"autocad": False, "blender": True}  # noqa: E731
        self.assertIn("kurulu değil", programs.missing("AutoCAD", here))
        self.assertIn("Kurulu olan: Blender", programs.missing("AutoCAD", here))
        self.assertEqual([programs.missing(n, here) for n in ("Blender", "Chrome", "Revit")], ["", "", ""])
        self.assertEqual(programs.missing("AutoCAD", lambda: 1 / 0), "")
        d = self.desk([], missing=lambda n: programs.missing(n, here))
        d.s.tell("autocad aç")
        d.idle()
        self.assertEqual(d.hands.did, [])
        self.assertIn("AutoCAD bu bilgisayarda kurulu değil", str(d.shown))

    def test_drawing_by_command(self):
        lines = ["LINE", "0,0", "500,0", ""]
        d = self.desk(["Tuval"], {"actions": [{"action": "commands", "lines": lines}]}, {"actions": [{"action": "done"}]}, front=lambda: "acad.exe", front_title=lambda: "")
        real = d.s.pilot.look

        def look():
            v, j, m = real()
            v.app = "acad.exe"
            return v, j, m
        d.s.pilot.look = look
        d.s.tell("autocad'de beş metrelik bir çizgi çiz")
        self.assertTrue(d.until(lambda: not d.s.busy and d.s.jobs.empty() and d.hands.did, 8))
        did = [(a, b) for a, b in d.hands.did]
        self.assertEqual([b for a, b in did if a.startswith("type")], ["D", "YNMODE", "0", "LINE", "0,0", "500,0"], did)
        self.assertEqual(sum(b == "enter" for _a, b in did), 6)
        self.assertIn("ÇİZİM KOMUTLA YAPILIR", d.asked[0])
        for bad in ("SHELL", "_START", "(startapp \"cmd\")", "NETLOAD", "(command \"SHELL\")", "script", "_-RunPythonScript"):
            with self.assertRaises(ValueError, msg=bad):
                programs.script(["LINE", bad])
        self.assertEqual(programs.script(["_LINE", "0,0", None, "SCALE", "STRETCH"]), ["_LINE", "0,0", "", "SCALE", "STRETCH"])


class Jokes(Case):
    def test_he_chooses_how_she_writes(self):
        kept = {}
        with mock.patch.object(sky, "_config", lambda: dict(kept)), mock.patch.object(sky, "_save", lambda **v: kept.update(v)):
            d = self.desk(["A"], {"say": "Bu kadar sekmeyle uçak bile kalkmaz 🛫😂", "actions": [{"action": "done"}]}, {"actions": [{"action": "done"}]})
            d.s.tell("bana bir şaka yap")
            d.idle()
            self.assertIn("ŞAKACI KİP", d.asked[0])
            self.assertIn("🛫😂", str(d.shown))
            d.s.tell("ciddi ol")
            self.assertEqual((kept["humour"], sky.settings()["humour"]), ("serious", "serious"))
            d.s.tell("sayfaya bak bakalım")
            d.idle()
            self.assertIn("CİDDİ KİP", d.asked[-1])


class Kept(unittest.TestCase):
    def test_the_best_plan_of_a_game_is_kept(self):
        with tempfile.TemporaryDirectory() as t:
            f, m = Path(t) / "g.json", {"w": 1280, "h": 720}
            plan = {"action": "play", "region": [0, 0, 9, 9], "rules": [{"do": "mouse"}]}
            self.assertTrue(play.keep("Ateş ve Su 1 - Google Chrome", plan, m, 20, False, f))
            self.assertFalse(play.keep("Ateş ve Su 2 - Google Chrome", {**plan, "rules": []}, m, 12, False, f))       # worse than before
            self.assertTrue(play.keep("Ateş ve Su", {**plan, "rules": [{"do": "path"}]}, m, 15, True, f))              # it reached the end
            self.assertIn('"do": "path"', play.kept("Ateş ve Su - bölüm 3 - Google Chrome", f))
            self.assertEqual(play.kept("Başka", f), "")


class Picture(Case):
    ROWS = [{"thumb": f"t{i}", "full": f"f{i}", "title": f"Motor {i}", "page": "https://www.ornek.org/x"} for i in range(3)]

    def test_the_line_about_the_picture_never_stands_on_the_card(self):
        raw = "[[resim: V8 engine | parçalı]]\nYakıtı harekete çevirir."
        for i in range(1, raw.index("]]")):
            self.assertEqual(cards.picture_of(raw[:i]), ("", False, ""), raw[:i])
        self.assertEqual(cards.picture_of(raw), ("V8 engine", True, "Yakıtı harekete çevirir."))
        self.assertEqual(cards.picture_of("Düz yazı"), ("", False, "Düz yazı"))
        self.assertEqual([cards.pictures(s) for s in ("bunu ozetle", "resmiyle ozetle", "resimsiz ozetle")], ["may", "must", "no"])
        self.assertTrue(cards.wanted("bu motor ne ise yariyor"))

    def test_a_real_one_in_parts_or_a_photo_and_then_a_drawing(self):
        made = []

        def run(choose, **k):
            return list(pics.pictures("V8 engine", True, find=lambda _q: self.ROWS, get=lambda _u: jpeg(), choose=choose, make=lambda p: (made.append(p), ("/tmp/x.png", ""))[1], **k))
        got = run(lambda _j, _a: 2)
        self.assertEqual((len(got), got[0]["under"], got[0]["drawn"], made), (1, "Motor 1 (ornek.org)", False, []))
        got = run(lambda _j, ask: 1 if "fotoğraf" in ask else 0)
        self.assertEqual([g["drawn"] for g in got], [False, True])
        self.assertEqual(got[1]["under"], pics.DRAWN)
        self.assertIn("Exploded view", made[0])
        self.assertEqual(run(lambda _j, _a: 2, stop=lambda: True), [])

    def test_words_and_picture_come_side_by_side(self):
        go = threading.Event()
        handle, name = tempfile.mkstemp(suffix=".jpg")
        os.close(handle)
        path = Path(name)
        path.write_bytes(jpeg("red"))
        self.addCleanup(lambda: path.unlink(missing_ok=True) if os.name != "nt" else None)      # Windows keeps it while the document reads it

        def find(name, apart, stop):
            go.wait(5)
            yield {"path": str(path), "under": f"{name} {apart}", "drawn": False}

        def writer(*_a):
            yield "[[resim: V8 engi"
            yield "ne | parçalı]]\nYakıtı"
            yield " harekete çevirir."
        d = self.desk(["A"], writer=writer, find_picture=find, read_text=lambda _v: {"selected": "", "text": "motor"})
        d.s.tell("bu motor ne işe yarıyor, özetle")
        self.assertTrue(d.until(lambda: d.s.card and d.s.card["text"] and not d.s.busy, 6))
        self.assertEqual(d.s.card["text"], "Yakıtı harekete çevirir.")
        self.assertNotIn("[[", str(d.shown))
        go.set()                                            # the picture comes later; nothing waited for it
        self.assertTrue(d.until(lambda: d.s.card.get("picture"), 3))
        self.assertEqual(d.s.card["under"], "V8 engine True")
        with tempfile.TemporaryDirectory() as t:
            doc = cards.save("Motor", d.s.card["text"], Path(t), picture=str(path), under="x")
            from docx import Document
            self.assertEqual(len(Document(str(doc)).inline_shapes), 1)


if __name__ == "__main__":
    unittest.main()

"""The full Holo Masa: blueprints stay inside their limits, wishes find the right model, files are taken in safely, spoken orders are honest."""
import io
import json
import os
import struct
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import holo_blueprint, holo_engine as he, holo_glb, holo_ready
from core.holo_desk import BRINGS, STAGE
from plugins import holo_desk as command


def glb(doc, binary=b""):
    head = json.dumps(doc).encode()
    head += b" " * (-len(head) % 4)
    body = struct.pack("<II", len(head), holo_glb.JSON) + head + (struct.pack("<II", len(binary), holo_glb.BIN) + binary if binary else b"")
    return b"glTF" + struct.pack("<II", 2, 12 + len(body)) + body


def triangle(**more):
    return {"asset": {"version": "2.0"}, "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}], "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}],
            "bufferViews": [{"buffer": 0, "byteLength": 36}], "buffers": [{"byteLength": 36}], **more}


class Blueprints(unittest.TestCase):
    def test_every_ready_model_is_whole(self):
        for key in holo_ready.READY:
            plan = holo_ready.plan(key)
            self.assertEqual(plan["dropped"], 0, key)
            self.assertGreaterEqual(len(plan["parts"]), 7, key)
            self.assertTrue(all(p["info"] for p in plan["parts"]), key)
            self.assertEqual(len({p["name"] for p in plan["parts"]}), len(plan["parts"]), key)

    def test_ready_models_only_by_their_own_name(self):
        self.assertEqual(holo_ready.match("Jet motoru"), "jet")
        self.assertEqual(holo_ready.match("GÜNEŞ SİSTEMİ"), "gunes")
        for other in ("motor", "motosiklet", "kol saati", "saat", "villa planı", ""):
            self.assertEqual(holo_ready.match(other), "", other)

    def test_what_a_model_writes_is_held_to_its_limits(self):
        plan = holo_blueprint.check({"title": "<b>Ev</b>", "size_m": True, "materials": {"x": {"color": "url(http://a)"}, "y": {"color": "#112233", "metal": 9}}, "parts": [
            {"name": "Duvar", "shapes": [{"type": "box", "size": [1, -2, 3], "mat": "y", "repeat": {"n": 99999, "step": [1, 0, 0]}}, {"type": "box", "size": [1, float("nan"), 1]}, {"type": "script", "code": "alert(1)"}, {"type": "sphere"}, "çöp"]},
            {"name": "Boş", "shapes": []}, 7, {"name": "Yay", "spin": {"axis": "q", "speed": 1e9}, "shapes": [{"type": "coil", "r": 1, "wire": .1, "h": 2, "turns": 1e9}]}]})
        wall, coil = plan["parts"]
        self.assertEqual((wall["shapes"][0]["size"], wall["shapes"][0]["repeat"]["n"], len(wall["shapes"])), ([1, 2, 3], holo_blueprint.MOST_COPIES, 1))
        self.assertEqual((coil["shapes"][0]["turns"], coil["spin"]["axis"], coil["spin"]["speed"]), (60, "y", 20))
        self.assertEqual((list(plan["materials"]), plan["materials"]["y"]["metal"], plan["size_m"], plan["dropped"]), (["y"], 1, 0, 4))
        self.assertNotIn("<", plan["title"])
        for bad in (None, [], {}, {"parts": []}, {"parts": [{"shapes": [{"type": "box"}]}]}):
            with self.assertRaises(ValueError):
                holo_blueprint.check(bad)

    def test_compose_asks_once_more_and_then_says_no(self):
        good = {"title": "Masa", "parts": [{"name": n, "shapes": [{"type": "box", "size": [1, 1, 1]}]} for n in "abc"]}
        with patch("core.gemini.as_json", side_effect=[None, good]) as ask:
            self.assertEqual(len(holo_blueprint.compose("masa", lambda *_: None)["parts"]), 3)
            self.assertEqual(ask.call_count, 2)
        with patch("core.gemini.as_json", return_value=None), self.assertRaises(ValueError):
            holo_blueprint.compose("masa", lambda *_: None)


class Changes(unittest.TestCase):
    def setUp(self):
        self.plan = holo_ready.plan("motor")

    def test_only_what_was_said_changes(self):
        new, names = holo_blueprint.patched(self.plan, {"paint": [{"part": "ÜST KAPAK", "mat": "gold"}], "remove": ["Bujiler"], "parts": [{"name": "Turbo", "shapes": [{"type": "sphere", "r": 1}]}, {"name": "Volan", "info": "Ağır."}]})
        self.assertEqual(sorted(names), ["Turbo", "Volan", "Üst kapak"])
        old, now = ({p["name"]: p for p in x["parts"]} for x in (self.plan, new))
        self.assertNotIn("Bujiler", now)
        self.assertEqual((now["Volan"]["shapes"], now["Volan"]["spin"], now["Volan"]["info"]), (old["Volan"]["shapes"], old["Volan"]["spin"], "Ağır."))
        for n in set(old) - {"Bujiler", "Volan", "Üst kapak"}:
            self.assertEqual(now[n], old[n])
        self.assertEqual(new["turn"], self.plan["turn"])

    def test_a_change_that_changed_nothing_is_not_told_as_done(self):
        for raw in (None, [], {}, {"parts": "x"}, {"paint": [{"part": "Yok", "mat": "gold"}]}, {"remove": ["Yok"]}):
            with self.assertRaises(ValueError):
                holo_blueprint.patched(self.plan, raw if raw != {"parts": "x"} else {"parts": ["x"]})
        with patch("core.gemini.as_json", return_value={}) as ask, self.assertRaises(ValueError):
            holo_blueprint.change(self.plan, "büyüt", log=lambda *_: None)
        self.assertEqual(ask.call_count, 2)

    def test_the_second_look_never_ruins_a_drawing(self):
        for raw in (None, {"parts": []}, {"remove": [p["name"] for p in self.plan["parts"][:12]]}, {"parts": [{"name": "Volan", "shapes": [{"type": "?"}]}], "remove": "x"}):
            with patch("core.gemini.as_json", return_value=raw):
                got = holo_blueprint.improve(self.plan, "motor", None)
                self.assertTrue(got is None or len(got["parts"]) >= len(self.plan["parts"]) * .8, raw)


class ByHand(unittest.TestCase):
    def test_cuts_are_held_to_their_limits(self):
        box = {"type": "box", "size": [1, 1, 1]}
        p = holo_blueprint.check({"parts": [{"name": "Duvar", "shapes": [box], "cut": [{**box, "repeat": {"n": 20, "step": [1, 0, 0]}}, {**box, "repeat": {"n": 9, "step": [1, 0, 0]}}, {"type": "coil", "r": 1, "wire": .1, "h": 1, "turns": 3}, "x"], "fix": {"scale": [0, 900, -2]}}]})
        self.assertEqual((len(p["parts"][0]["cut"]), p["dropped"], p["parts"][0]["fix"]["scale"]), (1, 3, [.05, 20, 2]))
        self.assertNotIn("cut", holo_blueprint.check({"parts": [{"shapes": [box], "cut": "x"}]})["parts"][0])

    def test_only_the_part_that_was_set_changes(self):
        plan = holo_ready.plan("villa")
        new = holo_blueprint.adjusted(plan, "Çatı", mat="wood", shift=[0, 1, 0])
        for a, b in zip(plan["parts"], new["parts"]):
            (self.assertNotEqual if a["name"] == "Çatı" else self.assertEqual)(a, b)
        again = holo_blueprint.adjusted(new, "Çatı", shift=[0, 1, 0])
        self.assertEqual(next(p for p in again["parts"] if p["name"] == "Çatı")["fix"]["shift"], [0, 2, 0])
        for wrong in ({"part": "Yok"}, {"part": "Çatı"}, {"part": "Çatı", "color": "red"}, {"part": "Çatı", "mat": "hava"}):
            with self.assertRaises(ValueError):
                holo_blueprint.adjusted(plan, **wrong)

    def test_a_colour_keeps_what_the_material_is(self):
        new = holo_blueprint.adjusted(holo_ready.plan("jet"), "Fan", color="#00FF00")
        mat = new["materials"]["renk Fan"]
        self.assertEqual((mat["base"], mat["color"]), ("titanium", "#00ff00"))
        self.assertEqual(holo_blueprint.adjusted(new, "Fan", color="#0000ff")["materials"]["renk Fan"]["base"], "titanium")

    def test_make_needs_words_or_a_picture(self):
        player = Mock()
        player.holo_desk_command.return_value = {"status": "started"}
        self.assertIn("[failed]", command.run({"mode": "make"}, player))
        self.assertIn("[started]", command.run({"mode": "make", "picture": True}, player))
        self.assertIn("[started]", command.run({"mode": "make", "path": "a.png"}, player))


class Files(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def test_a_gltf_may_only_bring_its_own_files(self):
        (self.tmp / "gizli.txt").write_text("x" * 36)
        inside = self.tmp / "model"
        inside.mkdir()
        path = inside / "a.gltf"
        for uri in ("../gizli.txt", "file:///etc/passwd", "yok.bin"):
            path.write_text(json.dumps(triangle(buffers=[{"byteLength": 36, "uri": uri}])))
            with self.assertRaises(ValueError):
                holo_glb.settle(path, self.tmp / "o.glb")
        self.assertFalse((self.tmp / "o.glb").exists())

    def test_old_metal_stays_metal(self):
        path = self.tmp / "a.glb"
        path.write_bytes(glb(triangle(materials=[{"extensions": {"KHR_materials_pbrSpecularGlossiness": {"diffuseFactor": [0, 0, 0, 1], "specularFactor": [.9, .8, .3], "glossinessFactor": .8}}}]), b"\0" * 36))
        doc, _ = holo_glb._chunks(holo_glb.settle(path, self.tmp / "o.glb").read_bytes())
        self.assertEqual((doc["materials"][0]["pbrMetallicRoughness"]["metallicFactor"], doc["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"][:3]), (1, [.9, .8, .3]))

    def test_half_and_foreign_files_are_refused_in_words(self):
        whole = glb(triangle(), b"\0" * 36)
        for data in (b"", b"<html>", whole[:-9], glb({"asset": {}}), glb(triangle(extensionsRequired=["KHR_draco_mesh_compression"]), b"\0" * 36)):
            path = self.tmp / "a.glb"
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                holo_glb.settle(path, self.tmp / "o.glb")

    def test_an_archive_cannot_write_outside(self):
        box = io.BytesIO()
        with zipfile.ZipFile(box, "w") as z:
            z.writestr("../kotu.gltf", "{}")
            z.writestr("run.exe", "x")
            z.writestr("scene.gltf", "{}")
        self.assertEqual(holo_glb.unzip(box.getvalue(), self.tmp / "z"), self.tmp / "z" / "scene.gltf")
        self.assertEqual(sorted(p.name for p in self.tmp.rglob("*") if p.is_file()), ["scene.gltf"])

    def test_own_files(self):
        with patch.object(he, "folder", lambda: self.tmp):
            src = self.tmp / "salon masası.glb"
            src.write_bytes(glb(triangle(), b"\0" * 36))
            thing = he.open_file(f'"{src}"')
            self.assertEqual((thing["kind"], thing["title"]), ("glb", "salon masası"))
            self.assertEqual([r["title"] for r in he.shelf()], ["salon masası"])
            for name, word in (("a.dwg", "DXF"), ("a.exe", "koyamıyorum")):
                (self.tmp / name).write_bytes(b"x")
                with self.assertRaisesRegex(ValueError, word):
                    he.open_file(self.tmp / name)
            with self.assertRaisesRegex(ValueError, "bulamadım"):
                he.open_file(self.tmp / "yok.glb")

    def test_a_plan_lies_down_in_layers_and_in_metres(self):
        dxf = self.tmp / "kat.dxf"
        line = lambda layer, *p: ["0", "LINE", "8", layer, "10", p[0], "20", p[1], "11", p[2], "21", p[3]]               # noqa: E731
        rows = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "5", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES", *line("DUVAR", 0, 0, 1000, 0), *line("DUVAR", 1000, 0, 1000, 800), *line("KAPI", 100, 0, 190, 0), "0", "ENDSEC", "0", "EOF"]
        dxf.write_text("\n".join(map(str, rows)) + "\n")
        thing = he.open_file(dxf)
        self.assertEqual({x["name"] for x in thing["lines"]}, {"DUVAR", "KAPI"})
        self.assertAlmostEqual(thing["size_m"], 10)


class Wishes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        p = patch.object(he, "folder", lambda: self.tmp)
        p.start()
        self.addCleanup(p.stop)

    def test_the_last_word_is_what_the_thing_is(self):
        self.assertEqual(he.fits("human heart", "Realistic Human Heart"), 1)
        self.assertEqual(he.fits("race car", "Race track"), 0)
        self.assertGreater(he.fits("V8 engine", "Chevrolet V8 Engines"), .9)
        self.assertEqual(he.fits("chair", "Hair salon"), 0)

    def test_the_way_follows_the_wish(self):
        order = []

        def way(name, ok):
            def go(*_a):
                order.append(name)
                if ok:
                    return {"title": name}
                raise he.Nothing(name + " yok.")
            return go
        for said, how, ways, want in (("kalp", "auto", (False, False, True), ["library", "generate", "parts"]), ("saç kurutma makinesinin iç yapısı", "auto", (True, True, True), ["parts"]), ("kedi", "generate", (True, True, True), ["generate"])):
            order.clear()
            with patch.object(he, "_from_library", way("library", ways[0])), patch.object(he, "generate", way("generate", ways[1])), patch.object(he, "draw", way("parts", ways[2])), patch.object(he, "english", lambda s: s):
                he.bring(said, how=how, log=lambda *_: None)
            self.assertEqual(order, want, said)
        with patch.object(he, "_from_library", way("library", 0)), patch.object(he, "generate", way("generate", 0)), patch.object(he, "draw", way("parts", 0)), self.assertRaisesRegex(RuntimeError, "library yok.*generate yok.*parts yok"):
            he.bring("kalp", "heart", log=lambda *_: None)

    def test_no_library_is_not_nothing_found(self):
        with patch.object(he, "_get", side_effect=ConnectionError("x")), self.assertRaises(ConnectionError):
            he.search("chair", lambda *_: None)

    def test_a_broken_model_gives_way_to_the_next(self):
        rows = [{"from": "sketchfab", "id": c * 32, "title": t, "pic": b""} for c, t in (("a", "Bir"), ("b", "İki"))]
        with patch.object(he, "search", lambda *_: rows), patch.object(he, "fetch", side_effect=[ValueError("bozuk"), {"title": "İki"}]):
            thing = he._from_library("sandalye", "chair", lambda *_: None)
        self.assertEqual((thing["title"], [o["on"] for o in thing["others"]]), ("İki", [False, True]))

    def test_the_shelf_forgets_the_oldest_with_its_file(self):
        with patch.object(he, "KEEP", 2):
            for n in "abc":
                (self.tmp / f"{n}.glb").write_bytes(b"x")
                he._keep(he._thing(self.tmp / f"{n}.glb", n), self.tmp / f"{n}.glb")
        self.assertEqual([r["title"] for r in he.shelf()], ["c", "b"])
        self.assertFalse((self.tmp / "a.glb").exists())


class Spoken(unittest.TestCase):
    def test_every_order_has_its_words(self):
        for mode in STAGE:
            if mode in ("photo", "state"):
                continue
            player = Mock()
            player.holo_desk_command.return_value = {"status": "done", "parts": ["A"], "part": "A", "title": "T", "size": "1 m"}
            said = command.run({"mode": mode, "part": "a", "look": "holo", "meters": 2, "name": "t"}, player)
            self.assertTrue(said.startswith("[done]"), (mode, said))
        for mode in ("photo", "state", "patlat"):
            self.assertIn("[failed]", command.run({"mode": mode}, Mock()))

    def test_bringing_is_not_said_to_be_done(self):
        player = Mock()
        player.holo_desk_command.return_value = {"status": "started"}
        said = command.run({"mode": "show", "query": "kalp", "english": "human heart"}, player)
        self.assertTrue(said.startswith("[started]"))
        order = player.holo_desk_command.call_args[0][0]
        self.assertEqual(order["english"], "human heart")
        for result, word in (({"asked": "kalp", "error": "İnternet yok."}, "Could not"), ({"title": "Kalp", "parts": 3, "credit": "X"}, "now stands")):
            player.request_say.reset_mock()
            order["report"](result)
            end = time.monotonic() + 3
            while not player.request_say.called and time.monotonic() < end:
                time.sleep(.01)
            self.assertIn(word, player.request_say.call_args[0][0])

    def test_numbers_are_held(self):
        player = Mock()
        player.holo_desk_command.return_value = {"status": "done"}
        command.run({"mode": "section", "at": 55, "axis": "w", "on": "false"}, player)
        self.assertEqual(player.holo_desk_command.call_args[0][0], {"mode": "section", "at": 1, "on": False})
        self.assertIn("[failed]", command.run({"mode": "scale", "factor": float("nan")}, player))


class Window(unittest.TestCase):
    """The desk without the page: what it says when it cannot do a thing. The page itself is tried by tools/verify_holo_stage.py."""
    def test_without_the_page_nothing_is_promised(self):
        from PyQt6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from gui.holo_desk import HoloDesk
        with tempfile.TemporaryDirectory() as tmp, patch("gui.holo_stage.available", return_value=False):
            desk = HoloDesk(notes_path=Path(tmp) / "n.json", web=True)
            self.assertIn("WebEngine", desk.bring({"mode": "show", "query": "kalp"}))
            box = []
            desk.order({"do": "explode"}, box.append)
            self.assertFalse(box[0]["ok"])
            from types import SimpleNamespace
            from gui.window import MainWindow
            owner = SimpleNamespace(_holo_desk=desk, _log=Mock(), _cam_stop=Mock(), _gesture_stop=Mock(), _hud_cam_stack=Mock())
            owner._holo_desk_command = lambda r: MainWindow._holo_desk_command(owner, r)
            event = Mock()
            for params, status in (({"mode": "explode"}, "failed"), ({"mode": "show", "query": "x"}, "failed")):
                request = {"params": params, "event": event}
                MainWindow._holo_desk_command(owner, request)
                self.assertEqual(request["result"]["status"], status)
                self.assertTrue(event.set.called)
                event.reset_mock()
            desk.close()
            app.processEvents()

    def test_the_page_may_read_only_what_is_on_the_table(self):
        from PyQt6.QtCore import QUrl

        from gui import holo_stage as hs
        stage = type("S", (), {"_files": {Path("/tmp/model.glb").resolve()}})()
        ok = lambda u: hs.HoloStage.allowed(stage, u)                                                                          # noqa: E731
        self.assertTrue(ok(QUrl.fromLocalFile(str(hs.HOLO_ROOT / "holo.js"))) and ok(QUrl.fromLocalFile("/tmp/model.glb")))
        for bad in (QUrl("https://example.com/a.js"), QUrl("http://127.0.0.1/"), QUrl.fromLocalFile("/tmp/other.glb"), QUrl.fromLocalFile(str(hs.HOLO_ROOT.parent.parent / "config" / "api_keys.json"))):
            self.assertFalse(ok(bad), bad.toString())


if __name__ == "__main__":
    unittest.main()

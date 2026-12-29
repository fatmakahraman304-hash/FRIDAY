"""The full Holo Masa in a real Qt window: the page starts, things come, come apart, are cut, measured and go. Saves pictures.

    python tools/verify_holo_stage.py OUT        (Linux: under xvfb-run; without a graphics card set QTWEBENGINE_CHROMIUM_FLAGS as in .github/workflows/holo-desk.yml)

No internet, camera, microphone or key is used.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "holo-stage")
    out.mkdir(parents=True, exist_ok=True)
    from PyQt6.QtWidgets import QApplication
    from gui import holo_stage
    assert holo_stage.available(), "PyQt6-WebEngine is missing"             # it must be loaded before the application starts
    app = QApplication(sys.argv)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["FRIDAY_DATA_DIR"] = tmp
        from core import holo_engine
        holo_engine.folder = lambda: Path(tmp)
        from gui.holo_desk import HoloDesk
        desk = HoloDesk(notes_path=Path(tmp) / "notes.json", web=True)
        assert desk.stage is not None, "PyQt6-WebEngine is missing"
        desk.resize(1500, 900)
        desk.show()

        def until(check, what, seconds=90):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                app.processEvents()
                if check():
                    return
                time.sleep(.01)
            raise AssertionError(f"not in {seconds} s: {what}")

        def ask(**order):
            box = []
            desk.order(order, box.append)
            until(lambda: box, f"answer to {order}")
            return box[0]

        def shot(name, seconds=2.6):
            end = time.monotonic() + seconds
            until(lambda: time.monotonic() > end, name)
            desk.grab().save(str(out / f"{name}.png"))
        until(lambda: desk.stage is None or desk.stage.state.get("items") == ["Çekirdek"], "first thing on the table")
        assert desk.stage is not None, desk.status.text()
        assert not desk.camera.isChecked() and desk._thread is None, "camera opened by itself"
        shot("1-acilis")
        told = []
        assert not desk.bring({"mode": "show", "query": "jet motoru"}, told.append)
        assert desk.bring({"mode": "show", "query": "başka"}), "two at once"
        until(lambda: told, "jet engine")
        assert told[0]["parts"] == 14 and "Fan" in told[0]["state"]["parts"], told
        shot("2-jet-motoru")
        assert ask(do="explode")["ok"]
        got = ask(do="part", part="yanma odası")
        assert got["part"] == "Yanma odası" and got["info"], got
        shot("3-parcali", 4)
        assert not ask(do="part", part="direksiyon")["ok"], "a part that is not there was found"
        ask(do="assemble")
        assert ask(do="section", axis="z", at=.5)["ok"]
        shot("4-kesit", 4)
        ask(do="section", on=False)
        ask(do="look", look="holo")
        shot("5-hologram")
        assert ask(do="size", meters=4.6)["size"].startswith("4,6 m"), "real size"
        assert ask(do="hide", part="kaporta")["ok"] and "Kaporta" in ask(do="state")["state"]["hidden"]
        # something that does not exist, drawn and then changed in words (the language model is played here)
        from unittest.mock import patch
        dome = {"type": "sphere", "r": .7, "part": .5, "at": [0, .3, 0], "mat": "glass"}
        house = {"title": "Uzay evi", "parts": [{"name": "Gövde", "shapes": [{"type": "cylinder", "r": .8, "h": .6, "round": .1, "mat": "white"}]}, {"name": "Kubbe", "shapes": [dome]},
                                                {"name": "Ayaklar", "shapes": [{"type": "cylinder", "r": .06, "h": .9, "at": [.6, -.7, 0], "mat": "steel", "repeat": {"n": 3, "around": "y"}}]}]}
        lines = [house, {"parts": []}, {"paint": [{"part": "Gövde", "mat": "paint_red"}], "say": "Gövde kırmızı oldu."}, {"parts": [{"name": "Kubbe", "shapes": [{**dome, "scale": [1, 1.8, 1]}]}], "say": "Kubbe yükseldi."}]
        with patch("core.gemini.as_json", lambda *_a, **_k: lines.pop(0)):
            told.clear()
            assert not desk.bring({"mode": "make", "query": "üç ayaklı uzay evi"}, told.append)
            assert not desk.bring({"mode": "change", "query": "gövdesi kırmızı olsun"}, told.append) and not desk.bring({"mode": "change", "query": "kubbe yüksek olsun"}, told.append), "changes were not put in line"
            until(lambda: len(told) == 3, "drawing and two changes")
        assert [t.get("did") for t in told] == ["", "Gövde kırmızı oldu.", "Kubbe yükseldi."] and not any(t.get("error") for t in told), told
        assert ask(do="state")["state"]["items"] == ["Turbofan uçak motoru", "Uzay evi"], "a change left a second copy"
        shot("6-uzay-evi")
        views = ask(do="views")
        assert views["data"].startswith("data:image/jpeg") and views["loose"] == [], views["loose"]
        # set by hand, as the sliders beside the parts say it
        desk._stage_said("adjust", {"ref": desk.stage.state["ref"], "part": "Kubbe", "scale": [1, 1.5, 1]})
        until(lambda: not desk._bringing and desk.stage.state.get("undo") is not False, "adjust")
        from core import holo_engine as engine
        assert next(p for p in engine._drawings[desk.stage.state["ref"]]["plan"]["parts"] if p["name"] == "Kubbe")["fix"]["scale"] == [1, 1.5, 1]
        assert ask(do="size", meters=6)["ok"] and ask(do="dims")["size"], "sizes"
        ask(do="look", look="clay")
        shot("7-maket-olculu")
        from core import holo_glb
        for kind in ("glb", "stl"):
            told.clear()
            file = Path(tmp) / f"ev.{kind}"
            assert not desk.bring({"mode": "save", "format": kind, "path": str(file)}, told.append)
            until(lambda: told, "save " + kind)
            assert told[0].get("path") == str(file), told
            if kind == "glb":
                assert {"Kubbe", "Ayaklar"} <= {n.get("name") for n in holo_glb._chunks(file.read_bytes())[0]["nodes"]}, "parts lost their names"
            else:
                assert file.stat().st_size == 84 + 50 * int.from_bytes(file.read_bytes()[80:84], "little"), "broken STL"
        told.clear()
        desk.bring({"mode": "undo"}, told.append)                  # the slider
        until(lambda: told, "undo")
        assert told[0]["did"].startswith("Son") and ask(do="remove")["title"] == "Uzay evi", told
        obj = Path(tmp) / "masa ayağı.obj"
        obj.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\nf 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n", encoding="utf-8")
        told.clear()
        desk.bring({"mode": "file", "path": str(obj)}, told.append)
        until(lambda: told, "own file")
        assert told[0].get("triangles") == 4, told
        # the model of one skin gets its real parts and their names (the Space and the language model are played here)
        from core import holo_parts

        def found(path, out_file, log):
            log("Bakıyorum…")
            import numpy as np
            doc, binary = holo_glb._chunks(Path(path).read_bytes())
            pieces = holo_parts._pieces(doc, binary)
            n = sum(len(p["faces"]) for p in pieces)
            return out_file, holo_parts.divide(doc, binary, pieces, np.arange(n) % 2, Path(out_file)), "SegviGen"
        with patch("core.holo_parts.find", found), patch("core.gemini.as_json", lambda *_a, **_k: {"parts": [{"n": 1, "name": "Tabla", "info": "Üstü."}]}):
            told.clear()
            assert not desk.bring({"mode": "find_parts"}, told.append)
            until(lambda: told, "real parts")
        assert not told[0].get("error") and told[0]["parts"] == 2 and told[0]["named"] == 1, told
        assert ask(do="state")["state"]["parts"] == ["Tabla", "Parça 2"], desk.stage.state
        shot("8-gercek-parcalar", 4)
        # the list of free engines, another engine beside the first, and a new surface (Hugging Face is played here)
        from core import holo_engines, holo_model
        from PIL import Image
        photo = Path(tmp) / "foto.png"
        Image.new("RGB", (64, 64), "white").save(photo)
        dressed = []

        def build(images, log, engine="", quality=""):
            copy = Path(tmp) / f"uzak-{time.monotonic_ns()}.glb"
            copy.write_bytes((Path(tmp) / "ev.glb").read_bytes())
            return copy, holo_engines.known(engine or "trellis2")["space"]

        def dress(path, picture, log, quality=""):
            dressed.append(path)
            return build([], log)[0]
        with patch.object(holo_engines, "states", lambda: {"Upsampler/trellis-2": "on", "stabilityai/TripoSR": "off"}), patch.object(holo_model, "build", build), patch.object(holo_model, "dress", dress), patch.object(holo_model, "token", lambda: "hf_x"), \
                patch("core.image_studio.make", lambda *_a, **_k: (photo, "")):
            ask(do="clear")
            for order in ({"mode": "photos", "paths": [str(photo)], "query": "Koltuk"}, {"mode": "again"}, {"mode": "dress", "query": "ceviz"}):
                told.clear()
                time.sleep(1.1)                                     # the files are named by the second
                assert not desk.bring(order, told.append), order
                until(lambda: told, str(order))
                assert not told[0].get("error"), told
            state = ask(do="state")["state"]
            assert state["items"] == ["Koltuk", "Koltuk"] and len(dressed) == 1, state
            assert ask(do="engines")["ok"]
            shot("9-motorlar")
        bad = Path(tmp) / "bozuk.stl"
        bad.write_bytes(b"solid nothing")
        told.clear()
        desk.bring({"mode": "file", "path": str(bad)}, told.append)
        until(lambda: told, "broken file")
        assert told[0].get("error"), told
        assert len(ask(do="state")["state"]["items"]) == 2, "a broken file changed the table"
        assert ask(do="clear")["ok"] and not ask(do="state")["state"]["items"]
        assert not ask(do="explode")["ok"], "an empty table was taken apart"
        desk.hide()
        app.processEvents()
        desk.close()
        desk.deleteLater()
        app.processEvents()
    print("PASS: 3D table in Qt: ready model, parts, section, look, size, own file, broken file, empty table; camera off")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

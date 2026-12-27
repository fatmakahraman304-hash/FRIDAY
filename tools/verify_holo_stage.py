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
        obj = Path(tmp) / "masa ayağı.obj"
        obj.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\nf 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n", encoding="utf-8")
        told.clear()
        desk.bring({"mode": "file", "path": str(obj)}, told.append)
        until(lambda: told, "own file")
        assert told[0].get("triangles") == 4, told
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

"""Skydive draws in a real CAD program on this desktop: LibreCAD, which is free and takes typed commands the way AutoCAD does.

    python tools/skydive_cad.py            "LibreCAD'i aç", then a room with two walls and a circle, by command; exit code 1 when nothing is drawn

A stand-in gives the lines; opening, typing, watching and the rules are FRIDAY's own. AutoCAD itself needs a licence and is not tried here.
"""
import faulthandler
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

LINES = ["line", "0,0", "200,0", "200,120", "0,120", "0,0", "", "line", "80,0", "80,120", "", "circle", "140,60", "25", ""]


def main() -> int:
    faulthandler.enable(all_threads=False)                     # core/logbook.py says why not all of them
    import subprocess

    import numpy as np

    from core import screenact, screenview, skydive

    def brain(words, view, _j, _m, history, _e, _h, film=()):
        print("   önde:", view.app, "|", view.title, "|", len(view.elements), "öğe")
        yield json.dumps({"actions": [{"action": "done"}] if any(h.action == "commands" for h in history) else [{"action": "commands", "lines": LINES}]})
    exe = next((p for b in (r"C:\Program Files", r"C:\Program Files (x86)") for p in Path(b).glob("LibreCAD*/LibreCAD.exe")), None)
    if exe is None:
        print("LibreCAD kurulu değil")
        return 1
    subprocess.Popen([str(exe)])
    end = time.monotonic() + 40
    while time.monotonic() < end and "librecad" not in screenview._foreground()[0].lower():
        time.sleep(0.5)
    time.sleep(4)
    for _ in range(4):                                         # its first questions: units, language
        view = screenview.look()
        print("önde:", view.app, "|", view.title, [(e.role, e.name[:24]) for e in view.elements if e.interactable][:14])
        ok = next((e for e in view.elements if e.name.strip("&") in ("OK", "Close", "Tamam") and e.role == "button"), None)
        if ok is None or len(view.elements) > 120:
            break
        screenact.click(ok)
        time.sleep(3)

    def shot():
        return np.asarray(screenview.capture()[0].convert("L"), np.int16)
    said: list = []
    s = skydive.Session(brain=brain, recipes=None, rules=[], keep=False, log=lambda t: (said.append(t), print("  ", t))).open()
    before = shot()
    try:
        s.tell("librecad'de iki odalı bir plan ve bir masa çiz")
        end = time.monotonic() + 40
        while time.monotonic() < end and (not s.pilot.history or s.busy or not s.jobs.empty()):
            time.sleep(0.2)
        took = [h.note for h in s.pilot.history]
        screenact.press("esc")
        screenact.type_text("za")                              # everything in sight
        screenact.press("enter")
        time.sleep(1)
        after = shot()
    finally:
        s.close()
    from PIL import Image
    Image.fromarray(after.astype(np.uint8)).save("skydive_cad.png")
    h, w = after.shape
    field = (slice(int(h * 0.2), int(h * 0.75)), slice(int(w * 0.2), int(w * 0.75)))
    changed = float((abs(after[field] - before[field]) > 40).mean())
    words = [e.value[-600:] or e.name[-200:] for e in screenview.look().elements if e.role in ("edit", "text", "document") and len(e.value) > 20]
    print("hamle:", took, "| çizim alanında değişen:", f"%{100 * changed:.2f}", "| komut penceresi:", words[:3])
    wrong = [t for t in words if "unknown" in t.lower()]
    good = not wrong and 0.0005 < changed < 0.5 and any("yazıldı" in n for n in took)
    print("✓ LibreCAD'de komutla çizdi" if good else "✗ LibreCAD'de çizim görünmedi")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())

"""Measure the HUD's start-up and hidden-window work in a selected checkout.

Separate processes keep imports and Qt state independent. The comparison
uses baseline/candidate on the SAME runner, without calling a model or microphone.
"""
from __future__ import annotations
import argparse
import json
import statistics
import sys
import time
from pathlib import Path


def measure(root: Path, out: Path):
    started = time.perf_counter()
    sys.path.insert(0, str(root.resolve()))
    from PyQt6.QtWidgets import QApplication
    from gui.hud import HudCanvas
    from unittest.mock import patch
    import inspect
    import psutil
    import_ms = (time.perf_counter() - started) * 1000
    app = QApplication.instance() or QApplication([])
    with patch("memory.config_manager.get_hud_style", return_value="face"):
        started = time.perf_counter()
        widget = HudCanvas(*([""] if "face_path" in inspect.signature(HudCanvas.__init__).parameters else []))      # the baseline still asked for a picture
        construct_ms = (time.perf_counter() - started) * 1000
    callbacks, moved = [], []
    if (core := getattr(widget, "_reactor", None)) is not None:              # every step of the core, whoever asks for it
        step = core.step
        core.step = lambda *a, **k: (moved.append(1), step(*a, **k))[1]
    widget._tmr.timeout.connect(lambda: callbacks.append(time.monotonic()))
    cpu = time.process_time()
    started = time.monotonic()
    while time.monotonic() - started < 1.0:
        app.processEvents()
        time.sleep(.002)
    hidden_cpu_ms = (time.process_time() - cpu) * 1000
    widget._tmr.stop()
    out.mkdir(parents=True, exist_ok=True)
    result = {"import_ms": import_ms, "hud_construct_ms": construct_ms,
              "hidden_timer_callbacks": len(callbacks), "hidden_animation_steps": getattr(widget, "_tick", len(moved)),
              "hidden_cpu_ms": hidden_cpu_ms, "physical_user_hardware_verified": False}
    result["rss_mb"] = psutil.Process().memory_info().rss / 1024 ** 2
    widget.close()
    (out / "metrics.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))


def compare(base: Path, candidate: Path, output: Path):
    before = [json.loads(p.read_text()) for p in sorted(base.glob("*/metrics.json"))]
    after = [json.loads(p.read_text()) for p in sorted(candidate.glob("*/metrics.json"))]
    if len(before) != 3 or len(after) != 3:
        raise AssertionError("Three runs per checkout are required")
    keys = ("import_ms", "hud_construct_ms", "hidden_timer_callbacks", "hidden_animation_steps",
            "hidden_cpu_ms", "rss_mb")
    summary = {"before": {k: statistics.median(r[k] for r in before) for k in keys},
               "after": {k: statistics.median(r[k] for r in after) for k in keys},
               "physical_user_hardware_verified": False}
    assert summary["after"]["hidden_animation_steps"] == 0, "Hidden HUD still computed animation"
    assert summary["after"]["hidden_timer_callbacks"] < summary["before"]["hidden_timer_callbacks"] / 2, "Hidden timer work was not reduced"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--compare", nargs=2, type=Path, metavar=("BASE_RESULTS", "CANDIDATE_RESULTS"))
    args = parser.parse_args()
    if args.compare:
        compare(*args.compare, args.out)
    elif args.root:
        measure(args.root, args.out)
    else:
        parser.error("--root or --compare is required")

"""On a real desktop: FRIDAY is started five times, one stays; its window is closed, nothing of it is left running.

python tools/verify_one_friday.py            (Windows closes the window itself; elsewhere only the starts are tried)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def fridays() -> list:
    from core.one_friday import _is_friday
    found = []
    for p in psutil.process_iter(["name"]):
        try:
            if _is_friday(p) and Path(p.cwd()).resolve() == ROOT:
                found.append(p)
        except (psutil.Error, OSError):
            continue
    parents = {p.ppid() for p in found}
    return [p for p in found if p.pid not in parents]                # Windows: the .venv's python only starts the real one


def wait(what, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(.2)
    return bool(what())


def main() -> int:
    started, wrong, got = [], [], {}
    with tempfile.TemporaryDirectory(prefix="friday-tek-", ignore_cleanup_errors=True) as folder:
        env = {**os.environ, "LOCALAPPDATA": folder, "XDG_DATA_HOME": folder, "FRIDAY_RESTART_RECEIPT": str(Path(folder) / "acildi"), "PYTHONIOENCODING": "utf-8"}
        log = open(Path(folder) / "gunluk.txt", "wb")                # noqa: SIM115 - given to the processes

        def start():
            started.append(subprocess.Popen([sys.executable, "main.py"], cwd=ROOT, env=env, stdout=log, stderr=log))
        try:
            for _ in range(3):                                       # an impatient triple click
                start()
            if not wait(lambda: (Path(folder) / "acildi").exists(), 120):
                wrong.append("pencere açılmadı")
            for _ in range(2):
                start()
            if not wait(lambda: sum(p.poll() is None for p in started) == 1, 40):
                wrong.append("fazladan açılanlar gitmedi")
            got["açık kalan"] = len(fridays())
            if got["açık kalan"] != 1:
                wrong.append(f"{got['açık kalan']} FRIDAY açık")
            if sys.platform == "win32":
                import ctypes

                from tools.measure_window_startup import window_for
                window = window_for(fridays()[0])
                left = [c for p in fridays() for c in p.children(recursive=True) if "python" in c.name().lower()]
                at = time.monotonic()
                ctypes.windll.user32.PostMessageW(ctypes.c_void_p(window), 0x0010, 0, 0)
                if not wait(lambda: not fridays(), 30):
                    wrong.append("pencere kapandı, FRIDAY arka planda kaldı")
                got["kapanma (sn)"] = round(time.monotonic() - at, 1)
                if not wait(lambda: not any(c.is_running() for c in left), 10):
                    wrong.append("yardımcı süreç kaldı")
        finally:
            for p in fridays():
                p.kill()
            log.close()
            if wrong:
                print((Path(folder) / "gunluk.txt").read_text(encoding="utf-8", errors="replace")[-4000:])
    print(json.dumps({**got, "sorun": wrong}, ensure_ascii=False))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())

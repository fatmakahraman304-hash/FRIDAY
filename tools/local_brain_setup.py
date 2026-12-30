"""The button "Kur ve aç" on a real computer, with a small model in place of the big one: llama.cpp is installed by winget, the model is
downloaded, opened, asked once and closed again.  python tools/local_brain_setup.py repo:quant"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import brains, local_brain  # noqa: E402


def main() -> int:
    kept: dict = {}
    brains.saved = lambda _s: kept                         # the user's own settings are not touched
    brains.save = lambda _s, **v: kept.update(v)
    local_brain.MODEL, local_brain.DISK_GB, local_brain.FREE_RAM_GB = sys.argv[1], 5, 1.0
    print("önce kurulu mu:", local_brain.program() or "hayır")
    ok, text = local_brain.setup(print)
    print(ok, text)
    print("program:", local_brain.program())
    if ok:
        print("cevap:", local_brain.ask("Yalnız JSON yaz.", 'Şunu aynen yaz: {"actions":[{"action":"done"}]}', timeout=60))
        import httpx
        bare = httpx.post(local_brain.URL + "/v1/chat/completions", json={"messages": [{"role": "user", "content": "x"}]}, trust_env=False)
        print("anahtarsız soru:", bare.status_code)
        if bare.status_code != 401:
            return 1
        local_brain.stop()
        time.sleep(1)
        print("kapandı:", not local_brain._alive())
        ok = not local_brain._alive()
        began = time.monotonic()
        ok = ok and local_brain.start(wait=120)
        print(f"ikinci açılış: {time.monotonic() - began:.0f} sn, hazır: {local_brain.ready()}")
        local_brain.stop()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""How much the plugin sandbox costs: first start, a call, a brokered request, memory.

    python tools/measure_sandbox.py
"""
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.sandbox import host, permissions as P  # noqa: E402

SOURCE = '''PLUGIN = {"name": "olcum", "description": "olcum"}
def run(p):
    if p.get("ask"):
        friday.log("ping")
    return str(sum(range(1000)))
'''


def main() -> int:
    ok, how = host.isolation()
    print(f"sandbox: {ok} — {how}")
    if not ok:
        return 1
    starts, calls, asks = [], [], []
    for _ in range(5):
        sp = host.SandboxedPlugin("olcum", SOURCE, P.parse({}))
        t = time.perf_counter()
        try:
            sp.start()
        except Exception as exc:
            import traceback
            traceback.print_exc()
            print("worker stderr:", bytes(sp._stderr).decode("utf-8", errors="replace")[-3000:])
            return 1
        starts.append((time.perf_counter() - t) * 1000)
        for _ in range(20):
            t = time.perf_counter()
            sp.invoke({})
            calls.append((time.perf_counter() - t) * 1000)
            t = time.perf_counter()
            sp.invoke({"ask": True})
            asks.append((time.perf_counter() - t) * 1000)
        rss = 0
        try:
            import psutil
            proc = psutil.Process(sp.proc.pid)
            rss = sum(p.memory_info().rss for p in [proc, *proc.children(recursive=True)]) >> 20
        except Exception:
            pass
        sp.stop()
    print(f"start:  median {statistics.median(starts):.0f} ms, max {max(starts):.0f} ms")
    print(f"call:   median {statistics.median(calls):.1f} ms")
    print(f"call with one brokered request: median {statistics.median(asks):.1f} ms")
    print(f"worker memory: {rss} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

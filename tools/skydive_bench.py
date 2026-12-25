"""Skydive measured on this computer's own desktop: how fast it sees, and the exam (core/skydive_exam.py).

    python tools/skydive_bench.py            a stand-in reads the controls: FRIDAY's own part, no key needed
    python tools/skydive_bench.py --model    the real model, with the key in FRIDAY's settings
"""
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")


def ms(fn, n=5):
    took, got = [], None
    for _ in range(n):
        t = time.perf_counter()
        got = fn()
        took.append((time.perf_counter() - t) * 1000)
    return round(statistics.median(took)), got


def ollama(name: str):
    """A small open model on this very computer (ollama): slow, and weaker than FRIDAY's own, but it thinks. It reads the list, not the picture."""
    import urllib.request

    from core import skydive

    def brain(words, view, _jpeg, mapping, history, extra, _heavy):
        ask = skydive.question(words, view, mapping, history, extra)
        body = {"model": name, "stream": True, "think": False, "keep_alive": "30m", "messages": [{"role": "user", "content": ask}],
                "options": {"temperature": 0, "num_ctx": 12288, "num_predict": 400}}
        req = urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
        said, at = "", time.monotonic()
        with urllib.request.urlopen(req, timeout=600) as r:
            for line in r:
                got = json.loads(line)
                said += got.get("message", {}).get("content", "")
                yield got.get("message", {}).get("content", "")
        print(f"    MODEL {time.monotonic() - at:.0f} sn, {got.get('prompt_eval_count')} okudu:", " ".join(said.split())[:600])
    return brain


def main() -> int:
    from core import screen_agent, screenview, skydive, skydive_exam
    own = "--own-profile" in sys.argv
    page = skydive_exam.Page(own_profile=own)
    print(page.open() or "sayfa açık")
    time.sleep(3)
    name, title, _pid, handle = screenview._foreground()
    print("önde:", name, "|", title)
    if sys.platform == "win32" and handle:
        scale = screenview._physical_to_logical()
        for label, scan in (("tek tek", screenview._walk_windows), ("tek seferde", screenview._scan_at_once)):
            try:
                took, els = ms(lambda: scan(handle, scale, time.monotonic() + 30), 3)
                print(f"{label}: {took} ms, {len(els)} öğe, {sum(e.interactable for e in els)} basılabilir")
            except Exception as exc:
                print(label, "olmadı:", type(exc).__name__, exc)
        for e in els[:60]:
            print("   ", e.eid, e.role, repr(e.name[:40]), repr(e.value[:20]), e.rect)
    took, view = ms(screenview.look)
    print(f"look: {took} ms ({view.source}, {len(view.elements)} öğe, {view.reason})")
    print(f"ekran resmi: {ms(screenview.capture)[0]} ms")
    took, got = ms(lambda: screen_agent.default_look(view=view))
    print(f"model için resim: {took} ms, {len(got[1]) // 1024} KB, liste {len(view.to_model_block())} harf")

    def session(show, say):
        extra = ({"brain": ollama(sys.argv[sys.argv.index("--ollama") + 1])} if "--ollama" in sys.argv else
                 {} if "--model" in sys.argv else {"brain": skydive_exam.reader()})
        return skydive.Session(show=show, say=say, confirm=lambda title, *_a, **_k: print("    SORDU:", title, _a, _k.get("risk")) or False, recipes=None, rules=[], log=lambda t: print("   ", t), **extra).open()
    page.state, start = {}, time.monotonic()
    page.close = lambda close=page.close: close()
    page.open = lambda: ""
    result = skydive_exam.run(session, page, limit=600 if "--ollama" in sys.argv else 45, on_row=lambda r: print(json.dumps(r.__dict__, ensure_ascii=False)))
    print(result.text(), f"\ntoplam {time.monotonic() - start:.0f} sn")
    need = int(sys.argv[sys.argv.index("--need") + 1]) if "--need" in sys.argv else 0
    extra = [r.name for r in result.rows if r.moves > (8 if r.name == "uzun iş" else 4)] if "--few-moves" in sys.argv else []
    print("gereksiz hamle:", extra or "yok")
    return 0 if result.passed >= need and not extra else 1


if __name__ == "__main__":
    raise SystemExit(main())

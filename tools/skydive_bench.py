"""Skydive measured on this computer's own desktop: how fast it sees, and the exam (core/skydive_exam.py).

    python tools/skydive_bench.py            a stand-in reads the controls: FRIDAY's own part, no key needed
    python tools/skydive_bench.py --model    the real model, with the key in FRIDAY's settings
    python tools/skydive_bench.py --soak 300 five minutes of work and rest on the same page, with the live screen; time, processor and memory
"""
import faulthandler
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

    def writer(ask, view, _jpeg, got, before, results=""):
        """The card, written by the same model from the words that were read."""
        import httpx

        from core import skydive_card
        body = {"model": name, "stream": False, "think": False, "messages": [{"role": "user", "content": skydive_card.question(ask, view, got, before, results)}],
                "options": {"temperature": 0, "num_ctx": 12288, "num_predict": 400}}
        yield httpx.post("http://127.0.0.1:11434/api/chat", json=body, timeout=600, trust_env=False).json()["message"]["content"]
    brain.writer = writer
    return brain


def soak(seconds: float, own: bool) -> int:
    """The same jobs over and over with the real eyes and hands, then rest: does it get slower, does it grow, does it let go of anything?"""
    import threading

    import psutil

    from core import screenview, skydive, skydive_exam
    page = skydive_exam.Page(own_profile=own)
    print(page.open() or "sayfa açık")
    ready = time.monotonic() + 20                                # a cold Chrome shows its window before the page's controls
    while time.monotonic() < ready and not any(e.name == "Proje adı" for e in screenview.look().elements):
        time.sleep(0.3)
    print("önde:", screenview._foreground()[:2])
    said: list = []
    s = skydive.Session(brain=skydive_exam.reader(), recipes=None, rules=[], keep=False, log=lambda _t: None, show=lambda n, d, _w: said.append(d.get("text")) if n in ("state", "answer") else None).open()
    jobs = [("Proje adına Villa Deneme yaz", lambda p: p.get("ad") == "Villa Deneme"), ("Kat sayısını 3 yap", lambda p: p.get("kat") == "3"),
            ("Yaptığını geri al", lambda p: p.get("kat") != "3"), ("Cepheyi ahşap yap", lambda p: p.get("cephe") == "ahsap"), ("Önizle'ye tıkla", lambda p: "onizle" in p.get("clicks", ()))]
    me, took, wrong, marks, n = psutil.Process(), [], [], [], 0
    began = time.monotonic()
    try:
        while time.monotonic() - began < seconds * 0.8:
            words, right = jobs[n % len(jobs)]
            n += 1
            at = time.monotonic()
            s.tell(words)
            while time.monotonic() - at < 15 and not (right(page.state) and not s.busy and s.jobs.empty()):
                time.sleep(0.03)
            took.append(time.monotonic() - at)
            if took[-1] >= 15:
                wrong.append(f"{n}. {words}: {[t for t in said if t][-3:]}")
            said.clear()
            if n % 10 == 0:
                marks.append((me.memory_info().rss / 1e6, threading.active_count()))
            time.sleep(0.3)
        worked = s.meter.numbers(s.pilot.stream)
        t0, c0 = time.monotonic(), me.cpu_times()
        time.sleep(max(5.0, seconds * 0.2))
        c1 = me.cpu_times()
        rest = 100 * (c1.user + c1.system - c0.user - c0.system) / (time.monotonic() - t0)
    finally:
        s.close()
        page.close()
    third = max(1, len(took) // 3)
    first, last = statistics.median(took[:third]), statistics.median(took[-third:])
    grown = marks[-1][0] - marks[len(marks) // 3][0] if len(marks) > 3 else 0.0
    out = {"iş": n, "olmayan": wrong, "ilk üçte bir (sn)": round(first, 2), "son üçte bir (sn)": round(last, 2), "ortadan sona büyüme (MB)": round(grown, 1),
           "iş parçacığı": [m[1] for m in marks][-3:], "dinlenirken işlemci (%)": round(rest, 1), "çalışırken": worked}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    ok = not wrong and grown < 40 and last < first * 1.6 + 0.3 and rest < 25
    print("uzun çalışma:", "iyi" if ok else "SORUN VAR")
    return 0 if ok else 1


def main() -> int:
    faulthandler.enable(all_threads=False)                     # core/logbook.py says why not all of them
    if "--soak" in sys.argv:
        return soak(float(sys.argv[sys.argv.index("--soak") + 1]), "--own-profile" in sys.argv)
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
    from core import pdf_ocr
    if pdf_ocr.available():
        shot = screenview.capture()[0]
        pdf_ocr.places(shot, 20)                                 # opening it is paid once
        took, lines = ms(lambda: pdf_ocr.places(shot, 20), 3)
        print(f"ekrandaki yazıyı bu bilgisayarın okuması: {took} ms, {len(lines)} satır: {[t[:30] for t, _b in lines[:6]]}")
        pdf_ocr.close_reader()
    print(f"ekran resmi: {ms(screenview.capture)[0]} ms")
    took, got = ms(lambda: screen_agent.default_look(view=view))
    print(f"model için resim: {took} ms, {len(got[1]) // 1024} KB, liste {len(view.to_model_block())} harf")

    def session(show, say):
        extra = ({"brain": (small := ollama(sys.argv[sys.argv.index("--ollama") + 1])), "writer": small.writer} if "--ollama" in sys.argv else
                 {} if "--model" in sys.argv else {"brain": skydive_exam.reader(), "writer": skydive_exam.echo})
        return skydive.Session(show=show, say=say, recipes=None, rules=[], log=lambda t: print("   ", t), **extra).open()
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

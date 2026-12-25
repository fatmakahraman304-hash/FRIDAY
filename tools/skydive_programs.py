"""Skydive's plain orders in real Windows programs, heard word by word as from the microphone. No model and no stand-in for the hands.

    python tools/skydive_programs.py
"""
import faulthandler
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
faulthandler.dump_traceback_later(150, exit=True)          # stuck: say where


def main() -> int:
    import pyperclip

    from actions.open_app import open_app
    from core import screenview, skydive

    def no_model(*_a, **_k):
        asked.append(1)
        yield '{"actions":[{"action":"fail","text":"model gerekti"}]}'
    asked, rows, states = [], [], []
    s = skydive.Session(brain=no_model, recipes=None, rules=[], open_app=lambda n: open_app({"app_name": n}), confirm=lambda *_a, **_k: False,
                        show=lambda n, d, _w: (states.append(d["text"]), print("      ", d)) if n == "state" else None, log=lambda t: print("   ", t)).open()

    def say(sentence, right, limit=20.0):
        """The words arrive one after another; right() is asked of Windows, not of Skydive."""
        words, before, ok, early = sentence.split(), len(asked), False, False
        for i in range(1, len(words) + 1):
            s.ear.hear(" ".join(words[:i]))
            time.sleep(0.18)
        at = time.monotonic()
        early = bool(right())
        s.ear.turn_over(sentence)
        while time.monotonic() - at < limit and not ok:
            ok = bool(right())
            time.sleep(0.05)
        took = time.monotonic() - at
        while s.busy or not s.jobs.empty():
            time.sleep(0.05)
        rows.append((sentence, ok, took, early, len(asked) - before))
        print("✓" if ok else "✗", sentence, f"{took:.1f} sn", "(cümle bitmeden)" if early else "", "MODEL SORULDU" if len(asked) > before else "", "| önde:", screenview._foreground()[:2])
        time.sleep(0.6)

    front = lambda name: name in screenview._foreground()[0].lower()  # noqa: E731

    def field():
        return " ".join(e.value for e in screenview.look().elements if e.role in ("edit", "text"))

    def copied(text):
        return pyperclip.paste().strip() == text
    pyperclip.copy("")
    say("Not Defteri'ni aç", lambda: front("notepad"))
    print("pencereler:", screenview.all_windows())
    print("öğeler:", [(e.role, e.name[:30], e.value[:30], e.focused) for e in screenview.look().elements][:25])
    if not front("notepad"):                                   # the next keys would go to whatever is in front
        s.close()
        return 1
    say("buraya Çatı eğimi ölçüsü yaz", lambda: "Çatı eğimi ölçüsü" in field())
    say("hepsini seç ve kopyala", lambda: copied("Çatı eğimi ölçüsü"))
    say("geri al", lambda: "Çatı" not in field())
    say("Hesap makinesini aç", lambda: "calc" in screenview._foreground()[0].lower() or "calc" in screenview._foreground()[1].lower())
    say("dosya gezginini aç ve masaüstünü göster", lambda: not front("calc") and "explorer" in screenview._foreground()[0].lower())
    s.close()
    uia = screenview._uia8
    print("süre sınırı:", bool(uia and uia[0]))
    opened = [t for t in states if "File Explorer" in t]
    print("Dosya Gezgini açılışı:", len(opened))
    if len(opened) != 1 or not (uia and uia[0]):
        rows.append(("iki kez açma / süre sınırı", False, 0, False, 0))
    print(f"{sum(r[1] for r in rows)}/{len(rows)}")
    return 0 if all(r[1] and not r[4] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())

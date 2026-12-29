"""The direct line to the owner's phone: found through the shared memory, spoken without it.

A word through the shared memory takes seconds; a finger on the laptop's screen cannot wait for that. The phone (web/line.js) puts an offer
into this computer's box, the answer goes back the same way, and from then on the two browsers talk to each other directly and encrypted.
Whoever could write that offer could already write commands, so the line opens nothing that was closed.

The other end here is a process of its own (gui/line_page.py). What it does not do itself — the coding agent, YouTube, files — it asks
for, and core/phone_panel.py answers.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

from core.swallowed import note as _swallowed

ROOT = Path(__file__).resolve().parent.parent
ANSWER_WAIT = 25.0
IDLE_S = 300.0                                        # closed this long: the process ends

_lock = threading.RLock()
_line: dict = {"proc": None, "open": False, "since": 0.0, "answers": {}, "ice": True}


class LineError(RuntimeError):
    pass


def is_open() -> bool:
    return bool(_line["open"])


def _tell(proc, **said) -> None:
    with _lock:
        proc.stdin.write(json.dumps(said).encode("ascii") + b"\n")
        proc.stdin.flush()


def _tani(t):
    with open(r'C:\\tani.log','a',encoding='utf-8') as f: f.write(f'{time.perf_counter():8.2f} {time.monotonic():8.2f} {t}\n')


def _heard(proc, m: dict) -> None:
    _tani({k: (len(v) if isinstance(v, str) and len(v) > 200 else v) for k, v in m.items()})
    if "ask" in m:
        threading.Thread(target=_answer, args=(proc, m["ask"]), daemon=True, name="phone-panel").start()
    elif "eye" in m:
        from core import phone_camera
        phone_camera.feed(m["eye"])
    elif "id" in m:
        box = _line["answers"].get(m["id"])
        if box:
            box.update(m)
            box["event"].set()
    elif "state" in m:
        _line["open"], _line["since"] = m["state"] == "open", time.monotonic()
        print(f"[Telefon hattı] {'açıldı' if _line['open'] else 'kapandı'}")
        if not _line["open"]:
            from core import phone_camera
            phone_camera.stop()
    elif m.get("missing"):
        _line["missing"] = True


def push(words: dict) -> bool:
    """Something FRIDAY says to the phone by herself. False when nobody is on the line."""
    proc = _line["proc"]
    if not _line["open"] or proc is None:
        return False
    try:
        _tell(proc, push=words)
        return True
    except (OSError, ValueError) as exc:
        _swallowed(exc)
        return False


def _answer(proc, ask: dict) -> None:
    from core import phone_panel
    got = phone_panel.handle(ask.get("op") or "", ask.get("args") or {}, own=ask.get("own") is True)
    path, mime = got.pop("path", None), got.pop("mime", "")
    try:
        _tell(proc, answer={"n": ask.get("n"), **got}, path=str(path) if path else None, mime=mime)
    except (OSError, ValueError) as exc:              # the phone, or the process, went away meanwhile
        _swallowed(exc)


def _listen(proc) -> None:
    for line in proc.stdout:
        try:
            _heard(proc, json.loads(line))
        except ValueError as exc:
            _swallowed(exc)
    with _lock:
        gone = _line["proc"] is proc
        if gone:
            _line.update(proc=None, open=False)
    if gone:
        from core import phone_camera
        phone_camera.stop()
    for box in list(_line["answers"].values()):
        box["event"].set()


def _complaints(proc) -> None:
    for line in proc.stderr:
        text = line.decode("utf-8", "replace").rstrip()
        _tani('err '+text)
        if text and (not text.startswith(("DevTools", "[")) or "sandbox" in text):
            print(f"[Telefon hattı] {text[:300]}")


def _rest(proc) -> None:
    """Nobody on the line for a while: the browser behind it costs memory, so it goes."""
    while proc.poll() is None:
        time.sleep(20)
        if not _line["open"] and not _line["answers"] and time.monotonic() - _line["since"] > IDLE_S:
            stop()
            return


def _start():
    with _lock:
        proc = _line["proc"]
        if proc is not None and proc.poll() is None:
            return proc
        hide = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        proc = subprocess.Popen([sys.executable, "-m", "gui.line_page"], cwd=str(ROOT), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **hide)
        _line.update(proc=proc, open=False, since=time.monotonic(), missing=False)
    for fn in (_listen, _complaints, _rest):
        threading.Thread(target=fn, args=(proc,), daemon=True, name="phone-line").start()
    return proc


def accept(cid: str, sdp: str) -> str:
    """The phone's offer → this computer's answer. LineError says why there is none."""
    if not isinstance(sdp, str) or not sdp.startswith("v=0") or len(sdp) > 60_000:
        raise LineError("Telefondan geçerli bir bağlantı isteği gelmedi.")
    box = {"event": threading.Event()}
    _line["answers"][cid] = box
    try:
        proc = _start()
        _line["since"] = time.monotonic()
        _tell(proc, id=cid, offer=sdp, ice=_line["ice"])
        box["event"].wait(ANSWER_WAIT)
    except OSError as exc:
        raise LineError(f"Hat açılamadı: {exc}") from None
    finally:
        _line["answers"].pop(cid, None)
    if box.get("answer"):
        return box["answer"]
    if _line.get("missing"):
        raise LineError("Bilgisayarda PyQt6-WebEngine kurulu değil; doğrudan hat onunla açılıyor.")
    raise LineError(f"Hat açılamadı: {box.get('error') or 'bilgisayardaki ucu cevap vermedi'}.")


def stop() -> None:
    with _lock:
        proc = _line["proc"]
        _line.update(proc=None, open=False)
    if proc is not None and proc.poll() is None:
        proc.terminate()

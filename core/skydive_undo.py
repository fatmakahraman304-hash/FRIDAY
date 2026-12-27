"""Skydive's way back: "yaptığını geri al". While a job runs, what each move found is written down; afterwards the job is taken back
from its last move to its first.

A field gets its old words, a box its old tick, a list its old choice, and each is READ again: only what stands as before is told as
undone. A field somebody has changed since is left alone. Words written into a document and lines drawn are taken back with the
program's own Ctrl+Z. What FRIDAY's tools did goes through core/undo.py. A pressed button, an opened page, a sent message have no
way back; they are named, not hidden.
"""
from __future__ import annotations

from core.library import fold

_BOXES = ("checkbox", "radio")


def _same(a, b) -> bool:
    return " ".join(str(a or "").split()) == " ".join(str(b or "").split())


def before(action: str, el, view) -> dict | None:
    """What this move is about to change, or None when it changes nothing (looking, scrolling)."""
    if action in ("wait", "hover", "scroll", "done", "wait_until", "watch", "point", "open_app", "switch_window", "go_url"):
        return None
    role, name = getattr(el, "role", ""), getattr(el, "name", "")
    place = {"app": getattr(view, "app", ""), "role": role, "name": name}
    if action in ("type", "clear_and_type") and role in ("edit", "combobox") and name and not getattr(el, "protected", False):
        return {**place, "kind": "field", "was": el.value}
    if action in ("type", "clear_and_type"):
        return {**place, "kind": "keys", "times": 1}
    if action == "select" and name:
        return {**place, "kind": "choice", "was": el.value}
    if action in ("click", "check", "uncheck") and role in _BOXES and name:
        on = [e.name for e in view.elements if e.role == "radio" and e.value == "selected" and e.name]
        return {**place, "kind": "box", "was": el.value, "radios": on}
    if action == "draw":
        return {**place, "kind": "keys", "times": 1}
    if action == "picture":
        return {**place, "kind": "keys", "times": 1}
    if action == "tool":
        from core import undo
        return {**place, "kind": "tool", "had": len(undo.history())}
    return {**place, "kind": "other", "what": action}


def _program(name) -> str:
    return str(name or "").lower().removesuffix(".exe")


def _find(view, role: str, name: str):
    got = [e for e in view.elements if e.role == role and fold(e.name) == fold(name)]
    return got[0] if len(got) == 1 else None


def back(records: list[dict], *, read, act, hands, choose, front, check, changed) -> tuple[list[str], list[str]]:
    """(what is as before again, what is not and why). `read()` gives the controls now, `act(fn, *args)` moves the hands,
    `choose(element, text)` picks from a list, `changed(view)` says whether the window differs from that reading, `front()` is the program in front, `check()` raises when the user stops it."""
    done, left = [], []
    for r in reversed(records):
        check()
        label = r.get("name") or r.get("what") or r["kind"]
        if r["kind"] == "tool":
            from core import undo
            if len(undo.history()) > r["had"]:
                got = undo.undo_last()
                (done if got.startswith("Undone") else left).append(label if got.startswith("Undone") else f"{label}: {got[:80]}")
            continue
        if r["kind"] == "other":
            left.append(f"{r.get('name') or 'tıklama'} ({r['what']})")
            continue
        if r["app"] and _program(front()) != _program(r["app"]):
            left.append(f"{label}: o program önde değil")
            continue
        if r["kind"] == "keys":
            old = read()
            for _ in range(min(200, r["times"])):
                check()
                act(hands.press, "ctrl+z")
            what = r.get("name") or "yazı ya da çizim"
            done.append(what) if changed(old) else left.append(f"{what}: Ctrl+Z bir şey değiştirmedi")
            continue
        el = _find(read(), r["role"], r["name"])
        if el is None:
            left.append(f"{label}: yerinde değil")
            continue
        if _same(el.value, r["was"]):
            continue
        if r["kind"] == "field":
            if "now" in r and not _same(el.value, r["now"]):
                left.append(f"{label}: sonradan değişmiş, dokunmadım")
                continue
            act(hands.click, el)
            act(hands.press, "ctrl+a")
            act(hands.type_text, r["was"]) if r["was"] else act(hands.press, "delete")
        elif r["kind"] == "choice":
            choose(el, r["was"])
        elif r["role"] == "radio":
            was = next((x for x in (_find(read(), "radio", n) for n in r["radios"]) if x is not None and x.value != "selected"), None)
            if was is None:
                left.append(f"{label}: önceki seçenek belli değil")
                continue
            act(hands.click, was)
        else:
            act(hands.click, el)
        now = _find(read(), r["role"], r["name"])
        (done if now is not None and _same(now.value, r["was"]) else left).append(label)
    return list(dict.fromkeys(done)), list(dict.fromkeys(left))

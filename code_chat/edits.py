"""What a model writes into a file, taken as it was meant and refused where it would do harm.

Free models copy the old text of a file almost right: with the line numbers it was shown with, another indentation, a lost space at the end of a line,
curly quotes. The place is found all the same, but only when it is the only one that fits. And they leave parts out ("... rest of the code
unchanged"): that would delete working code, so it is refused with the reason. No Qt.
"""
from __future__ import annotations

import difflib
import re

_NUMBER = re.compile(r"^\s{0,6}\d{1,6}\| ?")                   # how read_file shows a line
_ALIKE = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "\u00a0": " ", "–": "-", "—": "-", "\u2011": "-"})
_LEFT_OUT = re.compile(r"^\s*(?:#|//|/\*|<!--|--|\{/\*|\*|;|%)\s*(?=.*(?:\.\.\.|…))(?=.*\b(?:existing|rest|remaining|previous|unchanged|other|same|omitted|"
                       r"mevcut|geri ?kalan\w*|kalan\w*|diğer\w*|önceki\w*|aynı\w*|değişmeyen\w*|değişmedi)\b)", re.I)


def left_out(new: str, before: str) -> str:
    """The line that stands for code that was not written, or ''. One that was in the file already is the file's own."""
    had = {line.strip() for line in before.splitlines()}
    return next((line.strip()[:160] for line in new.splitlines() if line.strip() not in had and _LEFT_OUT.match(line)), "")


def _bare(text: str) -> str:
    """Without the numbers of read_file, when every line has one."""
    lines = text.split("\n")
    full = [x for x in lines if x.strip()]
    return "\n".join(_NUMBER.sub("", x, count=1) for x in lines) if full and all(_NUMBER.match(x) for x in full) else text


def _indent(line: str) -> str:
    return line[:len(line) - len(line.lstrip())]


def _places(lines: list[str], want: list[str], key) -> list[int]:
    keyed, first = [key(x) for x in want], key(want[0])
    return [i for i in range(len(lines) - len(want) + 1) if key(lines[i]) == first and all(key(lines[i + n]) == k for n, k in enumerate(keyed))]


def _moved(new: str, was: list[str], here: list[str]) -> str | None:
    """`new` with the indentation of the place it goes to; None when the two do not differ by one and the same shift."""
    pairs = {(_indent(a), _indent(b)) for a, b in zip(was, here, strict=True) if a.strip()}
    if all(a == b for a, b in pairs):
        return new
    for deeper in (True, False):                             # the file stands deeper than what was written, or less deep
        shifts = {b[len(a):] if deeper and b.startswith(a) else a[len(b):] if not deeper and a.startswith(b) else None for a, b in pairs}
        if len(shifts) != 1 or None in shifts:
            continue
        shift, out = shifts.pop(), []
        for line in new.split("\n"):
            if line.strip() and not deeper and not line.startswith(shift):
                return None
            out.append(line if not line.strip() else shift + line if deeper else line[len(shift):])
        return "\n".join(out)
    return None


def replaced(text: str, old: str, new: str, every: bool = False) -> tuple[str | None, str, int]:
    """(the text after it, what the model is told: a fault, or how the place was found, how many places). None: nothing was changed."""
    if not old:
        return None, "`old` boş. Yeni dosya için write_file, sona eklemek için write_file append=true kullan.", 0
    if old == new:
        return None, "`old` ile `new` aynı; değişecek bir şey yok.", 0
    n = text.count(old)
    if n == 1 or n and every:
        return text.replace(old, new), "", n
    if n:
        return None, f"`old` metni {n} kez geçiyor; daha uzun bağlam ver ya da replace_all kullan.", n
    old, new = _bare(old), _bare(new)
    if text.count(old) == 1:
        return text.replace(old, new), "Satır numaraları metinden ayıklandı.", 1
    want, end = old.split("\n"), ""
    while len(want) > 1 and not want[-1].strip():
        want.pop()
        end = "\n"
    while len(want) > 1 and not want[0].strip():
        want.pop(0)
        new = new[1:] if new.startswith("\n") else new
    if end and new.endswith("\n"):
        new = new[:-1]
    if len(re.sub(r"\W", "", "".join(want))) >= 6:           # a brace alone fits everywhere
        lines = text.split("\n")
        for key in (str.rstrip, lambda x: x.translate(_ALIKE).rstrip(), lambda x: " ".join(x.translate(_ALIKE).split())):
            found = _places(lines, want, key)
            if len(found) > 1:
                return None, f"`old` metni {len(found)} yere uyuyor; daha uzun bağlam ver.", len(found)
            if found:
                here = lines[found[0]:found[0] + len(want)]
                put = _moved(new, want, here)
                if put is None:
                    break
                return "\n".join([*lines[:found[0]], *(put.split("\n") if put else []), *lines[found[0] + len(want):]]), "Metin boşluk farkıyla bulundu; dosyadaki girinti korundu.", 1
    return None, "Eski metin bulunamadı. " + _nearest(text, want), 0


def _nearest(text: str, want: list[str]) -> str:
    """What stands in the file where the model most likely meant."""
    lines = text.split("\n")
    head = max(want, key=lambda x: len(x.strip()), default="").strip()
    if not head or len(lines) > 20_000:
        return "Dosyayı yeniden okuyup tam metni kullan."
    near = difflib.get_close_matches(head, {x.strip() for x in lines if x.strip()}, 1, 0.6)
    if not near:
        return "Dosyayı yeniden okuyup tam metni kullan."
    at = next(i for i, x in enumerate(lines) if x.strip() == near[0])
    top = max(0, at - want.index(next(x for x in want if x.strip() == head)) - 1)
    return "Dosyada en yakın yer şöyle; `old` için bunu birebir kullan:\n" + "\n".join(f"{i + 1:5}| {lines[i][:400]}" for i in range(top, min(len(lines), top + min(len(want), 40) + 2)))


def all_of(text: str, args: dict) -> tuple[str | None, str, int]:
    """One change or a list of them (`edits`), one after another: all of them or none. Like replaced()."""
    rows = args.get("edits") if isinstance(args.get("edits"), list) and args.get("edits") else [args]
    said, n = [], 0
    for k, e in enumerate(rows, 1):
        if not isinstance(e, dict):
            return None, f"edits[{k}] bir nesne olmalı: {{old, new}}.", 0
        old, new = str(e.get("old") or "").replace("\r\n", "\n"), str(e.get("new") or "").replace("\r\n", "\n")
        gap = left_out(new, text)
        if gap:
            return None, f"Reddedildi: ‘{gap}’ yazılmayan kodun yerini tutuyor ve çalışan kodu silerdi. Kodun tamamını yaz ya da yalnız değişen yeri düzenle.", 0
        after, why, times = replaced(text, old, new, bool(e.get("replace_all") or args.get("replace_all")))
        if after is None:
            return None, (f"{k}. değişiklik yapılamadı, hiçbiri yazılmadı. " if len(rows) > 1 else "") + why, times
        text, n = after, n + times
        said += [why] if why and why not in said else []
    return text, " ".join(said), n


__all__ = ["all_of", "left_out", "replaced"]

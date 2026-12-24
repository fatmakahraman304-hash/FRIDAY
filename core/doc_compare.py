"""
Two versions of a document (contract, regulation, specification, report): what was added, what went, what was reworded, which figures moved.

Plain comparison, no model: every line it reports stands in one of the two files. Sentences are compared, not lines or pages, so a text
that only flows differently shows no change; a sentence that only moved is said to have moved.
"""
from __future__ import annotations

import re
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from core.library import KINDS, read
from core.pdf_ocr import MARK

MAX_UNITS = 12_000
_END = re.compile(r"(?<=[.!?;:])\s+(?=[A-ZÇĞİÖŞÜ0-9“\"(•\-–])")
_FIGURE = re.compile(r"(?:[₺$€£%]\s?|\b(?:yüzde|binde)\s)?(?<![\w])\d+(?:[.,/:]\d+)*(?:\s?(?:%|₺|m²|m³|(?:TL|USD|EUR|m2|m3|cm|mm|km|kg|m|kW)\b|metrekare|metre|gün|ay\b|hafta|yıl|saat|adet|kat\b|lira|kişi))?", re.I)
_SIGN = r"(?:madde\s*)?\(?(?:\d{1,3}(?:\.\d{1,3}){0,4}|[a-zçğıöşü]|[ivx]{2,4})\s*(?:[.):]\s*[-–]?|[-–])"
_ALONE, _BEFORE = re.compile(_SIGN, re.I), re.compile(rf"({_SIGN})\s+(?=[A-ZÇĞİÖŞÜ“\"(])", re.I)


class CompareError(RuntimeError):
    pass


def _key(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\u00ad", "").replace("’", "'").replace("“", '"').replace("”", '"')).strip().casefold()


def _open(path: Path) -> list[tuple[str, str]]:
    try:
        return list(read(path))
    except ValueError:                                             # its own words: "parolalı PDF"
        raise
    except Exception as exc:
        raise CompareError(f"{path.name} açılamadı; dosya bozuk olabilir ({type(exc).__name__})") from exc


def _edges(path: Path) -> set[str]:
    """The running header, footer and page number of a PDF: what stands at the top or bottom of nearly every page."""
    if path.suffix.lower() != ".pdf":
        return set()
    pages = [[_shape(ln) for ln in t.split("\n") if ln.strip()] for _p, t in _open(path)]
    pages = [p for p in pages if p]
    seen = Counter(ln for p in pages for ln in {*p[:3], *p[-3:]})
    return {ln for ln, n in seen.items() if len(pages) > 1 and n > len(pages) * .6}


def _shape(line: str) -> str:
    return re.sub(r"\d+", "#", _key(line))


def units(path: Path, edges: set[str] = frozenset()) -> list[tuple[str, str]]:
    """[(place, sentence)]"""
    if path.suffix.lower() not in KINDS:
        raise CompareError(f"{path.suffix or 'uzantısız'} dosyayı okuyamıyorum")
    pages = _open(path)
    if path.suffix.lower() == ".pdf":
        pages = [(p, re.sub(r"(?<=\w)-\n(?=[a-zçğıöşü])", "", "\n".join(ln for ln in t.split("\n") if _shape(ln) not in edges)).replace("\n", " ")) for p, t in pages]
        joined, place_at = "", []                                  # a sentence may run over the page
        for p, t in pages:
            place_at.append((len(joined), p))
            joined += t.strip() + " "
        out, at = [], 0
        for part in _END.split(joined):
            here = joined.find(part, at)
            at = here + len(part)
            out.append((next(p for n, p in reversed(place_at) if n <= here), " ".join(part.split())))
    else:
        out = [(p, " ".join(part.split())) for p, t in pages for line in t.split("\n") for part in _END.split(line)]
    out = [(p, s) for p, s in out if re.search(r"\w", s)]
    if not out:
        raise CompareError(f"{path.name} içinde yazı yok (taranmış görüntü olabilir; bu bilgisayar okuyamadı)")
    if len(out) > MAX_UNITS:
        raise CompareError(f"{path.name} çok uzun ({len(out)} cümle)")
    return _numbered(out)


def _numbered(rows: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """The number of an article goes to its place ("bölüm: Cezalar · Madde 4."): one new article gives every later one another number, and
    those are not changes in what they say."""
    out, wait = [], None
    for place, s in rows:
        if _ALONE.fullmatch(s):
            if wait:
                out.append(wait)
            wait = (place, s)
            continue
        m = None if wait else _BEFORE.match(s)
        sign, s = (wait[1], s) if wait else (m[1], s[m.end():]) if m else ("", s)
        out.append((f"{place} · {' '.join(sign.split())}" if sign else place, s))
        wait = None
    return out + ([wait] if wait else [])


def words(a: str, b: str) -> list[tuple[str, str]]:
    """[("=" | "-" | "+", text)] from the old sentence to the new one."""
    x, y = a.split(), b.split()
    out = []
    for op, i, j, k, m in SequenceMatcher(None, [_key(w) for w in x], [_key(w) for w in y], autojunk=False).get_opcodes():
        if op == "equal":
            out.append(("=", " ".join(y[k:m])))
        else:
            out += [("-", " ".join(x[i:j]))] * (j > i) + [("+", " ".join(y[k:m]))] * (m > k)
    return out


def figures(a: str, b: str) -> tuple[list[str], list[str]]:
    """The figures only the old sentence has, and only the new one."""
    x, y = (Counter(" ".join(f.split()) for f in _FIGURE.findall(s)) for s in (a, b))
    return list((x - y).elements()), list((y - x).elements())


def compare(old: Path, new: Path) -> dict:
    """{"changed": [{"place", "old", "new", "figures"}], "added": [(place, s)], "removed": [...], "moved": [...], "same": n}"""
    edges = _edges(old) | _edges(new)
    a, b = units(old, edges), units(new, edges)
    ka, kb = [_key(s) for _p, s in a], [_key(s) for _p, s in b]
    changed, gone, came, same, renumbered = [], [], [], 0, []

    def number(x: int, y: int) -> None:
        was, now = (p.partition(" · ")[2] for p in (a[x][0], b[y][0]))
        if was and now and was != now:
            renumbered.append((was, now))
    for op, i, j, k, m in SequenceMatcher(None, ka, kb, autojunk=False).get_opcodes():
        if op == "equal":
            same += j - i
            for n in range(j - i):
                number(i + n, k + n)
            continue
        left, right = list(range(i, j)), list(range(k, m))
        if left and right and len(left) * len(right) <= 40_000:
            scores = []
            for x in left:
                match = SequenceMatcher(None, autojunk=False)
                match.set_seq2(ka[x].split())
                for y in right:
                    match.set_seq1(kb[y].split())
                    if match.real_quick_ratio() > .5 and match.quick_ratio() > .5 and (r := match.ratio()) > .5:
                        scores.append((r, x, y))
            for _r, x, y in sorted(scores, key=lambda s: (-s[0], abs((s[1] - i) - (s[2] - k)))):
                if x in left and y in right:
                    left.remove(x)
                    right.remove(y)
                    if ka[x] != kb[y]:
                        changed.append((y, {"place": b[y][0], "old": a[x][1], "new": b[y][1], "figures": figures(a[x][1], b[y][1])}))
                    else:
                        same += 1
                        number(x, y)
        gone += left
        came += right
    back = {}
    for y in came:
        back.setdefault(kb[y], []).append(y)
    moved = []
    for x in list(gone):
        if back.get(ka[x]) and len(ka[x].split()) > 3:
            y = back[ka[x]].pop()
            gone.remove(x)
            came.remove(y)
            moved.append((a[x][0], b[y][0], b[y][1]))
    return {"old": old.name, "new": new.name, "same": same, "changed": [c for _y, c in sorted(changed, key=lambda c: c[0])],
            "added": [b[y] for y in sorted(came)], "removed": [a[x] for x in sorted(gone)], "moved": moved, "renumbered": renumbered,
            "scan": sorted({f.name for f, u in ((old, a), (new, b)) if any(MARK in place for place, _s in u)})}


def total(d: dict) -> int:
    return sum(len(d[k]) for k in ("changed", "added", "removed", "moved"))


def report(d: dict, limit: int = 0) -> str:
    text = _report(d, limit)
    return text + (f"\n\nDikkat: {', '.join(d['scan'])} taranmış; harf ve rakamı makine okudu, küçük farklar okuma hatası olabilir. Aslına bak." if d.get("scan") else "")


def _report(d: dict, limit: int = 0) -> str:
    def cut(rows):
        return (rows[:limit], len(rows) - limit) if limit and len(rows) > limit else (rows, 0)
    signs = d.get("renumbered") or []
    numbers = "Sözü aynı kalıp numarası değişen maddeler: " + ", ".join(f"{x} → {y}" for x, y in signs[:15]) + (f" … {len(signs) - 15} tane daha" if len(signs) > 15 else "") if signs else ""
    if not total(d):
        return f"{d['old']} ile {d['new']} arasında yazı farkı yok ({d['same']} cümle aynı)." + (f" {numbers}" if numbers else "")
    out = [f"{d['old']} → {d['new']}: {len(d['changed'])} cümle değişmiş, {len(d['added'])} eklenmiş, {len(d['removed'])} çıkarılmış"
           + (f", {len(d['moved'])} yer değiştirmiş" if d["moved"] else "") + f"; {d['same']} cümle aynı."]
    moved_figures = [c for c in d["changed"] if any(c["figures"])]
    if moved_figures:
        rows, more = cut(moved_figures)
        out.append("\nRakam değişenler:\n" + "\n".join(f"- [{c['place']}] {', '.join(c['figures'][0]) or 'yoktu'} → {', '.join(c['figures'][1]) or 'kalktı'}: {c['new']}" for c in rows)
                   + (f"\n… {more} tane daha" if more else ""))
    rest = [c for c in d["changed"] if not any(c["figures"])]
    for head, rows, line in (("Sözü değişenler", rest, lambda c: f"[{c['place']}] ÖNCE: {c['old']}\n  SONRA: {c['new']}"), ("Eklenenler", d["added"], lambda r: f"[{r[0]}] {r[1]}"),
                             ("Çıkarılanlar", d["removed"], lambda r: f"[{r[0]}] {r[1]}"), ("Yeri değişenler", d["moved"], lambda r: f"[{r[0]} → {r[1]}] {r[2]}")):
        if rows:
            rows, more = cut(rows)
            out.append(f"\n{head}:\n" + "\n".join("- " + line(r) for r in rows) + (f"\n… {more} tane daha" if more else ""))
    return "\n".join([*out, *([f"\n{numbers}"] if numbers else [])])


def write_docx(d: dict, folder: Path) -> Path:
    """The differences as a Word page: what went struck through in red, what came in underlined blue."""
    from docx.shared import RGBColor

    from core.office_text import printable, word
    from core.survey import _free
    d = printable(d)
    doc = word()
    doc.core_properties.title, doc.core_properties.author = "Karşılaştırma", ""
    doc.add_heading("Karşılaştırma", 0)
    doc.add_paragraph(printable(report(d).split("\n")[0]))

    def write(par, sign, text):
        run = par.add_run(text + " ")
        if sign == "-":
            run.font.strike, run.font.color.rgb = True, RGBColor(0xB0, 0x20, 0x20)
        elif sign == "+":
            run.font.underline, run.font.color.rgb = True, RGBColor(0x10, 0x50, 0xB0)
    for head, rows in (("Değişen cümleler", [(c["place"], words(c["old"], c["new"])) for c in d["changed"]]), ("Eklenenler", [(p, [("+", s)]) for p, s in d["added"]]),
                       ("Çıkarılanlar", [(p, [("-", s)]) for p, s in d["removed"]]), ("Yeri değişenler", [(f"{x} → {y}", [("=", s)]) for x, y, s in d["moved"]])):
        if rows:
            doc.add_heading(head, 1)
        for place, parts in rows:
            par = doc.add_paragraph(style="List Bullet")
            par.add_run(f"[{place}] ").bold = True
            for sign, text in parts:
                write(par, sign, text)
    stem = re.sub(r"[^\w -]+", "-", f"{Path(d['old']).stem[:40]} - {Path(d['new']).stem[:40]} farklar")
    path = _free(folder, stem, ".docx")
    doc.save(path)
    return path

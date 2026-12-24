"""Spreadsheets and CSV files as plain rows: read, write, sort, filter, count — nothing to install beyond openpyxl.

Turkish files as they are: Excel's own CSV is separated by ";" and often in cp1254; 1.250,50 is a number and "İ" sorts
after "I". A file is always written in the format its name says.
"""
from __future__ import annotations

import csv
import io
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import NamedTuple

MAX_ROWS = 200_000
_ORDER = {c: i for i, c in enumerate("0123456789abcçdefgğhıijklmnoöpqrsştuüvwxyz")}


class Sheet(NamedTuple):
    name: str                      # "" for a CSV
    others: list                   # the names of the other sheets that hold something
    title: list                    # what stands above the table
    head: list
    rows: list
    totals: list                   # "Toplam" rows at the end: not one of the entries, so not counted, sorted or filtered with them


_TOTAL = re.compile(r"(genel |ara |alt |gen\. ?)?(toplam|top\.|yek[uü]n|total|grand total|sum)\b", re.I)


def load(path: Path, sheet: str = "") -> Sheet:
    """The table of a spreadsheet as a person sees it: not the first row but the row of names is its head, empty columns are not part of it.
    `sheet` by its name or number; without it the first one that is visible and holds something."""
    from core import office_read
    path = Path(path)
    sort = office_read.kind(path) if path.suffix.lower() not in (".csv", ".tsv", ".txt") or path.read_bytes()[:2] == b"PK" else "text"
    name, others = "", []
    if sort == "text":
        text = decode(path.read_bytes())
        lines = [ln for ln in text.splitlines()[:40] if ln.strip()]
        if lines and re.fullmatch(r"(?i)\ufeff?sep=.", lines[0].strip()):       # Excel's own way to name the separator
            delim, text = lines[0].strip()[-1], text.split("\n", 1)[1] if "\n" in text else ""
        else:
            delim = "\t" if path.suffix.lower() == ".tsv" else _separator(lines)
        raw = [[_value(v) if i else v for v in row] for i, row in enumerate(csv.reader(io.StringIO(text), delimiter=delim))][:MAX_ROWS]
    else:
        found = [(n, hidden, rows) for n, hidden, rows in office_read.sheets(path, MAX_ROWS) if any(v not in (None, "") for r in rows for v in r)]
        if not found:
            return Sheet("", [], [], [], [], [])
        want = str(sheet or "").strip()
        fold = lambda t: str(t).replace("I", "ı").replace("İ", "i").casefold().strip()         # noqa: E731
        if want:
            hits = [f for f in found if fold(f[0]) == fold(want)] or [f for f in found if fold(want) in fold(f[0])] or (found[int(want) - 1:int(want)] if want.isdigit() and int(want) else [])
            if not hits:
                raise ValueError(f"'{want}' sayfası yok. Sayfalar: {', '.join(f[0] for f in found)}")
        else:
            hits = [f for f in found if not f[1]] or found
        name, _hidden, raw = hits[0]
        others = [f[0] for f in found if f is not hits[0]]
    raw = [r for r in raw if any(v not in (None, "") for v in r)]
    if not raw:
        return Sheet(name, others, [], [], [], [])
    width = max(len(r) for r in raw)
    raw = [list(r) + [None] * (width - len(r)) for r in raw]
    if sort != "text":
        full = [k for k in range(width) if any(r[k] not in (None, "") for r in raw)]
        raw = [[r[k] for k in full] for r in raw]
    k = _head_row(raw)
    title = [" ".join(str(v).strip() for v in r if v not in (None, "")) for r in raw[:k]]
    head, seen = [], {}
    for i, v in enumerate(raw[k]):
        said = " ".join(str(v).split()) if v not in (None, "") else f"Sütun {i + 1}"
        seen[said] = seen.get(said, 0) + 1
        head.append(said if seen[said] == 1 else f"{said} ({seen[said]})")
    rows, totals = raw[k + 1:], []
    while len(rows) > 1 and _TOTAL.match(str(next((v for v in rows[-1] if v not in (None, "")), "")).strip()):
        totals.insert(0, rows.pop())
    return Sheet(name, others, title, head, rows, totals)


def read(path: Path, sheet: str = "") -> tuple[list[str], list[list]]:
    """(column names, rows), the rows of totals at the end among them; every row is as wide as the header."""
    got = load(path, sheet)
    return got.head, got.rows + got.totals


def _separator(lines: list[str]) -> str:
    """The sign that cuts the lines into the most columns of one number: in "1,5;2,5" that is ";", though "," comes as often."""
    if not lines:
        return ","
    best = max(";,\t|", key=lines[0].count)
    if lines[0].count(best) and sum(lines[0].count(d) == lines[0].count(best) for d in ";,\t|") == 1 and all(ln.count(best) >= lines[0].count(best) for ln in lines[:5]):
        return best

    def even(d: str) -> tuple:
        cuts = [len(row) for row in csv.reader(lines, delimiter=d)]
        usual = max(set(cuts), key=cuts.count)
        return (usual > 1, cuts.count(usual) / len(cuts), d != ",", usual)
    return max(";,\t|", key=even)


def _head_row(raw: list[list]) -> int:
    """Which row names the columns. Above it stand the title, the client, the date: rows with a word or two."""
    filled = [sum(v not in (None, "") for v in r) for r in raw]
    if len(raw) < 3 or len(raw[0]) < 3:
        return 0
    for k in range(min(20, len(raw) - 1)):
        below = sorted(filled[k + 1:k + 11])
        usual = below[len(below) // 2]
        words = [v for v in raw[k] if v not in (None, "")]
        if filled[k] >= max(2, 0.6 * usual) and sum(isinstance(v, str) and number(v) is None for v in words) >= 0.7 * len(words):
            return k
        if filled[k] >= max(3, 0.6 * usual):                           # figures already: the table has no names
            return 0
    return 0


def decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "cp1254"):
        try:
            return data.decode(enc)
        except UnicodeError:
            continue
    return data.decode("utf-8", "replace")


def number(value):
    """1250.5, "1.250,50", "1250,5", "%12" → a number; anything else (a date, 0532…, a part code) → None."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return value
    t = str(value).strip().replace("\u00a0", "").replace(" ", "").strip("%₺$€")
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", t):
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d+,\d+", t):
        t = t.replace(",", ".")
    if not re.fullmatch(r"-?(0|[1-9]\d*)(\.\d+)?", t):
        return None
    n = float(t)
    return int(n) if n.is_integer() and "." not in t else n


def _value(text: str):
    """A CSV cell: a plain number becomes one; everything else stays exactly as written."""
    t = text.strip()
    return number(t) if re.fullmatch(r"-?(0|[1-9]\d*)([.,]\d+)?", t) else text


def column(head: list[str], name) -> int:
    """The column the user means: exact, then without case, then the only one that starts with it."""
    fold = lambda s: str(s).replace("I", "ı").replace("İ", "i").casefold().strip()         # noqa: E731
    want = fold(name)
    for test in (lambda h: h == str(name), lambda h: fold(h) == want, lambda h: want and fold(h).startswith(want)):
        hits = [i for i, h in enumerate(head) if test(h)]
        if len(hits) == 1:
            return hits[0]
    raise KeyError(f"'{name}' sütunu yok. Sütunlar: {', '.join(head)}")


def _key(value):
    if value in (None, ""):
        return (3, 0)
    if isinstance(value, datetime):
        return (1, value.timestamp())
    if isinstance(value, date):
        return (1, datetime(value.year, value.month, value.day).timestamp())
    n = number(value)
    if n is not None:
        return (0, n)
    low = str(value).replace("I", "ı").replace("İ", "i").lower()
    return (2, [_ORDER.get(c, 100 + ord(c)) for c in low])


def order(rows: list[list], col: int, ascending: bool = True) -> list[list]:
    """Numbers as numbers, dates as dates, words by the Turkish alphabet; empty cells always at the end."""
    full = [r for r in rows if r[col] not in (None, "")]
    empty = [r for r in rows if r[col] in (None, "")]
    return sorted(full, key=lambda r: _key(r[col]), reverse=not ascending) + empty


def keep(rows: list[list], col: int, condition: str, value) -> list[list]:
    cond = str(condition or "equals").strip().lower()
    want, n = str(value).replace("I", "ı").replace("İ", "i").casefold().strip(), number(value)
    if cond in ("gt", "lt", "ge", "le", ">", "<", ">=", "<="):
        if n is None:
            raise ValueError(f"'{value}' bir sayı değil")
        test = {"gt": lambda x: x > n, ">": lambda x: x > n, "lt": lambda x: x < n, "<": lambda x: x < n,
                "ge": lambda x: x >= n, ">=": lambda x: x >= n, "le": lambda x: x <= n, "<=": lambda x: x <= n}[cond]
        return [r for r in rows if number(r[col]) is not None and test(number(r[col]))]
    text = lambda v: str("" if v is None else v).replace("I", "ı").replace("İ", "i").casefold().strip()   # noqa: E731
    if cond == "contains":
        return [r for r in rows if want in text(r[col])]
    if cond in ("equals", "eq", "=", "=="):
        return [r for r in rows if text(r[col]) == want or n is not None and number(r[col]) == n]
    raise ValueError(f"bilinmeyen koşul: {condition}")


def stats(head: list[str], rows: list[list]) -> list[dict]:
    """Per column: how many are filled, and for number columns min, max, sum, mean; else how many different values."""
    out = []
    for i, name in enumerate(head):
        cells = [r[i] for r in rows if r[i] not in (None, "")]
        nums = [number(c) for c in cells]
        row = {"column": name, "filled": len(cells)}
        if cells and all(n is not None for n in nums):
            row.update(min=min(nums), max=max(nums), sum=round(sum(nums), 6), mean=round(sum(nums) / len(nums), 4))
        else:
            row["different"] = len({str(c) for c in cells})
        out.append(row)
    return out


def write(path: Path, head: list[str], rows: list[list]) -> Path:
    """In the format the name says: .xlsx, .csv (UTF-8 that Excel opens with its Turkish letters), .json, .tsv."""
    path = Path(path)
    kind = path.suffix.lower()
    if kind in (".xlsx", ".xlsm"):
        import openpyxl

        from core.office_text import printable
        from core.office_text import sheet as finish
        book = openpyxl.Workbook()
        ws = book.active
        ws.append(printable(list(head)))
        for r in rows:
            ws.append(printable(list(r)))
            for cell in ws[ws.max_row]:
                if isinstance(cell.value, str):
                    cell.data_type = "s"                             # words that begin with "=" are words, not a formula out of someone's file
        finish(ws)
        book.save(path)
    elif kind == ".json":
        path.write_text(json.dumps([{h: v.isoformat() if isinstance(v, (date, datetime)) else v for h, v in zip(head, r)} for r in rows],
                                   ensure_ascii=False, indent=2), encoding="utf-8")
    elif kind in (".csv", ".tsv"):
        # As Turkish Excel opens it: with "," between the columns everything lands in the first one, and 2.5 becomes the second of May.
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter="\t" if kind == ".tsv" else ";")
            w.writerow(head)
            w.writerows([["" if v is None else str(v).replace(".", ",") if isinstance(v, float) else v for v in r] for r in rows])
    else:
        raise ValueError(f"{kind} biçiminde tablo yazılamıyor (csv, xlsx, json, tsv)")
    return path


def preview(head: list[str], rows: list[list], n: int = 30) -> str:
    return "\n".join(" | ".join("" if v is None else str(v) for v in r) for r in [head, *rows[:n]])

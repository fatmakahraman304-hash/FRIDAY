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

MAX_ROWS = 200_000
_ORDER = {c: i for i, c in enumerate("0123456789abcçdefgğhıijklmnoöpqrsştuüvwxyz")}


def read(path: Path, sheet: str = "") -> tuple[list[str], list[list]]:
    """(column names, rows). Empty rows at the end are dropped; every row is as wide as the header."""
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        import openpyxl
        book = openpyxl.load_workbook(path, data_only=True, read_only=True)
        try:
            ws = book[sheet] if sheet and sheet in book.sheetnames else book.worksheets[0]
            raw = []
            for row in ws.iter_rows(values_only=True):
                raw.append(list(row))
                if len(raw) > MAX_ROWS:
                    break
        finally:
            book.close()
    elif path.suffix.lower() == ".xls":
        raise ValueError("eski .xls biçimi okunmuyor; dosyayı Excel'de .xlsx olarak kaydet")
    else:
        data = path.read_bytes()
        if data[:2] == b"PK" or b"\0" in data[:200] and data[:2] not in (b"\xff\xfe", b"\xfe\xff"):
            raise ValueError(f"{path.suffix} biçimi okunmuyor; dosyayı .xlsx ya da .csv olarak kaydet")
        text = decode(data)
        first = next((ln for ln in text.splitlines() if ln.strip()), "")
        delim = "\t" if path.suffix.lower() == ".tsv" else max(";,\t|", key=first.count) if first else ","
        raw = [[_value(v) if i else v for v in row] for i, row in enumerate(csv.reader(io.StringIO(text), delimiter=delim))][:MAX_ROWS]
    raw = [r for r in raw if any(v not in (None, "") for v in r)]
    if not raw:
        return [], []
    head, seen = [], {}
    for i, v in enumerate(raw[0]):
        name = str(v).strip() if v not in (None, "") else f"Sütun {i + 1}"
        seen[name] = seen.get(name, 0) + 1
        head.append(name if seen[name] == 1 else f"{name} ({seen[name]})")
    width = max(len(r) for r in raw)
    head += [f"Sütun {i + 1}" for i in range(len(head), width)]
    return head, [list(r) + [None] * (width - len(r)) for r in raw[1:]]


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
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter="\t" if kind == ".tsv" else ",")
            w.writerow(head)
            w.writerows([["" if v is None else v for v in r] for r in rows])
    else:
        raise ValueError(f"{kind} biçiminde tablo yazılamıyor (csv, xlsx, json, tsv)")
    return path


def preview(head: list[str], rows: list[list], n: int = 30) -> str:
    return "\n".join(" | ".join("" if v is None else str(v) for v in r) for r in [head, *rows[:n]])

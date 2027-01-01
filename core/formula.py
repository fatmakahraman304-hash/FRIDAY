"""The results of a workbook's formulas when the file does not hold them: Excel works a formula out when it saves, a program that only writes
the file does not. FRIDAY's own expense lists and measurements are such files, and read back they had no totals.

    work({sheet: rows}, {(sheet, row, column): formula}) -> {(sheet, row, column): value}

Rows and columns count from 0. A formula with something unknown in it is left out of the answer; nothing is guessed.
Checked against what Excel itself left in 200 workbooks.
"""
from __future__ import annotations

import math
import re
import time
from datetime import date, datetime, timedelta
from datetime import time as clock

from core import turkish

MOST_SECONDS = 8


class Unknown(Exception):
    """This one is not worked out here."""


class Wrong(Exception):
    """An error value of Excel: #DIV/0! and its like."""


_TOKEN = re.compile(r"""\s*(?:
    (?P<text>"(?:[^"]|"")*")
  | (?P<ref>(?:(?:'(?:[^']|'')+'|[^\W\d][\w.]*)!)?(?:\$?[A-Za-z]{1,3}\$?\d+(?::\$?[A-Za-z]{1,3}\$?\d+)?|\$?[A-Za-z]{1,3}:\$?[A-Za-z]{1,3}|\$?\d+:\$?\d+)(?![\w.(]))
  | (?P<number>\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)
  | (?P<name>[^\W\d][\w.]*)
  | (?P<error>\#(?:N/A|DIV/0!|VALUE!|REF!|NAME\?|NUM!|NULL!))
  | (?P<sign><=|>=|<>|[-+*/^&=<>%(),;{}])
)""", re.X)


def _tokens(text: str) -> list[tuple[str, str]]:
    out, i = [], 0
    while i < len(text.rstrip()):
        m = _TOKEN.match(text, i)
        if not m:
            raise Unknown(text[i:i + 10])
        out.append((m.lastgroup, m[m.lastgroup]))
        i = m.end()
    return out


class _Range(list):
    """Cells as rows of values."""

    def flat(self) -> list:
        return [v for row in self for v in row]


def _serial(v):
    if isinstance(v, datetime):
        gone = v - datetime(1899, 12, 30)
        return gone.days + gone.seconds / 86400
    if isinstance(v, date):
        return (v - date(1899, 12, 30)).days
    if isinstance(v, clock):
        return (v.hour * 3600 + v.minute * 60 + v.second) / 86400
    return v


def _number(v) -> float:
    if isinstance(v, _Range):
        if len(v) != 1 or len(v[0]) != 1:
            raise Unknown("a range where one value belongs")
        v = v[0][0]
    v = _serial(v)
    if v is None:
        return 0
    if isinstance(v, (bool, int, float)):
        return v
    if v.startswith("#") and v[-1:] in "!?A":
        raise Wrong(v)
    if re.fullmatch(r"\s*[-+]?\d+(\.\d+)?([eE][-+]?\d+)?\s*", v):
        return float(v)
    if re.search(r"\d", v):
        raise Unknown("a number written as words, by the rules of a country")
    raise Wrong("#VALUE!")


def _one(v):
    if isinstance(v, _Range):
        if len(v) != 1 or len(v[0]) != 1:
            raise Unknown("a range where one value belongs")
        v = v[0][0]
    if isinstance(v, str) and re.fullmatch(r"#(N/A|DIV/0!|VALUE!|REF!|NAME\?|NUM!|NULL!)", v):
        raise Wrong(v)
    return v


def _text(v) -> str:
    v = _one(v)
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (date, datetime, clock)):
        raise Unknown("a date as words")
    return f"{v:.15g}" if isinstance(v, float) else str(v)


def _true(v) -> bool:
    v = _one(v)
    if isinstance(v, str):
        if v.upper() in ("TRUE", "FALSE"):
            return v.upper() == "TRUE"
        raise Wrong("#VALUE!")
    return bool(_serial(v))


def _counted(args) -> list:
    """The numbers among the arguments: out of a range only real ones, of single values also "3"."""
    out = []
    for a in args:
        if isinstance(a, _Range):
            for v in a.flat():
                if isinstance(v, str) and re.fullmatch(r"#(N/A|DIV/0!|VALUE!|REF!|NAME\?|NUM!|NULL!)", v):
                    raise Wrong(v)
                v = _serial(v)
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    out.append(v)
        elif a is not None:
            out.append(_number(a))
        else:
            out.append(0)
    return out


def _fits(want):
    """COUNTIF's way of asking: 5, ">5", "<>", "kapı*"."""
    want = _one(want)
    sign, rest = "=", want
    if isinstance(want, str):
        sign, rest = re.fullmatch(r"(<=|>=|<>|[<>=]?)(.*)", want, re.S).groups()
        sign = sign or "="
        if re.fullmatch(r"[-+]?\d+(\.\d+)?", rest):
            rest = float(rest)
        elif re.search(r"\d", rest) and sign in ("<", ">", "<=", ">="):
            raise Unknown("a limit written by the rules of a country")
    rest = _serial(rest)
    if isinstance(rest, str):
        shape = re.compile("".join({"*": ".*", "?": "."}.get(p, re.escape(p[-1:] if p[:1] == "~" and len(p) > 1 else p)) for p in re.findall(r"~[*?~]|.", rest, re.S)), re.I | re.S)
        if sign == "=":
            return lambda v: v in (None, "") if rest == "" else isinstance(v, str) and shape.fullmatch(v) is not None
        if sign == "<>":
            return lambda v: v not in (None, "") if rest == "" else not (isinstance(v, str) and shape.fullmatch(v))
        return lambda v: isinstance(v, str) and _compare(v, rest, sign)
    if rest is None:
        rest = 0
    if sign == "<>":
        return lambda v: not (isinstance(_serial(v), (int, float)) and _serial(v) == rest)
    return lambda v: isinstance(_serial(v), (int, float)) and isinstance(v, bool) == isinstance(rest, bool) and _compare(_serial(v), rest, sign)


def _compare(a, b, sign: str) -> bool:
    a, b = _serial(a), _serial(b)
    kind = lambda v: 2 if isinstance(v, bool) else 1 if isinstance(v, str) else 0                 # noqa: E731
    if a is None:
        a = "" if isinstance(b, str) else False if isinstance(b, bool) else 0
    if b is None:
        b = "" if isinstance(a, str) else False if isinstance(a, bool) else 0
    if isinstance(a, str) and isinstance(b, str):
        a, b = a.casefold(), b.casefold()
    elif isinstance(a, float) or isinstance(b, float):
        if kind(a) == kind(b) and math.isclose(a, b, rel_tol=1e-15):
            a = b
    x, y = (kind(a), a), (kind(b), b)
    return {"=": x == y, "<>": x != y, "<": x < y, ">": x > y, "<=": x <= y, ">=": x >= y}[sign]


def _round(v, places, way) -> float:
    n, p = _number(v), int(_number(places))
    k = 10.0 ** p
    if p > 15:
        return n
    x = abs(n) * k if p >= 0 else abs(n) / 10.0 ** -p
    x = float(f"{x:.15g}")
    x = math.floor(x + 0.5) if way == 0 else math.ceil(x) if way > 0 else math.floor(x)
    return math.copysign(x / k if p >= 0 else x * 10.0 ** -p, n)


def _match(want, cells: list, how: float):
    want = _one(want)
    if how == 0:
        fits = _fits(want) if isinstance(want, str) and re.search(r"[*?~]", want) else lambda v: v is not None and _compare(v, want, "=")
        return next((i for i, v in enumerate(cells) if fits(v)), None)
    same = [(i, v) for i, v in enumerate(cells) if v is not None and isinstance(v, str) == isinstance(want, str)]
    got = None
    for i, v in same:
        if _compare(v, want, "<=" if how > 0 else ">="):
            got = i
        else:
            break
    return got


def _if_ranges(args, sums: bool):
    """The cells of the first range whose row fits every condition."""
    cells = args[0].flat() if sums else None
    pairs = args[1:] if sums else args
    if len(pairs) % 2 or not all(isinstance(a, _Range) for a in pairs[::2]):
        raise Unknown("conditions")
    asks = [(pairs[i].flat(), _fits(pairs[i + 1])) for i in range(0, len(pairs), 2)]
    size = len(asks[0][0])
    if any(len(c) != size for c, _f in asks) or cells is not None and len(cells) != size:
        raise Unknown("ranges of different size")
    return [i for i in range(size) if all(f(c[i]) for c, f in asks)], cells


def _sumif(args, mean=False):
    where = args[0]
    what = args[2] if len(args) > 2 else where
    if not isinstance(where, _Range) or not isinstance(what, _Range):
        raise Unknown("SUMIF")
    if len(what.flat()) != len(where.flat()):
        raise Unknown("ranges of different size")
    fits = _fits(args[1])
    got = [v for w, v in zip(where.flat(), map(_serial, what.flat())) if fits(w) and isinstance(v, (int, float)) and not isinstance(v, bool)]
    if mean:
        return _divide(sum(got), len(got))
    return sum(got)


def _divide(a, b):
    if not b:
        raise Wrong("#DIV/0!")
    return a / b


def _lookup(a):
    table = a[1]
    if not isinstance(table, _Range):
        raise Unknown("VLOOKUP")
    k = int(_number(a[2]))
    i = _match(a[0], [r[0] for r in table], 1 if len(a) < 4 or _true(a[3]) else 0)
    if i is None:
        raise Wrong("#N/A")
    if not 0 < k <= len(table[0]):
        raise Wrong("#REF!")
    return table[i][k - 1]


def _index(a):
    table, r, c = a[0], int(_number(a[1])) if len(a) > 1 else 1, int(_number(a[2])) if len(a) > 2 else 1
    if not isinstance(table, _Range) or len(a) > 3:
        raise Unknown("INDEX")
    if len(a) == 2 and len(table) == 1:
        r, c = 1, r
    if not r or not c:
        raise Unknown("a whole row")
    if r > len(table) or c > len(table[0]) or r < 0 or c < 0:
        raise Wrong("#REF!")
    return table[r - 1][c - 1]


def _matched(a):
    if not isinstance(a[1], _Range):
        raise Unknown("MATCH")
    i = _match(a[0], a[1].flat(), _number(a[2]) if len(a) > 2 else 1)
    if i is None:
        raise Wrong("#N/A")
    return i + 1


def _product(args):
    if not all(isinstance(a, _Range) for a in args) or len({(len(a), len(a[0])) for a in args if a}) != 1:
        raise Unknown("SUMPRODUCT")
    total = 0
    for row in zip(*(a.flat() for a in args)):
        values = [_serial(_one(v)) for v in row]
        total += math.prod(v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0 for v in values)
    return total


def _stdev(args, less: int):
    got = _counted(args)
    mean = _divide(sum(got), len(got))
    return math.sqrt(_divide(sum((v - mean) ** 2 for v in got), len(got) - less))


def _middle(args):
    got = sorted(_counted(args))
    if not got:
        raise Wrong("#NUM!")
    return got[len(got) // 2] if len(got) % 2 else (got[len(got) // 2 - 1] + got[len(got) // 2]) / 2


def _logic(args) -> list[bool]:
    out = []
    for a in args:
        if isinstance(a, _Range):
            out += [bool(v) for v in map(_serial, a.flat()) if isinstance(v, (bool, int, float))]
        else:
            out.append(_true(a))
    return out


def _step(a, way):
    if len(a) > 2:
        raise Unknown("FLOOR with three")
    n, s = _number(a[0]), _number(a[1]) if len(a) > 1 else 1
    if not s:
        return 0
    if n > 0 > s:
        raise Wrong("#NUM!")
    if n < 0 < s:
        raise Unknown("its direction differs between versions")
    return (math.ceil if way > 0 else math.floor)(float(f"{n / s:.14g}")) * s


_DO = {
    "SUM": lambda a: math.fsum(_counted(a)), "COUNT": lambda a: sum(1 for x in a for v in (x.flat() if isinstance(x, _Range) else [x]) if isinstance(_serial(v), (int, float)) and not isinstance(v, bool)),
    "COUNTA": lambda a: sum(1 for x in a for v in (x.flat() if isinstance(x, _Range) else [x]) if v is not None),
    "COUNTBLANK": lambda a: sum(1 for v in a[0].flat() if v in (None, "")),
    "AVERAGE": lambda a: _divide(math.fsum(_counted(a)), len(_counted(a))), "MIN": lambda a: min(_counted(a), default=0), "MAX": lambda a: max(_counted(a), default=0),
    "PRODUCT": lambda a: math.prod(_counted(a)) if _counted(a) else 0, "MEDIAN": _middle, "STDEV": lambda a: _stdev(a, 1), "STDEVP": lambda a: _stdev(a, 0),
    "SUMIF": _sumif, "AVERAGEIF": lambda a: _sumif(a, True), "COUNTIF": lambda a: len(_if_ranges(a, False)[0]), "COUNTIFS": lambda a: len(_if_ranges(a, False)[0]),
    "SUMIFS": lambda a: (lambda hits, cells: math.fsum(_counted([_Range([[cells[i] for i in hits]])])))(*_if_ranges(a, True)),
    "SUMPRODUCT": _product, "VLOOKUP": _lookup, "INDEX": _index, "MATCH": _matched,
    "ROUND": lambda a: _round(a[0], a[1], 0), "ROUNDUP": lambda a: _round(a[0], a[1], 1), "ROUNDDOWN": lambda a: _round(a[0], a[1], -1), "TRUNC": lambda a: _round(a[0], a[1] if len(a) > 1 else 0, -1),
    "INT": lambda a: math.floor(_number(a[0])), "ABS": lambda a: abs(_number(a[0])), "SIGN": lambda a: (_number(a[0]) > 0) - (_number(a[0]) < 0),
    "MOD": lambda a: _number(a[0]) - _number(a[1]) * math.floor(_divide(_number(a[0]), _number(a[1]))), "POWER": lambda a: _power(_number(a[0]), _number(a[1])),
    "SQRT": lambda a: _power(_number(a[0]), 0.5), "PI": lambda a: math.pi, "CEILING": lambda a: _step(a, 1), "FLOOR": lambda a: _step(a, -1),
    "SIN": lambda a: math.sin(_number(a[0])), "COS": lambda a: math.cos(_number(a[0])), "TAN": lambda a: math.tan(_number(a[0])), "RADIANS": lambda a: math.radians(_number(a[0])),
    "DEGREES": lambda a: math.degrees(_number(a[0])), "ATAN": lambda a: math.atan(_number(a[0])),
    "AND": lambda a: all(_logic(a)), "OR": lambda a: any(_logic(a)), "NOT": lambda a: not _true(a[0]), "TRUE": lambda a: True, "FALSE": lambda a: False,
    "LEN": lambda a: len(_text(a[0])), "LEFT": lambda a: _text(a[0])[:int(_number(a[1])) if len(a) > 1 else 1], "UPPER": lambda a: turkish.upper(_text(a[0])), "LOWER": lambda a: turkish.lower(_text(a[0])),
    "RIGHT": lambda a: (lambda t, n: t[len(t) - min(n, len(t)):])(_text(a[0]), int(_number(a[1])) if len(a) > 1 else 1),
    "MID": lambda a: _text(a[0])[max(0, int(_number(a[1])) - 1):max(0, int(_number(a[1])) - 1) + int(_number(a[2]))], "TRIM": lambda a: re.sub(" +", " ", _text(a[0])).strip(" "),
    "CONCATENATE": lambda a: "".join(map(_text, a)), "CONCAT": lambda a: "".join(_text(v) for x in a for v in (x.flat() if isinstance(x, _Range) else [x])),
    "TODAY": lambda a: _serial(date.today()), "NOW": lambda a: _serial(datetime.now()), "YEAR": lambda a: _day(a[0]).year, "MONTH": lambda a: _day(a[0]).month, "DAY": lambda a: _day(a[0]).day,
    "ISBLANK": lambda a: (a[0][0][0] if isinstance(a[0], _Range) and len(a[0]) == 1 else a[0]) is None,
    "ISNUMBER": lambda a: isinstance(_serial(a[0][0][0] if isinstance(a[0], _Range) and len(a[0]) == 1 and len(a[0][0]) == 1 else a[0]), (int, float)) and not isinstance(a[0], bool),
}


def _day(v) -> date:
    n = _number(v)
    if not 61 <= n < 2958466:
        raise Unknown("a day before March 1900")
    return date(1899, 12, 30) + timedelta(days=int(n))


def _power(a, b):
    try:
        got = a ** b
    except ZeroDivisionError:
        raise Wrong("#DIV/0!") from None
    except OverflowError:
        raise Wrong("#NUM!") from None
    if isinstance(got, complex):
        raise Wrong("#NUM!")
    return got


class _Reader:
    """One formula, read from left to right; what is not needed (the other way of an IF) is not worked out."""

    def __init__(self, tokens, cells):
        self.t, self.i, self.cells = tokens, 0, cells

    def peek(self) -> str:
        return self.t[self.i][1] if self.i < len(self.t) and self.t[self.i][0] in ("sign",) else ""

    def take(self, sign: str) -> None:
        if self.peek() != sign:
            raise Unknown(f"{sign} missing")
        self.i += 1

    def compared(self):
        a = self.joined()
        while self.peek() in ("=", "<>", "<", ">", "<=", ">="):
            sign = self.t[self.i][1]
            self.i += 1
            a = _compare(_one(a), _one(self.joined()), sign)
        return a

    def joined(self):
        a = self.sum()
        while self.peek() == "&":
            self.i += 1
            a = _text(a) + _text(self.sum())
        return a

    def sum(self):
        a = self.product()
        while self.peek() in ("+", "-"):
            sign = self.t[self.i][1]
            self.i += 1
            x, y = _number(_one(a)), _number(_one(self.product()))
            a = x + y if sign == "+" else x - y
            if a and abs(a) < 1e-15 * max(abs(x), abs(y)) * 4:         # as Excel does: 0,3-0,2-0,1 is nothing
                a = 0
        return a

    def product(self):
        a = self.power()
        while self.peek() in ("*", "/"):
            sign = self.t[self.i][1]
            self.i += 1
            x, y = _number(_one(a)), _number(_one(self.power()))
            a = x * y if sign == "*" else _divide(x, y)
        return a

    def power(self):
        a = self.signed()
        while self.peek() == "^":
            self.i += 1
            a = _power(_number(_one(a)), _number(_one(self.signed())))
        return a

    def signed(self):
        if self.peek() == "-":                                         # in Excel -2^2 is 4
            self.i += 1
            return -_number(_one(self.signed()))
        if self.peek() == "+":
            self.i += 1
            return self.signed()
        a = self.atom()
        while self.peek() == "%":
            self.i += 1
            a = _number(_one(a)) / 100
        return a

    def _pass(self) -> None:
        """Over one argument without working it out."""
        deep = 0
        while self.i < len(self.t):
            s = self.peek()
            if not deep and s in (",", ")"):
                return
            deep += (s in ("(", "{")) - (s in (")", "}"))
            self.i += 1

    def atom(self):
        if self.i >= len(self.t):
            raise Unknown("it ends too soon")
        kind, said = self.t[self.i]
        self.i += 1
        if kind == "number":
            return float(said) if re.search(r"[.eE]", said) else int(said)
        if kind == "text":
            return said[1:-1].replace('""', '"')
        if kind == "error":
            raise Wrong(said)
        if kind == "ref":
            return self.cells(said)
        if said == "(":
            a = self.compared()
            self.take(")")
            return a
        if kind != "name":
            raise Unknown(said)
        name = said.upper().removeprefix("_XLFN.")
        if self.peek() != "(":
            if name in ("TRUE", "FALSE"):
                return name == "TRUE"
            raise Unknown(said)
        self.i += 1
        if name == "IF":
            yes = _true(self.compared())
            got: object = yes
            if self.peek() == ",":
                self.i += 1
                if yes:
                    got = self._maybe()
                else:
                    self._pass()
                    got = False
            if self.peek() == ",":
                self.i += 1
                if yes:
                    self._pass()
                else:
                    got = self._maybe()
            self.take(")")
            return got
        if name in ("IFERROR", "ISERROR", "ISNA", "IFNA"):
            at = self.i
            try:
                got, bad = _one(self.compared()), ""
            except Wrong as exc:
                self.i, got, bad = at, None, str(exc)
                self._pass()
            if name in ("ISERROR", "ISNA"):
                got = bool(bad) if name == "ISERROR" else bad == "#N/A"
            else:
                self.take(",")
                if bad and (name == "IFERROR" or bad == "#N/A"):
                    got = self._maybe()
                elif bad:
                    raise Wrong(bad)
                else:
                    self._pass()
            self.take(")")
            return got
        if name not in _DO:
            raise Unknown(name)
        args = []
        if self.peek() != ")":
            args.append(self._maybe())
            while self.peek() == ",":
                self.i += 1
                args.append(self._maybe())
        self.take(")")
        if name not in ("ISBLANK", "ISNUMBER", "COUNT", "COUNTA"):
            for a in args:
                if not isinstance(a, _Range):
                    _one(a)
        try:
            return _DO[name](args)
        except (IndexError, TypeError, AttributeError, ValueError, OverflowError) as exc:
            raise Unknown(f"{name}: {exc}") from None

    def _maybe(self):
        return None if self.peek() in (",", ")") else self.compared()


def _place(ref: str) -> tuple[int | None, int | None]:
    m = re.fullmatch(r"\$?([A-Za-z]*)\$?(\d*)", ref)
    col = 0
    for c in m[1].upper():
        col = 26 * col + ord(c) - 64
    return int(m[2]) - 1 if m[2] else None, col - 1 if m[1] else None


def work(sheets: dict[str, list[list]], formulas: dict[tuple[str, int, int], str]) -> dict[tuple[str, int, int], object]:
    names = {n.casefold(): n for n in sheets}
    done: dict[tuple[str, int, int], object] = {}
    busy: set = set()
    begun = time.monotonic()

    def value(sheet: str, r: int, c: int):
        key = (sheet, r, c)
        if key in done:
            got = done[key]
            if got is Unknown:
                raise Unknown("built on one that is unknown")
            return got
        if key in formulas:
            return solve(key)
        rows = sheets[sheet]
        return rows[r][c] if 0 <= r < len(rows) and 0 <= c < len(rows[r]) else None

    def solve(key):
        if key in busy or time.monotonic() - begun > MOST_SECONDS:
            raise Unknown("it leads back to itself, or takes too long")
        busy.add(key)
        try:
            def cells(ref: str):
                head, _x, tail = ref.rpartition("!")
                sheet = names.get(head.strip("'").replace("''", "'").casefold()) if head else key[0]
                if sheet is None:
                    raise Unknown("another file")
                first, _x, last = tail.partition(":")
                (r0, c0), (r1, c1) = _place(first), _place(last or first)
                if not last:
                    got = value(sheet, r0, c0)
                    return _Range([[got]])
                own = [k for k in formulas if k[0] == sheet] if None in (r1, c1) else []
                deep = max([len(sheets[sheet]) - 1, *(k[1] for k in own)]) if r1 is None else r1
                wide = max([max(map(len, sheets[sheet]), default=1) - 1, *(k[2] for k in own)]) if c1 is None else c1
                r0, c0 = r0 or 0, c0 or 0
                r0, deep, c0, wide = min(r0, deep), max(r0, deep), min(c0, wide), max(c0, wide)
                if (deep - r0 + 1) * (wide - c0 + 1) > 2_000_000:
                    raise Unknown("too many cells")
                return _Range([[value(sheet, r, c) for c in range(c0, wide + 1)] for r in range(r0, deep + 1)])
            reader = _Reader(_tokens(formulas[key].removeprefix("=")), cells)
            try:
                got = _one(reader.compared())
                if reader.i != len(reader.t):
                    raise Unknown("something is left over")
                got = 0 if got is None else got
                if isinstance(got, float) and not math.isfinite(got):
                    raise Wrong("#NUM!")
            except Wrong as exc:
                got = str(exc)
            if isinstance(got, float):                                 # Excel shows fifteen digits: 59.6, not 59.599999999999994
                got = float(f"{got:.15g}")
                got = int(got) if got.is_integer() and abs(got) < 1e15 else got
            done[key] = got
            return got
        except (Unknown, RecursionError):
            done[key] = Unknown
            raise Unknown("") from None
        finally:
            busy.discard(key)
    for key in sorted(formulas):
        if key not in done:
            try:
                solve(key)
            except Unknown:
                pass  # said by leaving it out
    return {k: v for k, v in done.items() if v is not Unknown}

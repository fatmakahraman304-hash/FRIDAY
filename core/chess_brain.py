"""Chess, thought out on this computer: the rules and a small search. No model, no internet, no quota.

    Board()              the start, or Board.fen("...")
    board.legal()        moves as (from, to, promotion or '')      squares 0..63, a8 = 0, h1 = 63, as a screen is read
    board.after(move)    the position after it
    best(board, 1.0)     a good move within so many seconds; None when the game is over
    board.status()       '' | 'mat' | 'pat' | 'berabere'
"""
from __future__ import annotations

import time

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
WORTH = {"p": 100, "n": 320, "b": 332, "r": 500, "q": 950, "k": 0}
# How good a square is for a white piece, a8 first. Black reads them upside down.
_P = (0, 0, 0, 0, 0, 0, 0, 0, 78, 83, 86, 73, 102, 82, 85, 90, 7, 29, 21, 44, 40, 31, 44, 7, -17, 16, -2, 15, 14, 0, 15, -13,
      -26, 3, 10, 22, 20, 1, 0, -23, -22, 9, 5, -11, -10, -2, 3, -19, -31, 8, -7, -37, -36, -14, 3, -31, 0, 0, 0, 0, 0, 0, 0, 0)
_N = (-66, -53, -40, -30, -30, -40, -53, -66, -40, -20, 5, 5, 5, 5, -20, -40, -25, 8, 18, 24, 24, 18, 8, -25, -18, 10, 24, 30, 30, 24, 10, -18,
      -18, 6, 22, 28, 28, 22, 6, -18, -25, 6, 18, 18, 18, 18, 6, -25, -40, -20, 0, 6, 6, 0, -20, -40, -66, -38, -28, -25, -25, -28, -38, -66)
_B = (-20, -10, -10, -10, -10, -10, -10, -20, -10, 5, 0, 0, 0, 0, 5, -10, -8, 6, 12, 12, 12, 12, 6, -8, -6, 12, 12, 18, 18, 12, 12, -6,
      -6, 10, 16, 18, 18, 16, 10, -6, -6, 14, 14, 12, 12, 14, 14, -6, -6, 16, 6, 8, 8, 6, 16, -6, -20, -10, -14, -10, -10, -14, -10, -20)
_R = (8, 8, 10, 12, 12, 10, 8, 8, 16, 22, 24, 24, 24, 24, 22, 16, -4, 0, 4, 6, 6, 4, 0, -4, -6, 0, 2, 4, 4, 2, 0, -6,
      -8, -2, 0, 2, 2, 0, -2, -8, -10, -2, 0, 2, 2, 0, -2, -10, -14, -4, 0, 2, 2, 0, -4, -14, -8, -4, 6, 14, 14, 8, -4, -8)
_Q = (-14, -4, 0, 4, 4, 0, -4, -14, -8, 0, 4, 6, 6, 4, 0, -8, -4, 4, 8, 10, 10, 8, 4, -4, -2, 4, 8, 12, 12, 8, 4, -2,
      -2, 4, 8, 10, 10, 8, 4, -2, -6, 4, 6, 6, 6, 6, 4, -6, -10, -2, 4, 2, 2, 2, -2, -10, -18, -12, -8, 2, -6, -12, -12, -18)
_K = (-60, -60, -60, -60, -60, -60, -60, -60, -50, -50, -50, -50, -50, -50, -50, -50, -40, -40, -45, -50, -50, -45, -40, -40, -35, -38, -42, -48, -48, -42, -38, -35,
      -30, -32, -38, -45, -45, -38, -32, -30, -20, -22, -28, -34, -34, -28, -22, -20, 4, 6, -12, -24, -24, -12, 6, 4, 18, 30, 12, -10, -4, 8, 32, 20)
_KE = tuple(int(30 - 9 * (abs(i % 8 - 3.5) + abs(i // 8 - 3.5))) for i in range(64))      # with few pieces left the king belongs in the middle
_SQ = {"p": _P, "n": _N, "b": _B, "r": _R, "q": _Q, "k": _K}
TABLE = {}
for _t, _row in _SQ.items():
    TABLE[_t.upper()] = tuple(WORTH[_t] + v for v in _row)
    TABLE[_t] = tuple(-(WORTH[_t] + _row[i ^ 56]) for i in range(64))
_NEAR = {"n": ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)), "k": ((0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)),
         "b": ((1, 1), (1, -1), (-1, 1), (-1, -1)), "r": ((0, 1), (1, 0), (0, -1), (-1, 0))}
_NEAR["q"] = _NEAR["b"] + _NEAR["r"]


def _rays():
    out = {}
    for t, ways in _NEAR.items():
        out[t] = []
        for i in range(64):
            rows = []
            for dy, dx in ways:
                y, x, ray = i // 8 + dy, i % 8 + dx, []
                while 0 <= y < 8 and 0 <= x < 8:
                    ray.append(y * 8 + x)
                    if t in "nk":
                        break
                    y, x = y + dy, x + dx
                if ray:
                    rows.append(tuple(ray))
            out[t].append(tuple(rows))
    return out


RAYS = _rays()
_CORNER = {63: "K", 56: "Q", 7: "k", 0: "q", 60: "KQ", 4: "kq"}


def name(i: int) -> str:
    return "abcdefgh"[i % 8] + str(8 - i // 8)


def square(said: str) -> int:
    return "abcdefgh".index(said[0]) + 8 * (8 - int(said[1]))


class Board:
    __slots__ = ("at", "white", "rights", "ep", "calm")

    def __init__(self, at=None, white=True, rights="KQkq", ep=-1, calm=0):
        self.at = at if at is not None else list("rnbqkbnr" + "p" * 8 + "." * 32 + "P" * 8 + "RNBQKBNR")
        self.white, self.rights, self.ep, self.calm = white, rights, ep, calm

    @classmethod
    def fen(cls, text: str) -> "Board":
        parts = str(text).split()
        rows = parts[0].split("/")
        at = [c for r in rows for ch in r for c in ("." * int(ch) if ch.isdigit() else ch)]
        if len(rows) != 8 or len(at) != 64 or at.count("K") != 1 or at.count("k") != 1 or any(c not in ".pnbrqkPNBRQK" for c in at):
            raise ValueError("tahta anlaşılmadı")
        rights = parts[2] if len(parts) > 2 else "KQkq"
        keep = "".join(c for c, k, r in (("K", 60, 63), ("Q", 60, 56), ("k", 4, 7), ("q", 4, 0)) if c in rights and at[k] == ("K" if c.isupper() else "k") and at[r] == ("R" if c.isupper() else "r"))
        return cls(at, len(parts) < 2 or parts[1] == "w", keep, square(parts[3]) if len(parts) > 3 and len(parts[3]) == 2 else -1, int(parts[4]) if len(parts) > 4 and parts[4].isdigit() else 0)

    def key(self):
        return "".join(self.at), self.white, self.rights, self.ep

    def hit(self, i: int, by_white: bool) -> bool:
        """Is square i attacked by that side?"""
        at = self.at
        for t in ("n", "k"):
            p = t.upper() if by_white else t
            for (j,) in RAYS[t][i]:
                if at[j] == p:
                    return True
        for t in ("b", "r"):
            p, q = (t.upper(), "Q") if by_white else (t, "q")
            for ray in RAYS[t][i]:
                for j in ray:
                    c = at[j]
                    if c != ".":
                        if c == p or c == q:
                            return True
                        break
        row, p = (i // 8 + 1, "P") if by_white else (i // 8 - 1, "p")
        return 0 <= row < 8 and any(0 <= i % 8 + d < 8 and at[row * 8 + i % 8 + d] == p for d in (-1, 1))

    def moves(self, takes: bool = False) -> list[tuple]:
        """Every move but for leaving the king in check. takes: only those that win something."""
        at, white, out = self.at, self.white, []
        for i, c in enumerate(at):
            if c == "." or c.isupper() != white:
                continue
            t = c.lower()
            if t == "p":
                step, home, last = (-8, 6, 0) if white else (8, 1, 7)
                j = i + step
                if at[j] == ".":
                    if j // 8 == last:
                        out += [(i, j, k) for k in ("qnrb" if not takes else "q")]
                    elif not takes:
                        out.append((i, j, ""))
                        if i // 8 == home and at[j + step] == ".":
                            out.append((i, j + step, ""))
                for d in (-1, 1):
                    if 0 <= i % 8 + d < 8:
                        k = j + d
                        if k == self.ep or at[k] != "." and at[k].isupper() != white:
                            out += [(i, k, q) for q in "qnrb"] if k // 8 == last else [(i, k, "")]
                continue
            for ray in RAYS[t][i]:
                for j in ray:
                    if at[j] == ".":
                        if not takes:
                            out.append((i, j, ""))
                        continue
                    if at[j].isupper() != white:
                        out.append((i, j, ""))
                    break
            if t == "k" and not takes:
                k, q, home = ("K", "Q", 60) if white else ("k", "q", 4)
                if i == home and (k in self.rights or q in self.rights) and not self.hit(i, not white):
                    if k in self.rights and at[i + 1] == at[i + 2] == "." and not self.hit(i + 1, not white):
                        out.append((i, i + 2, ""))
                    if q in self.rights and at[i - 1] == at[i - 2] == at[i - 3] == "." and not self.hit(i - 1, not white):
                        out.append((i, i - 2, ""))
        return out

    def after(self, move) -> "Board":
        i, j, become = move
        at, c = list(self.at), self.at[i]
        calm = 0 if c in "pP" or at[j] != "." else self.calm + 1
        at[i], ep = ".", -1
        if c in "pP":
            if j == self.ep:
                at[j + (8 if self.white else -8)] = "."
            if abs(i - j) == 16:
                ep = (i + j) // 2
            if become:
                c = become.upper() if self.white else become
        at[j] = c
        if c in "kK" and abs(i - j) == 2:
            a, b = (j + 1, j - 1) if j > i else (j - 2, j + 1)
            at[b], at[a] = at[a], "."
        rights = self.rights
        if rights:
            for k in (i, j):
                for r in _CORNER.get(k, ""):
                    rights = rights.replace(r, "")
        return Board(at, not self.white, rights, ep, calm)

    def safe(self) -> bool:
        """Did the side that has just moved keep its king?"""
        k = "k" if self.white else "K"
        return k in self.at and not self.hit(self.at.index(k), self.white)

    def legal(self) -> list[tuple]:
        return [m for m in self.moves() if self.after(m).safe()]

    def check(self) -> bool:
        return self.hit(self.at.index("K" if self.white else "k"), not self.white)

    def status(self) -> str:
        if not self.legal():
            return "mat" if self.check() else "pat"
        left = sorted(c.lower() for c in self.at if c not in ".kK")
        return "berabere" if self.calm >= 100 or left in ([], ["b"], ["n"]) else ""

    def colours(self) -> str:
        """64 letters: . empty, w white, b black."""
        return "".join("." if c == "." else "w" if c.isupper() else "b" for c in self.at)

    def score(self) -> int:
        """For the side to move, in hundredths of a pawn."""
        at, total, heavy = self.at, 0, 0
        for i, c in enumerate(at):
            if c != ".":
                total += TABLE[c][i]
                if c in "qQrRbBnN":
                    heavy += WORTH[c.lower()]
        if heavy < 2700:
            a, b = at.index("K"), at.index("k")
            total += _KE[a] - _K[a] - _KE[b] + _K[b ^ 56]
            if abs(total) > 400 and heavy < 1500:              # won: the other king to the edge, mine beside it
                lone, mine = (b, a) if total > 0 else (a, b)
                push = 12 * (abs(lone % 8 - 3.5) + abs(lone // 8 - 3.5)) - 6 * (abs(lone % 8 - mine % 8) + abs(lone // 8 - mine // 8))
                total += int(push) if total > 0 else -int(push)
        return total if self.white else -total


class _Late(Exception):
    pass


MATE = 30_000
DRAW = 45                                                 # a draw is worth this much less than nothing: it plays to win


def best(board: Board, seconds: float = 1.0, deepest: int = 12, seen=(), clock=time.monotonic, stop=lambda: False):
    """The move to play. `seen`: keys of the positions that were on the board, so that a won game is not repeated into a draw."""
    end, table, nodes = clock() + seconds, {}, [0]
    seen = set(seen)
    # In a level, locked position it would shuffle its pieces to and fro until fifty moves make it a draw. There it counts as drawn sooner, so that a pawn
    # opens the way while that costs little. A won endgame has all its fifty moves.
    patience = 100 if board.calm >= 60 or abs(board.score()) > 300 else 70 if board.calm >= 24 else 30

    def order(b, moves, first):
        at = b.at

        def rank(m):
            gain = WORTH.get(at[m[1]].lower(), 0) * 10 - WORTH[at[m[0]].lower()] if at[m[1]] != "." else 0
            return (m == first) * 100_000 + gain + (900 if m[2] == "q" else 0) + (TABLE[at[m[0]]][m[1]] - TABLE[at[m[0]]][m[0]]) * (1 if b.white else -1)
        return sorted(moves, key=rank, reverse=True)

    def quiet(b, low, high):
        nodes[0] += 1
        if nodes[0] % 256 == 0 and (clock() > end or stop()):
            raise _Late
        now = b.score()
        if now >= high:
            return now
        low = max(low, now)
        for m in order(b, b.moves(takes=True), None):
            if now + WORTH.get(b.at[m[1]].lower(), 100) + 200 < low and not m[2]:
                continue
            n = b.after(m)
            if not n.safe():
                continue
            v = -quiet(n, -high, -low)
            if v >= high:
                return v
            low = max(low, v)
        return low

    def search(b, depth, low, high, ply, leap=True):
        if ply and (b.key() in seen or b.calm >= patience):
            return -DRAW if b.white == board.white else DRAW
        hurt = b.check()
        if hurt:
            depth += 1
        if depth <= 0:
            return quiet(b, low, high)
        nodes[0] += 1
        if nodes[0] % 256 == 0 and (clock() > end or stop()):
            raise _Late
        k = b.key()
        d, v, kind, first = table.get(k, (-1, 0, 0, None))
        if ply and d >= depth and (kind == 0 or kind > 0 and v >= high or kind < 0 and v <= low):
            return v
        if leap and ply and depth >= 3 and not hurt and sum(c in ("QRBN" if b.white else "qrbn") for c in b.at) > 1:      # even without moving it stands well: enough
            v = -search(Board(b.at, not b.white, b.rights, -1, b.calm + 1), depth - 3, -high, -high + 1, ply + 1, False)
            if v >= high:
                return v
        begin, top, choice, any_ = low, -MATE * 2, None, False
        for n_, m in enumerate(order(b, b.moves(), first)):
            n = b.after(m)
            if not n.safe():
                continue
            if not any_:
                v = -search(n, depth - 1, -high, -low, ply + 1)
            else:
                less = 1 if depth >= 3 and n_ > 5 and not hurt and b.at[m[1]] == "." and not m[2] else 0
                v = -search(n, depth - 1 - less, -low - 1, -low, ply + 1)
                if v > low and (less or v < high):
                    v = -search(n, depth - 1, -high, -low, ply + 1)
            any_ = True
            if v > top:
                top, choice = v, m
            low = max(low, v)
            if low >= high:
                break
        if not any_:
            return -MATE + ply if hurt else 0
        table[k] = (depth, top, 0 if begin < top < high else 1 if top >= high else -1, choice)
        return top
    moves = board.legal()
    if not moves:
        return None
    pick = order(board, moves, None)[0]
    for depth in range(1, deepest + 1):
        try:
            value = search(board, depth, -MATE * 2, MATE * 2, 0)
        except _Late:
            break
        got = table.get(board.key())
        if got and got[3] in moves:
            pick = got[3]
        if abs(value) > MATE - 100 or len(moves) == 1:
            break
    return pick

"""Skydive's chess: a board is found on the screen, read, and played on with the mouse. The moves come from core/chess_brain.py: no model is
asked, so no quota is used and it plays as long as it takes, also without the internet when the game itself needs none.

    find(picture)       the board in a look at the screen (blue, green, red), or None
    Board on the screen: 64 squares of two colours; what stands on one is told by what differs from the square's own colour
    follow(...)         which legal move turns the position known into the one that is seen
    Match(...).play()   until mate, draw, his word, or a board that no longer answers

Only against a computer: help from a program against a person is cheating on every chess site, and closes the user's account.
No Qt and no real screen in here.
"""
from __future__ import annotations

import re
import time

from core import chess_brain as brain
from core.library import fold

# On core/skydive.plain(): he wants a game of chess to be played.
ASKS = re.compile(r"\bsatranc\w*\b.*\b(?:oyna|ac|gir|basla|yen|kazan|bitir)\w*|\b(?:oyna|ac|gir|basla)\w*\b.*\bsatranc\w*|^satranc$")
_NOT = re.compile(r"\b(?:ogret|anlat|nasil|goster|nedir|kural|ara|video|taktik|yorum\w*|izle)\w*\b")
_MOVE = re.compile(r"\b(?:sadece|yalniz|tek|bir) (?:bir )?hamle\b|\bhamle (?:yap|oner|soyle)\w*\b")
HOME = "https://lichess.org/#ai"
# A page that says it is a game against the computer, and one that says it is not.
MACHINE = re.compile(r"\b(?:stockfish|computer|bilgisayar\w*|bot|bots|engine|yapay zeka|seviye|level|friday|chess titans)\b")
PEOPLE = re.compile(r"\b(?:puanli|rated|casual|dostluk maci|blitz|bullet|rapid|yildirim|resign and|cekil|berabere teklif|offer draw|rakip arani\w*|online oyna|play online|live chess|canli satranc)\b")
SITES = re.compile(r"\b(?:lichess|chess ?com|chess24|playchess|chessbase)\b")


def wanted(said: str) -> bool:
    return bool(ASKS.search(said)) and not _NOT.search(said)


def against_people(title: str, words: str) -> bool:
    """A chess site's own game against a person? Only a page that names the computer as the opponent is played on there."""
    head, all_ = fold(title), fold(words)
    if not SITES.search(head + " " + all_[:4000]):
        return False
    return not (MACHINE.search(head) or MACHINE.search(all_))


# What starts a game against the site's own computer, in the order it is pressed.
_STARTS = (r"play (?:with|against) (?:the )?computer|bilgisayar(?:a karsi|la) oyna|play (?:vs )?(?:computer|bots?)", r"(?:level|seviye) 3|3", r"white|beyaz(?:lar)?|play as white", r"play|oyna|start|basla|choose|sec")


def _spot(e) -> tuple:
    """Which control: its name and where it is. A dialog's button often says the same as the one that opened it."""
    x, y = getattr(e, "center", (0, 0))
    return str(getattr(e, "name", "")), int(x) // 40, int(y) // 40


def next_button(elements, pressed: dict):
    """The next control to press, or None. The same one is pressed again only after a while, and until then no plain "Play" is pressed instead:
    what it opens needs a moment, and a menu of that name would throw it away."""
    now = time.monotonic()
    for rx in _STARTS:
        if rx is _STARTS[-1] and any(now - at < 9 for at in pressed.values()):
            return None
        for e in elements:
            said = " ".join(re.findall(r"[^\W_]+", fold(str(getattr(e, "name", "") or ""))))
            if said and getattr(e, "role", "button") in ("button", "link", "radio", "menuitem") and getattr(e, "interactable", True) and re.fullmatch(rx, said) and now - pressed.get(_spot(e), -99.0) > 9:
                return e
    return None


# ── finding the board ──────────────────────────────────────────────────────
class Seen:
    """A board on the screen: left, top, size of a square, and its two colours."""

    def __init__(self, left: float, top: float, cell: float, light, dark):
        self.left, self.top, self.cell, self.light, self.dark = left, top, cell, light, dark

    def centre(self, i: int, turned: bool) -> tuple[float, float]:
        i = 63 - i if turned else i
        return self.left + (i % 8 + 0.5) * self.cell, self.top + (i // 8 + 0.5) * self.cell


def find(picture) -> Seen | None:
    """The biggest 8 x 8 field of two alternating colours. Empty squares give the lattice; pieces, letters and marks do not disturb it."""
    import cv2
    import numpy as np
    h, w = picture.shape[:2]
    small = (picture[::4, ::4] // 12).astype(np.int32)
    codes, counts = np.unique(small[..., 0] * 4096 + small[..., 1] * 64 + small[..., 2], return_counts=True)
    boxes = []                                             # (x, y, size, colour)
    for code in codes[np.argsort(-counts)][:18]:
        c = np.array([code // 4096, code // 64 % 64, code % 64]) * 12 + 6
        mask = cv2.inRange(picture, np.clip(c - 13, 0, 255).astype(np.uint8), np.clip(c + 13, 0, 255).astype(np.uint8))
        n, _l, stats, _m = cv2.connectedComponentsWithStats(mask, connectivity=4)
        if n > 6000:
            continue
        for x, y, bw, bh, area in stats[1:]:
            if 22 <= bw <= 220 and abs(int(bw) - int(bh)) <= max(2, bw * 0.05) and area > bw * bh * 0.8:
                boxes.append((int(x), int(y), (int(bw) + int(bh)) / 2, c))
    best = (0, None)
    sizes = sorted({round(b[2]) for b in boxes})
    for size in sizes:
        same = [b for b in boxes if abs(b[2] - size) <= max(1.5, size * 0.03)]
        if len(same) < 10:
            continue
        # squares of one row and neighbours give the true step, to a fraction of a dot
        xs, ys = np.array([b[0] for b in same], float), np.array([b[1] for b in same], float)
        step = _step(xs, ys, float(size))
        if step is None:
            continue
        ox, oy = _phase(xs, step), _phase(ys, step)
        cells = {}
        for x, y, _s, c in same:
            i, j = round((x - ox) / step), round((y - oy) / step)
            if abs(x - ox - i * step) < step * 0.12 and abs(y - oy - j * step) < step * 0.12:
                cells[i, j] = c
        if len(cells) < 10:
            continue
        got = _window(picture, cells, ox, oy, step, w, h)
        if got and got[0] * step > best[0]:
            best = (got[0] * step, got[1])
    return best[1]


def _step(xs, ys, size):
    import numpy as np
    found = []
    for v in (xs, ys):
        d = np.abs(v[:, None] - v[None, :]).ravel()
        for n in range(1, 8):
            near = d[np.abs(d - n * size) < 1 + n * 0.8]
            found += [(float(x) / n, n) for x in near[:400]]
    if not found:
        return None
    far = [s for s, n in found if n >= 3] or [s for s, _n in found]
    return float(np.median(far))


def _phase(v, step):
    import numpy as np
    turn = np.exp(2j * np.pi * v / step).mean()
    return float(np.angle(turn) / (2 * np.pi) * step)


def _corner(picture, x, y, step):
    """The square's own colour: the median of its four corners, where no piece reaches."""
    import numpy as np
    r, inset = max(2, int(step * 0.09)), max(1, int(step * 0.04))
    x0, y0, x1, y1 = int(round(x)) + inset, int(round(y)) + inset, int(round(x + step)) - inset, int(round(y + step)) - inset
    if x0 < 0 or y0 < 0 or x1 > picture.shape[1] or y1 > picture.shape[0]:
        return None
    parts = [picture[a:a + r, b:b + r].reshape(-1, 3) for a in (y0, y1 - r) for b in (x0, x1 - r)]
    mids = np.array([np.median(p, axis=0) for p in parts])
    return np.median(mids, axis=0)


def _window(picture, cells, ox, oy, step, w, h):
    """The 8 x 8 part of the lattice that alternates in just two colours."""
    import numpy as np
    even = np.array([c for (i, j), c in cells.items() if (i + j) % 2 == 0])
    odd = np.array([c for (i, j), c in cells.items() if (i + j) % 2])
    if len(even) < 4 or len(odd) < 4:
        return None
    a, b = np.median(even, axis=0), np.median(odd, axis=0)
    if np.abs(a - b).max() < 14:
        return None
    lo_i, hi_i, lo_j, hi_j = min(i for i, _ in cells), max(i for i, _ in cells), min(j for _, j in cells), max(j for _, j in cells)
    fits = {}
    for i in range(hi_i - 7 - 1, lo_i + 8 + 1):
        for j in range(hi_j - 7 - 7, lo_j + 8 + 7):
            c = _corner(picture, ox + i * step, oy + j * step, step)
            if c is not None:
                fits[i, j] = np.abs(c - (a if (i + j) % 2 == 0 else b)).max() < 26
    best = (0, None)
    for i in range(hi_i - 7, lo_i + 1):
        for j in range(hi_j - 7, lo_j + 1):
            n = sum(fits.get((i + p, j + q), False) for p in range(8) for q in range(8))
            if n > best[0]:
                best = (n, (i, j))
    if best[0] < 50:                                       # a few squares may be lit up; not many
        return None
    i, j = best[1]
    first, second = (a, b) if (i + j) % 2 == 0 else (b, a)
    if first.sum() < second.sum():                         # the upper left square of a chess board is a light one, from either side
        return None
    return best[0], Seen(ox + i * step, oy + j * step, step, first, second)


# ── reading it ─────────────────────────────────────────────────────────────
def squares(picture, seen: Seen) -> list[tuple[float, float]]:
    """For each square, as the screen shows them: (how much of it is covered, how much of that is bright, 0 to 255). A white piece on a white square
    is only an outline: what an outline closes in belongs to it."""
    return [got[:2] for got in _pieces(picture, seen)]


def _pieces(picture, seen: Seen) -> list[tuple]:
    """For each square (covered, bright, the filled shape, its picture); [] when a square cannot be read."""
    import cv2
    import numpy as np
    out = []
    for n in range(64):
        x, y = seen.left + n % 8 * seen.cell, seen.top + n // 8 * seen.cell
        own = _corner(picture, x, y, seen.cell)
        m = max(1.0, seen.cell * 0.03)
        part = picture[max(0, int(y + m)):int(y + seen.cell - m), max(0, int(x + m)):int(x + seen.cell - m)]
        if own is None or part.size < 300:
            return []
        other = (np.abs(part.astype(np.int16) - own).max(axis=2) > 30).astype(np.uint8)
        around, _h = cv2.findContours(other, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        whole = np.zeros_like(other)
        big = [c for c in around if cv2.contourArea(c) > other.size * 0.035]      # not the letter in the corner
        if big:
            cv2.drawContours(whole, big, -1, 1, cv2.FILLED)
        share = float(whole.mean())
        light = 0.0
        if share > 0.02:                                   # bright against dark in it: a white queen is half outline, a black king has holes that show the square
            tone = part[whole > 0].astype(np.int16)
            if (250 - own).max() > 30:
                tone = tone[np.abs(tone - own).max(axis=1) > 26]
            tone = tone[(tone[:, 2] - tone[:, 1] < 30) | (tone[:, 2] < 200)]      # the red glow under a king in check is neither
            grey = tone.mean(axis=1)
            bright, dark = float((grey > 165).sum()), float((grey < 95).sum())
            light = 255.0 * bright / max(1.0, bright + dark)
        out.append((share, light, whole, part))
    return out


def _form(whole, part):
    """A piece as something to compare: its shape and its light, small and a little blurred."""
    import cv2
    import numpy as np
    shape = cv2.GaussianBlur(cv2.resize(whole.astype(np.float32), (28, 28), interpolation=cv2.INTER_AREA), (3, 3), 0)
    grey = cv2.GaussianBlur(cv2.resize(part.mean(axis=2).astype(np.float32) / 255.0, (28, 28), interpolation=cv2.INTER_AREA), (3, 3), 0)
    return shape, grey * shape


def _apart(a, b) -> float:
    import numpy as np
    return float(np.abs(a[0] - b[0]).mean() + 0.5 * np.abs(a[1] - b[1]).mean())


COVERED = 0.12                                             # a round mark for "you may go here" covers up to 0.1


def colours(rows: list[tuple[float, float]], middle: float) -> str:
    """64 letters as the screen shows them: . empty, w, b. `middle`: between the lightness of white and black pieces."""
    return "".join("." if s < COVERED else "w" if light > middle else "b" for s, light in rows)


def beginning(rows: list[tuple[float, float]]) -> tuple[float, bool, "brain.Board"] | None:
    """(middle lightness, is the board seen from black's side?, the position) when a game has just begun: nobody has moved, or one or two moves
    are made, as when the other side is white."""
    if len(rows) != 64:
        return None
    up, down = sorted(l for s, l in rows[:16] if s >= COVERED), sorted(l for s, l in rows[48:] if s >= COVERED)
    if len(up) < 14 or len(down) < 14:
        return None
    a, b = up[len(up) // 2], down[len(down) // 2]
    if abs(a - b) < 50:
        return None
    low, high = (down, up) if a > b else (up, down)
    middle = (low[-1] + high[0]) / 2 if low[-1] < high[0] else (a + b) / 2      # between the lightest black piece and the darkest white one
    turned, board = a > b, brain.Board()
    seen = colours(rows, middle)
    moves = follow(board, seen[::-1] if turned else seen)
    if moves is None:
        return None
    for m in moves:
        board = board.after(m)
    return middle, turned, board


def follow(board: brain.Board, seen: str) -> list[tuple] | None:
    """The moves (none, one or two) that lead from the position known to the colours seen; None when no legal ones do."""
    if board.colours() == seen:
        return []
    legal = board.legal()
    for m in legal:
        if board.after(m).colours() == seen and m[2] in ("", "q"):
            return [m]
    now = board.colours()
    changed = [i for i in range(64) if now[i] != seen[i]]
    if len(changed) > 7:
        return None
    for m in legal:
        if m[2] in ("", "q") and (m[0] in changed or m[1] in changed):
            n = board.after(m)
            for k in n.legal():
                if k[2] in ("", "q") and n.after(k).colours() == seen:
                    return [m, k]
    return None


# ── a game ─────────────────────────────────────────────────────────────────
class Match:
    """look() gives the picture (blue, green, red), click(x, y) presses there. play() returns how it ended."""
    THINK_S = 1.2
    PATIENCE_S = 120.0

    def __init__(self, look, click, *, check=lambda: None, tell=lambda _t: None, position=None, clock=time.monotonic, sleep=time.sleep, one: bool = False):
        self.look, self.click, self.check, self.tell, self.position, self.clock, self.sleep, self.one = look, click, check, tell, position, clock, sleep, one
        self.board = brain.Board()
        self.seen: Seen | None = None
        self.middle, self.turned, self.mine_white = 128.0, False, True
        self.past: list = []
        self.moves = 0
        self.why = ""
        self.forms: dict = {}                              # how each piece looks on this page, learnt from a position that is known
        self.telling = False                               # do the kinds differ enough to be told apart?
        self.put_right = 0                                 # how often the position was read anew

    def _learn(self, picture) -> None:
        got = _pieces(picture, self.seen)
        at = self.board.at[::-1] if self.turned else self.board.at
        if len(got) == 64 and all((g[0] >= COVERED) == (c != ".") for g, c in zip(got, at)):
            for g, c in zip(got, at):
                if c != ".":
                    self.forms.setdefault(c, []).append(_form(g[2], g[3]))
            kinds = [(a, b) for a in self.forms for b in self.forms if a < b and a.isupper() == b.isupper()]
            self.telling = bool(kinds) and min(_apart(x, y) for a, b in kinds for x in self.forms[a] for y in self.forms[b]) > 0.09

    def _letters(self, picture) -> list[str] | None:
        """The 64 pieces as they look, like Board.at; None when one of them cannot be told. What is believed already wins a close call."""
        got = _pieces(picture, self.seen)
        if len(got) != 64 or len(self.forms) != 12 or not self.telling:
            return None
        believed = self.board.at[::-1] if self.turned else self.board.at
        out, near = [], []
        for n, (share, light, whole, part) in enumerate(got):
            if share < COVERED:
                out.append(".")
                near.append({})
                continue
            form, white = _form(whole, part), light > self.middle
            far = {c: min(_apart(form, k) for k in kept) for c, kept in self.forms.items() if c.isupper() == white}
            best = min(far, key=far.get)
            if far.get(believed[n], 9.0) < max(0.09, far[best] * 1.8):      # measured on lichess's pieces: the right one is within 0.07, a wrong one from 0.12
                best = believed[n]
            out.append(best)
            near.append(far)
        for king in "Kk":
            if out.count(king) == 0:                       # the glow of a check hides its shape: the one that fits its own kind worst
                own = [n for n, c in enumerate(out) if c != "." and c.isupper() == king.isupper()]
                if not own:
                    return None
                out[max(own, key=lambda n: near[n][out[n]])] = king
            elif out.count(king) > 1:
                return None
        return out[::-1] if self.turned else out

    def _put_right(self) -> bool:
        """True when the pieces stand otherwise than believed and the position was taken over from the screen, with me to move."""
        letters = self._letters(self._steady())
        if letters is None or letters == self.board.at:
            return False
        self.sleep(0.35)
        if self._letters(self._steady()) != letters:       # still moving
            return False
        side = "w" if self.mine_white else "b"
        rows = ["".join(letters[y * 8:y * 8 + 8]) for y in range(8)]
        fen = "/".join(re.sub(r"\.+", lambda m: str(len(m[0])), row) for row in rows)
        try:
            board = brain.Board.fen(f"{fen} {side} {self.board.rights or '-'} -")
        except ValueError:
            return False
        if not board.safe() or not board.legal():
            return False
        self.board = board
        self.put_right += 1
        return True

    def begin(self) -> str:
        """'' when the board is found and understood, else what is wrong. A page that is still opening, or a note over the board, gets a few seconds."""
        end = self.clock() + 5.0
        while True:
            self.check()
            picture = self.look()
            self.seen = find(picture)
            rows = squares(picture, self.seen) if self.seen else []
            start = beginning(rows)
            if start or self.clock() > end:
                break
            self.sleep(0.4)
        if self.seen is None:
            return "ekranda satranç tahtası göremiyorum"
        if start:
            self.middle, self.turned, self.board = start
        else:
            got = self.position(self) if self.position else None       # in the middle of a game somebody has to say which piece is which
            if got is None:
                if sum(s > 0.8 for s, _l in rows) or not rows:
                    return "tahtanın bir kısmının üstünde başka bir şey duruyor; önünü açarsan oynarım"
                return "oyun ortasından başlıyor; taşları tanıyamadım. Yeni bir oyun açarsan kendim oynarım"
            self.board, self.turned = got
            pieces = sorted(l for s, l in rows if s >= COVERED)
            self.middle = (pieces[0] + pieces[-1]) / 2
        self.mine_white = not self.turned                  # whose pieces stand below
        self._learn(picture)
        return ""

    def _steady(self):
        """The board once nothing glides over it: a piece on its way would be read on a square it only passes."""
        import numpy as np
        s = self.seen
        l, t, r, b = (max(0, int(v)) for v in (s.left, s.top, s.left + 8 * s.cell, s.top + 8 * s.cell))
        before, end = None, self.clock() + 1.5
        while True:
            picture = self.look()
            now = picture[t:b:3, l:r:3].astype(np.int16)
            if before is not None and before.shape == now.shape and float((np.abs(now - before).max(axis=2) > 24).mean()) < 0.0008 or self.clock() > end:
                return picture
            before = now
            self.sleep(0.07)

    def colours(self) -> str:
        rows = squares(self._steady(), self.seen)
        text = colours(rows, self.middle) if rows else ""
        return text[::-1] if self.turned else text

    def play(self) -> str:
        why = self.begin()
        if why:
            self.why = why
            return why
        self.tell("Beyazlar bende" if self.mine_white else "Siyahlar bende")
        waited = self.clock()
        while True:
            self.check()
            end = self.board.status()
            if end:
                lost = end == "mat" and self.board.white == self.mine_white
                return self._over("mat oldum" if lost else "mat ettim" if end == "mat" else "pat: berabere" if end == "pat" else "berabere")
            if self.board.white == self.mine_white:
                if self.moves and self._put_right():
                    continue
                move = brain.best(self.board, self.THINK_S, seen=self.past[:-1], stop=self._stopped)
                self.check()
                if not self._make(move):
                    if self.put_right < 6 and self._put_right():
                        continue
                    return self._over(f"tahta hamlemi almadı ({brain.name(move[0])}-{brain.name(move[1])})")
                waited = self.clock()
                if self.one:
                    return self._over(f"hamlem: {brain.name(move[0])}-{brain.name(move[1])}")
                continue
            got = follow(self.board, self.colours())
            if got and len(got) == 1:                      # two at once cannot be: the second would be mine
                self._took(got[0])
                waited = self.clock()
                continue
            if got is None and self.clock() - waited > 3.0 and self.put_right < 6 and self._put_right():      # no single move explains it
                waited = self.clock()
                continue
            if self.clock() - waited > self.PATIENCE_S:
                return self._over("rakip iki dakikadır oynamıyor ya da tahta değişti")
            self.sleep(0.12)

    def _stopped(self) -> bool:
        self.check()
        return False

    def _took(self, move) -> None:
        self.board = self.board.after(move)
        self.past.append(self.board.key())
        self.moves += 1

    def _make(self, move) -> bool:
        """The move with two clicks; it counts once the board shows it."""
        after = self.board.after(move)
        for _attempt in range(3):
            self.check()
            self.click(*self.seen.centre(move[0], self.turned))
            self.sleep(0.09)
            self.click(*self.seen.centre(move[1], self.turned))
            if move[2]:
                self.sleep(0.35)
                self.click(*self.seen.centre(move[1], self.turned))      # the queen is offered on that very square
            end = self.clock() + 2.5
            while self.clock() < end:
                self.check()
                now = self.colours()
                if now == after.colours():
                    self._took(move)
                    return True
                if now and now != self.board.colours():
                    answer = next((k for k in after.legal() if k[2] in ("", "q") and after.after(k).colours() == now), None)
                    if answer:                             # the other side has answered already
                        self._took(move)
                        self._took(answer)
                        return True
                self.sleep(0.05)
            again = find(self.look())                      # the page may have moved
            if again is not None:
                self.seen = again
        return False

    def _over(self, why: str) -> str:
        self.why = why
        return why

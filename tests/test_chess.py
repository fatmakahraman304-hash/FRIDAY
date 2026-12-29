"""Chess without a model: the rules, the board on the screen, a whole game, and what is left alone."""
import random
import unittest
from types import SimpleNamespace

import numpy as np

from core import chess_brain as cb, chess_play as cp
from core.skydive import plain


def painted(board, cell=60.0, left=70, top=40, light=(181, 217, 240), dark=(99, 136, 181), turned=False, last=(), size=(640, 900)):
    """A board as a site draws it: blue, green, red. A piece is a disc with a rim, white or black."""
    import cv2
    p = np.full((*size, 3), (18, 21, 22), np.uint8)
    for n in range(64):
        i = 63 - n if turned else n
        x, y = left + n % 8 * cell, top + n // 8 * cell
        c = light if (n % 8 + n // 8) % 2 == 0 else dark
        c = (60, 200, 190) if i in last else c
        cv2.rectangle(p, (round(x), round(y)), (round(x + cell) - 1, round(y + cell) - 1), c, -1)
        if n >= 56:
            cv2.putText(p, "a", (int(x + 3), int(y + cell - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (80, 80, 80), 1)
        if board.at[i] != ".":
            mid, white = (int(x + cell / 2), int(y + cell / 2)), board.at[i].isupper()
            cv2.circle(p, mid, int(cell * 0.3), (248, 248, 248) if white else (30, 30, 32), -1)
            cv2.circle(p, mid, int(cell * 0.3), (20, 20, 20), 2)
    return p


class Rules(unittest.TestCase):
    def test_as_many_moves_as_there_are(self):
        def count(b, d):
            return 1 if d == 0 else sum(count(b.after(m), d - 1) for m in b.legal())
        self.assertEqual(count(cb.Board(), 3), 8902)
        for fen, depth, n in (("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 2, 2039), ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 3, 2812),
                              ("r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1", 2, 264)):
            self.assertEqual(count(cb.Board.fen(fen), depth), n, fen)

    def test_it_mates_and_knows_the_end(self):
        b = cb.Board.fen("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1")
        m = cb.best(b, 1.0)
        self.assertEqual((cb.name(m[0]), cb.name(m[1]), b.after(m).status()), ("a1", "a8", "mat"))
        self.assertEqual(cb.Board.fen("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1").status(), "pat")
        self.assertEqual(cb.Board.fen("7k/8/6K1/8/8/8/8/8 b - - 0 1").status(), "berabere")
        with self.assertRaises(ValueError):
            cb.Board.fen("8/8/8/8/8/8/8/8 w - - 0 1")


class Eye(unittest.TestCase):
    def test_the_board_is_found_and_read_from_either_side(self):
        r = random.Random(4)
        for cell, turned, n in ((60.0, False, 0), (47.5, True, 12), (71.0, False, 40), (66.25, True, 70)):
            b, last = cb.Board(), ()
            for _ in range(n):
                m = r.choice(b.legal() or [None])
                if m is None:
                    break
                b, last = b.after(m), m[:2]
            p = painted(b, cell, 83, 21, turned=turned, last=last)
            s = cp.find(p)
            self.assertIsNotNone(s, cell)
            self.assertLess(abs(s.left - 83) + abs(s.top - 21) + abs(s.cell - cell), 2)
            got = cp.colours(cp.squares(p, s), 130)
            self.assertEqual(got[::-1] if turned else got, b.colours())
        self.assertIsNone(cp.find(np.full((600, 800, 3), 200, np.uint8)))

    def test_the_move_of_the_other_side_is_understood(self):
        b = cb.Board.fen("r3k2r/8/8/3pP3/8/8/8/R3K2R w KQkq d6 0 1")
        for m in b.legal():
            if m[2] in ("", "q"):
                self.assertEqual(cp.follow(b, b.after(m).colours()), [m])       # castling and taking in passing as well
        self.assertEqual(cp.follow(b, b.colours()), [])
        self.assertIsNone(cp.follow(b, "w" * 64))


class Table:
    """A page with a board: two presses move a piece, the other side answers a moment later."""

    def __init__(self, black=False, deaf=False):
        self.board, self.black, self.deaf, self.t, self.first, self.answer, self.last = cb.Board(), black, deaf, 0.0, None, 0.5 if black else None, ()
        self.r = random.Random(2)

    def look(self):
        self.sleep(0.02)
        return painted(self.board, turned=self.black, last=self.last)

    def sleep(self, s):
        self.t += s
        if self.answer is not None and self.t >= self.answer and self.board.legal():
            self.go(self.r.choice(self.board.legal()))
            self.answer = None

    def go(self, m):
        self.board, self.last = self.board.after(m), m[:2]

    def click(self, x, y):
        n = int((y - 40) // 60) * 8 + int((x - 70) // 60)
        i = 63 - n if self.black else n
        if self.deaf:
            return
        m = next((k for k in self.board.legal() if k[:2] == (self.first, i) and k[2] in ("", "q")), None)
        if m and self.board.white != self.black:
            self.go(m)
            self.first, self.answer = None, self.t + 0.4
        else:
            self.first = i

    def match(self, **k):
        m = cp.Match(self.look, self.click, clock=lambda: self.t, sleep=self.sleep, **k)
        m.THINK_S = 0.06
        return m


class Playing(unittest.TestCase):
    def test_a_whole_game_with_each_colour(self):
        for black in (False, True):
            t = Table(black)
            m = t.match()
            why = m.play()
            self.assertEqual((why, m.mine_white), ("mat ettim", not black), (m.moves, "".join(t.board.at)))
            self.assertEqual(m.board.at, t.board.at)

    def test_pieces_that_glide_do_not_confuse_it(self):
        """For three tenths of a second a piece is seen on squares it only passes, and the other side may answer meanwhile."""
        import cv2

        class Glide(Table):
            gone = None

            def go(self, m):
                self.gone = (self.t, m, self.board)
                super().go(m)

            def look(self):
                self.sleep(0.03)
                if not self.gone or self.t - self.gone[0] >= 0.3:
                    return painted(self.board, turned=self.black, last=self.last)
                at, m, b = self.gone
                rest, part = cb.Board(list(b.at)), (self.t - at) / 0.3
                piece, rest.at[m[0]] = rest.at[m[0]], "."
                p = painted(rest, turned=self.black)
                a, z = (((63 - i if self.black else i) % 8 * 60 + 100, (63 - i if self.black else i) // 8 * 60 + 70) for i in m[:2])
                spot = tuple(int(u + (v - u) * part) for u, v in zip(a, z))
                cv2.circle(p, spot, 18, (248, 248, 248) if piece.isupper() else (30, 30, 30), -1)
                cv2.circle(p, spot, 18, (20, 20, 20), 2)
                return p
        for black in (False, True):
            t = Glide(black)
            m = t.match()
            self.assertEqual((m.play(), m.board.at == t.board.at), ("mat ettim", True), m.moves)

    def test_a_wrong_belief_is_put_right_from_the_screen(self):
        """Each kind of piece has its own shape, the king in check stands in a red glow, and in the middle of the game FRIDAY believes something wrong."""
        import cv2
        kinds = {"p": ((-14, 20), (14, 20), (0, -14)), "r": ((-17, 22), (17, 22), (17, -20), (-17, -20)), "n": ((-14, 22), (22, 22), (10, -24), (-22, -6)),
                 "b": ((-8, 24), (8, 24), (8, -24), (-8, -24)), "q": ((-26, -20), (26, -20), (12, 24), (-12, 24)), "k": ((-25, 0), (0, -26), (25, 0), (0, 26))}

        class Shapes(Table):
            def look(self):
                self.sleep(0.02)
                p = painted(cb.Board(["."] * 64), turned=self.black, last=self.last)
                king = self.board.at.index("K" if self.board.white else "k") if self.board.check() else -1
                for i, c in enumerate(self.board.at):
                    n = 63 - i if self.black else i
                    x, y = n % 8 * 60 + 100, n // 8 * 60 + 70
                    if i == king:
                        for q in range(28, 0, -2):
                            cv2.circle(p, (x, y), q, (28 * 5 - q * 2, 28 * 5 - q * 2, 255), -1)
                    if c != ".":
                        shape = np.array(kinds[c.lower()], np.int32) + (x, y)
                        cv2.fillPoly(p, [shape], (248, 248, 248) if c.isupper() else (40, 40, 40))
                        cv2.polylines(p, [shape], True, (15, 15, 15), 2)
                return p
        for black in (False, True):
            t = Shapes(black)
            m = t.match()
            took = m._took

            def wrong(move, m=m, took=took):
                took(move)
                if m.moves in (8, 9) and m.board.white == m.mine_white:
                    n = next(i for i in ((15, 8, 14) if m.mine_white else (55, 48, 54)) if m.board.at[i] in "pP")
                    m.board.at[n] = "."
            m._took = wrong
            self.assertEqual((m.play(), m.board.at == t.board.at, m.put_right), ("mat ettim", True, 1), m.moves)

    def test_one_move_a_deaf_board_and_no_board(self):
        t = Table()
        self.assertIn("hamlem:", t.match(one=True).play())
        self.assertIn("almadı", Table(deaf=True).match().play())
        t = Table()
        t.look = lambda: np.full((600, 800, 3), 200, np.uint8)
        self.assertIn("tahtası göremiyorum", t.match().play())

    def test_a_game_already_going_needs_the_position(self):
        t = Table()
        for a, b in (("e2", "e4"), ("e7", "e5"), ("g1", "f3"), ("b8", "c6")):
            t.go((cb.square(a), cb.square(b), ""))
        self.assertIn("oyun ortasından", t.match().play())
        now = t.board
        self.assertIn("hamlem:", t.match(position=lambda _m: (now, False), one=True).play())

    def test_words_and_people(self):
        for s in ("satranç oyna", "satranca gir ve oyna", "chrome'da satranç aç", "benim yerime satranç oyna"):
            self.assertTrue(cp.wanted(plain(s)), s)
        for s in ("satranç nasıl oynanır", "satranç videosu aç", "oyun oyna", "bana satrancı öğret"):
            self.assertFalse(cp.wanted(plain(s)), s)
        self.assertTrue(cp.against_people("Your turn • lichess.org", "Blitz Rated Offer draw Resign"))
        self.assertFalse(cp.against_people("Play Stockfish • lichess.org", "Stockfish level 3 Resign"))
        self.assertFalse(cp.against_people("Satranç", "Yeni oyun"))
        row = [SimpleNamespace(name=n, interactable=True) for n in ("Sign in", "Play with the computer", "White")]
        self.assertEqual(cp.next_button(row, {}).name, "Play with the computer")
        import time
        self.assertEqual(cp.next_button(row, {cp._spot(row[1]): time.monotonic()}).name, "White")
        # lichess: the first press opens a dialog; meanwhile the menu "PLAY" is left alone, and the dialog's own button of the same name is pressed at once
        page, menu, dialog = (SimpleNamespace(name=n, role=r, interactable=True, center=c) for n, r, c in
                              (("Play against computer", "button", (125, 323)), ("PLAY", "link", (112, 117)), ("Play against computer", "button", (519, 683))))
        pressed = {cp._spot(page): time.monotonic()}
        self.assertIsNone(cp.next_button([menu, page], pressed))
        self.assertIs(cp.next_button([menu, page, dialog], pressed), dialog)
        self.assertIs(cp.next_button([menu], {}), menu)


if __name__ == "__main__":
    unittest.main()

"""Study cards, the bibliography and habits: counted right, marked fairly, and nothing made up."""
import random
import tempfile
import threading
import unittest
import urllib.error
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from core import flashcards as fc, habit_log as hb, open_data, sources as so
from core.trials import _kit


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)
        for p in (patch.object(fc, "_path", lambda: self.tmp / "k.json"), patch.object(so, "_path", lambda: self.tmp / "s.json"), patch.object(hb, "_path", lambda: self.tmp / "h.json"),
                  patch("actions.file_controller._get_documents", lambda: self.tmp), patch("plugins.file_to_device.roots", lambda: [self.tmp])):
            p.start()
            self.addCleanup(p.stop)


class Cards(Base):
    def test_right_answers_wait_longer_and_a_wrong_one_starts_again(self):
        fc.add("Ders", [("s", "c", "")])
        cid, day, waits = fc.load()["Ders"][0]["id"], date(2026, 12, 23), []
        for _ in range(9):
            card = fc.answered(cid, True, day)
            nxt = date.fromisoformat(card["due"])
            waits.append((nxt - day).days)
            day = nxt
        self.assertEqual(waits, [1, 3, 7, 16, 35, 90, 180, 180, 180])
        card = fc.answered(cid, False, day)
        self.assertEqual((card["box"], card["due"], card["wrong"]), (0, day.isoformat(), 1))

    def test_asking_twice_in_a_day_is_not_learning_twice(self):
        fc.add("Ders", [("s", "c", "")])
        cid, day = fc.load()["Ders"][0]["id"], date(2026, 12, 23)
        first = fc.answered(cid, True, day)["due"]
        self.assertEqual(fc.answered(cid, True, day)["due"], first)
        self.assertIsNone(fc.answered("yok", True))

    def test_fair_marks(self):
        for given, answer, want in (("ISI KÖPRÜSÜ", "Isı köprüsü", True), ("isi koprusu", "Isı köprüsü", True), ("Isı köprüsu.", "Isı köprüsü", True), ("yoguşma", "Yoğuşma", True), ("", "x", False), ("...", "x", False),
                                    ("15", "12", False), ("12 cm", "12 santimetre", None), ("on iki", "12", None), ("köprü", "Isı köprüsü", None), ("çatı", "Temel", False), ("ısının kaçtığı yer", "Yalıtımın kesildiği ve ısının kaçtığı nokta", None)):
            self.assertIs(fc.close(given, answer), want, (given, answer))

    def test_choices_hold_the_answer_once_and_stop_when_it_is_known(self):
        fc.add("D", [(f"s{i}", a, "") for i, a in enumerate(("Bir", "bir ", "İki", "Üç", "Dört", "x" * 200))])
        cards = fc.load()["D"]
        for seed in range(30):
            for q in fc.board(cards, cards, random.Random(seed)):
                if q["options"]:
                    self.assertEqual((len(q["options"]), sum(fc._plain(o) == fc._plain(q["answer"]) for o in q["options"])), (4, 1))
                else:
                    self.assertGreater(len(q["answer"]), 90)
        cards[0]["box"] = 2
        self.assertEqual(fc.board(cards[:1], cards)[0]["options"], [])

    def test_order_overdue_first_then_new(self):
        t = date(2026, 12, 23)
        cards = [{"id": "yeni", "due": "", "seen": 0}, {"id": "sonra", "due": "2026-12-24", "seen": 1}, {"id": "bugün", "due": "2026-12-23", "seen": 1}, {"id": "geç", "due": "2026-12-01", "seen": 2}]
        self.assertEqual([c["id"] for c in fc.due(cards, t)], ["geç", "bugün", "yeni"])

    def test_marking_from_two_places_loses_nothing(self):
        fc.add("D", [(f"s{i}", "c", "") for i in range(12)])
        ts = [threading.Thread(target=fc.answered, args=(c["id"], True)) for c in fc.load()["D"]]
        [t.start() for t in ts], [t.join() for t in ts]
        self.assertEqual([c["seen"] for c in fc.load()["D"]], [1] * 12)

    def test_the_tool(self):
        self.assertIn("Henüz kart yok", _kit.use("flashcards", {"action": "review"}))
        _kit.use("flashcards", {"action": "add", "deck": "Yapı", "question": "Kiriş nedir?", "answer": "Yatay taşıyıcı"})
        self.assertIn("zaten var", _kit.use("flashcards", {"action": "add", "deck": "yapı", "question": "kiriş nedir?", "answer": "x"}))
        self.assertIn("ekranında", _kit.use("flashcards", {"action": "review"}))
        self.assertIn("yeniden sorulacak", _kit.use("flashcards", {"action": "mark", "question": "Kiriş", "known": False}))
        with _kit.approve(False):
            _kit.use("flashcards", {"action": "remove", "deck": "Yapı"})
        self.assertIn("Yapı", fc.load())
        with _kit.approve():
            self.assertIn("silindi", _kit.use("flashcards", {"action": "remove", "deck": "Yapı"}))
        self.assertEqual(fc.load(), {})


class Apa(Base):
    def person(self, *names):
        return [so.split_name(n) for n in names]

    def test_lines_as_the_manual_writes_them(self):
        book = {"kind": "book", "title": "Thinking architecture", "authors": self.person("Peter Zumthor"), "year": 2006, "publisher": "Birkhäuser"}
        art = {"kind": "article", "title": "Isı köprüsü nedir?", "authors": self.person("Yılmaz, Ali İhsan", "Kaya, Jean-Paul"), "year": 2020, "journal": "Yapı", "volume": "12", "issue": "3", "pages": "5-9", "doi": "10.1/x"}
        chap = {"kind": "chapter", "title": "Cephe", "authors": self.person("A B"), "editors": self.person("Can Demir"), "year": 2001, "journal": "Yapı kitabı", "pages": "1-4", "publisher": "YEM"}
        web = {"kind": "web", "title": "Yönetmelik", "authors": [], "year": None, "site": "ornek.org", "url": "https://ornek.org/a", "seen": "2026-12-23"}
        for s, tr, en in ((book, "Zumthor, P. (2006). Thinking architecture. Birkhäuser.", "Zumthor, P. (2006). Thinking architecture. Birkhäuser."),
                          (art, "Yılmaz, A. İ. ve Kaya, J.-P. (2020). Isı köprüsü nedir? Yapı, 12(3), 5–9. https://doi.org/10.1/x", "Yılmaz, A. İ., & Kaya, J.-P. (2020). Isı köprüsü nedir? Yapı, 12(3), 5–9. https://doi.org/10.1/x"),
                          (chap, "B, A. (2001). Cephe. C. Demir (Ed.), Yapı kitabı içinde (ss. 1–4). YEM.", "B, A. (2001). Cephe. In C. Demir (Ed.), Yapı kitabı (pp. 1–4). YEM."),
                          (web, "Yönetmelik. (t.y.). ornek.org. 23 Aralık 2026 tarihinde https://ornek.org/a adresinden erişildi.", "Yönetmelik. (n.d.). ornek.org. Retrieved December 23, 2026, from https://ornek.org/a")):
            self.assertEqual((so.plain(so.entry(s)), so.plain(so.entry(s, True))), (tr, en))

    def test_against_the_official_style(self):
        """What the official APA style writes for the same fields (its citeproc output, looked up once on 600 made-up records)."""
        eds = [{"family": f, "given": g} for f, g in (("Can", "J.R."), ("Kaya", "İrem"), ("Öz", "Ali"))]
        chap = {"kind": "chapter", "title": "Cephe", "authors": self.person("A B"), "editors": eds, "year": 2001, "journal": "Kitap", "pages": "1-4", "publisher": "YEM"}
        self.assertEqual(so.plain(so.entry(chap, True)), "B, A. (2001). Cephe. In J. R. Can, İ. Kaya, & A. Öz (Eds.), Kitap (pp. 1–4). YEM.")
        self.assertEqual(so.plain(so.entry(chap)), "B, A. (2001). Cephe. J. R. Can, İ. Kaya ve A. Öz (Ed.), Kitap içinde (ss. 1–4). YEM.")
        art = {"kind": "article", "title": "T", "authors": self.person("A B"), "year": 2001, "journal": "Yapı", "issue": "3", "pages": "5"}
        self.assertEqual(so.plain(so.entry(art, True)), "B, A. (2001). T. Yapı, (3), 5.")
        book = {"kind": "book", "title": "Thinking", "authors": self.person("A B"), "year": 2001}
        self.assertEqual(so.entry(book), [("B, A. (2001). ", False), ("Thinking", True), (".", False)])                       # the full stop does not lean
        own = {"kind": "web", "title": "Rehber", "authors": [so.split_name("Mimarlar Odası")], "year": 2020, "site": "Mimarlar Odası", "url": "https://a.org"}
        self.assertEqual(so.plain(so.entry(own)), "Mimarlar Odası. (2020). Rehber. https://a.org")

    def test_without_an_author_and_with_namesakes(self):
        s = {"kind": "article", "title": "The eyes of the skin: Architecture and the senses", "year": 1965}
        self.assertEqual((so.inline(s), so.inline(s, True)), ("(“The eyes of the”, 1965)", "(“Eyes of the Skin,” 1965)"))
        self.assertEqual(so.inline({"kind": "book", "title": "Yapı", "year": None}), "(Yapı, t.y.)")
        a, b = ({"title": t, "year": 2020, "authors": self.person(n)} for t, n in (("x", "Ali Yılmaz"), ("y", "Berk Yılmaz")))
        self.assertEqual((so.inline(a, among=[a, b]), so.inline(b, among=[a, b]), so.inline(a, among=[a])), ("(A. Yılmaz, 2020)", "(B. Yılmaz, 2020)", "(Yılmaz, 2020)"))

    def test_names(self):
        for name, want in (("Ludwig van der Meer", ("van der Meer", "Ludwig")), ("Le Corbusier", ("Le Corbusier", "")), ("Çevre ve Şehircilik Bakanlığı", ("Çevre ve Şehircilik Bakanlığı", "")), ("Zumthor, Peter", ("Zumthor", "Peter")), ("Sinan", ("Sinan", ""))):
            got = so.split_name(name)
            self.assertEqual((got["family"], got["given"]), want)
        many = self.person(*[f"Ad Soyad{i}" for i in range(1, 25)])
        line = so._people(many, "ve")
        self.assertTrue(line.endswith("Soyad19, A., … Soyad24, A."))

    def test_in_the_text(self):
        for n, tr, en in ((1, "(S1, 2020)", "(S1, 2020)"), (2, "(S1 ve S2, 2020)", "(S1 & S2, 2020)"), (3, "(S1 vd., 2020)", "(S1 et al., 2020)")):
            s = {"title": "t", "year": 2020, "authors": [{"family": f"S{i + 1}"} for i in range(n)]}
            self.assertEqual((so.inline(s), so.inline(s, True)), (tr, en))

    def test_turkish_order_and_twins(self):
        def s(f, y, t="t", g="A"):
            return {"title": t, "year": y, "authors": [{"family": f, "given": g}]}
        rows = so.ordered([s("Şahin", 2001), s("Işık", 2001), s("İnan", 2001), s("Çelik", 2001), s("Demir", 2002, "b"), s("Cansever", 2001), s("Demir", 2002, "a"), s("Demir", 2002, "c", "Z")])
        self.assertEqual([x["authors"][0]["family"] + l for x, l in rows], ["Cansever", "Çelik", "Demira", "Demirb", "Demir", "Işık", "İnan", "Şahin"])

    def test_figures_that_do_not_add_up(self):
        for text, ok in (("978-3-7643-7495-2", True), ("978-3-7643-7495-3", False), ("9780262510875", True), ("0-262-51087-1", True), ("080442957X", True), ("0804429570", False), ("12", False), ("", False)):
            self.assertEqual(bool(so.isbn(text)), ok, text)

    def test_odd_records_and_no_network(self):
        for m in ({}, {"title": []}, {"title": [None]}, {"title": ["x"], "author": [None, 5, {"name": "TMMOB"}], "issued": {"date-parts": [[None]]}}, {"title": ["<i>x</i>\u202e"], "author": "a", "issued": None}):
            so.plain(so.entry({**so.from_crossref(m), "title": so.from_crossref(m)["title"] or "x"}))
        self.assertEqual(so.from_crossref({"title": ["<i>x</i>\u202e"]})["title"], "x")
        for err, want in ((urllib.error.HTTPError("", 404, "", None, None), "kayıtlarda yok"), (OSError("x"), "ulaşılamadı")):
            with patch.object(open_data, "_get", side_effect=err):
                self.assertIn(want, _kit.use("sources", {"action": "add", "doi": "10.1000/x"}))
                self.assertIn("ulaşılamadı", _kit.use("sources", {"action": "find", "query": "x"}))
        self.assertEqual(so.load(), {})

    def test_a_book_by_its_isbn(self):
        rec = {"ISBN:9780262510875": {"title": "A", "subtitle": "b", "authors": [{"name": "Harold Abelson"}], "publishers": [{"name": "MIT Press"}], "publish_date": "July 25, 1996"}}
        with patch.object(open_data, "_get", lambda *_a: rec):
            self.assertIn("Abelson, H. (1996). A: b. MIT Press.", _kit.use("sources", {"action": "add", "isbn": "978-0-262-51087-5"}))
        with patch.object(open_data, "_get", lambda *_a: {}):
            self.assertIn("sen söyle", _kit.use("sources", {"action": "add", "isbn": "0-262-51087-1"}))


class Habits(Base):
    def test_runs(self):
        t = date(2026, 12, 23)                                              # a Wednesday
        def h(week, *back):
            return {"name": "x", "week": week, "days": [(t - timedelta(days=b)).isoformat() for b in back]}
        for habit, want in ((h(7), 0), (h(7, 0), 1), (h(7, 1, 2), 2), (h(7, 2, 3), 0), (h(7, 0, 1, 3), 2), (h(3, 0, 1, 2), 1), (h(3, 0, 1), 0), (h(3, 0, 3, 4, 5), 1), (h(2, 0, 1, 3, 4, 10, 11), 3), (h(1, 14), 0)):
            self.assertEqual(hb.run_of(habit, t), want, habit)

    def test_a_damaged_file_is_not_the_end(self):
        (self.tmp / "h.json").write_text('[{"name": "a", "week": 99, "days": ["2026-12-01", "x", null]}, 5, {"week": 1}]')
        self.assertEqual(hb.load(), [{"name": "a", "week": 7, "days": ["2026-12-01"]}])
        self.assertIn("a (her gün)", _kit.use("habits", {"action": "list"}))


if __name__ == "__main__":
    unittest.main()

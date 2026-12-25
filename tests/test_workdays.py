"""Holidays as published, working days counted, and a programme held against trying it out."""
import random
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from core import identity, user_now, work_programme as wp, workdays as wd
from plugins import calendar_days, work_plan


class Days(unittest.TestCase):
    def test_the_published_calendar(self):
        h = wd.holidays(2027)
        self.assertEqual([h[date(2027, 3, d)][1] for d in (8, 9, 10, 11)], [0.5, 1, 1, 1])
        self.assertEqual([h[date(2027, 5, d)][0].split(" ·")[0] for d in (15, 16, 19)], ["Kurban Bayramı arifesi", "Kurban Bayramı 1. gün", "Kurban Bayramı 4. gün"])
        self.assertEqual(h[date(2027, 10, 28)][1], 0.5)
        self.assertNotIn(date(2027, 3, 12), h)
        self.assertIn(("Atatürk'ü Anma, Gençlik ve Spor Bayramı", date(2027, 5, 19), date(2027, 5, 19)), wd.spans(2027))
        north = {r[0] for r in wd.spans(2027, "kktc")}
        self.assertTrue({"Barış ve Özgürlük Bayramı", "KKTC Cumhuriyet Bayramı", "Mevlid Kandili"} <= north)
        self.assertNotIn("Demokrasi ve Millî Birlik Günü", north)

    def test_what_is_not_certain_is_said(self):
        self.assertEqual(wd.doubt(date(2026, 1, 1), date(2027, 12, 31)), "")
        self.assertIn("oynayabilir", wd.doubt(date(2027, 1, 1), date(2028, 1, 1)))
        self.assertIn("2033–2035", wd.doubt(date(2031, 1, 1), date(2035, 1, 1)))

    def test_counting_and_adding_agree(self):
        luck = random.Random(3)
        for _ in range(300):
            a, week, where = date(2026, 1, 1) + timedelta(days=luck.randrange(1500)), luck.choice([5, 6, 7]), luck.choice(["tr", "kktc"])
            n = luck.randrange(1, 60)
            b = wd.add(a, n, where, week)
            self.assertEqual(wd.count(a + timedelta(days=1), b, where, week), n)
            self.assertEqual(wd.count(wd.add(b, -n, where, week), b, where, week), n + (not wd.off(wd.add(b, -n, where, week), where, week)))
            self.assertEqual(wd.off(b, where, week), "")

    def test_where_the_user_lives(self):
        for city, want in (("Lefkoşa", "kktc"), ("Girne", "kktc"), ("Gazimağusa", "kktc"), ("İstanbul", "tr"), ("Karaköy İskelesi", "tr"), ("", "tr")):
            with mock.patch("core.open_data.home_city", return_value=city):
                self.assertEqual(wd.land(), want, city)


class Programme(unittest.TestCase):
    def test_slack_is_what_trying_shows(self):
        """Moved by its slack the end stays; moved by one working day more it goes."""
        luck = random.Random(9)
        for _ in range(120):
            rows = [{"name": f"i{i}", "days": luck.randrange(1, 12), "after": [f"i{j}" for j in range(i) if luck.random() < .35], "wait": luck.choice([0, 0, 3, 7]), "start": "", "done": False} for i in range(luck.randrange(1, 8))]
            start, week, where = date(2027, luck.randrange(1, 13), luck.randrange(1, 28)), luck.choice([5, 6, 7]), luck.choice(["tr", "kktc"])
            plan = wd.programme(rows, start, where, week)
            finish = max(r["end"] for r in plan)
            for i, r in enumerate(plan):
                self.assertEqual(wd.count(r["begin"], r["end"], where, week), r["days"])
                for extra, later in ((r["slack"], False), (r["slack"] + 1, True)):
                    moved = [dict(x) for x in rows]
                    moved[i]["start"] = (wd.add(r["begin"], extra, where, week) if extra else r["begin"]).isoformat()
                    self.assertEqual(max(x["end"] for x in wd.programme(moved, start, where, week)) > finish, later)

    def test_as_it_is_said(self):
        rows = wd.tidy([{"name": "Kazı", "days": "beş"}, {"name": "Temel", "days": 2.5}])
        self.assertEqual([(r["name"], r["days"], r["after"]) for r in rows], [("Kazı", 5, []), ("Temel", 3, ["Kazı"])])          # none said: one after the other
        rows = wd.tidy([{"name": "Kazı", "days": 1}, {"name": "Temel duvarı", "days": 1, "after": "kazı"}, {"name": "Çatı", "days": 1, "after": ["temel"]}])
        self.assertEqual(rows[2]["after"], ["Temel duvarı"])
        for bad, word in (([], "hangi işler"), ([{"name": "A"}], "kaç gün"), ([{"name": "A", "days": 0}], "kaç gün"), ([{"name": "A", "days": 1}, {"name": "a", "days": 1}], "iki kez"), ([{"days": 1}], "adı olmayan"),
                          ([{"name": "A", "days": 1, "after": ["B"]}], "öyle bir iş yok"), ([{"name": "A", "days": 1, "after": ["A"]}], "kendisinden"), ("x", "hangi işler"), ([None], "adı olmayan")):
            with self.assertRaises(wd.PlanError) as said:
                wd.tidy(bad)
            self.assertIn(word, str(said.exception))
        with self.assertRaises(wd.PlanError):
            wd.programme(wd.tidy([{"name": "A", "days": 1, "after": ["B"]}, {"name": "B", "days": 1, "after": ["A"]}]), date(2027, 1, 4))


class Tools(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.box = Path(box.name)
        for p in (mock.patch.object(identity, "data_home", lambda: self.box), mock.patch("actions.file_controller._get_documents", lambda: self.box), mock.patch("core.open_data.home_city", return_value="")):
            p.start()
            self.addCleanup(p.stop)

    def test_the_programme_is_kept_and_read_back(self):
        made = work_plan.run({"action": "make", "name": "Villa", "start": "2027-03-01", "tasks": [{"name": "Kazı", "days": 5}, {"name": "=Temel", "days": 3}]})
        self.assertIn("söylediğin sırayla", made)
        self.assertIn("01.03.2027 – 12.03.2027", made)                    # 9–11 March is the feast
        self.assertIn("villa 2", work_plan.run({"action": "make", "name": "villa", "start": "2027-03-01", "tasks": [{"name": "A", "days": 1}]}))
        self.assertIn("Hangi program", work_plan.run({"action": "show"}))
        self.assertEqual(set(wp.load()), {"Villa", "villa 2"})
        path = wp.write_xlsx(wp.load()["Villa"], self.box)
        from openpyxl import load_workbook
        ws = load_workbook(path).active
        self.assertEqual((ws["A4"].value, ws["A4"].data_type), ("=Temel", "s"))
        self.assertEqual(ws["C4"].value, datetime(2027, 3, 6))

    def test_a_long_programme_is_drawn_in_weeks(self):
        plan = {"name": "Uzun / iş", "start": "2027-01-04", "week": 5, "land": "tr", "tasks": wd.tidy([{"name": "A", "days": 300}])}
        from openpyxl import load_workbook
        ws = load_workbook(wp.write_xlsx(plan, self.box)).active
        self.assertLess(ws.max_column, 80)

    def test_the_talk_begins_knowing_it(self):
        work_plan.run({"action": "make", "name": "Villa", "start": "2027-03-01", "tasks": [{"name": "Kazı", "days": 5}, {"name": "Temel", "days": 9}]})
        said = user_now.calendar_facts(date(2027, 3, 8))
        self.assertEqual(said, ["Public holiday tomorrow: Ramazan Bayramı, until 11.03.", "Work programme “Villa”: now Temel; should be finished but not said so: Kazı."])
        self.assertEqual(user_now.calendar_facts(date(2027, 2, 2)), [])

    def test_questions(self):
        self.assertIn("anlayamadım", calendar_days.run({"action": "count", "from": "mavi", "to": "2027-01-01"}))
        self.assertIn("Hangi güne", calendar_days.run({"action": "count"}))
        self.assertIn("Kaç iş günü", calendar_days.run({"action": "add"}))
        self.assertIn("bilmiyorum", calendar_days.run({"action": "when", "name": "paskalya"}))
        self.assertIn("en çok", calendar_days.run({"action": "count", "from": "1990-01-01", "to": "2030-01-01"}))


if __name__ == "__main__":
    unittest.main()

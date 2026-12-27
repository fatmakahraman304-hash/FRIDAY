import unittest
from unittest import mock


class TodoListTest(unittest.TestCase):
    def setUp(self):
        self.mem = {"notes": {"başka not": {"value": "x"}}}

        def remember(key, value, category="notes"):
            self.mem.setdefault(category, {})[key] = {"value": value}

        def forget(key, category="notes"):
            self.mem.get(category, {}).pop(key, None)
        self.patches = [mock.patch("memory.memory_manager.load_memory", side_effect=lambda: self.mem),
                        mock.patch("memory.memory_manager.remember", side_effect=remember),
                        mock.patch("memory.memory_manager.forget", side_effect=forget)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_add_list_done_use_the_shared_key_format(self):
        from plugins import todo_list
        self.assertIn("boş", todo_list.run({"action": "list"}))
        todo_list.run({"action": "add", "item": "Süt al"})
        todo_list.run({"action": "add", "item": "Faturayı öde"})
        self.assertIn("yapılacak: Süt al", self.mem["notes"])           # same key as web/app.js todoTool
        self.assertEqual(todo_list.run({"action": "list"}), "1. Süt al\n2. Faturayı öde")
        self.assertIn("Faturayı öde", todo_list.run({"action": "done", "item": "fatura"}))
        self.assertNotIn("yapılacak: Faturayı öde", self.mem["notes"])
        self.assertIn("bulamadım", todo_list.run({"action": "done", "item": "yok"}))
        todo_list.run({"action": "clear_done"})
        self.assertIn("yapılacak: Süt al", self.mem["notes"])
        self.assertIn("1 madde", todo_list.run({"action": "clear"}))
        self.assertIn("başka not", self.mem["notes"])                     # other notes untouched

    def test_the_shopping_list_is_not_the_work(self):
        """25.12.2026: there was one list; "alışveriş listesini temizle" took the work off with the milk."""
        from plugins import todo_list
        run = lambda **p: todo_list.run(p)                                              # noqa: E731
        run(action="add", item="Statikçiyi ara")
        self.assertIn("Alışveriş listesine eklendi: süt, ekmek", run(action="add", item="süt ve ekmek", list_name="alışveriş listesi"))
        run(action="add", item="yumurta", list_name="market listeme")                  # the same list, said otherwise
        run(action="add", item="defter", list_name="okul malzemeleri")
        self.assertIn("yapılacak: [alışveriş] süt", self.mem["notes"])                 # same key as web/app.js todoTool
        self.assertEqual(run(action="list"), "1. Statikçiyi ara\nAlışveriş listesi:\n1. süt\n2. ekmek\n3. yumurta\nOkul malzemeleri listesi:\n1. defter")
        self.assertEqual(run(action="list", list_name="yapılacaklar"), "1. Statikçiyi ara")
        self.assertEqual(run(action="list", list_name="okul"), "Okul malzemeleri listesi:\n1. defter")
        self.assertIn("Olan listeler: yapılacaklar, alışveriş", run(action="list", list_name="tatil"))
        self.assertIn("çıktı: ekmek", run(action="done", item="ikinciyi", list_name="alışveriş"))
        self.assertIn("çıktı: süt", run(action="done", item="sütü"))                  # no list said: found where it is
        self.assertIn("Zaten listede", run(action="add", item="Yumurta", list_name="alışveriş"))
        self.assertIn("Listeye eklendi: yumurta", run(action="add", item="yumurta"))  # on the other list it is another thing
        self.assertIn("[alışveriş] yumurta", run(action="done", item="yumurta kır"[:7] + "yı"))
        said = run(action="clear", list_name="alışveriş")
        self.assertTrue(said.startswith("1 madde silindi") and "yapılacaklar (2)" in said, said)
        self.assertIn("yapılacak: Statikçiyi ara", self.mem["notes"])
        self.assertIn("3 madde", run(action="clear", list_name="bütün listeler"))

    def test_which_list_is_meant(self):
        from plugins.todo_list import EVERY, list_of
        for said, want in {"": "", "yapılacaklar listem": "", "görevlerim": "", "alışveriş listeme": "alışveriş", "market": "alışveriş", "bakkal listesi": "alışveriş", "tatil listesine": "tatil", "okul listemden": "okul malzemeleri", "hepsi": EVERY,
                           "[parti] listesi": "parti", "parti alışverişi": "parti alışverişi"}.items():
            with self.subTest(said):
                self.assertEqual(list_of(said, ["", "alışveriş", "okul malzemeleri"]), want)

    def test_the_day_and_what_matters_come_first(self):
        from datetime import date, timedelta

        from plugins import todo_list

        def run(**p):
            return todo_list.run(p)
        run(action="add", item="Süt al")
        run(action="add", item="Rapor", by=(date.today() + timedelta(days=9)).isoformat())
        self.assertIn("Fatura (yarın)", run(action="add", item="Fatura", by="yarın"))
        run(action="add", item="Teslim", important=True)
        self.assertEqual([x.split(" (")[0] for x in run(action="list").splitlines()], ["1. Teslim", "2. Fatura", "3. Rapor", "4. Süt al"])
        self.assertEqual(run(action="mark", item="dördüncüyü", important=True, by="bugün"), "Değişti: Süt al (önemli, bugün).")
        self.assertTrue(run(action="list").startswith("1. Süt al (önemli, bugün)"))
        self.assertIn("çıktı: Süt al", run(action="done", item="1"))                 # the number is the one that was read out
        self.assertEqual(run(action="mark", item="faturayı", by="yok"), "Değişti: Fatura.")
        self.assertIn("hangi gün", run(action="add", item="x", by="zurnanın günü"))
        self.assertIn("Hangi güne", run(action="mark", item="Rapor"))
        self.mem["notes"]["yapılacak: Eski"] = {"value": "açık; son gün 2020-01-01"}
        self.assertIn("Eski (günü geçti)", run(action="list"))

    def test_ambiguous_completion_preserves_tasks_and_exact_match_wins(self):
        from plugins import todo_list
        for item in ("İlaç al", "İlaç al ve ara"):
            todo_list.run({"action": "add", "item": item})
        self.assertIn("Hangi madde", todo_list.run({"action": "done", "item": "ilaç"}))
        self.assertIn("Tamamlandı", todo_list.run({"action": "done", "item": "ilaç al"}))
        self.assertEqual(todo_list.run({"action": "list"}), "1. İlaç al ve ara")


if __name__ == "__main__":
    unittest.main()

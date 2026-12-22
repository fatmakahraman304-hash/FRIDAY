"""core/table.py: spreadsheets without pandas. Before 2026-12-22 every CSV failed to open ("errors" is not a pandas
option), a sorted .xlsx was CSV text under an Excel name, and a media result was announced when ffmpeg had failed."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from actions import file_processor as fp
from core import table


class Table(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.d = Path(self.t.name)
        self.addCleanup(self.t.cleanup)

    def write(self, text, name="a.csv", enc="utf-8"):
        p = self.d / name
        p.write_bytes(text.encode(enc))
        return p

    def test_numbers(self):
        for text, n in (("1.250,50", 1250.5), ("1250,5", 1250.5), ("%12", 12), ("-3", -3), ("2.5", 2.5), ("1.000", 1000)):
            self.assertEqual(table.number(text), n, text)
        for text in ("05321234567", "", None, "A-12", "12.12.2026", "1e5", True):
            self.assertIsNone(table.number(text), text)

    def test_phone_numbers_stay_as_written(self):
        head, rows = table.read(self.write("Ad,Tel\nAli,05321234567\n"))
        out = table.write(self.d / "b.csv", head, rows)
        self.assertIn("05321234567", out.read_text(encoding="utf-8-sig"))

    def test_separators_encodings_and_uneven_rows(self):
        for text, enc in (("Ad;Yaş\nİpek;30\nÇağ;;5\n", "cp1254"), ("Ad,Yaş\nİpek,30\nÇağ,,5\n", "utf-8-sig"), ("Ad\tYaş\nİpek\t30\nÇağ\t\t5\n", "utf-16")):
            head, rows = table.read(self.write(text, enc=enc))
            self.assertEqual((head[:2], rows[0][:2], len(head), len(rows[0])), (["Ad", "Yaş"], ["İpek", 30], 3, 3), enc)

    def test_turkish_order_and_empty_last(self):
        rows = [["Zemin"], ["çatı"], [None], ["Cam"], ["ısı"], ["İzmir"], ["Duvar"]]
        self.assertEqual([r[0] for r in table.order(rows, 0)], ["Cam", "çatı", "Duvar", "ısı", "İzmir", "Zemin", None])
        self.assertIsNone(table.order(rows, 0, False)[-1][0])

    def test_filter(self):
        rows = [["Şap", 10], ["Boya", "1.500,00"], ["Alçı", None]]
        self.assertEqual(table.keep(rows, 1, "gt", "1.000"), [rows[1]])
        self.assertEqual(table.keep(rows, 0, "contains", "ŞA"), [rows[0]])
        self.assertEqual(table.keep(rows, 1, "equals", "1500"), [rows[1]])
        with self.assertRaises(ValueError):
            table.keep(rows, 1, "gt", "çok")

    def test_the_sorted_excel_is_an_excel(self):
        src = table.write(self.d / "m.xlsx", ["Ad", "N"], [["b", 2], ["a", 1]])
        text = fp.file_processor({"file_path": str(src), "action": "sort", "column": "n"})
        self.assertIn("m_sorted.xlsx", text)
        self.assertEqual(table.read(self.d / "m_sorted.xlsx")[1], [["a", 1], ["b", 2]])
        fp.file_processor({"file_path": str(src), "action": "sort", "column": "n", "ascending": False})
        self.assertEqual(table.read(self.d / "m_sorted.xlsx")[1], [["a", 1], ["b", 2]])       # the first result is still there
        self.assertEqual(table.read(self.d / "m_sorted-2.xlsx")[1], [["b", 2], ["a", 1]])

    def test_unknown_column_is_said(self):
        src = self.write("Ad,N\na,1\n")
        self.assertIn("'Fiyat' sütunu yok", fp.file_processor({"file_path": str(src), "action": "sort", "column": "Fiyat"}))

    def test_json_to_csv(self):
        src = self.write(json.dumps([{"a": 1}, {"a": 2, "ü": "ş"}]), "x.json")
        self.assertIn("Saved", fp.file_processor({"file_path": str(src), "action": "to_csv"}))
        self.assertEqual(table.read(self.d / "x_converted.csv"), (["a", "ü"], [[1, None if False else ""], [2, "ş"]]))


class Media(unittest.TestCase):
    def test_a_failed_ffmpeg_is_not_a_result(self):
        with tempfile.TemporaryDirectory() as t:
            src = Path(t) / "v.mp4"
            src.write_bytes(b"x")
            r = mock.Mock(returncode=1, stderr="Invalid data found\n")
            with mock.patch.object(fp.shutil, "which", return_value="ffmpeg"), mock.patch.object(fp.subprocess, "run", return_value=r):
                for action in ("trim", "convert", "compress", "extract_audio", "extract_frame", "transcribe"):
                    self.assertIn("failed", fp.file_processor({"file_path": str(src), "action": action}), action)
            self.assertEqual([p.name for p in Path(t).iterdir()], ["v.mp4"])


if __name__ == "__main__":
    unittest.main()

"""Office files of every age are read whole and in order; what the older reader passed over (numbers of articles, notes, text boxes, results of
formulas) is there, and a file that cannot be read is told in words."""
import tempfile
import unittest
import zipfile
from datetime import date, datetime, time
from pathlib import Path

from core import file_health, office_read, ole_read, table
from core.formula import work

SAMPLES = Path(office_read.__file__).with_name("trials") / "samples.zip"


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)
        with zipfile.ZipFile(SAMPLES) as z:
            z.extractall(self.tmp)

    def again(self, name: str, new: str, change=None) -> Path:
        """The same Office file with some of its parts changed."""
        out = self.tmp / new
        with zipfile.ZipFile(self.tmp / name) as a, zipfile.ZipFile(out, "w") as b:
            for n in a.namelist():
                b.writestr(n, (change or {}).get(n, lambda d: d)(a.read(n)))
        return out


class Words(Base):
    def test_every_format_says_the_same(self):
        for name in ("sartname.docx", "sartname.doc", "sartname.rtf", "sartname.odt"):
            with self.subTest(name=name):
                text = office_read.text(self.tmp / name)
                at = [text.find(s) for s in ("Genel hükümler", "yüz yirmi gündür", "C30", "Kür süresi", "B420C", "Oda | En | Boy", "Salon | 5,20 | 6,40", "Mutfak |  | 3,60", "ğüşıöç ĞÜŞİÖÇ")]
                self.assertNotIn(-1, at)
                self.assertEqual(at, sorted(at))
                for noted in ("Resmî tatiller dâhildir", "Kiler eksik", "Kuzey cephesi kapalıdır"):
                    self.assertEqual(text.count(noted), 1, noted)

    def test_word_draws_numbers_that_are_not_in_the_text(self):
        text = office_read.text(self.tmp / "sartname.docx")
        for line in ("Madde 1. Beton sınıfı", "a) Kür süresi", "b) Donda", "Madde 2. Demir"):
            self.assertIn(line, text)
        self.assertIn("Öğretmen, “aşağıdadır” için: Kiler eksik.", text)
        self.assertIn("bölüm: Ölçüler", [p for p, _t in office_read.parts(self.tmp / "sartname.docx")])

    def test_deleted_words_stay_deleted(self):
        def change(data):
            p = ('<w:p><w:del w:id="9" w:author="x"><w:r><w:delText>silinen</w:delText></w:r></w:del><w:ins w:id="8" w:author="x"><w:r><w:t>eklenen</w:t></w:r></w:ins></w:p>'
                 '<w:sdt><w:sdtContent><w:p><w:r><w:t>denetim içinde</w:t></w:r></w:p></w:sdtContent></w:sdt></w:body>')
            return data.decode().replace("</w:body>", p).encode()
        text = office_read.text(self.again("sartname.docx", "b.docx", {"word/document.xml": change}))
        self.assertIn("eklenen", text)
        self.assertIn("denetim içinde", text)
        self.assertNotIn("silinen", text)

    def test_the_name_may_lie(self):
        for name, new in (("sartname.rtf", "a.doc"), ("sartname.doc", "a.docx"), ("sartname.docx", "b.doc")):
            (self.tmp / new).write_bytes((self.tmp / name).read_bytes())
            self.assertEqual(file_health.problem(self.tmp / new), "", new)
            self.assertIn("B420C", office_read.text(self.tmp / new), new)

    def test_rtf_letters(self):
        self.assertEqual(office_read.rtf(rb"{\rtf1\ansi\ansicpg1254{\fonttbl{\f0 Arial;}}\f0 \'fe\'f0\'fd \u351?\u304\'49 \{a\}\par b}"), "şğı şİ {a}\nb")


class Slides(Base):
    def test_words_and_notes(self):
        for name in ("sunum.pptx", "sunum.ppt", "sunum.odp"):
            with self.subTest(name=name):
                got = office_read.parts(self.tmp / name)
                self.assertEqual([p for p, _t in got], ["slayt 1", "slayt 2"])
                self.assertEqual(got[0][1].splitlines(), ["Yamaç Evi", "Eğim yüzde on sekiz", "Güneş ışığı güneyden", "(Konuşmacı notu: Jüriye önce kesiti göster)"])

    def test_a_chart_as_figures_and_drawn_numbers(self):
        from pptx import Presentation
        from pptx.chart.data import CategoryChartData
        from pptx.enum.chart import XL_CHART_TYPE
        from pptx.util import Cm
        p = Presentation()
        s = p.slides.add_slide(p.slide_layouts[6])
        data = CategoryChartData()
        data.categories = ["Zemin", "Birinci"]
        data.add_series("Alan", (120, 96.5))
        s.shapes.add_chart(XL_CHART_TYPE.PIE, 0, 0, Cm(8), Cm(8), data)
        frame = s.shapes.add_textbox(0, 0, Cm(5), Cm(5)).text_frame
        for i, t in enumerate(("Kazı", "Temel")):
            par = frame.paragraphs[0] if not i else frame.add_paragraph()
            par.text = t
            par._p.get_or_add_pPr().append(par._p.makeelement(office_read.A + "buAutoNum", {"type": "arabicPeriod"}))
        s._element.set("show", "0")
        p.save(self.tmp / "g.pptx")
        (place, text), = office_read.parts(self.tmp / "g.pptx")
        self.assertEqual(place, "slayt 1 (gizli)")
        self.assertIn("Alan: Zemin 120, Birinci 96.5", text)
        self.assertIn("1. Kazı\n2. Temel", text)


class Sheets(Base):
    def test_every_format_gives_the_same_table(self):
        for name in ("kesif.xlsx", "kesif.xls", "kesif.ods"):
            with self.subTest(name=name):
                got = table.load(self.tmp / name)
                self.assertEqual((got.name, got.others, got.title), ("Keşif", ["Mahal", "Notlar"], ["Yamaç Evi keşif özeti"]))
                self.assertEqual(got.head, ["Kalem", "Tarih", "Miktar", "Fiyat", "Tutar"])
                self.assertEqual(got.rows[0], ["Beton C30", date(2026, 3, 5), 42.5, 3500, 148750])
                self.assertEqual((len(got.rows), got.totals), (3, [["Toplam", None, None, None, 304550]]))
                self.assertEqual(table.load(self.tmp / name, "mahal").rows, [["Salon", 33.28], ["Mutfak", 12]])
                self.assertEqual(table.load(self.tmp / name, "2").head, ["Oda", "Alan"])
                self.assertIn("sayfa: Notlar (gizli)", [p for p, _t in office_read.parts(self.tmp / name)])
                with self.assertRaisesRegex(ValueError, "'Yok' sayfası yok. Sayfalar: Keşif, Mahal"):
                    table.load(self.tmp / name, "Yok")

    def test_a_size_written_wrong_and_an_unknown_style(self):
        def sheet(data):
            import re
            return re.sub(rb'<dimension ref="[^"]*"/>', b'<dimension ref="A1"/>', data)
        p = self.again("kesif.xlsx", "b.xlsx", {"xl/worksheets/sheet1.xml": sheet, "xl/styles.xml": lambda d: d.replace(b"<fills ", b"<bilinmeyen/><fills ")})
        self.assertEqual(table.load(p).rows, table.load(self.tmp / "kesif.xlsx").rows)

    def test_what_is_called_xls_is_often_a_web_page(self):
        (self.tmp / "banka.xls").write_bytes("<html><meta charset=windows-1254><table><tr><th>Açıklama<th>Tutar<tr><td>Kira<td>1.250,50<tr><td colspan=2>Şube</table>".encode("cp1254"))
        got = table.load(self.tmp / "banka.xls")
        self.assertEqual((got.head, got.rows[0]), (["Açıklama", "Tutar"], ["Kira", "1.250,50"]))
        (self.tmp / "x.xls").write_text('<?xml version="1.0"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet"><Worksheet ss:Name="A"><Table>'
                                        '<Row><Cell><Data ss:Type="String">Ad</Data></Cell><Cell ss:Index="3"><Data ss:Type="Number">5</Data></Cell></Row></Table></Worksheet></Workbook>', encoding="utf-8")
        self.assertEqual(office_read.sheets(self.tmp / "x.xls"), [("A", False, [["Ad", None, 5]])])

    def test_her_own_files_have_their_totals(self):
        from core import expenses, survey
        spent = [{"day": f"2026-12-0{n}", "what": "x", "category": c, "project": "", "kurus": k, "currency": "TRY"} for n, c, k in ((1, "Malzeme", 125050), (2, "Malzeme", 50000), (3, "İşçilik", 900000))]
        book = {n: rows for n, _h, rows in office_read.sheets(expenses.write_xlsx(spent, self.tmp, "x"))}
        self.assertEqual(book["Özet"][1:], [["Malzeme", "TL", 1750.5], ["İşçilik", "TL", 9000]])
        room = {"room": "Salon", "project": "p", "width": 5, "length": 6, "height": 2.8, "openings": 2, "note": "", "area": 1, "walls": 1, "around": 1}
        got = table.load(survey.write_xlsx([room, room], self.tmp))
        self.assertEqual(got.totals[0][4:9], [60, 44, 4, 119.2, 168])

    def test_the_entries_and_not_the_total_are_counted(self):
        from actions import file_processor as fp
        p = self.tmp / "kesif.xls"
        self.assertIn("Tutar: 3 filled, min 55800, max 148750, sum 304550", fp.file_processor({"file_path": str(p), "action": "stats"}))
        said = fp.file_processor({"file_path": str(p), "action": "sort", "column": "Tutar"})
        self.assertIn("kesif_sorted.xlsx", said)
        self.assertEqual([r[0] for r in table.read(self.tmp / "kesif_sorted.xlsx")[1]], ["Şap", "Çatı kiremidi", "Beton C30", "Toplam"])
        self.assertIn("Mahal, Notlar", fp.file_processor({"file_path": str(p), "action": "info"}))
        self.assertIn("Rows: 2", fp.file_processor({"file_path": str(p), "action": "info", "sheet": "Mahal"}))


class Old(Base):
    def test_a_password_and_a_broken_file(self):
        with self.assertRaises(ole_read.Old):
            ole_read.streams(ole_read.MAGIC + b"\0" * 600)
        doc = bytearray((self.tmp / "sartname.doc").read_bytes())
        at = doc.find(b"\xec\xa5", 512)
        doc[at + 0x0B] |= 1                                             # "this one is locked"
        (self.tmp / "k.doc").write_bytes(doc)
        with self.assertRaises(ole_read.Locked):
            ole_read.word(self.tmp / "k.doc")
        for name in ("sartname.doc", "kesif.xls", "sunum.ppt", "sartname.docx", "kesif.xlsx", "sunum.pptx", "sartname.odt"):
            whole = (self.tmp / name).read_bytes()
            for size in (30, 600, len(whole) // 2, len(whole) - 700):
                (self.tmp / f"y{name}").write_bytes(whole[:size])
                try:
                    office_read.parts(self.tmp / f"y{name}")
                except office_read.Old as exc:
                    self.assertTrue(str(exc))                           # a sentence, and nothing of the library's

    def test_random_damage_never_escapes(self):
        import random
        chance = random.Random(4)
        for name in ("sartname.doc", "kesif.xls", "sunum.ppt", "kesif.xlsx", "sartname.docx"):
            whole = (self.tmp / name).read_bytes()[:60_000]
            for _ in range(60):
                bad = bytearray(whole)
                for _k in range(chance.randint(1, 30)):
                    bad[chance.randrange(len(bad))] = chance.randrange(256)
                (self.tmp / "z").write_bytes(bad)
                try:
                    office_read.parts(self.tmp / "z")
                except office_read.Old:
                    pass

    def test_dates(self):
        self.assertEqual([ole_read._moment(v, False) for v in (45292, 45292.5, 0.25)], [date(2024, 1, 1), datetime(2024, 1, 1, 12), time(6)])
        for text, is_day in (("dd.mm.yyyy", True), ("dd\\-mmm\\-yyyy\\ hh:mm:ss.000", True), ("[h]:mm", True), ('#,##0.00" TL"', False), ("0.00%", False), ("General", False), ("[Red]0", False), ('0" gün"', False)):
            self.assertEqual(ole_read._is_date(text), is_day, text)


class Formulas(unittest.TestCase):
    def one(self, text, *rows, **more):
        return work({"S": list(rows) or [[]], **more}, {("S", 50, 0): text}).get(("S", 50, 0), "bilinmiyor")

    def test_as_excel_works_them_out(self):
        rows = [["a", 1, 2], ["b", 3, None], ["a", 5, "x"], [None, 0.1, 0.2]]
        for text, want in (("=SUM(B1:C4)", 11.3), ("=B1+C2*2", 1), ("=-2^2", 4), ("=2^3^2", 64), ("=10%*50", 5), ('=SUMIF(A1:A3,"a",B1:B3)', 6), ('=SUMIFS(B1:B3,A1:A3,"a",B1:B3,">1")', 5),
                           ('=COUNTIF(B1:B4,">=1")', 3), ("=ROUND(2.5,0)", 3), ("=ROUND(-1.005,2)", -1.01), ("=ROUNDUP(121,-1)", 130), ('=IF(B1>2,"çok","az")', "az"), ("=IFERROR(1/0,7)", 7), ("=1/0", "#DIV/0!"),
                           ('="Oda "&B1', "Oda 1"), ("=VLOOKUP(\"b\",A1:B3,2,FALSE)", 3), ("=INDEX(B1:B3,MATCH(\"b\",A1:A3,0))", 3), ("=AVERAGE(B1:B3)", 3), ("=B4+C4-0.3", 0), ("=MAX(B:B)", 5), ("=SUM(1,2,3)/4", 1.5),
                           ("=SUMPRODUCT(B1:B2,B2:B3)", 18), ('=IF(A1="A",1,0)', 1), ("='İki Sayfa'!A1*2", 8), ("=A1*2", "#VALUE!"), ("=AND(B1=1,C1=2)", True)):
            self.assertEqual(self.one(text, *rows, **{"İki Sayfa": [[4]]}), want, text)

    def test_what_is_not_known_is_left_out(self):
        for text in ("=BILINMEYEN(1)", "=[1]Baska!A1", "=TEXT(1,\"0\")", "=SUM(", "=A51", "=Yok!A1", "=SUBTOTAL(109,A1:A3)"):
            self.assertEqual(self.one(text, [1]), "bilinmiyor", text)
        self.assertEqual(work({"S": [[1]]}, {("S", 1, 0): "=A3", ("S", 2, 0): "=A2", ("S", 3, 0): "=A1+1"}), {("S", 3, 0): 2})

    def test_long_chains(self):
        formulas = {("S", r, 0): f"=A{r}+1" for r in range(1, 5000)}
        self.assertEqual(work({"S": [[1]]}, formulas)[("S", 4999, 0)], 5000)


class Csv(unittest.TestCase):
    def read(self, text, enc="utf-8"):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.csv"
            p.write_bytes(text.encode(enc))
            return table.load(p)

    def test_the_sign_between_the_columns(self):
        for text in ("Ad;Alan\na;1,5\nb;2,5\n", "sep=;\nAd;Alan\na;1,5\nb;2,5\n", "Ad\tAlan\na\t1,5\nb\t2,5\n", '"Ad","Alan"\na,"1,5"\nb,"2,5"\n'):
            got = self.read(text)
            self.assertEqual((got.head, got.rows), (["Ad", "Alan"], [["a", 1.5], ["b", 2.5]]), text)
        self.assertEqual(self.read("Not, açıklama;Tutar\nx;1\ny;2\n").head, ["Not, açıklama", "Tutar"])

    def test_turkish_excel_opens_what_is_written(self):
        with tempfile.TemporaryDirectory() as d:
            p = table.write(Path(d) / "a.csv", ["Ad", "Alan"], [["Şap; ince", 2.5], ["b", 1250]])
            self.assertEqual(p.read_bytes().decode("utf-8-sig").splitlines(), ["Ad;Alan", '"Şap; ince";2,5', "b;1250"])
            self.assertEqual(table.read(p), (["Ad", "Alan"], [["Şap; ince", 2.5], ["b", 1250]]))

    def test_the_row_of_names(self):
        got = self.read("Proje;;;\nTarih: 1.1.2026;;;\nNo;Ad;Alan;Kat\n1;Salon;32;Z\n2;Oda;12;1\nGenel toplam;;44;\n")
        self.assertEqual((got.title, got.head, len(got.rows), got.totals), (["Proje", "Tarih: 1.1.2026"], ["No", "Ad", "Alan", "Kat"], 2, [["Genel toplam", "", 44, ""]]))
        self.assertEqual(self.read("1;2;3\n4;5;6\n7;8;9\n").head, ["1", "2", "3"])


if __name__ == "__main__":
    unittest.main()

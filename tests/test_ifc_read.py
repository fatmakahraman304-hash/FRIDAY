"""IFC from other programs: units, letters, what is missing, and what changed between two versions."""
import tempfile
import unittest
from pathlib import Path

from core import ifc_read as ifc

SMALL = Path(__file__).parent / "data" / "kucuk.ifc"


class Read(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)

    def edited(self, *pairs, name="yeni.ifc"):
        s = SMALL.read_text(encoding="latin-1")
        for a, b in pairs:
            self.assertEqual(s.count(a), 1, a)
            s = s.replace(a, b)
        p = self.tmp / name
        p.write_text(s, encoding="latin-1")
        return ifc.read(p)

    def test_units_letters_storeys_and_rooms(self):
        m = ifc.read(SMALL)
        self.assertEqual((m["name"], m["program"], m["schema"]), ("Şile Evi, 'A' blok", "Deneme; program", "IFC2X3"))
        self.assertEqual(m["storeys"], [{"name": "Zemin kat", "z": 0.0}, {"name": "1. kat", "z": 3.0}])
        self.assertEqual([(r["no"], r["name"], r["area"], r["said"], r["storey"]) for r in m["rooms"]],
                         [("101", "Salon", 24.5, "NetFloorArea", "Zemin kat"), ("102", "Mutfak", None, "", "Zemin kat")])
        got = {i["guid"]: i for i in m["items"]}
        self.assertEqual((got["K0"]["name"], got["K0"]["size"], got["K0"]["at"]), ("Kapı 1", (0.9, 2.1), (1.2, 0.0, 0.0)))
        self.assertEqual((got["W0"]["kind"], got["W0"]["name"], got["C0"]["storey"], got["X0"]["storey"]), ("duvar", "Düü duvar", "Zemin kat", ""))

    def test_a_missing_area_is_said_not_worked_out(self):
        said = " ".join(ifc.read(SMALL)["notes"])
        for part in ("1 mahalin alanı yazılmamış (Mutfak)", "1 eleman hiçbir kata bağlı değil: 1 kolon", "1 kapı/pencerenin ölçüsü yazılmamış"):
            self.assertIn(part, said)
        self.assertIn("toplamı 24,50 m²", ifc.report(ifc.read(SMALL)))

    def test_ducts_rebar_and_what_it_does_not_know(self):
        """A mechanical model from Revit was told as "eleman yok" with 480 ducts in it, and the beams of a truss were not counted."""
        m = self.edited(("#33=IFCRELDEFINESBYTYPE", "#40=IFCFLOWSEGMENT('D0',$,'Kanal',$,$,$,$,$);\n#41=IFCREINFORCINGBAR('B0',$,'Donat',$,$,$,$,$,$);\n"
                                                    "#42=IFCELEMENTASSEMBLY('A0',$,'Makas',$,$,$,$,$,$,$);\n#43=IFCBEAM('E0',$,'Kiris',$,$,$,$,$);\n#44=IFCTENDON('N0',$,'Halat',$,$,$,$,$);\n"
                                                    "#45=IFCRELAGGREGATES('R7',$,$,$,#42,(#43));\n#46=IFCRELCONTAINEDINSPATIALSTRUCTURE('R8',$,$,$,(#40,#41,#42,#44),#8);\n#33=IFCRELDEFINESBYTYPE"))
        said = ifc.report(m)
        for part in ("1 boru / kanal", "1 donatı çubuğu", "1 birleşik eleman", "1 kiriş", "1 eleman sayılmadı, türünü tanımıyorum: 1 IFCTENDON"):
            self.assertIn(part, said)
        self.assertEqual(next(i["storey"] for i in m["items"] if i["guid"] == "E0"), "Zemin kat")
        self.assertNotIn("sayılmadı", ifc.report(ifc.read(SMALL)))

    def test_what_is_written_of_walls_and_doors(self):
        """Fire rating, outer or inner, load bearing, U value; from the element or its type, and Revit's own 'Fire Rating' is no rating."""
        end = "#33=IFCRELDEFINESBYTYPE('R6',$,$,$,(#27),#32);"
        sets = ("#50=IFCPROPERTYSINGLEVALUE('FireRating',$,IFCLABEL('EI 60'),$);\n#51=IFCPROPERTYSINGLEVALUE('IsExternal',$,IFCBOOLEAN(.T.),$);\n"
                "#52=IFCPROPERTYSINGLEVALUE('LoadBearing',$,IFCBOOLEAN(.T.),$);\n#53=IFCPROPERTYSET('P0',$,'Pset_WallCommon',$,(#50,#51,#52));\n#54=IFCRELDEFINESBYPROPERTIES('R9',$,$,$,(#23),#53);\n"
                "#55=IFCPROPERTYSINGLEVALUE('FireRating',$,IFCLABEL('Fire Rating'),$);\n#56=IFCPROPERTYSINGLEVALUE('ThermalTransmittance',$,IFCTHERMALTRANSMITTANCEMEASURE(1.8),$);\n"
                "#57=IFCPROPERTYSET('P1',$,'Pset_DoorCommon',$,(#55,#56));\n")
        m = self.edited((end, sets + end), ("'Ah\\S\\~ap 90',$,$,$,", "'Ah\\S\\~ap 90',$,$,(#57),"))
        facts = {i["guid"]: i["facts"] for i in m["items"]}
        self.assertEqual(facts["W0"], {"FireRating": "EI 60", "IsExternal": "evet", "LoadBearing": "evet"})
        self.assertEqual(facts["K0"], {"ThermalTransmittance": "1,8"})
        said = ifc.report(m)
        self.assertIn("Duvarlar: 1 dış; 1 taşıyıcı; yangın dayanımı hepsinde yazılı (EI 60)", said)
        self.assertIn("Kapılar: U değeri hepsinde yazılı (1,8)", said)
        self.assertNotIn("Duvarlar:", ifc.report(ifc.read(SMALL)))
        lines, _how = ifc.compare(ifc.read(SMALL), m)
        self.assertIn("1 duvar [Zemin kat]: yangın dayanımı yazılmamış → EI 60", lines)

    def test_feet_become_metres(self):
        m = self.edited(("#3=IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.);",
                         "#3=IFCCONVERSIONBASEDUNIT(#90,.LENGTHUNIT.,'FOOT',#91);\n#91=IFCMEASUREWITHUNIT(IFCLENGTHMEASURE(0.3048),#92);\n#92=IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.);"),
                        ("2100.,900.", "7.,3."), ("3000.", "10."))
        self.assertEqual((m["storeys"][1]["z"], next(i["size"] for i in m["items"] if i["guid"] == "K0")), (3.048, (0.914, 2.134)))

    def test_what_changed(self):
        new = self.edited(("24.5", "26.25"), ("2100.,900.", "2100.,1000."), ("(1200.,0.,0.)", "(1500.,0.,0.)"), ("#29=IFCCOLUMN('X0'", "#29=IFCBEAM('X9'"),
                          ("3000.", "3200."), ("'Mutfak'", "'Kiler'"))
        lines, how = ifc.compare(ifc.read(SMALL), new)
        said = "\n".join(lines)
        for part in ("1. kat kotu 3,00 → 3,20", "Salon [Zemin kat] alanı 24,50 m² → 26,25 m²", "Mahal adı: Mutfak → Kiler", "Eklendi: 1 kiriş Kolon", "Kalktı: 1 kolon Kolon",
                     "kapı Kapı 1 [Zemin kat]: ölçüsü 0,90×2,10 → 1,00×2,10, 0,30 m yer değiştirdi"):
            self.assertIn(part, said)
        self.assertEqual(len(lines), 6, said)
        self.assertIn("kimlik", how)
        self.assertEqual(ifc.compare(ifc.read(SMALL), ifc.read(SMALL))[0], [])

    def test_new_identities_everywhere_are_not_a_new_building(self):
        s = SMALL.read_text(encoding="latin-1")
        for g in ("M0", "M1", "W0", "K0", "C0", "X0"):
            s = s.replace(f"('{g}'", f"('Z{g}'")
        p = self.tmp / "y.ifc"
        p.write_text(s.replace("24.5", "25.").replace("#29=IFCCOLUMN(", "#29=IFCBEAM("), encoding="latin-1")
        lines, how = ifc.compare(ifc.read(SMALL), ifc.read(p))
        self.assertIn("ortak kimlik yok", how)
        self.assertEqual(lines, ["Salon [Zemin kat] alanı 24,50 m² → 25,00 m²", "katsız: kiriş sayısı 0 → 1", "katsız: kolon sayısı 1 → 0"])

    def test_not_an_ifc_and_half_a_file(self):
        for data, say in ((b"PK\x03\x04zip", "düz .ifc"), (SMALL.read_bytes()[:1500], "yarım")):
            p = self.tmp / "x.ifc"
            p.write_bytes(data)
            with self.assertRaisesRegex(ifc.IfcError, say):
                ifc.read(p)

    def test_a_damaged_line_is_told(self):
        self.assertNotIn("bozuk", " ".join(ifc.read(SMALL)["notes"]))
        self.assertIn("1 satırı bozuk", self.edited(("'Mutfak'", "'Mutfak"))["notes"][0])

    def test_the_excel_has_the_rooms_and_no_formula_from_a_name(self):
        from openpyxl import load_workbook
        book = load_workbook(ifc.write_xlsx(ifc.read(SMALL), self.tmp))
        self.assertEqual(book.sheetnames, ["Mahaller", "Kapılar", "Pencereler", "Eksikler"])
        self.assertEqual([c.value for c in book["Mahaller"][2]][:4], ["Zemin kat", "101", "Salon", 24.5])
        self.assertEqual((book["Mahaller"]["D4"].value, book["Pencereler"]["B2"].value, book["Pencereler"]["B2"].data_type), ("=SUM(D2:D3)", "=2+2", "s"))


if __name__ == "__main__":
    unittest.main()

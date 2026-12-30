"""The phone without the laptop: its room plan is the laptop's (web/roomplan.js against core/room_plan.py), and only Gemini draws its pictures."""
import base64
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import room_plan as rp

ROOT = Path(__file__).resolve().parents[1]
ROOM = {"name": "Salon", "rooms": [{"name": " Salon  büyük ", "outline": [[0, 0], [0, 4.1], [5.2, 4.1], [5.2, 0]], "height": 2.7}, {"name": "Mutfak", "outline": [[5.4, 0], [8, 0], [8, 3], [5.4, 3]], "height": 40}],
        "openings": [{"kind": "door", "a": [0.3, 0.1], "b": [1.2, 0], "height": 2.1}, {"kind": "kapak", "a": [5.3, 1], "b": [5.3, 1.9]}, {"kind": "window", "a": [9, 9], "b": [10, 9]}, {"kind": "window", "a": [2, 4.1], "b": [4, 4.1], "height": 1.5, "sill": 0.9}, {"a": 3}],
        "furniture": [{"name": "Kanepe", "rect": [1, 3.6, 0.1, 1.4]}, {"name": "Dışarda", "rect": [20, 20, 21, 21]}, {"rect": [1]}], "proposal": [{"name": "Masa", "rect": [2, 1, 3.5, 2]}], "notes": ["Ölçek kapıdan."]}
BAD = [{"rooms": []}, {"rooms": [{"outline": [[0, 0], [2, 2], [2, 0], [0, 2]]}]}, {"rooms": [{"outline": [["x", 0], [1, 1], [2, 2]]}]}, {}]
CORNERS = [{"corners": [[0, 0], [5.02, 0.03], [5, 4.1], [0.02, 4.08]], "height": 2.71, "openings": [{"kind": "door", "a": [1, 0], "b": [1.9, 0.01]}]}, {"corners": [[1, 1], [1, 4], [4, 4], [4, 2.5], [6, 2.5], [6, 1]]}, {"corners": [[0, 0], [4, 1.5], [2, 4]]}, {"corners": [[0, 0], [1, 1]]}, {}]


def made(fn, *a):
    try:
        return json.loads(json.dumps(fn(*a)))
    except rp.NoPlan as exc:
        return {"why": str(exc)}


@unittest.skipUnless(shutil.which("node"), "node yok")
class PhoneAlone(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", str(ROOT / "tests/js/roomplan_cli.js")], input=json.dumps({"plans": [ROOM, *BAD], "corners": CORNERS}), capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert r.returncode == 0, r.stderr
        cls.got = json.loads(r.stdout)

    def near(self, a, b, where=""):
        """Equal, but for the last millimetre of a rounding."""
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
            self.assertAlmostEqual(a, b, delta=0.0101 if "corners" in where else 0.0011, msg=where)
        elif isinstance(a, dict):
            self.assertEqual(sorted(a), sorted(b), where)
            for k in a:
                self.near(a[k], b[k], f"{where}.{k}")
        elif isinstance(a, list):
            self.assertEqual(len(a), len(b), where)
            for i, (x, y) in enumerate(zip(a, b)):
                self.near(x, y, f"{where}[{i}]")
        else:
            self.assertEqual(a, b, where)

    def test_the_same_plan_as_on_the_laptop(self):
        for i, p in enumerate([ROOM, *BAD]):
            self.near(made(rp.clean, p), self.got["plans"][i], f"plan{i}")
        for i, c in enumerate(CORNERS):
            self.near(made(rp.from_corners, c), self.got["corners"][i], f"corners{i}")
        self.assertEqual(self.got["told"][0], rp.told(rp.clean(ROOM)))
        self.assertEqual(self.got["ask"].split("The owner says:")[0].strip(), rp.READ.format(more='"proposal": [].', words="").split("The owner says:")[0].strip())
        self.assertTrue(self.got["ask"].endswith("$& kapı 90"))

    def test_the_drawing_opens_in_autocad_with_the_offices_layers(self):
        from core import dxf_read
        from core.office_style import LAYERS
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "plan.dxf").write_bytes(base64.b64decode(self.got["dxf"]))
            doc = dxf_read.load(Path(tmp) / "plan.dxf")
        self.assertTrue(doc.whole)
        used = {s.layer for s in doc.shapes}
        self.assertTrue(used <= set(LAYERS), used - set(LAYERS))
        words = [s.text for s in doc.shapes if s.kind == "text"]
        for w in ("SALON BÜYÜK", "a:21.32m2", "K1 90/210", "P1 200/150", "260", "840"):
            self.assertIn(w, words)
        self.assertTrue(any("TEFRİŞ ÖNERİSİ" in w for w in words))
        self.assertIn("SALON BÜYÜK", self.got["svg"])

    def test_only_gemini_draws_for_the_phone(self):
        for f in (ROOT / "web").glob("*.*"):
            if f.suffix in (".js", ".html"):
                self.assertNotIn("pollinations", f.read_text(encoding="utf-8"), f.name)
        from core import gemini_web, image_studio
        with mock.patch.object(gemini_web, "draw", return_value=(None, "", "sınır doldu")), mock.patch.object(image_studio, "_key", return_value=""), mock.patch.object(image_studio, "_free_call") as other:
            path, why = image_studio.make("ev", free=False)
        self.assertIsNone(path)
        self.assertIn("sınır doldu", why)
        other.assert_not_called()

    def test_a_photo_left_while_the_laptop_was_off(self):
        from PIL import Image

        from core import phone_jobs, phone_panel
        out, seen = io.BytesIO(), []
        Image.new("RGB", (40, 30), "red").save(out, "PNG")
        with mock.patch.object(phone_jobs, "start", lambda kind, text, **k: seen.append((kind, k["tag"], [p.is_file() for p in k["photos"]])) or {}):
            self.assertTrue(phone_panel.handle("job.start", {"kind": "edit", "text": "gece", "tag": "tel-1", "inline": [base64.b64encode(out.getvalue()).decode()]})["ok"])
            self.assertFalse(phone_panel.handle("job.start", {"kind": "edit", "text": "gece", "inline": ["bozuk!"]})["ok"])
        self.assertEqual(seen, [("edit", "tel-1", [True])])


if __name__ == "__main__":
    unittest.main()

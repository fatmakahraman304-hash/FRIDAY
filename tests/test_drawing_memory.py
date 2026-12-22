"""A whole set of A3 sheets must not need a gigabyte: only one sheet is in memory at a time, and it is given back."""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Memory(unittest.TestCase):
    def test_a_twenty_sheet_pdf(self):
        try:
            import psutil  # noqa: F401
        except ImportError:
            self.skipTest("psutil yok")
        code = """
import sys, tempfile, threading, time, psutil
from pathlib import Path
from core import arch_drawings as ad
from core.trials.studio import _plan
b = ad.Building(_plan()); d = ad.roof_plan(b)
me = psutil.Process(); start = me.memory_info().rss; top = [start]; run = [True]
def look():
    while run[0]:
        top[0] = max(top[0], me.memory_info().rss); time.sleep(.01)
t = threading.Thread(target=look); t.start()
p = Path(tempfile.mkdtemp()) / "a.pdf"
ad.write_pdf([d] * 20, p, {"project": "x"})
run[0] = False; t.join()
raw = p.read_bytes()
print("MB", (top[0] - start) >> 20, (me.memory_info().rss - start) >> 20, raw.count(b"/Type /Page\\n") + raw.count(b"/Type /Page "), raw[:4])
"""
        r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
        line = next((ln for ln in r.stdout.splitlines() if ln.startswith("MB")), "")
        self.assertTrue(line, r.stderr[-600:])
        peak, kept = map(int, line.split()[1:3])
        self.assertLess(peak, 420, line)
        self.assertLess(kept, 150, line)

    def test_every_sheet_is_in_the_file(self):
        import tempfile
        from core import arch_drawings as ad
        from core.trials.studio import _plan
        d = ad.roof_plan(ad.Building(_plan()))
        with tempfile.TemporaryDirectory() as tmp:
            p = ad.write_pdf([d] * 3, Path(tmp) / "a.pdf", {"project": "x"})
            from pypdf import PdfReader
            pages = PdfReader(str(p)).pages
            self.assertEqual(len(pages), 3)
            self.assertAlmostEqual(float(pages[2].mediabox.width) / 72 * 25.4, 420, delta=1)       # A3 across
            self.assertEqual([x.name for x in Path(tmp).iterdir()], ["a.pdf"])


if __name__ == "__main__":
    unittest.main()

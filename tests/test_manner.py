"""FRIDAY hears her own robot habits, leaves natural speech alone, and the phone counts the same way."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from core import manner

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
CASES = {
    "Render tamam. Süre: dört dakika. Boyut: iki megabayt.": {"label", "clipped"},
    "Şunlar var:\n- pil\n- disk": {"label"},
    "Tamam. Bitti. Hazır.": {"clipped"},
    "Hallediyorum, patron. Bitti patron.": {"patron"},
    "Harika!": {"loud"}, "Bitti 🎉": {"loud"},
    "Çizdim. Bir de kesit ister misin?": {"offer"},
    "Bitti patron. İstersen telefona da atarım.": {"offer"},
    "Render bitti patron, dört dakika sürdü; telefonuna da attım.": set(),
    "Saat 14:30'da toplantın var, 1:50 ölçekli paftayı da yanına al.": set(),
    "IŞIK KAPALI, PATRON.": set(),
    "": set(),
}


class Manner(unittest.TestCase):
    def test_each_habit(self):
        for text, want in CASES.items():
            self.assertEqual(manner.habits(text), want, text)

    def test_one_slip_is_not_a_habit(self):
        good = [f"{w} güzel gidiyor, birazdan sana göstereceğim." for w in ("Plan", "Kesit", "Cephe", "Render", "Model", "Pafta", "Çatı")]
        self.assertEqual(manner.review(good), [])
        self.assertEqual(manner.review([*good, "Harika!"]), [])
        self.assertEqual(manner.review([*good, "Harika oldu!", "Bitti sonunda!"]), ["loud"])
        self.assertEqual(manner.review(["Harika oldu!"] * 5), [])                     # too little to judge

    def test_same_opening_again_and_again(self):
        self.assertEqual(manner.review([f"Tabii patron, {w} üzerinde çalışmaya başladım bile." for w in "abcdefg"]), ["tic"])

    def test_the_manner_she_is_given_passes_her_own_check(self):
        """The examples in the prompt are what she imitates."""
        prompt = (ROOT / "core" / "prompt.txt").read_text(encoding="utf-8")
        part = prompt[prompt.index("[ADDRESS AND MANNER"):prompt.index("[ACKNOWLEDGE BEFORE A SILENCE]")]
        said = [" ".join(q.split()) for q in re.findall(r'"([^"]{12,})"', part)]
        self.assertGreater(len(said), 4)
        for q in said:
            if "Süre:" not in q:                                  # quoted there as what NOT to say
                self.assertEqual(manner.habits(q) - {"offer"}, set(), q)

    def test_no_example_anywhere_teaches_the_robot_way(self):
        """Every sentence quoted to the model as something to say."""
        import ast
        seen, bad = 0, []
        for f in [ROOT / "main.py", *(ROOT / "core").glob("*.py"), *(ROOT / "plugins").glob("*.py")]:
            if f.name == "manner.py":
                continue
            for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if not (isinstance(n, ast.Constant) and isinstance(n.value, str)):
                    continue
                for q in re.findall(r"'([^'\n]{12,220}[.?!])'", n.value):
                    if "patron" in q:
                        seen += 1
                        if manner.habits(q) - {"offer"}:
                            bad.append((f.name, q))
        self.assertGreater(seen, 5)
        self.assertEqual(bad, [])

    @unittest.skipUnless(NODE, "node not installed")
    def test_the_phone_counts_the_same(self):
        many = [[*CASES], ["Harika oldu!"] * 7, [f"Tabii patron, {w} bitti." for w in "abcdefg"], list(CASES)[8:10] * 6]
        js = ("const p=require(process.argv[1]),d=JSON.parse(process.argv[2]);"
              "console.log(JSON.stringify([d.one.map(t=>[...p.habits(t)].sort()),d.many.map(p.review)]))")
        r = subprocess.run([NODE, "-e", js, str(ROOT / "web" / "plan.js"), json.dumps({"one": list(CASES), "many": many})], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        one, all_ = json.loads(r.stdout)
        self.assertEqual(one, [sorted(manner.habits(t)) for t in CASES])
        self.assertEqual(all_, [manner.review(m) for m in many])


if __name__ == "__main__":
    unittest.main()

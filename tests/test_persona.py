"""FRIDAY speaks like the assistant of the films: a person who knows the user's day, 'patron', 'sen', dry wit — overridable by the user."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Persona(unittest.TestCase):
    def test_prompt_carries_the_film_manner(self):
        p = (ROOT / "core" / "prompt.txt").read_text(encoding="utf-8")
        self.assertIn("[ADDRESS AND MANNER — FRIDAY]", p)
        for must in ('"patron"', '"sen"', "THE USER COMES FIRST", "SPEAK LIKE A PERSON", "NOTICE.", "caring is not agreeing", "You are an AI", "Never in every sentence", "STANDING INSTRUCTIONS FROM THE USER",
                     "Never during a failure", "No exclamation marks, no emoji"):
            self.assertIn(must, p)
        # what the user called talking like a robot
        for gone in ("machine-like", "operations AI", "status first", "operator reporting", "heads-up display", "hoş geldiniz", "Sistemler hazır"):
            self.assertNotIn(gone, p)
        self.assertLess(p.index("[ADDRESS AND MANNER"), p.index("[ACKNOWLEDGE BEFORE A SILENCE]"))

    def test_greeting_follows_it(self):
        m = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn("as the assistant who knows their day", m)
        self.assertIn("Günaydın patron", m)
        self.assertNotIn("efendim", (ROOT / "core" / "prompt.txt").read_text(encoding="utf-8"))
        self.assertNotIn('f" Address the user as {name}."', m)

    def test_prompt_renders(self):
        p = (ROOT / "core" / "prompt.txt").read_text(encoding="utf-8")

        tokens = set(re.findall(r"\{([a-z_]+)\}", p))
        self.assertTrue(tokens <= {"assistant_name", "platform", "capabilities", "limits", "braces"}, tokens)

class SpokenLines(unittest.TestCase):
    """The film's FRIDAY says "patron" and "sen". Every sentence written into the program, and every example given to
    the model, must sound the same: one "Efendim, çalışıyorsunuz" is enough to make her somebody else."""

    FORMAL = re.compile(r"\b(\w+(?:s[ıiuü]n[ıiuü]z|[ıiuü]n[ıiuü]z(?:[ıiuüae]|den|dan|de|da)?)|[Ee]fendim|[Ss]iz(?:in|e|i|den)?)\b")
    FINE = re.compile(r"^(yalnız|deniz|beniz|temiz|domuz|birinize|ikiniz)", re.I)
    # not FRIDAY speaking to the owner: JARVIS's own manner, words matched in other people's text, sites' own limits
    ELSEWHERE = {"core/debate.py", "core/intent.py", "core/gemini_web.py", "core/whatsapp_receipts.py"}
    # how to write to somebody else on the owner's behalf: politeness towards a stranger is right there
    TO_OTHERS = "You are {assistant}, the personal AI assistant of {owner}. On WhatsApp"

    def test_no_formal_address(self):
        import ast
        bad = []
        files = [p for d in ("core", "plugins", "actions") for p in (ROOT / d).rglob("*.py")] + [ROOT / "main.py"]
        for p in files:
            rel = p.relative_to(ROOT).as_posix()
            if rel in self.ELSEWHERE or rel.startswith("core/trials"):
                continue
            tree = ast.parse(p.read_text(encoding="utf-8"))
            docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))
                    and n.body and isinstance(n.body[0], ast.Expr)}
            for n in ast.walk(tree):
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs and not n.value.startswith(self.TO_OTHERS) and re.search("[çğışöü]|[Ee]fendim", n.value):
                    bad += [f"{rel}:{n.lineno} {w}" for w in self.FORMAL.findall(n.value)
                            if not self.FINE.match(w) and '"efendim", "beyefendi"' not in n.value and w not in ("size",)]
        self.assertEqual(bad, [])

    def test_phone_and_computer_share_the_manner(self):
        desk = (ROOT / "core" / "prompt.txt").read_text(encoding="utf-8")
        web = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        for word in ("patron", "Hallediyorum"):
            self.assertIn(word, desk)
            self.assertIn(word, web)
        self.assertIn("ANTICIPATE", desk)
        self.assertIn("Bir adım önde ol", web)
        self.assertIn("Önce kullanıcıyı düşün", web)
        self.assertNotIn("makine gibi (", web)


if __name__ == "__main__":
    unittest.main()

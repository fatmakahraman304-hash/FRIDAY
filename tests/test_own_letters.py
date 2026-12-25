"""Every text file is read and written as UTF-8 by name. Without it Python takes the computer's own letters: UTF-8 on the machines that test,
cp1254 on a Turkish Windows, where the same file then comes back garbled or cannot be written at all ("ı" is not in cp1252)."""
import ast
import os
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def nameless(source: str):
    """(line, what) of each text file opened without saying its letters."""
    for call in ast.walk(ast.parse(source)):
        if not isinstance(call, ast.Call) or any(k.arg in ("encoding", None) for k in call.keywords):
            continue
        name = call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", "")
        if name == "read_text" and not call.args or name == "write_text" and len(call.args) == 1:
            yield call.lineno, name
        elif name in ("open", "fdopen", "NamedTemporaryFile", "TemporaryFile"):
            modes = [a.value for a in [*call.args, *(k.value for k in call.keywords if k.arg == "mode")] if isinstance(a, ast.Constant) and isinstance(a.value, str)
                     and a.value and set(a.value) <= set("rwaxbt+")]
            text = modes and "b" not in modes[0]
            if text or (not modes and isinstance(call.func, ast.Name) and name == "open" and len(call.args) == 1):
                yield call.lineno, name


class OwnLetters(unittest.TestCase):
    def test_the_rule_sees_what_it_should(self):
        for bad in ('p.read_text()', 'p.write_text("ı")', 'open(p)', 'open(p, "w")', 'p.open("a")', 'os.fdopen(fd, "w")', 'NamedTemporaryFile("w")'):
            with self.subTest(bad):
                self.assertTrue(list(nameless(bad)))
        for good in ('p.read_text(encoding="utf-8")', 'open(p, "rb")', 'open(p, "w", encoding="utf-8")', 'Image.open(p)', 'z.open(i)', 'p.write_text("x", "utf-8")', 'NamedTemporaryFile()'):
            with self.subTest(good):
                self.assertFalse(list(nameless(good)))

    def test_no_file_of_the_program_is_opened_in_the_computers_own_letters(self):
        try:
            files = subprocess.run(["git", "ls-files", "*.py"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True).stdout.split("\n")
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("git yok")
        found = [f"{f}:{line} {what}" for f in files if f and not f.startswith(("tests/", "tools/")) and (ROOT / f).is_file()
                 for line, what in nameless((ROOT / f).read_text(encoding="utf-8"))]
        self.assertEqual(found, [])


class ConsoleLetters(unittest.TestCase):
    def test_a_turkish_computers_answer_is_read_whichever_page_it_was_written_in(self):
        from core import console_text
        said = "Erişim engellendi: ığüşöçİĞ"
        for page in ("utf-8", "cp857"):
            with self.subTest(page), unittest.mock.patch.object(console_text, "_own_page", lambda: "cp857"):      # the page is the computer's, not the text's
                self.assertEqual(console_text.decode(said.encode(page)), said)
        self.assertEqual(console_text.decode(b""), "")
        self.assertEqual(b"abc".decode(console_text._own_page()), "abc")

    @unittest.skipUnless(os.name == "nt", "gerçek Windows'ta")
    def test_a_real_powershell(self):
        from actions import code_helper
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "deneme.ps1"
            code_helper._save_file(script, "Write-Output 'çü'")
            self.assertIn("çü", code_helper._run_file(script, [], 60))

    def test_a_powershell_script_carries_the_mark_only_where_it_needs_it(self):
        from actions import code_helper
        with tempfile.TemporaryDirectory() as tmp:
            for name, text, mark in (("a.ps1", "Write-Output 'ığ'", True), ("b.ps1", "Write-Output 1", False), ("c.py", "print('ığ')", False)):
                with self.subTest(name):
                    path = Path(tmp) / name
                    for _ in range(2):                          # saved again, still one mark
                        code_helper._save_file(path, code_helper._read_file(str(path))[0] or text)
                    self.assertEqual(path.read_bytes().count(b"\xef\xbb\xbf"), int(mark))
                    self.assertTrue(path.read_text(encoding="utf-8-sig").startswith(text))


if __name__ == "__main__":
    unittest.main()

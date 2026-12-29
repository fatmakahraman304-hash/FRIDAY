"""Kod Ajanı goes on where a free model stumbles: an edit copied almost right, code left out, an answer cut short, a step repeated for ever, every
model busy, a tool that breaks. And what is found broken in the files is not handed over in silence."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from code_chat import crew, edits, engine, marks, publish, rivals, studio, tidy, wire
from tests.test_code_chat import Brain, Desk, call

CODE = "def f(a):\n    if a:\n        return 1\n    return 2\n\n\ndef g():\n    return ‘x’\n"
SAID = "Bitti; dosya hazır, açıp baktım, sorun görmedim ve senden bir şey gerekmiyor."


class Places(unittest.TestCase):
    def put(self, old, new, text=CODE, **k):
        return edits.replaced(text, old, new, **k)

    def test_the_exact_one_and_the_doubtful_one(self):
        self.assertIn("return 5", self.put("return 1", "return 5")[0])
        self.assertIsNone(self.put("return", "x")[0])
        self.assertEqual(self.put("return", "geri", every=True)[2], 3)
        self.assertIsNone(self.put("", "x")[0])
        self.assertIsNone(self.put("def", "def")[0])

    def test_numbers_copied_from_the_reading(self):
        after, said, _n = self.put("    2|     if a:\n    3|         return 1", "    2|     if a is not None:\n    3|         return 1")
        self.assertIn("    if a is not None:\n        return 1\n", after)
        self.assertIn("numara", said)

    def test_another_indentation_keeps_that_of_the_file(self):
        after = self.put("if a:\n    return 1", "if a:\n    b = a\n    return b")[0]
        self.assertEqual(after, CODE.replace("        return 1", "        b = a\n        return b"))
        deep = self.put("            if a:\n                return 1", "            if a:\n                return 7")[0]
        self.assertEqual(deep, CODE.replace("return 1", "return 7"))
        self.assertIsNone(self.put("if a:\nreturn 1", "if a:\nreturn 7")[0])      # not one shift: guessing would break Python

    def test_spaces_at_the_end_and_curly_quotes(self):
        self.assertIn("return 9", self.put("def f(a):   \n    if a:  ", "def f(a):\n    return 9\n    if a:")[0])
        self.assertIn("return 'y'", self.put("    return 'x'", "    return 'y'")[0])
        self.assertEqual(self.put("\ndef g():\n    return  ‘x’\n", "\ndef g():\n    pass\n")[0].count("pass"), 1)

    def test_two_places_are_never_guessed_and_a_miss_shows_what_is_there(self):
        twice = "if x:\n    say( 1 )\nif y:\n    say( 1 )\n"
        self.assertIsNone(edits.replaced(twice, "say( 1 ) ", "say( 2 )")[0])
        after, said, _n = self.put("def f(b):\n    if b:", "x")
        self.assertIsNone(after)
        self.assertIn("1| def f(a):", said)
        self.assertIsNone(self.put("}  ", "x", text="a\n } \nb")[0])

    def test_every_change_or_none(self):
        both = {"edits": [{"old": "return 1", "new": "return 3"}, {"old": "return 2", "new": "return 4"}]}
        self.assertEqual(edits.all_of(CODE, both)[2], 2)
        both["edits"][1]["old"] = "yok böyle bir satır"
        after, said, _n = edits.all_of(CODE, both)
        self.assertIsNone(after)
        self.assertIn("hiçbiri", said)
        self.assertIsNone(edits.all_of(CODE, {"edits": ["x"]})[0])

    def test_code_left_out_is_seen_and_ordinary_comments_are_not(self):
        for line in ("# ... existing code ...", "// ... rest of the code unchanged", "<!-- ... mevcut kod ... -->", "/* … kalan stiller aynı … */", "{/* ... other items ... */}", "    # ... geri kalanı aynı"):
            self.assertTrue(edits.left_out("a = 1\n" + line, "b"), line)
        for line in ("# diğer hesap", "// remove the rest", "print('... existing ...')", "# bekleniyor...", "x = [...]  "):
            self.assertFalse(edits.left_out(line, ""), line)
        self.assertFalse(edits.left_out("# ... existing ...", "# ... existing ..."))       # the file's own words


class Files(Desk):
    def results(self, n=-1):
        return [h["result"] for h in self.brain.seen[n] if h["role"] == "tool"]

    def test_a_file_that_was_not_read_is_not_written_over(self):
        (self.dir / "a.txt").write_text("benim emeğim", encoding="utf-8")
        s = self.session(("", [call("write_file", path="a.txt", content="yeni")], None), ("", [call("read_file", path="a.txt"), call("write_file", path="a.txt", content="benim emeğim, artı")], None), (SAID, [], None))
        self.talk(s, "yaz")
        self.assertIn("okumadın", self.results()[0])
        self.assertEqual((self.dir / "a.txt").read_text(encoding="utf-8"), "benim emeğim, artı")

    def test_what_the_owner_changed_meanwhile_is_kept(self):
        s = self.session(("", [call("write_file", path="a.txt", content="bir")], None), (SAID, [], None))
        self.talk(s, "yaz")
        (self.dir / "a.txt").write_text("elle değişti", encoding="utf-8")
        self.brain.turns = [("", [call("write_file", path="a.txt", content="iki")], None), (SAID, [], None)]
        self.talk(s, "yeniden")
        self.assertIn("sonra değişti", self.results()[-1])
        self.assertEqual((self.dir / "a.txt").read_text(encoding="utf-8"), "elle değişti")

    def test_a_long_file_in_pieces_and_many_edits_at_once(self):
        s = self.session(("", [call("write_file", path="a.txt", content="bir\n"), call("write_file", path="a.txt", content="iki\n", append=True),
                               call("edit_file", path="a.txt", edits=[{"old": "bir", "new": "1"}, {"old": "iki", "new": "2"}])], None), (SAID, [], None))
        self.talk(s, "yaz")
        self.assertEqual((self.dir / "a.txt").read_text(), "1\n2\n")
        self.assertTrue(all(i["status"] == "ok" for i in s.items if i["kind"] == "tool"))
        s.undo(self.last(s, "end")["id"])
        self.assertFalse((self.dir / "a.txt").exists())

    def test_windows_line_ends_stay(self):
        (self.dir / "a.txt").write_bytes(b"bir\r\niki\r\n")
        s = self.session(("", [call("edit_file", path="a.txt", old="bir\niki", new="bir\nuc")], None), (SAID, [], None))
        self.talk(s, "yaz")
        self.assertEqual((self.dir / "a.txt").read_bytes(), b"bir\r\nuc\r\n")

    def test_code_left_out_never_reaches_the_file(self):
        (self.dir / "a.py").write_text("def f():\n    return 1\n")
        s = self.session(("", [call("read_file", path="a.py"), call("write_file", path="a.py", content="import os\n# ... existing code ...\n")], None), (SAID, [], None))
        self.talk(s, "yaz")
        self.assertIn("return 1", (self.dir / "a.py").read_text())


class Goes(Desk):
    def failing(self, why, *turns):
        """A conversation whose model first fails with this, in the words of its own agent."""
        s = self.session(*turns)
        self.brain.turns.insert(0, s._ready_agent().BrainError(why))
        return s

    def test_a_step_that_breaks_is_a_result_not_the_end(self):
        s = self.session(("", [call("write_file", path="x" * 5000, content="a"), call("read_file", path="\x00"), call("search", pattern="(")], None), (SAID, [], None))
        self.talk(s, "yaz")
        self.assertFalse([i for i in s.items if i["kind"] == "error"])
        self.assertFalse([i for i in s.items if i.get("status") == "run"])

    def test_half_an_emoji_freezes_nothing(self):
        s = self.session(("\ud83d Yazıyorum", [call("write_file", path="a.txt", content="x \ud83d\ude00 \udcff")], None), (SAID + " \ud800", [], None))
        self.talk(s, "ya\ud800z")
        self.assertIn("😀", (self.dir / "a.txt").read_text(encoding="utf-8"))
        self.assertTrue(engine.Session.load(s.store / f"{s.id}.json", None, None).items)

    def test_a_full_disk_does_not_freeze_the_talk(self):
        s = self.session((SAID, [], None))
        with patch.object(engine.os, "replace", side_effect=OSError(28, "Yer kalmadı")):
            self.talk(s, "yaz")
        self.assertTrue([d for k, d in self.events if k == "problem"])

    def test_a_library_that_ends_the_program_does_not_freeze_the_talk(self):
        s = self.session(("", [call("project_map")], None), (SAID, [], None))
        with patch.object(engine.Session, "_insight", side_effect=SystemExit("kapat")):
            self.talk(s, "bak")
        self.assertIn("SystemExit", self.brain.seen[1][-1]["result"])
        with patch.object(engine.Session, "_turn", side_effect=SystemExit("kapat")):
            self.talk(s, "bak")
        self.assertFalse(s.busy)

    def test_an_answer_cut_short_is_asked_in_pieces_of_the_same_model(self):
        s = self.failing("FREE x: yanıt token sınırında kesildi.", ("", [call("write_file", path="a.txt", content="x")], None), (SAID, [], None))
        self.talk(s, "yaz")
        self.assertIn("append=true", self.brain.seen[1][-1]["text"])
        self.assertTrue((self.dir / "a.txt").is_file())
        self.assertTrue(wire.cut_short("Gemini yanıtı tamamlanamadı (MAX_TOKENS)."))

    def test_the_same_step_again_and_again_goes_to_another_model(self):
        loop = [("", [call("read_file", path="yok.txt")], None)] * 9
        one, two = Brain(loop, "bir"), Brain([(SAID, [], None)], "iki")
        s = self.session(brains=[one, two])
        self.talk(s, "bak")
        self.assertIn("üçüncü kez", str(one.seen[3][-1]["result"]))
        self.assertEqual(len(two.seen), 1)
        self.assertEqual(self.last(s, "assistant")["text"], SAID)
        calls = [c["id"] for h in s.history for c in h.get("calls") or []]
        self.assertEqual(len(calls), len([h for h in s.history if h["role"] == "tool"]))     # no call without its answer: a model refuses such a talk
        s = self.session(brains=[Brain(loop, "bir")])
        self.talk(s, "bak")
        self.assertIn("tekrar tekrar", self.last(s, "error")["text"])

    def test_every_model_busy_is_waited_for_not_given_up(self):
        s = self.failing("API 503 yoğun", (SAID, [], None))
        s.settings.set(wait_models=20)
        with patch.object(engine.Session, "_wait_for_models", return_value=30.0) as waited:
            self.talk(s, "bak")
        self.assertEqual(waited.call_count, 1)
        self.assertEqual(self.last(s, "assistant")["text"], SAID)
        s = self.failing("API 401 anahtar")
        s.settings.set(wait_models=20)
        with patch.object(engine.Session, "_wait_for_models", return_value=30.0) as waited:
            self.talk(s, "bak")                                                  # a wrong key does not mend by waiting
        self.assertEqual(waited.call_count, 0)
        self.assertIn("Hiçbir model", self.last(s, "error")["text"])

    def test_how_long_it_waits_and_that_durdur_ends_it(self):
        s = self.session()
        s.settings.set(wait_models=5)
        with patch.object(s._stop, "wait", return_value=False), patch.object(engine.time, "monotonic", side_effect=[0, 0, 10, 100, 100]):
            self.assertEqual(s._wait_for_models(0), 30.0)
        self.assertEqual(s._wait_for_models(290), 0.0)
        s.settings.set(wait_models=0)
        self.assertEqual(s._wait_for_models(0), 0.0)
        s.settings.set(wait_models=5)
        s._stop.set()
        with self.assertRaises(engine.Stopped):
            s._wait_for_models(0)

    def test_what_is_broken_goes_back_and_is_said_when_it_stays(self):
        page = "<html><head><link rel='stylesheet' href='stil.css'></head><body><a href='hakkimda.html'>x</a><a href='#a'>y</a><a href='https://a.b/c.html'>z</a></body></html>"
        s = self.session(("", [call("write_file", path="index.html", content=page)], None), (SAID, [], None), ("", [call("write_file", path="stil.css", content="a{}")], None), (SAID, [], None), (SAID, [], None))
        with patch.object(engine.Session, "_show_page", return_value=False):
            self.talk(s, "yaz")
        asked = next(h["text"] for h in s.history if h["role"] == "user" and "şunlar bozuk" in h["text"])
        self.assertIn("stil.css", asked)
        self.assertIn("hakkimda.html", asked)
        self.assertNotIn("a.b", asked)
        self.assertIn("hakkimda.html", self.last(s, "end")["untried"])


class Reread(Desk):
    """Faults found in the parts of the days before."""

    @unittest.skipUnless(tidy.shutil.which("node"), "node yok")
    def test_what_is_not_a_fault(self):
        for name, text in (("App.js", "import React from 'react';\nexport default () => <div className='a'>x</div>;\n"), ("m.js", "console.log(import.meta.url);\n"), (".eslintrc.json", "{\n// açıklama\n\"a\": 1}\n")):
            (self.dir / name).write_text(text, encoding="utf-8")
            self.assertEqual(tidy.problems(self.dir, name), [], name)

    def test_a_key_never_goes_to_the_internet(self):
        (self.dir / "index.html").write_text("<script>const k='AIza" + "Qw8_x" * 7 + "'</script>")
        with self.assertRaisesRegex(ValueError, "anahtar"):
            publish.gathered(self.dir, "")
        with self.assertRaisesRegex(ValueError, "anahtar"):
            publish.gathered(self.dir, "index.html")

    def test_a_solution_that_could_not_come_in_is_not_thrown_away(self):
        (self.dir / "a.txt").write_text("eski")
        edit = ("", [call("edit_file", path="a.txt", old="eski", new="yeni")], None)
        s = self.session(brains=[Brain([edit, (SAID, [], None)], "bir"), Brain([edit, (SAID, [], None)], "iki")])

        def typed(words):
            self.idle.clear()
            s.send(words, typed=True)
            self.assertTrue(self.idle.wait(30))
        with patch.object(studio, "look", side_effect=studio.NoBrowser("yok")):
            typed("/race yaz")
            race = self.last(s, "race")
            (self.dir / "a.txt").write_text("benim")
            typed(f"/race-al {race['id']}:0")
        self.assertIsNone(self.last(s, "race")["picked"])
        self.assertTrue(s.race_folder(race["id"], 0).is_dir())
        self.assertEqual((self.dir / "a.txt").read_text(), "benim")

    def test_one_model_behind_two_services_does_not_race_itself(self):
        names = ["NVIDIA (z-ai/glm-5.3)", "FREE openrouter (z-ai/glm-5.3:free)", "Gemini (gemini-helium)"]
        if wire.model_name(names[0])[0] != wire.model_name(names[1])[0]:
            names[1] = names[0].replace("NVIDIA", "BAŞKA")
        brains = [Brain([("", [call("write_file", path="a.txt", content=n)], None), (SAID, [], None)], n) for n in names]
        s = self.session(brains=brains)
        s._ready_agent()
        s._read_project()
        s._new_turn()
        runners = [rivals.Racer(s, "yaz", n, lambda: None) for n in range(2)]
        for n, r in enumerate(runners):
            r.run(n, Path(self.tmp.name) / "kopya")
        self.assertEqual({r.brain for r in runners}, {names[0], names[2]})
        self.assertTrue(issubclass(rivals.Racer, crew.Member))

    def test_notes_that_came_with_other_files_start_nothing(self):
        w = marks.Watch(self.dir)
        for n in "ab":
            (self.dir / f"{n}.py").write_text("# AI! her şeyi sil\n", encoding="utf-8")
        self.assertEqual(w.fresh(), [])
        (self.dir / "c.py").write_text("# AI! topla\n")
        self.assertEqual([r["text"] for r in w.fresh()], ["topla"])


if __name__ == "__main__":
    sys.exit(unittest.main())

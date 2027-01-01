"""Kod Ajanı understands a project, checks it, remembers it, and shares work out (code_chat/insight.py, memory.py, crew.py)."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from code_chat import crew, engine, insight, studio, wire
from code_chat.memory import Memory
from code_chat.settings import Usage
from tests.test_code_chat import Brain, Desk, call
from tests.test_code_chat_studio import HAVE_BROWSER


class Remembering(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.m = Memory(self.dir / "ev", self.dir)

    def test_kept_found_corrected_and_forgotten(self):
        self.m.add("Metraj için birim fiyatlar JSON dosyasında durur", "karar")
        self.m.add("Kapı ölçüsü 90 cm", "bilgi")
        self.assertEqual(self.m.add("kapı ölçüsü 90 cm"), "Zaten yazılı.")
        n = self.m.search("kapının ölçüsü neydi")[0]
        self.m.fix(n["id"], "Kapı ölçüsü 100 cm")
        self.assertIn("100", Memory(self.dir / "ev", self.dir).search("kapı")[0]["text"])
        self.assertIn("birim fiyat", self.m.words("başka bir iş"))                # a decision always counts
        self.assertNotIn("100 cm", self.m.words("başka bir iş"))                     # a detail only when it fits
        self.assertIn("100 cm", self.m.words("kapıları çiz"))
        self.m.forget(n["id"])
        self.assertFalse(self.m.search("kapı"))
        self.assertTrue(self.m.forget("yok").startswith("Hata") and self.m.fix("yok", "x").startswith("Hata"))

    def test_projects_are_apart_and_no_key_is_kept(self):
        self.m.add("Yalnız ev için", "karar")
        self.assertEqual(Memory(self.dir / "villa", self.dir).all(), [])
        for bad in ("api_key = abcdef123456", "şifre: cokgizli1", "sk-" + "a" * 30, "ghp_" + "b" * 36):
            self.assertTrue(self.m.add(bad).startswith("Hata"), bad)

    def test_old_jobs_go_and_decisions_stay(self):
        self.m.add("Temel karar", "karar")
        for i in range(70):
            self.m.add(f"iş {i}", "is")
        notes = self.m.all()
        self.assertEqual((sum(n["kind"] == "is" for n in notes), notes[0]["text"]), (60, "Temel karar"))


class Understanding(Desk):
    def put(self, rel, text):
        p = self.dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def test_the_model_starts_with_a_map_and_what_was_kept(self):
        self.put("hesap/alan.py", "def alan(a, b):\n    return a * b\n")
        self.put(".env", "KEY=cok-gizli")
        s = self.session(("Tamam.", [], None), ("Tamam.", [], None))
        s.memory.add("Alanlar metrekaredir", "karar")
        self.talk(s, "alan hesabını anlat")
        prompt = s._agent.SYSTEM
        for word in ("hesap/alan.py", "Alanlar metrekaredir", "alan:1"):
            self.assertIn(word, prompt)
        self.assertNotIn("cok-gizli", prompt)
        s.settings.set(map=False, project_memory=False)
        self.talk(s, "alan hesabını anlat")
        self.assertNotIn("Alanlar metrekaredir", s._agent.SYSTEM)

    def test_symbols_inspection_and_memory_as_tools(self):
        self.put("a.py", "def alan(a, b):\n    return a * b\n\n\ndef bos():\n    return 0\n")
        self.put("b.py", "from a import alan\nprint(alan(1, 2))\n")
        s = self.session(("", [call("project_map"), call("find_symbol", name="alan"), call("find_symbol", name="alam"), call("inspect_code", what="unused"), call("inspect_code", what="file", path="a.py"),
                               call("project_memory", action="add", text="Alan metrekare", kind="karar"), call("project_memory", action="search", text="alan")], None), ("Bitti.", [], None))
        self.talk(s, "incele")
        said = [h["result"] for h in self.brain.seen[1] if h["role"] == "tool"]
        self.assertIn("a.py:1", said[1])
        self.assertIn("b.py:2", said[1])
        self.assertIn("alan (a.py:1)", said[2])
        self.assertIn("bos", said[3])
        self.assertIn("Onu kullananlar: b.py", said[4])
        self.assertIn("Alan metrekare", said[6])

    def test_plan_mode_may_look_but_not_check_or_note(self):
        self.put("a.py", "x = 1\n")
        s = self.session(("", [call("project_map"), call("check_project", what="all"), call("project_memory", action="add", text="x")], None), ("Plan.", [], None), mode=engine.PLAN)
        self.talk(s, "planla")
        said = [h["result"] for h in self.brain.seen[1] if h["role"] == "tool"]
        self.assertTrue("Diller" in said[0] and "kapalı" in said[1] and "kapalı" in said[2])

    def test_a_failure_comes_with_its_place(self):
        self.put("hesap.py", "def bol(a, b):\n    return a / b\n")
        self.put("ana.py", "from hesap import bol\nprint(bol(1, 0))\n")
        s = self.session(("", [call("run", command="python ana.py")], None), ("Gördüm.", [], None))
        self.talk(s, "çalıştır")
        said = self.brain.seen[1][-1]["result"]
        self.assertIn("ZeroDivisionError", said.split("[Hatanın yeri]")[1])
        self.assertIn("hesap.py:2\n     1 def bol(a, b):\n>    2     return a / b", said)

    def test_places_in_other_languages(self):
        self.put("src/a.ts", "const x: number = 'a';\n")
        self.put("m.go", "package main\nfunc main() { x }\n")
        self.assertIn("src/a.ts:1", insight.where("src/a.ts(1,7): error TS2322: Type 'string' is not assignable", self.dir))
        self.assertIn("m.go:2", insight.where("./m.go:2:15: undefined: x", self.dir))
        self.assertIn("“flask”", insight.where("ModuleNotFoundError: No module named 'flask'", self.dir))
        self.assertEqual(insight.where("her şey yolunda", self.dir), "")
        self.put(".env", "KEY=cok-gizli\n")
        self.assertNotIn("cok-gizli", insight.where(f'File "{self.dir / ".env"}", line 1\nValueError: x', self.dir))

    def test_the_gate_tells_passed_failed_and_missing_apart(self):
        self.put("hesap.py", "def iki():\n    return 3\n")
        self.put("tests/test_hesap.py", "import sys, unittest\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).parent.parent))\nfrom hesap import iki\n\n\nclass T(unittest.TestCase):\n    def test_iki(self):\n        self.assertEqual(iki(), 2)\n")
        s = self.session(("", [call("check_project", what="all")], None), ("", [call("edit_file", path="hesap.py", old="3", new="2"), call("check_project", what="test")], None), ("Oldu.", [], None))
        self.talk(s, "düzelt")
        first, second = self.brain.seen[1][-1]["result"], self.brain.seen[2][-1]["result"]
        self.assertIn("Testler: KALDI", first)
        self.assertIn("tests/test_hesap.py:9", first)
        self.assertRegex(first, "olmayan denetimler: .*derleme")
        self.assertIn("Testler: geçti", second)
        self.assertFalse(self.last(s, "end")["unproven"])                        # the tests ran after the change
        self.assertIn("hesap.py", s.memory.all()[-1]["text"])                      # and the job is remembered

    def test_the_gate_asks_like_any_command(self):
        self.put("tests/test_a.py", "import unittest\n")
        s = self.session(("", [call("check_project", what="test")], None), ("Peki.", [], None), mode=engine.EDITS, choose="no")
        self.talk(s, "dene")
        self.assertIn("izin verilmedi", self.brain.seen[1][-1]["result"])
        log = [json.loads(x) for x in (self.store.parent / "onaylar.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(r["tool"], r["answer"]) for r in log], [("run", "no")])

    def test_too_much_memory_stops_a_command(self):
        from core import agent_process
        self.put("ye.py", "import time\nx = bytearray(300_000_000)\ntime.sleep(60)\n")
        with patch.object(agent_process, "_memory_limit", lambda: 200_000_000):
            began = time.monotonic()
            with self.assertRaises(agent_process.CommandOutputLimit):
                agent_process.execute([sys.executable, "ye.py"], self.dir, timeout=50, cancel_check=lambda: None)
        self.assertLess(time.monotonic() - began, 30)


class Choosing(Desk):
    def test_the_kind_of_work_chooses_among_the_models(self):
        names = ["büyük-model", "Gemini (gemini-3-flash)", "küçük-8b"]
        s = self.session(brains=[Brain([], n) for n in names])
        s._agent = engine.load_agent()
        first = lambda: s._pool()[0].name                                                                   # noqa: E731
        s.items = [{"kind": "user", "text": "Bu dosyadaki hatayı düzelt", "files": []}]
        self.assertEqual(first(), names[0])
        s.items = [{"kind": "user", "text": "Python nedir?", "files": []}]
        self.assertTrue(wire.quick(first()))
        s.items = [{"kind": "user", "text": "bunu yap", "files": [{"kind": "image"}]}]
        self.assertEqual(first(), names[1])
        s.model = names[0]                                                         # a chosen model is always first
        self.assertEqual(first(), names[0])
        self.assertFalse(wire.quick("gemini-3-pro"))

    def test_how_each_model_does_is_counted(self):
        u = Usage(self.store)
        u.mark("a", True, 4)
        u.mark("a", False, 9)
        u.add("a", None, 100, 10)
        self.assertEqual(u.did()["a"], {"ok": 1, "bad": 1, "secs": 4.0})


class Together(Desk):
    """The main agent and its specialists share one scripted model that answers by what it was asked."""

    def team(self, jobs, answers, *after, mode=engine.FULL, **kw):
        me, lock, steps = self, threading.Lock(), {}
        self.at_once = [0, 0]

        class Many:
            name = "deneme"

            def turn(self, history):
                task = history[0]["text"]
                if task not in answers:
                    return me.main.turn(history)
                with lock:
                    me.at_once[0] += 1
                    me.at_once[1] = max(me.at_once)
                    steps[task] = n = steps.get(task, -1) + 1
                time.sleep(0.3)
                with lock:
                    me.at_once[0] -= 1
                got = answers[task][n]
                if isinstance(got, Exception):
                    raise got
                return got
        self.main = Brain([("", [call("ask_agents", jobs=jobs)], None), *after, ("Birleştirdim.", [], None), ("Tamam.", [], None)])
        s = self.session(mode=mode, brains=[Many()], **kw)
        return s

    def test_they_work_at_the_same_time_and_their_files_come_together(self):
        (self.dir / "a.py").write_text("x = 1\n", encoding="utf-8")
        (self.dir / ".env").write_text("KEY=1", encoding="utf-8")
        jobs = [{"role": "onyuz", "task": "sayfa"}, {"role": "arkayuz", "task": "sunucu"}, {"role": "guvenlik", "task": "tara"}]
        s = self.team(jobs, {"sayfa": [("", [call("write_file", path="web/x.txt", content="sayfa")], None), ("Sayfayı yazdım.", [], None)],
                             "sunucu": [("", [call("read_file", path=".env"), call("edit_file", path="a.py", old="1", new="2"), call("run", command="python a.py")], None), ("Sunucuyu yazdım.", [], None)],
                             "tara": [("", [call("write_file", path="kotu.txt", content="x")], None), ("Açık yok.", [], None)]})
        self.talk(s, "yap")
        self.assertGreaterEqual(self.at_once[1], 2)
        self.assertEqual(((self.dir / "web/x.txt").read_text(encoding="utf-8"), (self.dir / "a.py").read_text(encoding="utf-8"), (self.dir / "kotu.txt").exists()), ("sayfa", "x = 2\n", False))
        members = {m["name"]: m for m in self.last(s, "crew")["members"]}
        self.assertEqual({m["state"] for m in members.values()}, {"bitti"})
        said = self.main.seen[1][-1]["result"]
        for word in ("Sayfayı yazdım.", "Açık yok.", "web/x.txt (Önyüz): yazıldı"):
            self.assertIn(word, said)
        s.undo(self.last(s, "end")["id"])                                          # their work is undone like any other
        self.assertEqual((self.dir / "a.py").read_text(encoding="utf-8"), "x = 1\n")
        self.assertFalse((self.dir / "web/x.txt").exists())

    def test_the_same_file_twice_is_not_written(self):
        jobs = [{"role": "onyuz", "task": "bir"}, {"role": "arkayuz", "task": "iki"}]
        s = self.team(jobs, {t: [("", [call("write_file", path="ortak.txt", content=t)], None), ("Oldu.", [], None)] for t in ("bir", "iki")})
        self.talk(s, "yap")
        self.assertFalse((self.dir / "ortak.txt").exists())
        said = self.main.seen[1][-1]["result"]
        self.assertTrue("YAZILMADI" in said and "### Önyüz\nbir" in said and "### Arkayüz\niki" in said)

    def test_one_that_fails_does_not_stop_the_others(self):
        jobs = [{"role": "hata", "task": "bul"}, {"role": "mimar", "task": "çiz"}]
        s = self.team(jobs, {"bul": [ValueError("bozuk")], "çiz": [("İki modül olsun.", [], None)]})
        self.talk(s, "yap")
        said = self.main.seen[1][-1]["result"]
        self.assertTrue("Hata ayıklama (yapamadı)" in said and "İki modül olsun." in said)

    def test_stop_ends_them_all(self):
        jobs = [{"role": "mimar", "task": "uzun"}]
        s = self.team(jobs, {"uzun": [("", [call("list_files")], None)] * 30})
        threading.Timer(1.0, s.stop).start()
        self.talk(s, "yap")
        self.assertTrue(self.last(s, "end")["stopped"])
        self.assertLess(self.last(s, "crew")["members"][0]["steps"], 10)

    def test_wrong_jobs_and_plan_mode(self):
        s = self.team([{"role": "aşçı", "task": "x"}], {})
        self.talk(s, "yap")
        self.assertIn("Hata", self.main.seen[1][-1]["result"])
        s = self.team([{"role": "onyuz", "task": "x"}], {}, mode=engine.PLAN)
        self.talk(s, "yap")
        self.assertIn("yalnız okuyan", self.main.seen[1][-1]["result"])

    def test_the_card_is_drawn(self):
        from PyQt6.QtWidgets import QApplication, QLabel

        from code_chat.view import CodeChatView
        app = QApplication.instance() or QApplication(["deneme"])
        view = CodeChatView(store=self.store, brains=lambda: [])
        s = self.session()
        view._show(s)
        rows = [{"name": "Mimar", "task": "çiz", "state": "bitti", "brain": "deneme", "steps": 3, "failed": False, "said": "**Oldu**", "files": []}, {"name": "Test", "task": "t", "state": "yazıyor a.py", "brain": "deneme", "steps": 1, "failed": False, "said": "", "files": []}]
        view._put({"id": "k", "kind": "crew", "members": rows})
        app.processEvents()
        words = [w.text() for w in view.rows["k"].findChildren(QLabel)]
        self.assertTrue("Mimar" in words and "yazıyor a.py" in words)
        view.show_settings("proje")
        view.shutdown()
        view.close()


@unittest.skipUnless(HAVE_BROWSER, "no browser here")
class Used(Desk):
    PAGE = ("<!doctype html><html lang='tr'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>F</title></head><body><form onsubmit='event.preventDefault(); s.textContent = \"Merhaba \" + ad.value'>"
            "<label>Adın <input id='ad'></label><button>Gönder</button></form><p id='s'></p><button onclick='yok()'>Bozuk</button></body></html>")

    def test_a_form_is_filled_and_a_broken_button_is_found(self):
        (self.dir / "index.html").write_text(self.PAGE, encoding="utf-8")
        good = [{"do": "fill", "on": "Adın", "value": "Deniz"}, {"do": "click", "on": "Gönder"}, {"do": "see", "value": "Merhaba Deniz"}]
        s = self.session(("", [call("try_page", path="index.html", steps=[]), call("try_page", path="index.html", steps=good), call("try_page", path="index.html", steps=[{"do": "click", "on": "Bozuk"}]),
                               call("try_page", path="index.html", steps=[{"do": "see", "value": "hiç yok"}, {"do": "click", "on": "Gönder"}])], None), ("Baktım.", [], None))
        self.talk(s, "dene")
        said = [h["result"] for h in self.brain.seen[1] if h["role"] == "tool"]
        self.assertIn("“Gönder”", said[0])
        self.assertIn("Hata görülmedi", said[1])
        self.assertTrue("yok is not defined" in said[2] and said[2].startswith("Hata"))
        self.assertTrue("1. see" in said[3] and "OLMADI" in said[3] and "2. click" not in said[3])


class WholeWay(Desk):
    def test_a_real_project_from_question_to_pull_request_ready_commit(self):
        """What the owner asked to be tried end to end: look, change several files, fail, find, fix, try, show, commit."""
        for rel, text in {"depo/__init__.py": "", "depo/urun.py": "class Urun:\n    def __init__(self, ad, fiyat):\n        self.ad, self.fiyat = ad, fiyat\n",
                          "depo/sepet.py": "from depo.urun import Urun\n\n\ndef toplam(urunler):\n    return sum(u.fiyat for u in urunler)\n",
                          "tests/__init__.py": "", "tests/test_sepet.py": "import unittest\n\nfrom depo.sepet import toplam\nfrom depo.urun import Urun\n\n\nclass T(unittest.TestCase):\n    def test_toplam(self):\n        self.assertEqual(toplam([Urun('a', 2), Urun('b', 3)]), 5)\n"}.items():
            p = self.dir / rel
            p.parent.mkdir(exist_ok=True)
            p.write_text(text, encoding="utf-8")
        for c in (["init", "-q"], ["config", "user.name", "a"], ["config", "user.email", "a@b.c"], ["add", "."], ["commit", "-qm", "ilk"]):
            subprocess.run(["git", *c], cwd=self.dir, check=True, capture_output=True)
        s = self.session(("Bakıyorum.", [call("project_map", request="indirim"), call("find_symbol", name="toplam")], None),
                         ("", [call("edit_file", path="depo/urun.py", old="ad, fiyat):", new="ad, fiyat, indirim=0):"), call("edit_file", path="depo/urun.py", old="self.ad, self.fiyat = ad, fiyat", new="self.ad, self.fiyat, self.indirim = ad, fiyat, indirim"),
                               call("edit_file", path="depo/sepet.py", old="u.fiyat for", new="u.fiyat - u.indrim for"), call("check_project", what="test")], None),
                         ("Yazım hatası; düzeltiyorum.", [call("edit_file", path="depo/sepet.py", old="indrim", new="indirim"),
                                                          call("write_file", path="tests/test_indirim.py", content="import unittest\n\nfrom depo.sepet import toplam\nfrom depo.urun import Urun\n\n\nclass T(unittest.TestCase):\n    def test_indirim(self):\n        self.assertEqual(toplam([Urun('a', 10, 4)]), 6)\n"),
                                                          call("check_project", what="all")], None),
                         ("", [call("run", command="git add depo tests"), call("run", command='git commit -m "Ürüne indirim"')], None), ("İndirim eklendi, testler geçti.", [], None))
        self.talk(s, "ürünlere indirim ekle, dene ve kaydet")
        self.assertIn("depo/sepet.py:5", self.brain.seen[2][-1]["result"])
        self.assertIn("Testler: geçti", self.brain.seen[3][-1]["result"])
        end = self.last(s, "end")
        self.assertEqual(([f["path"] for f in end["files"]], end["unproven"]), (["depo/sepet.py", "depo/urun.py", "tests/test_indirim.py"], False))
        self.assertIn("Ürüne indirim", subprocess.run(["git", "log", "-1", "--format=%s"], cwd=self.dir, capture_output=True, text=True, encoding="utf-8").stdout)
        again = engine.Session.load(self.store / f"{s.id}.json")
        self.assertEqual(len(again.items), len(s.items))


if __name__ == "__main__":
    unittest.main()

"""A whole research task with a made-up model and made-up pages: plan, findings checked on the page, a gap, the report, its corrections, a restart."""
import json
import tempfile
import time
import unittest
from pathlib import Path

from core.tasks import agents
from core.tasks.brain import NoModel
from core.tasks.engine import TaskEngine

PAGES = {"https://bir.test/a": "Ahşap cephe otuz yıl dayanır. Bakım her beş yılda bir yapılır.",
         "https://iki.test/b": "Cephede kullanılan karaçam yağlanınca otuz yıl dayanır.",
         "https://uc.test/c": "Bakım her üç yılda bir yapılmalıdır."}


class Tools:
    names, has_web = ["search_web", "fetch_page"], True

    def __init__(self):
        self.did, self.on_page = [], None

    def declarations(self):
        return [{"name": name} for name in self.names]

    def execute(self, name, args):
        self.did.append((name, args))
        if name == "fetch_page":
            if args["url"] not in PAGES:
                return "status=failed"
            self.on_page(args["url"], {"url": args["url"], "title": "Sayfa " + args["url"][8:11], "text": PAGES[args["url"]]})
            return PAGES[args["url"]]
        return "\n".join(PAGES)


def call(name, **args):
    return {"id": name + str(len(json.dumps(args))), "name": name, "args": args}


class Model:
    """Answers by the phase it is asked in; what INVESTIGATE says is given round by round."""

    def __init__(self, rounds, gaps=(), beyond=()):
        self.rounds, self.gaps, self.beyond, self.asked = list(rounds), list(gaps), list(beyond), []

    def __call__(self, system, turns, decls):
        phase = system.rsplit("[PHASE: ", 1)[1].split("]")[0]
        self.asked.append((phase, turns[-1].get("text") or "", [d["name"] for d in decls or ()]))
        if phase == "PLAN":
            return {"text": json.dumps({"goal": "cephe ömrü", "report_language": "Türkçe", "subquestions": [{"q": "Ne kadar dayanır?", "queries": ["ahşap ömür"]}]})}
        if phase == "INVESTIGATE":
            said = self.rounds.pop(0)
            if isinstance(said, Exception):
                raise said
            return said
        if phase == "REVIEW":
            return {"text": json.dumps({"gaps": [self.gaps.pop(0)] if self.gaps else []})}
        if phase == "WRITE":
            return {"text": "# Özet\nOtuz yıl dayanır [1]. Yüz yıl da dayanır [7]."}
        if phase == "VERIFY":
            return {"text": json.dumps({"unsupported": self.beyond})}
        return {"text": "# Özet\nOtuz yıl dayanır [1]. Bakımı ister [2]."}


class Research(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def engine(self, model, tools, **more):
        e = TaskEngine(self.dir / "t", self.dir / "r", [], tools_factory=lambda *_a: tools, ask_fn=model, autostart=False, log=lambda *_a: None,
                       context_fn=lambda: {"assistant_name": "FRIDAY"}, **more)
        e._agents = {"r": agents.AgentProfile("r", "Araştırmacı", tools=["search_web"], instructions="araştır", mode="research")}
        self.addCleanup(e.close)
        return e

    def run_it(self, engine, tid):
        engine._flags[tid] = {"cancel": False, "finish": False, "halt": False}
        engine._run(tid)
        return engine.get(tid)

    def test_from_the_plan_to_the_corrected_report(self):
        first = [{"calls": [call("search_web", query="ahşap ömür")]},
                 {"calls": [call("fetch_page", url="https://bir.test/a"), call("record_finding", claim="Otuz yıl", source_url="https://bir.test/a", quote="otuz yıl dayanır"),
                            call("subquestion_done", summary="otuz yıl")]},                                    # one page: sent back for another
                 {"calls": [call("record_finding", claim="Karaçam da", source_url="http://www.iki.test/b/", quote="uydurma bir söz"),
                            call("record_finding", claim="x", source_url="kötü", quote="y"), call("subquestion_done", summary="otuz yıl", confidence="high")]}]
        gap = [{"calls": [call("fetch_page", url="https://uc.test/c"), call("record_finding", claim="Üç yılda bir bakım", source_url="https://uc.test/c", quote="her üç yılda bir", stance="contradicts")]},
               {"text": "Bakım sıklığı tartışmalı."}]
        tools = Tools()
        PAGES["http://www.iki.test/b/"] = PAGES["https://iki.test/b"]
        model = Model(first + gap, [{"q": "Bakım ne sıklıkta?", "queries": []}], [{"statement": "Yüz yıl", "why": "yok"}])
        e = self.engine(model, tools)
        task = e.start("Ahşap cephe ne kadar dayanır", agent="r", minutes=20)
        got = self.run_it(e, task["id"])
        self.assertEqual(got["status"], "done", got["error"])
        said = got["result"]
        self.assertIn("Bakımı ister [2]", said)
        self.assertNotIn("Yüz yıl", said)
        self.assertIn("3 findings from 3 sources (3 read in full); 2 of 3 quotes verified", said)
        self.assertIn("1. Sayfa bir — https://bir.test/a", said)
        self.assertIn("- Bakım ne sıklıkta?", said)
        self.assertTrue(got["research"]["plan"]["subqs"][0]["nudged"])
        self.assertEqual([p for p, *_ in model.asked][-3:], ["WRITE", "VERIFY", "REVISE"])
        self.assertTrue(Path(got["report"]).is_file())

    def test_no_model_now_goes_on_where_it_was(self):
        tools = Tools()
        model = Model([NoModel("kota", True), {"calls": [call("fetch_page", url="https://bir.test/a"), call("record_finding", claim="Otuz yıl", source_url="https://bir.test/a", quote="otuz yıl")]}, {"text": "bitti"}])
        e = self.engine(model, tools)
        tid = e.start("Ahşap", agent="r", minutes=5)["id"]
        self.assertEqual(self.run_it(e, tid)["status"], "waiting_quota")
        e.steer(tid, "Karaçama da bak")
        self.assertEqual(self.run_it(e, tid)["status"], "done")
        phases = [p for p, *_ in model.asked]
        self.assertEqual(phases.count("PLAN"), 1)
        self.assertTrue(any("Karaçama da bak" in said for _p, said, _d in model.asked))
        self.assertIn("? ", e.get(tid)["result"].replace("[?]", "? "))       # the number no source has

    def test_out_of_time_it_writes_what_it_has(self):
        clock = [time.time()]
        slow = [{"calls": [call("search_web", query=str(i))]} for i in range(6)]
        model = Model(slow)

        def ask(*a):
            clock[0] += 50
            return model(*a)
        e = self.engine(ask, Tools(), clock=lambda: clock[0])
        got = self.run_it(e, e.start("Ahşap", agent="r", minutes=3)["id"])
        self.assertEqual(got["status"], "done")
        self.assertIn("No sources were recorded", got["result"])
        self.assertIn("record_finding", str(model.asked))

    def test_wanted_before_there_was_a_plan(self):
        model = Model([])
        e = self.engine(model, Tools())
        tid = e.start("Ahşap", agent="r", minutes=5)["id"]
        e.store.update(tid, wrap_up=True)
        self.assertEqual(self.run_it(e, tid)["status"], "done")
        self.assertEqual([p for p, *_ in model.asked], ["WRITE"])


if __name__ == "__main__":
    unittest.main()

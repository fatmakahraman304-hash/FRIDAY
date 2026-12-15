"""GPT-6 Astra and Claude Opus as FRIDAY's coding agent and thinking engine."""
import json
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from core import friday_agent as ja


def call(name, **args):
    return {"id": "c0", "name": name, "args": args}


class Recorder:
    def __init__(self, *responses):
        self.responses, self.requests = list(responses), []

    def __call__(self, url, body, headers, timeout=180):
        self.requests.append((url, json.loads(json.dumps(body)), headers, timeout))
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class Astra(unittest.TestCase):
    def test_request_and_tool_call_round_trip(self):
        out1 = [{"type": "reasoning", "id": "rs_1", "summary": []},
                {"type": "function_call", "id": "fc_1", "call_id": "call_A", "name": "read_file",
                 "arguments": '{"path": "app.py"}'}]
        rec = Recorder({"status": "completed", "output": out1},
                       {"status": "completed", "output": [{"type": "message", "content": [
                           {"type": "output_text", "text": "Tamam"}]}]})
        brain = ja.AstraBrain("sk-test", effort="xhigh")
        with patch.object(ja, "_http_json", rec):
            text, calls, raw = brain.turn([{"role": "user", "text": "görev"}])
            self.assertEqual(calls, [{"id": "call_A", "name": "read_file", "args": {"path": "app.py"}}])
            history = [{"role": "user", "text": "görev"},
                       {"role": "assistant", "text": text, "calls": calls, "raw_openai": raw},
                       {"role": "tool", "id": "call_A", "name": "read_file", "result": "1: print()"}]
            text2, calls2, _ = brain.turn(history)
        url, body, headers, timeout = rec.requests[0]
        self.assertEqual(url, "https://api.openai.com/v1/responses")
        self.assertEqual(body["model"], "gpt-6-astra")
        self.assertEqual(body["reasoning"], {"effort": "xhigh"})
        self.assertNotIn("temperature", body)
        self.assertEqual(headers["Authorization"], "Bearer sk-test")
        self.assertEqual(body["tools"][0]["type"], "function")
        self.assertEqual(body["tools"][0]["parameters"]["type"], "object")
        self.assertGreaterEqual(timeout, 600)
        second = rec.requests[1][1]["input"]
        self.assertEqual(second[1:3], out1)                    # reasoning + call passed back unchanged
        self.assertEqual(second[3], {"type": "function_call_output", "call_id": "call_A", "output": "1: print()"})
        self.assertEqual((text2, calls2), ("Tamam", []))

    def test_history_from_another_brain_gets_unique_ids(self):
        brain = ja.AstraBrain("k")
        history = [{"role": "user", "text": "x"},
                   {"role": "assistant", "text": "", "calls": [call("list_files")]},
                   {"role": "tool", "id": "c0", "name": "list_files", "result": "a"},
                   {"role": "assistant", "text": "", "calls": [call("read_file", path="a")]},
                   {"role": "tool", "id": "c0", "name": "read_file", "result": "b"}]
        items = brain._input(history)
        calls = [i["call_id"] for i in items if i.get("type") == "function_call"]
        outs = [i["call_id"] for i in items if i.get("type") == "function_call_output"]
        self.assertEqual(len(set(calls)), 2)
        self.assertEqual(calls, outs)

    def test_failures_are_brain_errors_without_secrets(self):
        brain = ja.AstraBrain("sk-secret")
        for response, word in (({"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}}, "max_output"),
                               ({"output": []}, "boş"),
                               ({"output": [{"type": "function_call", "call_id": "x", "name": "run", "arguments": "{bad"}]}, "bozuk")):
            with patch.object(ja, "_http_json", Recorder(response)), self.assertRaisesRegex(ja.BrainError, word):
                brain.turn([{"role": "user", "text": "x"}])
        err = ja.BrainError('401 {"error": {"message": "Incorrect API key provided"}}')
        with patch.object(ja, "_http_json", Recorder(err)), self.assertRaises(ja.BrainError) as ctx:
            brain.turn([{"role": "user", "text": "x"}])
        self.assertIn("401", str(ctx.exception))
        self.assertIn("Incorrect API key", str(ctx.exception))
        self.assertNotIn("sk-secret", str(ctx.exception))


class Claude(unittest.TestCase):
    def test_request_thinking_and_tool_results(self):
        content = [{"type": "thinking", "thinking": "plan…", "signature": "sig"},
                   {"type": "tool_use", "id": "toolu_1", "name": "run", "input": {"command": "pytest"}}]
        rec = Recorder({"stop_reason": "tool_use", "content": content},
                       {"stop_reason": "end_turn", "content": [{"type": "text", "text": "bitti"}]})
        brain = ja.ClaudeBrain("ak-test")
        with patch.object(ja, "_http_json", rec):
            _t, calls, raw = brain.turn([{"role": "user", "text": "görev"}])
            history = [{"role": "user", "text": "görev"},
                       {"role": "assistant", "text": "", "calls": calls, "raw_claude": raw},
                       {"role": "tool", "id": "toolu_1", "name": "run", "result": "ok"},
                       {"role": "user", "text": "devam"}]
            text2, _c, _r = brain.turn(history)
        url, body, headers, _ = rec.requests[0]
        self.assertEqual(url, "https://api.anthropic.com/v1/messages")
        self.assertEqual(body["model"], "claude-opus-5-5")
        self.assertEqual(body["thinking"], {"type": "adaptive"})
        self.assertEqual(body["output_config"], {"effort": "high"})
        self.assertEqual(headers["anthropic-version"], "2023-06-01")
        self.assertIn("input_schema", body["tools"][0])
        msgs = rec.requests[1][1]["messages"]
        self.assertEqual([m["role"] for m in msgs], ["user", "assistant", "user"])
        self.assertEqual(msgs[1]["content"], content)          # thinking + signature unchanged
        self.assertEqual(msgs[2]["content"][0], {"type": "tool_result", "tool_use_id": "toolu_1", "content": "ok"})
        self.assertEqual(msgs[2]["content"][1]["text"], "devam")  # merged, never two user turns in a row
        self.assertEqual(text2, "bitti")

    def test_cut_off_answer_is_not_success(self):
        with patch.object(ja, "_http_json", Recorder({"stop_reason": "max_tokens", "content": [{"type": "text", "text": "ya"}]})), \
             self.assertRaisesRegex(ja.BrainError, "max_tokens"):
            ja.ClaudeBrain("k").turn([{"role": "user", "text": "x"}])


class Selection(unittest.TestCase):
    def test_frontier_first_in_the_users_order(self):
        cfg = {"openai_api_key": "sk", "anthropic_api_key": "ak", "frontier_effort": "max"}
        with patch.dict("os.environ", {}, clear=False):
            names = [type(b).__name__ for b in ja.frontier_brains(cfg)]
            self.assertEqual(names, ["AstraBrain", "ClaudeBrain"])
            self.assertEqual([type(b).__name__ for b in ja.frontier_brains(dict(cfg, frontier_first="anthropic"))],
                             ["ClaudeBrain", "AstraBrain"])
            self.assertEqual(ja.frontier_brains(dict(cfg, use_frontier=False)), [])
            self.assertEqual(ja.frontier_brains(cfg)[0].effort, "max")
        with patch.object(ja, "_settings", return_value=cfg), \
             patch("core.nvidia_account.api_key", return_value=""), \
             patch.object(ja, "_gemini_key", return_value=""), \
             patch("core.free_models.enabled", return_value=False):
            self.assertEqual([b.name for b in ja.brains()][:1], ["OpenAI gpt-6-astra"])
            self.assertTrue(ja.available())

    def test_free_by_default_even_with_keys_in_the_environment(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY": "sk-other-program", "ANTHROPIC_API_KEY": "ak-x"}):
            self.assertEqual(ja.frontier_brains({}), [])
            self.assertEqual(ja.frontier_keys({}), {"openai": "", "anthropic": ""})


class Scripted:
    name = "test"

    def __init__(self, turns):
        self.turns, self.seen = list(turns), []

    def turn(self, history):
        self.seen.append([dict(h) for h in history])
        return self.turns.pop(0)


class PlanAndReview(unittest.TestCase):
    def test_agent_plans_reviews_its_diff_and_is_asked_to_once(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "notes.txt").write_text("eski\n", encoding="utf-8")
            brain = Scripted([
                ("", [call("plan", steps=["Dosyayı güncelle", "Gözden geçir"])], None),
                ("", [call("edit_file", path="notes.txt", old="eski", new="yeni")], None),
                ("", [call("finish", summary="bitti")], None),                    # nudged to review
                ("", [call("review_changes")], None),
                ("", [call("finish", summary="Gözden geçirildi, bitti.")], None),
            ])
            logs = []
            out = ja.run(Path(d), "notu güncelle", log=logs.append, brain_list=[brain])
        self.assertEqual(out, "Gözden geçirildi, bitti.")
        nudge = [h for h in brain.seen[3] if h["role"] == "tool"][-1]["result"]
        self.assertIn("review_changes", nudge)
        diff = [h for h in brain.seen[4] if h["role"] == "tool"][-1]["result"]
        self.assertIn("-eski", diff)
        self.assertIn("+yeni", diff)
        self.assertTrue(any("Plan (0/2)" in m for m in logs))

    def test_review_without_changes(self):
        with tempfile.TemporaryDirectory() as d:
            ws = ja.Workspace(Path(d), log=lambda m: None)
            self.assertIn("henüz", ws.t_review_changes())
            ws.t_write_file("yeni.py", "x = 1\n")
            self.assertIn("+x = 1", ws.t_review_changes())
            self.assertIn("/dev/null", ws.t_review_changes())
            self.assertIn("boş", ws.t_plan([]))


class ThinkingLadder(unittest.TestCase):
    def test_smart_questions_go_to_frontier_first_and_fall_back(self):
        from core import gemini
        seen = []

        def generate(model, contents, config=None):
            seen.append(model)
            return types.SimpleNamespace(candidates=[types.SimpleNamespace(content=types.SimpleNamespace(parts=[1]))],
                                         text="gemini cevabı")
        fake = types.SimpleNamespace(models=types.SimpleNamespace(generate_content=generate))
        common = [patch.object(gemini, "client", return_value=fake),
                  patch.object(gemini, "api_key", return_value="g"),
                  patch.object(gemini, "_provider_rungs", return_value=()),
                  patch.object(gemini, "usable_rungs", lambda ladder: [m for m in ladder if m != gemini.LIVE]),
                  patch("core.free_models.enabled", return_value=False),
                  patch("core.frontier.rungs", return_value=("frontier:openai",))]
        for p in common:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in common])
        with patch("core.frontier.complete", return_value="Astra cevabı") as comp:
            self.assertEqual(gemini.call("zor soru", tier=gemini.SMART).text, "Astra cevabı")
            comp.assert_called_once()
            self.assertEqual(gemini.call("kısa karar", tier=gemini.FAST).text, "gemini cevabı")
        with patch("core.frontier.complete", side_effect=RuntimeError("401 invalid api key")):
            self.assertEqual(gemini.call("zor soru 2", tier=gemini.SMART).text, "gemini cevabı")


class OpenAICompat(unittest.TestCase):
    def test_reasoning_models_get_no_temperature(self):
        from providers.llm_openai import _openai_reasoning_model
        self.assertTrue(_openai_reasoning_model("https://api.openai.com/v1", "gpt-6-astra"))
        self.assertTrue(_openai_reasoning_model("https://api.openai.com/v1", "o3"))
        self.assertFalse(_openai_reasoning_model("https://api.openai.com/v1", "gpt-4o"))
        self.assertFalse(_openai_reasoning_model("http://127.0.0.1:11434/v1", "gpt-6-astra"))


if __name__ == "__main__":
    unittest.main()


class FrontierAnswers(unittest.TestCase):
    CFG = {"openai_api_key": "sk", "anthropic_api_key": "ak"}

    def test_complete_both_providers(self):
        from core import frontier
        rec = Recorder({"status": "completed", "output": [{"type": "reasoning"}, {"type": "message", "content": [
                           {"type": "output_text", "text": "Astra der ki"}]}]},
                       {"stop_reason": "end_turn", "content": [{"type": "thinking", "thinking": "…"},
                                                               {"type": "text", "text": "Claude der ki"}]})
        with patch.object(ja, "_http_json", rec):
            self.assertEqual(frontier.complete("frontier:openai", ["a", "b"], "kural", cfg=self.CFG), "Astra der ki")
            self.assertEqual(frontier.complete("frontier:anthropic", "soru", cfg=self.CFG), "Claude der ki")
        astra, claude = rec.requests[0][1], rec.requests[1][1]
        self.assertEqual(astra["input"], "a\n\nb")
        self.assertIn("kural", astra["instructions"])
        self.assertEqual(astra["reasoning"]["effort"], "medium")
        self.assertEqual(claude["messages"], [{"role": "user", "content": "soru"}])
        self.assertEqual(frontier.rungs(self.CFG), ("frontier:openai", "frontier:anthropic"))
        self.assertEqual(frontier.rungs(dict(self.CFG, frontier_for_thinking=False)), ())

    def test_check_reports_each_model_plainly(self):
        from core import frontier
        rec = Recorder({"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": "Hazır"}]}]},
                       ja.BrainError('401 {"error": {"type": "authentication_error"}}'))
        with patch.object(ja, "_settings", return_value=self.CFG), patch.object(ja, "_http_json", rec):
            ok, msg = frontier.check()
        self.assertFalse(ok)
        self.assertIn("gpt-6-astra ✓", msg)
        self.assertIn("claude-opus-5-5 ✕ anahtar geçersiz", msg)
        self.assertEqual(rec.requests[0][1]["reasoning"]["effort"], "low")


class SecondOpinion(unittest.TestCase):
    def test_a_second_model_reviews_before_finish(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "calc.txt").write_text("a\n", encoding="utf-8")
            main = Scripted([
                ("", [call("edit_file", path="calc.txt", old="a", new="b")], None),
                ("", [call("review_changes")], None),
                ("", [call("finish", summary="ilk")], None),          # second opinion finds a bug
                ("", [call("edit_file", path="calc.txt", old="b", new="c")], None),
                ("", [call("review_changes")], None),
                ("", [call("finish", summary="düzeltildi")], None),
            ])
            reviewer = Scripted([("- 'b' yanlış, görev 'c' istiyor", [], None)])
            reviewer.name = "ikinci"
            logs = []
            out = ja.run(Path(d), "harfi c yap", log=logs.append, brain_list=[main, reviewer])
            self.assertEqual(out, "düzeltildi")
            self.assertEqual((Path(d) / "calc.txt").read_text(encoding="utf-8"), "c\n")
        asked = reviewer.seen[0][0]["text"]
        self.assertIn("harfi c yap", asked)
        self.assertIn("+b", asked)
        fed_back = [h for h in main.seen[3] if h["role"] == "tool"][-1]["result"]
        self.assertIn("görev 'c' istiyor", fed_back)
        self.assertTrue(any("İkinci görüş sorun buldu" in m for m in logs))

    def test_clean_review_and_failures_never_block(self):
        clean = Scripted([("SORUN YOK.", [], None)])
        self.assertEqual(ja.second_opinion(clean, "g", "+x"), "")

        class Broken:
            name = "x"

            def turn(self, history):
                raise ja.BrainError("429")
        self.assertEqual(ja.second_opinion(Broken(), "g", "+x"), "")
        self.assertEqual(ja.second_opinion(None, "g", "+x"), "")
        self.assertEqual(ja.second_opinion(clean, "g", ""), "")

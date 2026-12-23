"""MCP: what may be started, what reaches a site, how a bad server is met."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from core import mcp_client as mcp
from core.trials import _kit, _mcp_fake


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)
        p = patch.object(mcp, "_path", lambda: self.tmp / "mcp.json")
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(mcp.close_all)

    def program(self, code):
        f = self.tmp / "sunucu.py"
        f.write_text(code, encoding="utf-8")
        return mcp.spec(sys.executable, [str(f)])


class Spec(Base):
    def test_refused_before_it_is_ever_shown(self):
        for bad in (dict(command="cmd", args=["/c", "dir"]), dict(command="C:/Windows/System32/PowerShell.exe"), dict(command="npx", args=["a&calc"]),
                    dict(command="npx", args=["%PATH%"]), dict(command="npx", args=['a"b']), dict(command="npx", args=["a\nb"]), dict(command=""),
                    dict(url="http://example.com/mcp"), dict(command="npx", env=["TOKEN=deger"])):
            with self.assertRaises(mcp.McpError, msg=str(bad)):
                mcp.spec(**bad)

    def test_the_question_shows_everything_that_will_run(self):
        text = mcp.shown(mcp.spec("npx", ["-y", "paket@1.2.3", "C:/Users/a"], env=["GITHUB_TOKEN"]))
        for part in ("npx -y paket@1.2.3 C:/Users/a", "GITHUB_TOKEN"):
            self.assertIn(part, text)

    def test_no_mode_answers_for_the_owner(self):
        from core import confirm, full_authority
        ran = []
        with patch.object(full_authority, "enabled", return_value=True), patch.object(mcp, "approve", lambda *a: ran.append(a) or []), \
                patch.object(confirm, "_show_cb", None):
            _kit.use("mcp_servers", {"action": "add", "server": "x", "command": "npx", "args": "[]"})
        self.assertEqual(ran, [])


class Bad(Base):
    def test_a_program_that_closes_at_once(self):
        with self.assertRaisesRegex(mcp.McpError, "kapandı"):
            mcp.approve("x", self.program("raise SystemExit(1)"))
        self.assertEqual((mcp.load(), mcp._open), ({}, {}))

    def test_a_program_that_never_answers_is_given_up_and_closed(self):
        line = mcp.Program(self.program("import time\ntime.sleep(60)"))
        proc = line.proc
        t = time.monotonic()
        with self.assertRaisesRegex(mcp.McpError, "cevap gelmedi"):
            line.ask("tools/list", {}, timeout=.5)
        self.assertLess(time.monotonic() - t, 5)
        line.close()
        self.assertIsNotNone(proc.poll())

    def test_a_server_that_asks_us_gets_a_no_and_the_answer_still_comes(self):
        line = mcp.Program(self.program(
            "import json,sys\nm=json.loads(sys.stdin.readline())\nprint(json.dumps({'jsonrpc':'2.0','id':9,'method':'sampling/createMessage'}),flush=True)\n"
            "no=json.loads(sys.stdin.readline())\nprint(json.dumps({'jsonrpc':'2.0','id':m['id'],'result':{'code':no['error']['code']}}),flush=True)\n"))
        self.addCleanup(line.close)
        self.assertEqual(line.ask("x", {}, timeout=15), {"code": -32601})

    def test_a_missing_program_and_a_missing_variable_are_named(self):
        with self.assertRaisesRegex(mcp.McpError, "kurulu değil"):
            mcp.connect(mcp.spec("boyle-bir-program-yok"))
        with self.assertRaisesRegex(mcp.McpError, "OLMAYAN_X"):
            mcp.connect(mcp.spec(sys.executable, ["-V"], env=["OLMAYAN_X"]))

    def test_the_idle_program_is_closed(self):
        about = self.tmp / "t.txt"
        about.write_text("a", encoding="utf-8")
        mcp.approve("h", mcp.spec(sys.executable, [_mcp_fake.__file__, "new", str(about)]))
        proc = mcp._open["h"].proc
        mcp._open["h"].used -= mcp.IDLE + 1
        with patch.object(mcp.time, "sleep"):
            mcp._sweep()
        self.assertEqual(mcp._open, {})
        self.assertIsNotNone(proc.poll())


class Site(Base):
    def talk(self, kind, events):
        def answer(_method, _path, body, headers):
            msg = json.loads(body)
            got = _mcp_fake.answer(msg, kind, "tarif")
            if got is None:
                return 202, ""
            if events:
                return 200, ': yorum\n\ndata: {"jsonrpc":"2.0","method":"notifications/progress"}\n\n' + f"event: message\ndata: {json.dumps(got)}\n\n", "text/event-stream"
            return 200, got
        with _kit.server(answer) as (url, seen), patch("core.tasks.web.check_url", lambda u: u):
            s = {"url": url + "/mcp"}
            mcp.approve("site", s)
            said = mcp.call("site", "topla", {"a": 1, "b": 1})
        return said, seen

    def test_both_protocols_with_plain_and_streamed_answers(self):
        for kind in ("new", "old"):
            for events in (False, True):
                with self.subTest(kind=kind, events=events):
                    said, seen = self.talk(kind, events)
                    self.assertIn("Toplam 2", said)
                    head = {k.lower(): v for k, v in seen[-1][3].items()}
                    self.assertEqual(head["mcp-protocol-version"], "2026-07-28" if kind == "new" else "2025-06-18")
                    self.assertEqual(head.get("mcp-name"), "topla" if kind == "new" else None)

    def test_the_home_network_is_not_reached(self):
        with self.assertRaisesRegex(mcp.McpError, "ev ağı"):
            mcp.connect(mcp.spec(url="https://127.0.0.1/mcp"))

    def test_a_site_that_wants_a_sign_in_says_so(self):
        with _kit.server(lambda *_a: (401, "")) as (url, _), patch("core.tasks.web.check_url", lambda u: u):
            with self.assertRaisesRegex(mcp.McpError, "giriş istiyor"):
                mcp.connect({"url": url})


class Trusted(Base):
    def test_money_secrets_and_deletion_are_asked_even_of_a_trusted_tool(self):
        for tool, about, ask in (("create_payment", "", 1), ("createRefund", "", 1), ("run", "Places an order at the shop", 1), ("get_token", "", 1),
                                 ("delete_file", "", 1), ("search_docs", "Finds a page", 0), ("bookmark_list", "", 0)):
            with self.subTest(tool=tool):
                mcp._save({"s": {"spec": {"command": "x", "args": [], "env": []}, "tools": {tool: {"mark": "", "description": about, "schema": {}, "trusted": True}}}})
                with _kit.approve(False) as asked, patch.object(mcp, "call", return_value="") as call:
                    _kit.use("mcp_servers", {"action": "call", "server": "s", "tool": tool, "arguments": '{"amount": 5}'})
                self.assertEqual((len(asked), call.called), (ask, not ask))


if __name__ == "__main__":
    unittest.main()

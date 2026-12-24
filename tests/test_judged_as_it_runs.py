"""What the checks look at and what the tool gets are the same words, whatever shape the model sent them in."""
import asyncio
import contextlib
import io
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import hold
from core.action_loader import coerce_parameters, discover_actions, not_numbers
from core.plugin_loader import discover_plugins

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = {"type": "OBJECT", "properties": {
    "path": {"type": "STRING"}, "confirm": {"type": "BOOLEAN"}, "names": {"type": "ARRAY", "items": {"type": "STRING"}},
    "steps": {"type": "ARRAY", "items": {"type": "OBJECT"}}, "count": {"type": "INTEGER"}}}


class JudgedAsItRuns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with contextlib.redirect_stdout(io.StringIO()):
            cls.actions = discover_actions(ROOT / "actions")
            cls.plugins = discover_plugins(ROOT / "plugins", cls.actions.names())

    def call(self, name, args):
        import main
        live = main.FridayLive.__new__(main.FridayLive)
        live.ui, live._last_user_at, live._last_user_text = mock.MagicMock(muted=False), float("-inf"), ""
        live._action_registry, live._plugin_registry = self.actions, self.plugins
        asked, ran = [], []
        with mock.patch.object(main.confirm_gate, "request", lambda key, title, detail, run: asked.append(title) or "soruldu"), \
                mock.patch.object(type(self.plugins), "run", lambda *a, **k: ran.append(a[1:]) or "ok"):
            asyncio.run(live._execute_tool_inner(SimpleNamespace(id="1", name=name, args=args)))
        return asked, ran

    def test_a_deletion_in_an_odd_shape_is_still_asked(self):
        for name, args in (("todo_list", {"action": ["clear"]}), ("protocol", {"action": ["delete"], "name": "film"}),
                           ("routines", {"action": ["remove"], "name": "sabah"}), ("todo_list", {"action": "clear"})):
            with self.subTest(name=name, args=args):
                asked, ran = self.call(name, args)
                self.assertEqual((len(asked), ran), (1, []))

    def test_the_hold_sees_the_cleaned_words(self):
        seen = []
        with mock.patch.object(hold, "refuse", lambda name, args=None: seen.append(args) or "held"):
            self.plugins.run("todo_list", {"action": ["clear"], "item": None})
            self.actions.run("file_controller", {"action": ["delete"], "path": 5})
        self.assertEqual(seen, [{"action": "clear"}, {"action": "delete", "path": "5"}])

    def test_what_cannot_be_put_right_is_sent_back_in_words(self):
        for args, part in (({"path": {"a": 1}}, "path"), ({"confirm": "belki"}, "true or false"), ({"names": [{"a": 1}]}, "list of texts"),
                           ({"steps": 3}, "list"), ({"count": "birkaç"}, "not a number"), ({"path": [["x", None]]}, "not a text")):
            with self.subTest(args):
                self.assertIn(part, not_numbers(coerce_parameters(args, SCHEMA), SCHEMA))

    def test_another_word_for_the_same_step(self):
        """"create" where a tool says "save"; with two that could be meant, or a destructive one in between, nothing is guessed."""
        def got(options, said, key="action"):
            return coerce_parameters({key: said}, {"properties": {key: {"type": "STRING", "description": options}}})[key]
        for options, said, want in (("run | list | save | delete", "create", "save"), ("run | list | save | delete", "start", "run"), ("on | off | status", "kapat", "off"),
                                    ("start | list | cancel", "stop", "cancel"), ("open | stop | close", "kapat", "kapat"), ("add | list | clear", "remove", "remove"),
                                    ("add | list | clear (sil: her şeyi)", "sil", "sil"), ("add | list", "bambaşka", "bambaşka")):
            with self.subTest(options + "/" + said):
                self.assertEqual(got(options, said), want)
        self.assertEqual(got("today | yesterday | week", "dün", "period"), "yesterday")
        self.assertEqual(got("today | yesterday | week", "delete", "period"), "delete")

    def test_what_can_be_put_right_goes_through(self):
        got = coerce_parameters({"confirm": 1, "names": ["a", None, 5], "steps": [{"a": 1}], "path": 7, "count": "3"}, SCHEMA)
        self.assertEqual(coerce_parameters({"count": "yirmi beş"}, SCHEMA), {"count": 25})               # said in words
        self.assertEqual(got, {"confirm": True, "names": ["a", "5"], "steps": [{"a": 1}], "path": "7", "count": 3})
        self.assertEqual(not_numbers(got, SCHEMA), "")
        self.assertEqual(coerce_parameters({"confirm": " "}, SCHEMA), {})

    def test_no_tool_answers_an_object_with_a_python_error(self):
        for registry, records in ((self.actions, self.actions._actions), (self.plugins, self.plugins._plugins)):
            for name, rec in records.items():
                props = (rec.parameters or {}).get("properties") or {}
                key = next((k for k, d in props.items() if str(d.get("type")).upper() == "STRING"), None)
                if key:
                    with self.subTest(name):
                        self.assertIn("NOT EXECUTED", registry.run(name, {key: {"a": 1}}))


if __name__ == "__main__":
    unittest.main()

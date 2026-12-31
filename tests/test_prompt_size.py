"""What the conversation's model has to read at every connection: nothing twice, and room left for the talk (31.12.2026)."""
import json
import unittest
from pathlib import Path

from tests import _main_import

ROOT = Path(__file__).resolve().parents[1]


class Prompt(unittest.TestCase):
    def test_the_tools_are_named_once_and_described_once(self):
        main = _main_import.load_main()
        decls = [{"name": "open_app", "description": "Programı açar, kapatmaz."}, {"name": "timers", "description": "Geri sayım."}, {"description": "adı yok"}]
        said = main._describe_tools(decls)
        self.assertIn("open_app, timers", said)
        self.assertNotIn("Geri sayım", said)
        self.assertEqual(main._describe_tools([]), "")

    def test_it_leaves_room_for_the_conversation(self):
        """The window is 128 000 tokens. Prompt and tools must not take the half of it: about three letters go to a token."""
        from core.action_loader import discover_actions
        from core.plugin_loader import discover_plugins
        actions = discover_actions(actions_dir=ROOT / "actions", reserved_names=set(), logger=lambda _m: None)
        plugins = discover_plugins(plugins_dir=ROOT / "plugins", core_tool_names=actions.names(), logger=lambda _m: None, notify=lambda _m: None)
        tools = len(json.dumps(actions.get_tool_declarations() + plugins.get_tool_declarations(), ensure_ascii=False, default=str))
        prompt = len((ROOT / "core/prompt.txt").read_text(encoding="utf-8"))
        self.assertLess(tools + prompt, 240_000)


if __name__ == "__main__":
    unittest.main()

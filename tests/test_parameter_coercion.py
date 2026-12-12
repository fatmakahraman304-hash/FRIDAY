import unittest
from core.action_loader import ActionRegistry, ActionRecord, coerce_parameters

SCHEMA = {"type": "OBJECT", "properties": {
    "action": {"type": "STRING"}, "count": {"type": "INTEGER"},
    "ratio": {"type": "NUMBER"}, "loud": {"type": "BOOLEAN"}, "tags": {"type": "ARRAY"}}}


class Coerce(unittest.TestCase):
    def test_none_dropped_so_defaults_apply(self):
        self.assertEqual(coerce_parameters({"action": None, "count": 2}, SCHEMA), {"count": 2})

    def test_types_follow_schema(self):
        got = coerce_parameters({"action": 5, "count": "7", "ratio": "0,5", "loud": "evet",
                                 "tags": ["a"], "extra": 1}, SCHEMA)
        self.assertEqual(got, {"action": "5", "count": 7, "ratio": 0.5, "loud": True,
                               "tags": ["a"], "extra": 1})

    def test_list_joined_for_string_and_bad_input(self):
        self.assertEqual(coerce_parameters({"action": ["open", "file"]}, SCHEMA)["action"], "open file")
        self.assertEqual(coerce_parameters(None, SCHEMA), {})
        self.assertEqual(coerce_parameters({"action": {"x": 1}}, SCHEMA), {"action": {"x": 1}})

    def test_registry_handler_never_sees_none(self):
        seen = {}

        def handler(parameters):
            seen.update(parameters)
            return parameters.get("action", "play").lower()
        reg = ActionRegistry({"t": ActionRecord(name="t", description="d", parameters=SCHEMA,
                                                handler=handler, valid=True)}, lambda m: None)
        self.assertNotIn("failed", reg.run("t", {"action": None}))
        self.assertEqual(seen, {})
        self.assertNotIn("failed", reg.run("t", {"action": 3}))


if __name__ == "__main__":
    unittest.main()

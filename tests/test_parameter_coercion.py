import unittest
from core.action_loader import ActionRegistry, ActionRecord, coerce_parameters

SCHEMA = {"type": "OBJECT", "properties": {
    "action": {"type": "STRING"}, "count": {"type": "INTEGER"},
    "ratio": {"type": "NUMBER"}, "loud": {"type": "BOOLEAN"}, "tags": {"type": "ARRAY", "items": {"type": "STRING"}},
    "days": {"type": "ARRAY", "items": {"type": "INTEGER"}},
    "steps": {"type": "ARRAY", "items": {"type": "OBJECT"}}}}


class Coerce(unittest.TestCase):
    def test_none_dropped_so_defaults_apply(self):
        self.assertEqual(coerce_parameters({"action": None, "count": 2}, SCHEMA), {"count": 2})

    def test_types_follow_schema(self):
        got = coerce_parameters({"action": 5, "count": "7", "ratio": "0,5", "loud": "evet",
                                 "tags": ["a"], "extra": 1}, SCHEMA)
        self.assertEqual(got, {"action": "5", "count": 7, "ratio": 0.5, "loud": True,
                               "tags": ["a"], "extra": 1})

    def test_string_split_for_array(self):
        self.assertEqual(coerce_parameters({"tags": "iPhone 16, Galaxy S25"}, SCHEMA)["tags"],
                         ["iPhone 16", "Galaxy S25"])
        self.assertEqual(coerce_parameters({"tags": "Rust vs Go"}, SCHEMA)["tags"], ["Rust", "Go"])
        self.assertEqual(coerce_parameters({"tags": "tek"}, SCHEMA)["tags"], ["tek"])
        self.assertEqual(coerce_parameters({"days": "1, 3,5"}, SCHEMA)["days"], [1, 3, 5])
        self.assertEqual(coerce_parameters({"days": "pzt"}, SCHEMA)["days"], "pzt")
        self.assertEqual(coerce_parameters({"steps": '[{"a":1}]'}, SCHEMA)["steps"], '[{"a":1}]')

    def test_list_joined_for_string_and_bad_input(self):
        self.assertEqual(coerce_parameters({"action": ["open", "file"]}, SCHEMA)["action"], "open file")
        self.assertEqual(coerce_parameters(None, SCHEMA), {})
        self.assertEqual(coerce_parameters({"action": {"x": 1}}, SCHEMA), {"action": {"x": 1}})

    def test_a_field_that_wants_a_number_gets_one_or_the_tool_is_not_run(self):
        from core.action_loader import not_numbers
        for given, want in (("1.250,50", 1250.5), ("0,5", 0.5), ("-3", -3.0), ("7", 7.0), (2, 2)):
            clean = coerce_parameters({"ratio": given}, SCHEMA)
            self.assertEqual((clean["ratio"], not_numbers(clean, SCHEMA)), (want, ""), given)
        self.assertEqual(coerce_parameters({"ratio": " ", "count": ""}, SCHEMA), {})
        ran = []
        rec = ActionRecord(name="x", file="x.py", handler=lambda parameters: ran.append(1) or "ok", parameters=SCHEMA, valid=True)
        reg = ActionRegistry({"x": rec}, lambda *_a: None)
        for bad in ("iki saat", "nan", "inf", [], {"a": 1}, True, "2026-02-30"):
            for field in ("ratio", "count"):
                self.assertIn("is not a number", reg.run("x", {field: bad}), bad)
        self.assertEqual(ran, [])
        self.assertEqual((reg.run("x", {"ratio": "1,5"}), ran), ("ok", [1]))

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


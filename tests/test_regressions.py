"""Regression tests for startup and file-content validation bugs."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def _parse(relative_path):
    return ast.parse((ROOT / relative_path).read_text(encoding="utf-8"))


class RegressionTests(unittest.TestCase):
    def test_startup_never_calls_swallowed_before_definition(self):
        tree = _parse("main.py")
        helper = next(
            node for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "_swallowed"
        )
        calls = [
            node.lineno for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_swallowed"
        ]
        self.assertTrue(calls, "Expected _swallowed helper calls to remain covered.")
        self.assertTrue(
            all(line > helper.lineno for line in calls),
            "A startup path calls _swallowed before it is defined.",
        )

    def test_file_check_rejects_either_missing_expected_line(self):
        tree = _parse("core/function_tests.py")
        expected = {"FRIDAY dosya denemesi", "ikinci satır"}
        condition = next(
            node.test for node in ast.walk(tree)
            if isinstance(node, ast.If)
            and expected.issubset({
                value.value for value in ast.walk(node.test)
                if isinstance(value, ast.Constant) and isinstance(value.value, str)
            })
            and any(
                isinstance(value, ast.Name) and value.id == "read"
                for value in ast.walk(node.test)
            )
        )
        check = compile(ast.Expression(condition), "<file-test-condition>", "eval")
        self.assertTrue(eval(check, {}, {"read": "FRIDAY dosya denemesi"}))
        self.assertTrue(eval(check, {}, {"read": "ikinci satır"}))
        self.assertFalse(
            eval(check, {}, {"read": "FRIDAY dosya denemesi\nikinci satır"})
        )


if __name__ == "__main__":
    unittest.main()

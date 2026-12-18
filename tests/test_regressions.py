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

    def test_file_check_validates_creation_and_write_separately(self):
        tree = _parse("core/function_tests.py")
        t_files = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "t_files"
        )
        checks = {}
        for node in ast.walk(t_files):
            if not isinstance(node, ast.If):
                continue
            for value in ast.walk(node.test):
                if (
                    isinstance(value, ast.Compare)
                    and isinstance(value.left, ast.Constant)
                    and isinstance(value.left.value, str)
                    and value.ops
                    and isinstance(value.ops[0], ast.NotIn)
                    and value.comparators
                    and isinstance(value.comparators[0], ast.Name)
                ):
                    checks[value.comparators[0].id] = value.left.value
        self.assertEqual(
            checks,
            {
                "created_read": "FRIDAY dosya denemesi",
                "read": "ikinci satır",
            },
        )


if __name__ == "__main__":
    unittest.main()

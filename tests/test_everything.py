"""HER ŞEY, TEK TEK: what FRIDAY has is found in the code, so nothing new can be missing from the audit."""
import os
import re
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import audit_cover, everything, system_audit, trials


class Everything(unittest.TestCase):
    def test_all_of_it_is_in_the_audit_once(self):
        rows = [t for g, t, _f in system_audit.plan(components=False, devices=False, jobs=False) if g == system_audit.G_ALL]
        self.assertEqual(rows, [f"{kind} · {name}" for kind, name, _w, _t in everything.parts()])
        self.assertEqual(len(rows), len(set(rows)))
        self.assertGreater(len(rows), 300)
        for t in rows:
            self.assertIn(system_audit.area_of({"group": system_audit.G_ALL, "title": t}), system_audit.AREAS)

    def test_every_tool_and_everything_it_can_do_is_listed(self):
        listed = {re.search(r"\((\w+)\)$", name)[1]: what for kind, name, what, _t in everything.parts() if kind == "Araç"}
        self.assertEqual({t: ", ".join(acts) for t, acts in audit_cover.tools().items()}, listed)

    def test_a_new_tool_comes_in_by_itself(self):
        with mock.patch.object(audit_cover, "tools", return_value={"yepyeni": ["ac", "kapat"]}):
            self.assertIn("Araç · yepyeni (yepyeni)", [t for t, _f in everything.items()])

    def test_every_tool_has_a_name_people_understand(self):
        self.assertEqual([t for t in audit_cover.tools() if everything.tool_name(t) == t], [], "give it a name in everything.NAMES")

    def test_the_phones_tools_and_sheets_are_the_pages_own(self):
        from core.trials import phone
        self.assertEqual(set(everything.phone_tools()), phone.declared())
        self.assertEqual([t for t, what in everything.phone_tools().items() if not what], [])
        web = "".join(p.read_text(encoding="utf-8") for p in (everything.ROOT / "web").glob("*.js")) + (everything.ROOT / "web" / "index.html").read_text(encoding="utf-8")
        self.assertEqual(len(everything.phone_sheets()), len(re.findall(r"class(?:Name)? ?= ?['\"]sheet['\"]", web)))

    def test_every_trial_named_here_exists(self):
        named = {t for _k, _n, _w, t in everything.parts() if t not in ("", "*")}
        self.assertEqual(named - set(trials.load()), set())


class Rows(unittest.TestCase):
    """What a row says, from a run made up here."""

    def setUp(self):
        for patch in (mock.patch.object(everything, "_defined_only", return_value=False),
                      mock.patch.object(trials, "outcomes", return_value={trials.COVER: {"calls": [["isik", "ac"]], "web": {"web/app.js": {"a@1": True, "b@2": False}},
                                                                                         "code": {"core/x.py": ["bir"]}}})):
            patch.start()
            self.addCleanup(patch.stop)

    def test_what_nobody_tried_is_named_and_is_no_pass(self):
        with mock.patch.object(audit_cover, "tools", return_value={"isik": ["ac", "kapat"], "tek": []}):
            status, text, _fix = everything.tool_row("isik")
            self.assertEqual(status, "fail")
            self.assertIn("denenmeyen: kapat", text)
            self.assertEqual(everything.tool_row("tek")[0], "fail")

    def test_scripts(self):
        self.assertEqual(everything.script_row("web/app.js")[:2], ("ok", "1/2 işlev telefon denemelerinde çalıştı"))
        self.assertEqual(everything.script_row("web/yeni.js")[0], "fail")
        self.assertEqual(everything.script_row("web/sw.js")[0], "skip")

    def test_the_tests_count_too(self):
        from core import self_tests
        with mock.patch.object(audit_cover, "functions", return_value={"core/x.py": frozenset({"bir", "iki", "üç"})}), \
                mock.patch.object(self_tests, "reached", return_value={"core/x.py": ["iki"]}):
            text = everything.code_row("core")[1]
        self.assertIn("3 işlevin 2 tanesi denemelerde ve testlerde", text)
        self.assertIn("x.py 1", text)


if __name__ == "__main__":
    unittest.main()

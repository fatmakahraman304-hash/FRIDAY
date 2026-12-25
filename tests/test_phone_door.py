"""Windows' firewall and the phone at home (core/phone_door.py): the rules read the same whatever language Windows speaks."""
import os
import subprocess
import threading
import unittest
from unittest.mock import patch

from core import phone_door as pd

EXE = r"C:\Python313\pythonw.exe"
PORTS = (8000, 8001)


def rule(action="Block", more="", app=EXE, name="Python", active="TRUE", way="In"):
    return f"v2.31|Action={action}|Active={active}|Dir={way}|Protocol=6|{more}" + (f"App={app}|" if app else "") + f"Name={name}|"


def judge(*texts, here=("private",), programs=(EXE,)):
    return pd.judge([r for r in map(pd.parse, texts) if r], programs, EXE, PORTS, here)


class Reading(unittest.TestCase):
    def test_no_rule_means_closed_and_both_ports_mean_open(self):
        self.assertEqual(judge().kind, pd.CLOSED)
        self.assertEqual(judge(rule("Allow", "LPort=8000|", app="")).missing, (8001,))
        self.assertEqual(judge(rule("Allow", "LPort=8000|LPort=8001|", app="")).kind, pd.OPEN)
        self.assertEqual(judge(rule("Allow", "LPort2_10=7990-8010|", app="")).kind, pd.OPEN)
        self.assertEqual(judge(rule("Allow")).kind, pd.OPEN)

    def test_a_block_beats_every_opening(self):
        self.assertEqual(judge(rule("Allow", "LPort=8000|LPort=8001|", app=""), rule("Allow"), rule("Block")).kind, pd.BLOCKED)

    def test_a_rule_switched_off_going_out_or_for_something_else_is_not_one(self):
        opened = rule("Allow", "LPort=8000|LPort=8001|", app="")
        for text in (rule(active="FALSE"), rule(way="Out"), rule(app=r"C:\Other\python.exe"), "v2.31|", "", "bozuk"):
            with self.subTest(text):
                self.assertEqual(judge(opened, text), judge(opened))
        self.assertEqual(judge(rule("Allow", "Svc=Themes|", app="")).kind, pd.CLOSED)
        self.assertEqual(judge(rule("Allow", "", app="")).kind, pd.CLOSED)         # says neither which program nor which port

    def test_the_kind_of_network_counts(self):
        opened = rule("Allow", "LPort=8000|LPort=8001|", app="")
        self.assertEqual(judge(opened, rule("Block", "Profile=Public|")).kind, pd.OPEN)
        self.assertEqual(judge(opened, rule("Block", "Profile=Public|"), here=("public",)).kind, pd.BLOCKED)
        self.assertEqual(judge(opened, rule("Block", "Profile=Public|"), here=("private", "public")).kind, pd.BLOCKED)
        self.assertEqual(judge(rule("Allow", "Profile=Private|"), here=("private", "public")).kind, pd.CLOSED)
        self.assertEqual(judge(rule("Allow", "Profile=Private|Profile=Domain|")).kind, pd.OPEN)
        self.assertEqual(judge(opened, rule("Block", "Profile=Public|"), here=()).kind, pd.BLOCKED)      # not known: say the worse

    def test_the_path_is_the_same_path_however_it_is_written(self):
        self.assertEqual(judge(rule(app=r"c:\python313\.\PYTHONW.EXE")).kind, pd.BLOCKED)


class Repairing(unittest.TestCase):
    def test_blocks_go_first_and_only_this_pythons_own(self):
        state = judge(rule(name="Python"), rule(name="Python", app=r"C:\Other\python.exe"))
        lines = pd.commands(state, [EXE], PORTS)
        self.assertEqual(lines[0], f'advfirewall firewall delete rule name="Python" dir=in program="{EXE}"')
        self.assertNotIn("Other", " ".join(lines))
        self.assertTrue(all(any(f"localport={p}" in x for x in lines) for p in PORTS))

    def test_a_name_that_could_leave_its_quotes_is_not_run(self):
        for bad in ('x" & calc & "', "%COMSPEC%", "a\nb", "!x!", ""):
            with self.subTest(bad):
                state = pd.State(pd.BLOCKED, ((bad, EXE),))
                self.assertFalse([x for x in pd.commands(state, [EXE], PORTS) if "delete" in x and "program=" in x])

    def test_a_yes_that_changed_nothing_is_not_called_open(self):
        with patch.object(pd, "look", lambda _p: pd.State(pd.BLOCKED, (("Python", EXE),))), patch.object(pd, "last", None), patch("builtins.print"):
            self.assertEqual(pd.open_door(PORTS, ask=lambda _l: True).kind, pd.BLOCKED)

    def test_an_error_leaves_the_door_as_it_is_and_the_lock_free(self):
        def ask(_lines):
            raise OSError("olmadı")
        with patch.object(pd, "look", lambda _p: pd.State(pd.CLOSED, (), PORTS)), patch.object(pd, "last", None), patch("builtins.print"):
            self.assertEqual(pd.open_door(PORTS, ask=ask).kind, pd.CLOSED)
            self.assertFalse(pd._busy.locked())

    @unittest.skipIf(os.name == "nt", "başka sistemler için")
    def test_elsewhere_it_says_nothing(self):
        self.assertEqual(pd.look(PORTS).kind, pd.UNKNOWN)
        self.assertEqual(pd.words(pd.look(PORTS)), "")


class Window(unittest.TestCase):
    def test_a_warning_makes_the_window_taller_and_goes_when_the_door_opens(self):
        from PyQt6.QtWidgets import QApplication, QWidget
        app = QApplication.instance() or QApplication([])
        from gui.overlays import RemoteKeyOverlay
        home = QWidget()
        home.resize(900, 700)
        with patch.object(pd, "last", None):
            box = RemoteKeyOverlay("https://10.0.0.2:8001", "ABC123", "https://10.0.0.2:8001/x", parent=home)
            box.place()
            home.show()
            app.processEvents()
            usual = box.height()
            pd.last = pd.State(pd.BLOCKED, (("Python", EXE),))
            box._tick()
            app.processEvents()
            self.assertFalse(box._door_lbl.isHidden())
            self.assertGreater(box.height(), usual)
            self.assertLessEqual(box._qr_label.geometry().bottom(), box._door_lbl.geometry().top())      # the code stays readable
            pd.last = pd.State(pd.OPEN)
            box._tick()
            app.processEvents()
            self.assertTrue(box._door_lbl.isHidden())
            self.assertEqual(box.height(), usual)
        box._ctimer.stop()
        home.deleteLater()


@unittest.skipUnless(os.name == "nt", "gerçek Windows'ta")
class RealWindows(unittest.TestCase):
    def test_the_rules_of_this_computer_can_be_read(self):
        stored = pd._registry(pd.RULES + r"\FirewallRules")
        self.assertGreater(len([r for r in map(pd.parse, stored.values()) if r]), 20)
        self.assertIn(pd.look(PORTS).kind, (pd.OPEN, pd.CLOSED, pd.BLOCKED, pd.OFF))
        self.assertTrue(os.path.isfile(pd.running()))
        self.assertTrue(pd._networks() <= {"private", "public", "domain"})

    @unittest.skipUnless(os.environ.get("GITHUB_ACTIONS") == "true", "kimsenin bilgisayarının kurallarına denemede dokunulmaz")
    def test_a_real_block_is_found_and_put_right(self):
        name, ports = "Python Uygulaması ığüşöç", (48000, 48001)
        exe, netsh = pd.running(), pd._system("netsh.exe")

        def run(*a):
            return subprocess.run([netsh, "advfirewall", "firewall", *a], capture_output=True)

        def clean():
            for each in (name, pd.PROGRAM_RULE, *(pd.PORT_RULE.format(p) for p in ports)):
                run("delete", "rule", f"name={each}")
        self.addCleanup(clean)
        with patch.object(pd, "_on", lambda: True):
            for admin in (True, False):                          # straight, and through Windows' own question (this machine answers it itself)
                with self.subTest(administrator=admin), patch.object(pd, "_is_administrator", lambda a=admin: a):
                    self.assertEqual(run("add", "rule", f"name={name}", "dir=in", "action=block", f"program={exe}").returncode, 0)
                    before = pd.look(ports)
                    self.assertEqual(before.kind, pd.BLOCKED)
                    self.assertIn(name, [n for n, _ in before.blocks])
                    got = []
                    t = threading.Thread(target=lambda: got.append(pd.open_door(ports)), daemon=True)
                    t.start()
                    t.join(90)
                    self.assertTrue(got, "Windows sorusu cevap beklemede kaldı")
                    self.assertEqual(got[0].kind, pd.OPEN, got[0])
                    clean()


if __name__ == "__main__":
    unittest.main()

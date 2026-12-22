"""The version on the user's computer updates itself with ITS OWN updater. That one refuses when requirements.txt gains or
renames a package, so a change here can strand every installed copy: 'güncelle' would only answer that setup is needed."""
import unittest
from pathlib import Path

from core.app_updater import _needs_dependency_install

ROOT = Path(__file__).resolve().parent.parent
# the packages of the version in use (main, fcebc0f). Change this list only together with a decision that the owner runs
# setup.py by hand once, written down in docs/nihai/KARARLAR.md.
INSTALLED = ROOT / "tests" / "data" / "requirements_in_the_field.txt"


class FromTheField(unittest.TestCase):
    def test_the_installed_version_can_update_itself_to_this_one(self):
        old, new = INSTALLED.read_text(encoding="utf-8"), (ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.assertFalse(_needs_dependency_install(old, new), "the installed FRIDAY would refuse this update")

    def test_the_rule_does_refuse_a_renamed_package(self):
        old = INSTALLED.read_text(encoding="utf-8")
        self.assertTrue(_needs_dependency_install(old, old.replace("pynvml", "nvidia-ml-py")))


if __name__ == "__main__":
    unittest.main()

"""Window names are data, never executable shell source or log payloads."""
import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

from actions import computer_control as computer


class CommandBoundaries(unittest.TestCase):
    def test_windows_title_is_only_compared_with_the_open_windows(self):
        from core import appidentity, this_pc
        title = '\"); $(Write-Output private); #'
        with patch.object(computer, "_get_os", return_value="windows"), patch.object(computer.subprocess, "run") as run, \
             patch.object(this_pc, "_windows", return_value=[(5, title)]), patch.object(appidentity, "raise_window", return_value=True) as front:
            computer._focus_window(title)
        run.assert_not_called()
        front.assert_called_once_with(5)

    def test_mac_title_is_an_argument_not_applescript_source(self):
        title = 'x\"; do shell script \"echo unsafe\"'
        with patch.object(computer, "_get_os", return_value="mac"), \
             patch.object(computer.subprocess, "run", return_value=Mock(returncode=0)) as run, \
             patch.object(computer.time, "sleep"):
            computer._focus_window(title)
        command = run.call_args.args[0]
        self.assertNotIn(title, command[2])
        self.assertEqual(command[3], title)
        self.assertIn("item 1 of argv", command[2])

    def test_private_typed_text_is_not_printed_in_dispatch_log(self):
        output = io.StringIO()
        with redirect_stdout(output), patch.object(computer, "_type", return_value="requested"):
            computer._computer_control({"action": "type", "text": "synthetic-private-value"})
        self.assertNotIn("synthetic-private-value", output.getvalue())


    def test_missing_personal_field_is_not_replaced_with_invented_identity(self):
        with patch.object(computer, "_user_profile", return_value={}), patch.object(computer, "_random_data") as random:
            result = computer.computer_control({"action": "user_data", "field": "name"})
        random.assert_not_called()
        self.assertTrue(result.startswith("status=failed "))

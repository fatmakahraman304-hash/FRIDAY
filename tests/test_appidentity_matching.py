"""Which running program a spoken name means — the decision behind 'close X'."""
import types
import unittest
from unittest.mock import patch

from core import appidentity as ai


def proc(pid, name, exe=None):
    return types.SimpleNamespace(info={"pid": pid, "name": name, "exe": exe})


class Fold(unittest.TestCase):
    def test_spellings_meet(self):
        for a, b in (("Visual Studio Code", "visual-studio_code"), ("Café", "CAFE"),
                     ("Ünlü", "unlu"), ("Spotıfy", "spotify"), ("İnternet", "internet")):
            self.assertEqual(ai.fold(a), ai.fold(b), (a, b))
        self.assertEqual(ai.fold(None), "")

    def test_launcher_names(self):
        with patch.object(ai, "_OS", "Darwin"):
            self.assertEqual(ai.launcher_name("chrome"), "Google Chrome")
            self.assertEqual(ai.launcher_name("open google chrome please"), "Google Chrome")
        with patch.object(ai, "_OS", "Windows"):
            self.assertEqual(ai.launcher_name("edge"), "chrome")          # Edge is not used: Chrome opens
            self.assertEqual(ai.launcher_name("msedgewebview2"), "msedgewebview2")
            self.assertEqual(ai.launcher_name("BenimProgramım"), "BenimProgramım")
            self.assertEqual(ai.spelling_variants("edge"), ["edge", "chrome"])


class Scoring(unittest.TestCase):
    def test_ranks(self):
        self.assertEqual(ai._score("discord", "Discord.exe", []), ai._EXACT)
        self.assertEqual(ai._score("discord", "DiscordCanary.exe", []), ai._PREFIX)
        self.assertEqual(ai._score("spotifyi", "Spotify.exe", []), ai._PREFIX)   # "Spotify'ı"
        self.assertEqual(ai._score("studio", "AndroidStudio64.exe", []), ai._CONTAINS)
        self.assertEqual(ai._score("fatura", "EXCEL.EXE", ["Fatura.xlsx - Excel"]), ai._TITLE_ONLY)
        self.assertEqual(ai._score("ex", "EXCEL.EXE", []), 0)           # too short to guess with
        self.assertEqual(ai._score("ex", "ex.exe", []), ai._EXACT)


class Running(unittest.TestCase):
    def run_with(self, procs, spoken, include_self=False, chain=(), ours=()):
        fake = types.SimpleNamespace(process_iter=lambda attrs: procs)
        with patch.object(ai, "_PSUTIL", True), patch.object(ai, "psutil", fake), \
             patch.object(ai, "_ancestor_pids", return_value=set(chain)), \
             patch.object(ai, "self_exes", return_value=set(ours)), \
             patch.object(ai, "_windows_by_pid", return_value={2: ["Discord"]}), \
             patch.object(ai, "_own_stem", return_value="friday"):
            return ai.running(spoken, include_self=include_self)

    def test_best_first_window_wins_and_self_is_hidden(self):
        procs = [proc(1, "DiscordCanary.exe", "c:/d/canary.exe"), proc(2, "Discord.exe", "c:/d/discord.exe"),
                 proc(3, "Discord.exe", "c:/d/discord.exe"), proc(4, "friday.exe", None),
                 proc(5, "", None)]
        got = self.run_with(procs, "discord")
        self.assertEqual([m.pid for m in got], [2, 3, 1])     # the one with a window first
        self.assertEqual(self.run_with(procs, "friday"), [])
        mine = self.run_with(procs, "friday", include_self=True)
        self.assertTrue(mine and mine[0].is_self)

    def test_own_python_with_unreadable_path_is_never_a_target(self):
        procs = [proc(7, "python.exe", "c:/py/python.exe")]
        import os
        got = self.run_with(procs, "python", ours={os.path.normcase("c:/py/python.exe")})
        self.assertEqual(got, [])


if __name__ == "__main__":
    unittest.main()

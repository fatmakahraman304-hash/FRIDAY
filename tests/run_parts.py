"""FRIDAY's tests, all in one go or as one of several equal parts on different computers.

  python tests/run_parts.py                     every test, here
  python tests/run_parts.py --part 3 --of 8     the third of eight parts

Nothing is chosen by hand: every test unittest finds under tests/ is in exactly one part (tests/test_run_parts.py proves it), so
eight green parts say what one green run of all of them says. The tests of a class stay together, for they share what the class
set up (APART says which classes set nothing up). SECONDS holds how long the slow classes take on GitHub's Windows; it only spreads the work evenly. A class that is not
in it, or whose time has changed, is still run.
It lives in tests/ because core/testing.py knows a test run by that: then nothing opens the owner's Chrome.
"""
from __future__ import annotations

import argparse
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECONDS: dict[str, float] = {
    "test_trials.Runs": 173, "test_blender_arch.Buildings.test_user_merges_rooms_and_adds_a_pool": 109, "test_blender_request_path.RealPath": 106,
    "test_chrome_bridge.LiveTests": 102, "test_ui_tour.InterfaceTour": 94,
    "test_blender_arch.Buildings.test_new_building_pipeline_revises_the_plan": 92, "test_blender_brain.RealBlender": 78,
    "test_blender_live.LiveLink": 73, "test_blender_modern.ModernVilla": 59,
    "test_blender_arch.ShapedBuildings.test_l_house_with_terrace_and_curved_flat_block": 55,
    "test_blender_arch.ShapedBuildings.test_furniture_and_lights_stand_where_the_plans_draw_them": 43,
    "test_blender_arch.Buildings.test_house_with_hip_roof": 42, "test_blender_arch.Buildings.test_apartment_is_exact": 40,
    "test_blender_studio.BlenderWorkflow": 33, "test_arch_transform_blender.Real": 30, "test_gemini_web.ImageDownloadTests": 28,
    "test_gemini_web.ImitationPageTests": 28, "test_blender_world.WorldWorkflow": 25,
    "test_blender_arch.ShapedBuildings.test_furniture_the_model_placed_without_sides": 25, "test_web_chats.SendingToGemini": 24,
    "test_updated_hud.UpdatedHudTests": 23, "test_blender_arch.ShapedBuildings.test_site_with_parcel_kerb_and_road": 21,
    "test_blender_arch.ShapedBuildings.test_plan_with_true_false_null_reaches_blender": 20, "test_downloads_audit.NewJobs": 17,
    "test_web_studio.GameTests": 17, "test_plugin_sandbox.Sandbox": 17, "test_phone_app.PhoneApp": 16, "test_assistant_eight.SelfCheck": 15,
    "test_feature_checks.ProbeRunner": 14, "test_learned_tools_sandbox.LearnedToolInTheSandbox": 14, "test_app_updater.GitLocalChangesTests": 14,
    "test_architect.Studio": 13, "test_smart_home.RunTest": 13, "test_pdf_ocr.RealWindows": 12, "test_talk_over.OwnVoice": 12,
    "test_interrupted_git_update.Interrupted": 11, "test_chrome_pairing.ExtensionSide": 11, "test_office_standard.Standard": 11,
    "test_web_studio.BuildTests": 11, "test_system_audit.Audit": 10, "test_library_names.LibraryNames": 9, "test_archive.Locked": 8,
    "test_arch_doors.Rules": 8, "test_whatsapp_call.InChromium": 8, "test_memory_vault.Format": 7, "test_skydive.OnWindows": 7,
    "test_code_chat_extras.Streams": 7, "test_phone_steady.Steady": 7, "test_manner.Manner": 7, "test_update_security.UpdaterIntegration": 7,
    "test_release_package.ReleasePackage": 7, "test_skydive.Work": 6, "test_long_use.LongUse": 6, "test_junk_input.Junk": 6,
    "test_whatsapp_assistant.InChromium": 6, "test_blender_brain.WindowsSearch": 5, "test_arch_site.Site": 5, "test_demonstration.RealWindows": 5,
    "test_secure_task_checkpoint.LiveEncryptedRecordTests": 5, "test_statefile.Files": 5, "test_secure_task_checkpoint.SecureTaskCheckpointTests": 5,
    "test_app_updater.UpdaterTests": 5, "test_continuity.ContinuitySetupTests": 5, "test_native_diagnostics.NativeDiagnosticsTests": 4,
    "test_self_check.SelfCheck": 4, "test_assistant_eight.ProjectMemory": 4, "test_arch_site.Material": 4, "test_timers_expenses.Ledger": 4,
    "test_release_signatures.ReleaseSignatures": 4, "test_free_multi_brain.FreePoolTests": 4, "test_blender_knowledge.RealBlender": 4,
    "test_office_read.Old": 4, "test_arch_doors.WithoutAModel": 4, "test_say_queue.SayQueueTest": 4, "test_audit_reads_right.OwnTests": 4,
    "test_arch_doors.Sheets": 4,
}
APART = {"test_blender_arch.Buildings", "test_blender_arch.ShapedBuildings"}      # minutes long, and their tests share nothing: each may go elsewhere
TOGETHER = {"test_feature_catalog.Catalog": "test_trials.Runs"}      # both ask for the same minutes-long trials; in one process they are run once
A_TEST = 0.15                                  # what a test takes that is not in SECONDS


def cases(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from cases(t)
        else:
            yield t


def unit(test) -> str:
    """What stays together: "test_trials.Runs". A file that could not be imported is a unit too, and fails in its part."""
    kind = type(test)
    if kind.__module__.startswith("unittest."):
        return test.id()
    name = f"{kind.__module__.removeprefix('tests.')}.{kind.__qualname__}"
    if name in APART:
        return f"{name}.{test._testMethodName}"
    return TOGETHER.get(name, name)


def share(sizes: dict[str, int], parts: int) -> list[list[str]]:
    """{unit: number of tests} → the units of each part. The longest first, each to the part with the least work; the same on every computer."""
    cost = {u: SECONDS.get(u, n * A_TEST) for u, n in sizes.items()}
    out, load = [[] for _ in range(parts)], [0.0] * parts
    for u in sorted(cost, key=lambda u: (-cost[u], u)):
        at = min(range(parts), key=lambda i: (load[i], i))
        out[at].append(u)
        load[at] += cost[u]
    return out


def find() -> dict[str, list]:
    found: dict[str, list] = {}
    for t in cases(unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))):
        found.setdefault(unit(t), []).append(t)
    return found


class Timed(unittest.TextTestResult):
    """Remembers how long each class took, set-up included."""
    spent: dict[str, float] = {}
    _at = None

    def stopTest(self, test):                             # noqa: N802 - unittest's name
        super().stopTest(test)
        now = time.monotonic()
        self.spent[unit(test)] = self.spent.get(unit(test), 0.0) + now - Timed._at
        Timed._at = now


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--part", type=int, default=1)
    ap.add_argument("--of", type=int, default=1)
    a = ap.parse_args(argv)
    if not 1 <= a.part <= a.of:
        ap.error("--part must be between 1 and --of")
    sys.path[0] = str(ROOT)                    # not tests/: that is where python found this file
    found = find()
    mine = set(share({u: len(t) for u, t in found.items()}, a.of)[a.part - 1])
    suite = unittest.TestSuite(unittest.TestSuite(tests) for u, tests in found.items() if u in mine)      # in the order they were found
    print(f"Part {a.part} of {a.of}: {suite.countTestCases()} of {sum(map(len, found.values()))} tests", flush=True)
    Timed._at = time.monotonic()
    result = unittest.TextTestRunner(resultclass=Timed).run(suite)
    print("Slowest:")
    for u, s in sorted(Timed.spent.items(), key=lambda x: -x[1])[:40]:
        if s >= 2:
            print(f"  TIME {s:7.1f} {u}")
    sys.stdout.flush()
    if not result.testsRun:
        print("No test was run.")
        return 1
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())

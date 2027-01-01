"""The laptop's side, against the Android TV emulator: FRIDAY's own ADB code (core.adb_control)
learns the device, opens apps, touches like a mouse, installs the Alıcı built from this very code
(signed with a key of this run only; the published one waits for its owner's approval), turns the FRIDAY home screen on and off, and checks the version. Prints OK/FAIL."""
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core import adb_control as A  # noqa: E402

fails = 0


def check(label, cond, detail=""):
    global fails
    print(("OK " if cond else "FAIL ") + label + (f" ({str(detail)[:200]})" if detail else ""), flush=True)
    fails += 0 if cond else 1


def top():
    return A.shell("dumpsys activity activities | grep -m1 -E 'topResumedActivity|mResumedActivity'")[1]


ok, msg = A.learn("Projeksiyon", "127.0.0.1")
A.shell("pm uninstall com.friday.alici.debug")      # the debug build from smoke.sh would cover the release's home
check("laptop learns the projector", ok, msg)
A.press("home"); time.sleep(3)
ok, msg = A.open_app("ayarlar"); time.sleep(4)
check("open_app ayarlar", ok and "settings" in top(), msg + " | " + top())
png, info = A.screenshot()
check("screenshot", bool(png) and png[:4] == b"\x89PNG", info)
w, h = A.screen_size()
check("screen size", w >= 1280 and h >= 720, f"{w}x{h}")
for label, call in (("tap", lambda: A.tap(w // 2, h // 2)), ("long_press", lambda: A.long_press(w // 2, h // 2)),
                    ("swipe", lambda: A.swipe(w // 2, h * 0.7, w // 2, h * 0.3)), ("scroll", lambda: A.scroll("down")),
                    ("pointer dot", lambda: A.show_pointer(True))):
    ok, msg = call()
    check(label, ok, msg)
A.show_pointer(False)
A.press("home"); time.sleep(2)

built = Path(sys.argv[1]).resolve()
check("the built APK is the app the laptop looks for", A._is_this_app(built.read_bytes()), built.name)


def fetched(_installed_code=0):
    path = tempfile.mkstemp(suffix=".apk")[1]           # the laptop's code deletes what it was given
    return shutil.copyfile(built, path), "", True


A._fetch_alici = fetched
# A made-up shared memory of the right form: the laptop hands it over and presses "Bağlan" on the real screen.
from core import projector_link, sync_hub  # noqa: E402
sync_hub.settings = lambda: {"github_token": "ghp_" + "a" * 36, "gist_id": "ab" * 16}
sync_hub.github_login = lambda: ""
ok, msg = A.install_receiver(launch=False)
check("install the Alıcı and tie it to the phone", ok, msg)
A.shell(f"am start -n {A.ALICI_PKG}/.MainActivity"); time.sleep(3)
standing = projector_link._standing(projector_link._nodes(""))
check("the Alıcı says it is linked and its line is up", standing == {"linked": True, "line": True}, standing)
A.press("back"); A.shell(f"am force-stop {A.ALICI_PKG}"); time.sleep(2)
ok, msg = projector_link.repair()
check("repair wakes a stopped Alıcı", ok and "bağladım" not in msg, msg)
print("bound:", A.shell("dumpsys accessibility | grep -i 'bound services'")[1][:200])
pk = A.shell("pm list packages com.friday.alici")[1]
check("release package present", "package:com.friday.alici\n" in pk + "\n" or pk.strip().endswith("com.friday.alici"), pk)
granted = A.shell("dumpsys package com.friday.alici | grep WRITE_SECURE_SETTINGS")[1]
check("WRITE_SECURE_SETTINGS granted", "granted=true" in granted, granted)
a11y = A.shell("settings get secure enabled_accessibility_services")[1]
check("accessibility on for the release", A.ALICI_A11Y in a11y, a11y)
time.sleep(5)

ok, msg = A.friday_home(True); time.sleep(5)
check("FRIDAY home on", ok and "com.friday.alici/" in top() and "HomeActivity" in top(), msg + " | " + top())
A.press("home"); time.sleep(5)
check("home key keeps FRIDAY home", "HomeActivity" in top(), top())
print("stock home:", repr(A._stock_home()))
ok, msg = A.friday_home(False); time.sleep(5)
check("FRIDAY home off", "HomeActivity" not in top(), msg + " | " + top())

# the laptop's projector agent end to end on Android: real screenshots and real input,
# with a scripted "brain" instead of Gemini (no key in CI)
from core.projector_agent import ProjectorAgent  # noqa: E402
plan = iter([{"action": "app", "text": "ayarlar", "thought": "ayarları aç"},
             {"action": "keys", "keys": ["down", "down"], "thought": "aşağı in"},
             {"action": "tap", "x": 480, "y": 270, "thought": "ortaya dokun"},
             {"action": "scroll", "direction": "down", "thought": "kaydır"},
             {"action": "done", "summary": "tamam"}])
sizes = []


def decide(goal, image, mime, history, size):
    sizes.append(size)
    return next(plan)


res = ProjectorAgent("ayarlara gir ve kaydır", decide=decide, settle=lambda: time.sleep(1)).run()
check("projector agent runs on Android (look → act → done)", res.status == "done" and all(s.ok for s in res.steps),
      f"{res.status}: {[(s.action, s.ok, s.note) for s in res.steps]}")
check("agent sees a scaled screenshot", bool(sizes) and sizes[0][0] > 0, sizes[:1])
A.press("home"); time.sleep(2)

installed, latest = A.receiver_versions()
check("versions readable", installed > 0 and latest > 0, f"{installed}/{latest}")
check("auto-update has nothing to do when current", A.auto_update_receiver() == "" or installed < latest,
      f"{installed}/{latest}")
sys.exit(1 if fails else 0)

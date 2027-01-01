"""The projector's Alıcı, tied to the phone and kept working by the computer: nobody types an address, scans a code or presses a button.

The Alıcı says on its own screen how it stands (is it linked, does its line to the phone work), and that is read over ADB. What is missing
is done here: put on, allowed, linked to the shared memory, started again. Once linked, it tells its new address in the device list by itself
and the phone takes it from there (web/app.js, adoptReceiverLan).
"""
from __future__ import annotations

import re
import threading
import time
import xml.etree.ElementTree as ET

from core import adb_control as A

_SCREEN = "/data/local/tmp/friday-ekran.xml"     # only the shell can read that folder; taken away at once, as the address is a key
_tended = float("-inf")
_one = threading.Lock()                          # two repairs at once would press each other's buttons


def _nodes(name: str) -> list[tuple[str, tuple[int, int]]]:
    """(text, its middle) of everything written on the Alıcı's own screen."""
    _ok, out = A.shell(f"uiautomator dump {_SCREEN} >/dev/null 2>&1; cat {_SCREEN}; rm -f {_SCREEN}", name, timeout=30)
    start = (out or "").find("<?xml")
    try:
        tree = ET.fromstring(out[start:].encode("utf-8")) if start >= 0 else None
    except ET.ParseError:
        tree = None
    found = []
    for node in tree.iter("node") if tree is not None else ():
        box = re.findall(r"-?\d+", node.get("bounds") or "")
        if node.get("package") == A.ALICI_PKG and node.get("text") and len(box) == 4:
            left, top, right, bottom = map(int, box)
            found.append((node.get("text"), ((left + right) // 2, (top + bottom) // 2)))
    return found


def _standing(nodes) -> dict:
    """{"linked", "line"} from what it writes of itself; {} when it cannot be read."""
    text = "\n".join(words for words, _at in nodes)
    linked, line = re.search(r"^Bağlantı: (.+)$", text, re.M), re.search(r"^FRIDAY HTTPS köprüsü: (.+)$", text, re.M)
    return {"linked": linked[1].startswith("kurulu"), "line": bool(line) and line[1].strip() == "HTTPS bağlı"} if linked else {}


def _wait(name: str, good, seconds: float) -> dict:
    """Its standing, once it is good or the time is over."""
    until, now = time.monotonic() + seconds, {}
    while True:
        now = _standing(_nodes(name)) or now
        if now and good(now) or time.monotonic() >= until:
            return now
        time.sleep(1.5)


def _open(name: str) -> None:
    A.shell(f"am start -n {A.ALICI_PKG}/.MainActivity", name)
    time.sleep(2)


def _hands(name: str) -> bool:
    """Does its accessibility service run, the one that presses the keys? Allowed is not the same as running: reading the screen over ADB pauses
    it, and after a stop by force Android leaves it out until it is switched off and on once."""
    for turn in range(3):
        for _ in range(5):
            time.sleep(1.5)
            _ok, out = A.shell("dumpsys accessibility | grep -i 'bound services'", name)
            bound = re.search(r"Bound services:\s*\{(.*)", out or "")
            if bound is None or "FRIDAY Al" in bound[1] or A.ALICI_PKG in bound[1]:      # None: this Android does not tell
                return True
        others = [s for s in (A.shell("settings get secure enabled_accessibility_services", name)[1] or "").strip().split(":") if s not in ("", "null", A.ALICI_A11Y)]
        A.shell("settings put secure enabled_accessibility_services '" + ":".join(others) + "'" if others else "settings delete secure enabled_accessibility_services", name)
        time.sleep(1)
        A.allow_receiver(name)
    return False


def _link(name: str) -> str:
    """Hands it the shared memory and presses its "Bağlan". '' or why not."""
    from core import sync_hub
    device = A.resolve(name)[0] or "Projeksiyon"
    code = sync_hub.setup_code("", device)
    if not code:
        return "ortak hafıza bu bilgisayarda kurulu değil; önce 'FRIDAY'i telefonuma kur' de"
    A.shell(f"am start -n {A.ALICI_PKG}/.MainActivity -a android.intent.action.VIEW -d 'fridayalici://setup?s={code}'", name)
    try:
        for _ in range(8):
            time.sleep(1.5)
            button = next((at for words, at in _nodes(name) if words.strip().upper() == "BAĞLAN"), None)
            if button:
                A.tap(*button, name)
                return "" if _wait(name, lambda now: now["linked"], 15).get("linked") else "bağlantı kaydedilmedi"
        return "onay penceresi açılmadı"
    finally:
        A.shell("logcat -c", name)               # Android writes down what a program was opened with


def repair(name: str = "") -> tuple[bool, str]:
    """Everything that can be wrong, one after the other, and only what is. (does it work, one sentence for the user)."""
    with _one:
        target, why = A._target(name)
        if not target:
            return False, why
        installed, latest = A.receiver_versions(name)
        did = []
        if not installed or latest > installed:
            ok, why = A.install_receiver(name, launch=False, link=False)
            if not ok:
                return False, why
            did.append("Alıcı'yı kurdum" if not installed else "Alıcı'yı güncelledim")
        A.allow_receiver(name)
        _open(name)
        try:
            now = _wait(name, lambda now: True, 15)
            if not now:
                return False, "Alıcı projeksiyonda açılmadı ya da ekranı okunamadı. Projeksiyonu kapatıp açınca yeniden denerim."
            if not now["linked"]:
                if why := _link(name):
                    return False, f"Alıcı'yı telefona bağlayamadım: {why}."
                did.append("telefonuna bağladım")
            now = _wait(name, lambda now: now["line"], 15)
            if not now["line"]:
                A.shell(f"am force-stop {A.ALICI_PKG}", name)
                A.allow_receiver(name)           # a program that was stopped by force loses its accessibility service
                _open(name)
                did.append("yeniden başlattım")
                if not _wait(name, lambda now: now["line"], 30).get("line"):
                    return False, "Alıcı çalışıyor ama internete çıkamıyor. Projeksiyonun Wi-Fi'sinde internet yok gibi."
        finally:
            A.press("back", name)                # what was on the screen before comes back
        if not _hands(name):
            return False, "Alıcı bağlı ama projeksiyon tuşlara basma iznini uyandırmıyor. Projeksiyonu kapatıp aç; gerisini kendim yaparım."
        said = ", ".join(did)
        return True, (said[:1].upper() + said[1:] + ". " if did else "") + "Projeksiyon hazır; telefonun onu bir dakika içinde kendisi bulur, senin bir şey yapman gerekmez."


def tend() -> str:
    """In the background, now and then: a receiver nobody hears of is put right. Only when the projector is on, and never over something that is being watched."""
    global _tended
    from core import sync_hub
    if time.monotonic() - _tended < 3 * 3600:     # tried already: GitHub may be what is silent, and the projector's screen is not ours to open again and again
        return ""
    key, dev = A.resolve("")
    if not dev or not sync_hub.setup_code("", "") or any(d.get("kind") == "receiver" and not d.get("carried") and sync_hub.device_online(d) for d in sync_hub.devices()):
        return ""
    if not A.connect(dev["ip"])[0]:              # off, or elsewhere: no search through the whole network for this
        return ""
    front = A.now_playing("")
    if front and front != A.ALICI_PKG and front != A._stock_home("").partition("/")[0]:
        return ""
    _tended = time.monotonic()
    ok, said = repair("")
    return f"{key}: {said}" if ok else ""

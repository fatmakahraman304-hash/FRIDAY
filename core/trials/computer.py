"""Trials: mouse, keyboard, windows, programs, sound and the desktop. The devices are stand-ins that write down orders."""
from __future__ import annotations

import subprocess
import sys
import time
import types
from pathlib import Path

from core.trials import need, trial
from core.trials._kit import Mock, Screen, approve, patch, picture, use


class Hands:
    """pyautogui and pyperclip that only remember."""

    def __init__(self):
        self.did, self.clip = [], ""

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: self.did.append((name, a, k))

    def position(self):
        return 300, 300

    def size(self):
        return 1920, 1080

    def copy(self, text):
        self.clip = text

    def paste(self):
        return self.clip


def _view(label="Kaydet"):
    from core import screenview as sv
    el = sv.Element(1, "button", label, "", 100, 100, 80, 30)
    return sv.View(source="uia", degraded=False, app="notepad", title="Not Defteri", pid=4242, bounds=(0, 0, 1920, 1080),
                   window_rect=(0, 0, 1000, 800), elements=[el])


def _hands(cc, hands):
    from core import screenview as sv
    v = _view()
    v.digest = "abc"
    return [patch.object(cc, "pyautogui", hands), patch.object(cc, "pyperclip", hands), patch.object(cc, "_PYAUTOGUI", True),
            patch.object(cc, "_PYPERCLIP", True), patch.object(sv, "look", lambda *_a, **_k: v),
            patch.object(cc, "_focus_window", lambda t: f"Focused window: {t}"), patch.object(cc.time, "sleep", lambda _s: None)]


@trial("mouse", "sahte fare")
def _mouse(_tmp):
    from actions import computer_control as cc
    hands = Hands()
    ps = _hands(cc, hands)
    for p in ps:
        p.start()
    try:
        with approve() as asked:
            for action, extra in (("click", {"x": 140, "y": 115}), ("double_click", {"x": 140, "y": 115}), ("right_click", {"x": 140, "y": 115}),
                                  ("drag", {"x1": 10, "y1": 10, "x2": 200, "y2": 200})):
                use("computer_control", {"action": action, **extra})
            use("computer_control", {"action": "scroll", "direction": "down", "amount": 3})
            outside = use("computer_control", {"action": "click", "x": 1500, "y": 900})
        n = len(hands.did)
        with approve(False):
            use("computer_control", {"action": "click", "x": 140, "y": 115})
        need(len(hands.did) == n, "'hayır' denince yine tıkladı")
    finally:
        for p in ps:
            p.stop()
    names = [d[0] for d in hands.did]
    clicks = [d for d in hands.did if d[0] == "click"]
    need([c[2].get("clicks", 1) for c in clicks][:2] == [1, 2] and clicks[2][2]["button"] == "right", f"tıklamalar yanlış: {clicks}")
    need("scroll" in names and hands.did[names.index("scroll")][1][0] < 0, "aşağı kaydırma yapılmadı")
    need(any(n.startswith("drag") for n in names), "sürükleme yapılmadı")
    need("outside" in outside, "pencere dışına tıklama engellenmedi")
    need(len(asked) >= 4, "onay sorulmadı")
    return True, "tek/çift/sağ tık, sürükle, kaydır; pencere dışı ve 'hayır' engellendi"


@trial("keyboard", "sahte klavye")
def _keyboard(_tmp):
    from actions import computer_control as cc
    hands = Hands()
    ps = _hands(cc, hands)
    for p in ps:
        p.start()
    try:
        with approve():
            use("computer_control", {"action": "type", "text": "Çatı eğimi ölçüsü"})
            use("computer_control", {"action": "press", "key": "enter"})
            use("computer_control", {"action": "hotkey", "keys": "ctrl+s"})
    finally:
        for p in ps:
            p.stop()
    need(hands.clip == "Çatı eğimi ölçüsü" and ("hotkey", ("ctrl", "v"), {}) in hands.did or ("hotkey", ("command", "v"), {}) in hands.did,
         f"Türkçe harfler kayboldu: {hands.did}")
    need(any(d[0] == "press" and d[1] == ("enter",) for d in hands.did), "Enter basılmadı")
    need(("hotkey", ("ctrl", "s"), {}) in hands.did, f"Ctrl+S gitmedi: {hands.did}")
    return True, "Türkçe metin eksiksiz yazıldı, Enter ve Ctrl+S gönderildi"


@trial("focus_close", "sahte program")
def _focus_close(_tmp):
    """The named program is found among the running ones, asked politely to close — and never FRIDAY itself."""
    from actions import computer_control as cc
    from core import appidentity as ai
    from core import this_pc
    front = []
    with patch.object(cc, "_get_os", lambda: "windows"), patch.object(this_pc, "_windows", lambda: [(7, "plan.txt - Not Defteri")]), \
            patch.object(ai, "raise_window", lambda h: front.append(h) or True):
        text = use("computer_control", {"action": "focus_window", "title": "Not Defteri"})
        missing = use("computer_control", {"action": "focus_window", "title": "Olmayan"})
    need(front == [7] and "failed" not in text, "pencere öne istenmedi")
    need("status=failed" in missing, f"olmayan pencere için 'öne geldi' dedi: {missing[:120]}")
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        match = ai.Match(proc.pid, "deneme-programi.exe", 100, False, ["Deneme"])
        alive = lambda *_a, **_k: [match] if proc.poll() is None else []                    # noqa: E731
        # a real program would not be this process's child: the guard that protects FRIDAY's own tree is told so
        with patch.object(ai, "running", alive), approve(), patch.object(ai, "own_pids", lambda: set()), \
                patch.object(ai, "own_exes", lambda *_a: set()), patch.object(ai, "is_running", lambda _p: proc.poll() is None):
            result = use("computer_control", {"action": "close_app", "app_name": "deneme programı"})
        for _ in range(40):
            if proc.poll() is not None:
                break
            time.sleep(0.05)
        need(proc.poll() is not None, f"program kapanmadı: {result[:140]}")
    finally:
        proc.kill()
    own = ai.Match(1, "friday.exe", 100, True, ["FRIDAY"])
    with patch.object(ai, "running", lambda _n, include_self=False: [own] if include_self else []):
        selfie = use("computer_control", {"action": "close_app", "app_name": "friday"})
    need("will not close itself" in selfie, "FRIDAY kendini kapatmaya kalktı")
    return True, "doğru pencere öne geldi, olmayan pencere için söylendi, FRIDAY kendini kapatmadı"


@trial("open_app", "sahte program")
def _open_app(_tmp):
    from actions import open_app as oa
    from core import appidentity as ai
    started, focused = [], []
    new = ai.Match(77, "notepad.exe", 100, False, ["Adsız - Not Defteri"])
    scr = Screen()
    launch = lambda name: started.append(name) or True                                       # noqa: E731
    with patch.dict(oa._LAUNCHERS, {oa._SYSTEM: launch}), patch.object(ai, "running", lambda *_a, **_k: []), \
            patch.object(ai, "snapshot", lambda: set()), patch.object(ai, "wait_for_launch", lambda *_a, **_k: new):
        text = use("open_app", {"app_name": "not defteri"}, scr)
        for _ in range(40):
            if any("is open" in line for line in scr.logs):
                break
            time.sleep(0.05)
    need(started and any("is open" in line for line in scr.logs), f"program açılmadı: {text[:120]} {scr.logs}")
    with patch.object(ai, "running", lambda *_a, **_k: [new]), patch.object(ai, "focus", lambda m: focused.append(m) or True):
        again = use("open_app", {"app_name": "not defteri"}, scr)
    need(focused and "already_running" in again, "açık program öne getirilmedi")
    return True, "kapalıysa açtı ve açıldığını gördü; açıksa öne getirdi"


@trial("sound_light", "sahte ses ve ekran")
def _sound_light(_tmp):
    """The level is set, read back, and undo puts the old one back."""
    from actions import computer_settings as cs
    from core import undo
    state = {"v": 35, "b": 60, "keys": []}
    with patch.object(cs, "volume_get", lambda: state["v"]), patch.object(cs, "volume_set", lambda v: state.update(v=int(v))), \
            patch.object(cs, "brightness_get", lambda: state["b"]), patch.object(cs, "brightness_set", lambda v: state.update(b=int(v))), \
            patch.object(cs, "pyautogui", Mock(press=lambda k: state["keys"].append(k))), patch.object(cs, "_OS", "Windows"):
        a = use("computer_settings", {"action": "volume_set", "value": "60"})
        b = use("computer_settings", {"action": "brightness_set", "value": "25"})
        need(state["v"] == 60 and state["b"] == 25, f"ses {state['v']}, parlaklık {state['b']} · {a[:80]} · {b[:80]}")
        undo.undo_last()
        undo.undo_last()
        need(state["v"] == 35 and state["b"] == 60, "geri al eski düzeye dönmedi")
        use("computer_settings", {"action": "media_next"})
    need(state["keys"], "medya tuşu gönderilmedi")
    return True, "ses 60, parlaklık 25 oldu; geri alınca 35 ve 60'a döndü; medya tuşu gitti"


@trial("windows_list", "sahte pencereler")
def _windows(_tmp):
    from core import appidentity as ai, this_pc as pc
    shown = []
    gui = types.ModuleType("win32gui")
    gui.ShowWindow = lambda h, s: shown.append(("show", h, s))
    con = types.ModuleType("win32con")
    con.SW_MINIMIZE, con.SW_MAXIMIZE = 6, 3
    clip = types.SimpleNamespace(box="", copy=lambda t: setattr(clip, "box", t), paste=lambda: clip.box)
    from actions import computer_control as cc
    with patch.object(pc, "WIN", True), patch.object(pc, "_windows", lambda: [(1, "Blender"), (2, "Hesap Makinesi")]), patch.object(cc, "_get_os", lambda: "windows"), \
            patch.object(ai, "raise_window", lambda h: shown.append(("front", h)) or True), patch.object(cc, "pyperclip", clip), patch.object(cc, "_PYPERCLIP", True), \
            patch.dict(sys.modules, {"win32gui": gui, "win32con": con, "pyperclip": clip}):
        need("Blender" in use("computer_settings", {"action": "list_windows"}), "pencereler listelenmedi")
        use("computer_control", {"action": "focus_window", "title": "hesap"})
        need(("front", 2) in shown, "doğru pencere öne gelmedi")
        use("computer_settings", {"action": "minimize", "value": "blender"})
        need(("show", 1, 6) in shown, "adı söylenen pencere küçülmedi")
        need("status=failed" in use("computer_settings", {"action": "maximize", "value": "yok böyle"}) and len(shown) == 2, "olmayan pencere büyütüldü")
        use("computer_control", {"action": "copy", "text": "şerit çizgi"})
        need("şerit çizgi" in use("computer_control", {"action": "copy"}), "pano çalışmadı")
    text = use("computer_control", {"action": "busiest"})
    need("MB" in text, "işlemler okunamadı")
    need("kapatmıyorum" in use("computer_control", {"action": "end_program", "app_name": "explorer.exe"}), "sistem işlemi kapatılabiliyor")
    return True, "pencere listesi, öne getirme, küçültme, pano ve işlem listesi; sistem işlemi korundu"


@trial("wifi_power", "sahte Windows komutu")
def _wifi(_tmp):
    from core import this_pc as pc
    ran, on, files = [], ["EvAgi"], []

    def sh(cmd, timeout=20):
        ran.append(cmd)
        if "connect" in cmd:
            if cmd[-1] == "name=Komşu" and not files:
                return 1, "Belirtilen arabirimde atanmış böyle bir profil yok."
            on[0] = cmd[-1][5:] if cmd[-1] != "name=Komşu" else ""
        if "profile" in cmd:
            path = Path(cmd[4].partition("=")[2])
            files.append((path, path.read_text(encoding="utf-8")))
        if cmd == ["shutdown", "/a"]:
            return (0, "") if any("/s" in c for c in ran) else (pc.NOTHING_WAITING, "")
        if "interfaces" in cmd:
            return 0, f"    Ad                     : Wi-Fi\n    SSID                   : {on[0]}\n    AP BSSID : aa:bb\n    Sinyal                 : %91\n"
        if "networks" in cmd:
            return 0, "SSID 1 : EvAgi\nSSID 2 : Ofis\n"
        return 0, ""
    with patch.object(pc, "WIN", True), patch.object(pc, "_sh", sh), patch.object(pc, "JOIN_TRIES", 1):
        need("EvAgi (%91)" in use("computer_settings", {"action": "wifi_status"}), "bağlı ağ okunamadı")
        need("Ofis" in use("computer_settings", {"action": "wifi_list"}), "ağlar listelenmedi")
        need("bağlandı" in use("computer_settings", {"action": "wifi_connect", "value": "Ofis"}) and ["netsh", "wlan", "connect", "name=Ofis"] in ran, "ağa bağlanılmadı")
        need("bağlanamadı" in use("computer_settings", {"action": "wifi_connect", "value": "Komşu", "password": "yanlisparola"}), "yanlış parolayla bağlandı dedi")
        need(files and "yanlisparola" in files[0][1] and not files[0][0].exists(), "parolanın yazıldığı dosya geçici klasörde kaldı")
        need("yok" in use("computer_settings", {"action": "cancel_shutdown"}), "olmayan kapatmayı iptal ettim dedi")
        ran.clear()
        with approve(False):
            text = use("computer_settings", {"action": "shutdown", "value": "10"})
        need(not any("shutdown" in c for c in ran), f"onaysız kapatma: {text[:100]}")
        with approve():
            use("computer_settings", {"action": "shutdown", "value": "10"})
        need(any("shutdown" in c and "600" in " ".join(c) for c in ran), f"onaylanan kapatma kurulmadı: {ran}")
        need("iptal edildi" in use("computer_settings", {"action": "cancel_shutdown"}), "kurulan kapatma iptal edilmedi")
    return True, "ağ durumu, liste, bağlanma; yanlış parolada bağlandı demedi, parola dosyada kalmadı; kapatma ancak onayla ve 10 dakika sonraya kuruldu, iptal edildi"


@trial("desktop_tidy")
def _tidy(tmp):
    from actions import desktop as d
    desk = tmp / "Masaüstü"
    desk.mkdir()
    for n in ("plan.pdf", "cephe.png", "notlar.txt", "maket.stl"):
        (desk / n).write_text("x", encoding="utf-8")
    wall = picture(tmp / "duvar.png")
    set_to = []
    with patch.object(d, "_get_desktop", lambda: desk), patch.object(d, "_read_current", lambda: str(set_to[-1]) if set_to else ""), \
            patch.object(d, "_apply", lambda p: set_to.append(p) or ""):
        text = use("desktop_control", {"action": "organize"})
        need(not (desk / "plan.pdf").exists() and list(desk.rglob("plan.pdf")) and list(desk.rglob("cephe.png")), "dosyalar toplanmadı")
        need(len([p for p in desk.rglob("*") if p.is_file()]) == 4, "dosya kayboldu")
        done = use("desktop_control", {"action": "wallpaper", "path": str(wall)})
        need(set_to and "status=done" in done, f"duvar kâğıdı: {done[:140]}")
        need("status=failed" in use("desktop_control", {"action": "wallpaper", "path": str(tmp / "yok.png")}), "olmayan resim kabul edildi")
    return True, text.splitlines()[0] + " Hiçbir dosya kaybolmadı; duvar kâğıdı değişti."


@trial("screen_capture", "sahte ekran")
def _screen(_tmp):
    """The screen is photographed once and arrives as a picture with its size."""
    from core import screenview as sv
    shot = types.SimpleNamespace(size=(64, 48), rgb=bytes([10, 120, 200]) * (64 * 48), bgra=bytes([200, 120, 10, 255]) * (64 * 48), width=64, height=48)

    class Mss:
        monitors = [{"left": 0, "top": 0, "width": 64, "height": 48}] * 2

        def grab(self, _m):
            return shot

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False
    with patch.object(sv, "_mss", Mss):
        got = sv.capture({"left": 0, "top": 0, "width": 64, "height": 48})
        from actions import screen_processor
        seen, kind = screen_processor._capture_screen()
    need(got, "ekran görüntüsü alınamadı")
    need(len(seen) > 100 and kind == "image/jpeg", "konuşmaya giden ekran görüntüsü alınamadı")
    from PIL import Image
    import io
    blob = got[0] if isinstance(got, tuple) else got
    im = Image.open(io.BytesIO(blob)) if isinstance(blob, (bytes, bytearray)) else blob
    r, _g, b = im.convert("RGB").getpixel((5, 5))
    need(b > r + 80, "renkler karıştı")
    return True, "ekran görüntüsü doğru boyut ve renkte"


@trial("scan_research", "sahte pencere")
def _scan(_tmp):
    asked = []

    class Window(Screen):
        def research_scan(self, subject, book):
            asked.append((subject, book))
    use("scan_research", {"subject": "Barok mimari", "book": True}, Window())
    need(asked == [("Barok mimari", True)], f"tarama penceresi istenmedi: {asked}")
    need("arayüzü gerekli" in use("scan_research", {"subject": "x"}, None), "pencere yokken başladı dedi")
    return True, "kitap tarama penceresi doğru konuyla istendi"

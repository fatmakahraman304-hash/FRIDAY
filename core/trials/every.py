"""Trials: every remaining action of the computer, browser, file and house tools.

core/audit_cover.py counts which tool actions the trials really use. These are the ones nobody had tried before
24.12.2026; each is asked for the way the conversation asks for it and its effect is looked at, not only its words.
"""
from __future__ import annotations

import json
import re
import sys
import time
import types
from pathlib import Path

from core.trials import need, trial
from core.trials._kit import Mock, Screen, approve, patch, picture, use
from core.trials.computer import Hands, _hands


@trial("every_key", "sahte klavye")
def _every_key(_tmp):
    """Each named action presses its own keys on Windows; power and restart happen only after "evet"."""
    from actions import computer_settings as cs
    from core import radios
    keys = {"close_window": "ctrl+w", "full_screen": "f11", "minimize": "win+down", "maximize": "win+up", "snap_left": "win+left", "snap_right": "win+right",
            "switch_window": "alt+tab", "show_desktop": "win+d", "task_manager": "ctrl+shift+esc", "focus_search": "ctrl+l", "refresh_page": "f5", "close_tab": "ctrl+w",
            "new_tab": "ctrl+t", "next_tab": "ctrl+tab", "prev_tab": "ctrl+shift+tab", "go_back": "alt+left", "go_forward": "alt+right", "zoom_in": "ctrl+equal",
            "zoom_out": "ctrl+minus", "zoom_reset": "ctrl+0", "find_on_page": "ctrl+f", "scroll_top": "ctrl+home", "scroll_bottom": "ctrl+end", "page_up": "pageup",
            "page_down": "pagedown", "copy": "ctrl+c", "paste": "ctrl+v", "cut": "ctrl+x", "undo": "ctrl+z", "redo": "ctrl+y", "select_all": "ctrl+a", "save": "ctrl+s",
            "enter": "enter", "escape": "escape", "screenshot": "win+shift+s", "lock_screen": "win+l", "open_settings": "win+i", "file_explorer": "win+e", "open_run": "win+r",
            "pause_video": "space", "media_play_pause": "playpause", "media_previous": "prevtrack", "media_stop": "stop"}
    sent, ran, wrong = [], [], []
    gui = Mock(press=lambda k, **_k: sent.append(k), hotkey=lambda *k: sent.append("+".join(k)), scroll=lambda n: sent.append(n), write=lambda t, **_k: sent.append(t))
    sub = types.SimpleNamespace(run=lambda c, **_k: ran.append(c) or types.SimpleNamespace(returncode=0, stdout="", stderr=""), Popen=lambda c, **_k: ran.append(c), PIPE=-1)
    state = {"v": 50, "b": 40, "m": False}
    with patch.object(cs, "_OS", "Windows"), patch.object(cs, "pyautogui", gui), patch.object(cs, "_PYPERCLIP", False), patch.object(cs, "subprocess", sub), patch.object(cs.time, "sleep", lambda _s: None), \
            patch.object(cs, "volume_get", lambda: state["v"]), patch.object(cs, "mute_get", lambda: state["m"]), patch.object(cs, "brightness_get", lambda: state["b"]), \
            patch.object(cs, "mute_set", lambda m: state.update(m=m)), patch.object(cs, "_volume_step", lambda d: state.update(v=state["v"] + d)), \
            patch.object(cs, "_brightness_step", lambda d: state.update(b=state["b"] + d)):
        for action, expected in keys.items():
            sent.clear()
            said = use("computer_settings", {"action": action})
            if sent[-1:] != [expected] or "failed" in said:
                wrong.append(f"{action} → {sent}")
        need(not wrong, "yanlış tuş: " + "; ".join(wrong))
        sent.clear()
        use("computer_settings", {"action": "zoom_in", "times": 3})
        use("computer_settings", {"action": "press_key", "value": "f2"})
        use("computer_settings", {"action": "type_text", "value": "olcu 5.20"})
        need(sent[:4] == ["ctrl+equal"] * 3 + ["f2"] and "olcu 5.20" in sent, f"tekrar, tuş ya da yazı gitmedi: {sent}")
        sent.clear()
        use("computer_settings", {"action": "scroll_up", "value": "4"})
        use("computer_settings", {"action": "scroll_down", "value": "4"})
        use("computer_settings", {"action": "seek_forward", "value": "10"})
        use("computer_settings", {"action": "seek_backward", "value": "10"})
        need(sent[:2] == [480, -480] and "right" in sent and "left" in sent, f"kaydırma ya da sarma yanlış yönde: {sent}")
        for action, field, value in (("volume_up", "v", 60), ("volume_down", "v", 50), ("brightness_up", "b", 50), ("brightness_down", "b", 40), ("mute", "m", True),
                                     ("unmute", "m", False)):
            use("computer_settings", {"action": action})
            need(state[field] == value, f"{action}: {state}")
        with patch.object(cs, "volume_toggle_mute", lambda: state.update(m=not state["m"])), patch.dict(cs.ACTION_MAP, {"toggle_mute": lambda: state.update(m=not state["m"])}):
            use("computer_settings", {"action": "toggle_mute"})
        need(state["m"], "ses açıp kapama çalışmadı")
        lamps = []
        with patch.dict(cs.ACTION_MAP, {a: (lambda a=a: lamps.append(a)) for a in ("dark_mode", "sleep_display")}):
            for a in ("dark_mode", "sleep_display"):
                with approve():
                    use("computer_settings", {"action": a})
        need(lamps == ["dark_mode", "sleep_display"], f"koyu tema ya da ekran kapama çalışmadı: {lamps}")
        air = {"wifi": True, "bluetooth": False}

        def powershell(cmd, **_k):                                # Windows' own switch, answering as it does
            kind = "wifi" if "-eq 'WiFi'" in cmd[-1] else "bluetooth"
            asked = re.search(r"SetStateAsync\('(\w*)'\)", cmd[-1])[1]
            if asked and stubborn != [kind]:
                air[kind] = asked == "On"
            return types.SimpleNamespace(stdout=f"STATE {'On' if air[kind] else 'Off'}\n", stderr="", returncode=0)
        stubborn = []
        with patch.object(radios, "get", lambda kind: radios._windows(kind, None)), patch.object(radios, "put", radios._windows), \
                patch.object(radios, "subprocess", types.SimpleNamespace(run=powershell, DEVNULL=None)):
            with approve(False) as asked:
                use("computer_settings", {"action": "toggle_wifi", "value": "on"})
                need(air["wifi"] and not asked, "açık Wi-Fi'ye 'aç' denince soru sordu ya da kapattı")
                use("computer_settings", {"action": "toggle_wifi", "value": "off"})
                need(air["wifi"] and asked, "Wi-Fi sorulmadan kapandı")
            with approve():
                use("computer_settings", {"action": "toggle_wifi", "value": "off"})
            need(not air["wifi"], "onaylanan Wi-Fi kapatma çalışmadı")
            use("computer_settings", {"description": "bluetooth'u aç"})
            need(air["bluetooth"], "Bluetooth açılmadı")
            stubborn.append("bluetooth")
            need("status=failed" in use("computer_settings", {"action": "toggle_bluetooth", "value": "off"}), "Windows kabul etmediği hâlde kapattım dedi")
        ran.clear()
        for a in ("restart", "shutdown"):
            n = len(ran)
            with approve(False) as asked:
                use("computer_settings", {"action": a})
            need(asked and len(ran) == n, f"{a}: sorulmadan yapıldı")
            with approve():
                use("computer_settings", {"action": a})
        need([c[1] for c in ran] == ["/r", "/s"], f"yeniden başlatma / kapatma komutu yanlış: {ran}")
    return True, f"{len(keys)} işlem kendi tuşuna bastı; ses, parlaklık, sarma doğru yönde; kapatma ancak 'evet' ile"


@trial("control_rest", "sahte fare ve klavye")
def _control(tmp):
    """Writing into a field, finding a thing on the screen, copy and paste, waiting, made-up form data, the user's own data."""
    from actions import computer_control as cc
    hands, slept = Hands(), []
    ps = _hands(cc, hands)
    for p in ps:
        p.start()
    try:
        with patch.object(cc.time, "sleep", slept.append), patch.object(cc, "_screen_find", lambda d: (410, 220) if "Kaydet" in d else None), \
                patch.object(cc, "_user_profile", lambda: {"name": "Deneme Kişi"}), approve():
            use("computer_control", {"action": "smart_type", "text": "Kat planı"})
            need(hands.clip == "Kat planı", f"alana yazmadı: {hands.did}")
            use("computer_control", {"action": "clear_field"})
            need(("hotkey", ("ctrl", "a"), {}) in hands.did or ("hotkey", ("command", "a"), {}) in hands.did, "alan temizlenmedi")
            use("computer_control", {"action": "move", "x": 140, "y": 115})
            need(any(d[0] == "moveTo" for d in hands.did), "fare gitmedi")
            hands.clip = "panodaki söz"
            need("panodaki söz" in use("computer_control", {"action": "copy"}), "kopyalanan okunmadı")
            use("computer_control", {"action": "paste", "text": "yapıştır"})
            need(hands.clip == "yapıştır", "yapıştırılmadı")
            use("computer_control", {"action": "wait", "seconds": 2})
            need(2 in slept or 2.0 in slept, f"beklemedi: {slept}")
            need("410" in use("computer_control", {"action": "screen_find", "description": "Kaydet düğmesi"}), "ekranda bulunan şeyin yeri söylenmedi")
            missing = use("computer_control", {"action": "screen_find", "description": "olmayan"})
            need("410" not in missing and any(w in missing.lower() for w in ("not", "failed", "could")), f"olmayanı buldum dedi: {missing}")
            n = len([d for d in hands.did if d[0] == "click"])
            use("computer_control", {"action": "screen_click", "description": "Kaydet düğmesi"})
            need(len([d for d in hands.did if d[0] == "click"]) == n + 1, "bulunan yere tıklamadı")
        need("@" in use("computer_control", {"action": "random_data", "type": "email"}), "uydurma form verisi gelmedi")
        with patch.object(cc, "_user_profile", lambda: {"name": "Deneme Kişi"}):
            need("Deneme Kişi" in use("computer_control", {"action": "user_data", "field": "name"}), "kullanıcının adı gelmedi")
        shot = tmp / "ekran.png"
        hands.screenshot = lambda *a, **_k: types.SimpleNamespace(save=lambda p, *_a, **_k: picture(shot) and None)
        said = use("computer_control", {"action": "screenshot"})
        need("failed" not in said, f"ekran görüntüsü: {said}")
    finally:
        for p in ps:
            p.stop()
    return True, "alana yazdı, temizledi, kopyaladı, bekledi; ekranda bulup tıkladı, olmayanı bulamadığını söyledi"


@trial("browser_rest", "sahte tarayıcı penceresi")
def _browser(_tmp):
    """Reading, typing, moving through the history and closing: each reaches the page as itself."""
    from actions import browser_control as bc
    from core.trials.web import Page
    page, closed = Page(), []

    async def snap(_s):
        return page, "https://ornek.test/form", "aynı", "Ad Soyad  Ara"
    with patch.object(bc._registry, "has", lambda *_a: True), patch.object(bc._registry, "get", lambda *_a: page), patch.object(bc._registry, "pop_native_url", lambda: ""), \
            patch.object(bc, "_page_snapshot", snap), patch.object(bc, "_bridge_ok", lambda *_a: False), patch.object(bc, "_own_chrome_only", lambda *_a: False), \
            patch.object(bc._registry, "switch", lambda b: closed.append(("switch", b)) or f"Switched to {b}"), \
            patch.object(bc._registry, "list_sessions", lambda: "chrome (aktif), firefox"), patch.object(bc._registry, "close_all", lambda: closed.append("all") or "kapandı"), \
            patch.object(bc._registry, "close_one", lambda b: closed.append(b) or "kapandı"), approve() as asked:
        for action, extra in (("scroll", {"direction": "up", "amount": 300}), ("get_text", {}), ("get_url", {}), ("screenshot", {}), ("back", {}), ("forward", {}), ("reload", {})):
            use("browser_control", {"action": action, **extra})
        need(not asked, "okumak ve gezinmek için onay istedi")
        for action, extra in (("type", {"selector": "#q", "text": "taş"}), ("smart_type", {"description": "arama kutusu", "text": "taş"}),
                              ("smart_click", {"description": "Ara"}), ("press", {"key": "Enter"})):
            use("browser_control", {"action": action, **extra})
        need(len(asked) == 4, f"yazma ve tıklama sorulmadı: {len(asked)}")
        need("firefox" in use("browser_control", {"action": "list_browsers"}), "açık tarayıcılar sayılmadı")
        use("browser_control", {"action": "switch", "browser": "firefox"})
        use("browser_control", {"action": "close", "browser": "chrome"})
        use("browser_control", {"action": "close_all"})
    did = [d[0] for d in page.did]
    want = ["scroll", "get_text", "get_url", "screenshot", "back", "forward", "reload", "type_text", "smart_type", "smart_click", "press"]
    need(did == want, f"sayfaya giden: {did}")
    need(closed == [("switch", "firefox"), "chrome", "all"], f"kapatma ya da geçiş yanlış: {closed}")
    return True, "okuma, yazma, tuş, geri, ileri, yenile, tarayıcı değiştirme ve kapatma; okumak onay istemedi"


@trial("desk_rest")
def _desk(tmp):
    """What lies on the desktop and in a folder is told as it is; tidying hides nothing."""
    from actions import desktop as d
    desk = tmp / "Masaüstü"
    desk.mkdir()
    for n, size in (("plan.pdf", 5000), ("not.txt", 10)):
        (desk / n).write_bytes(b"x" * size)
    wall = picture(tmp / "indirilen.png")
    applied = []
    with patch.object(d, "_get_desktop", lambda: desk), patch.object(d, "_read_current", lambda: str(applied[-1]) if applied else "C:/duvar.png"), \
            patch.object(d, "_apply", lambda p: applied.append(p) or ""):
        need("plan.pdf" in use("desktop_control", {"action": "list"}), "masaüstü listelenmedi")
        need("2" in use("desktop_control", {"action": "stats"}), "dosyalar sayılmadı")
        need("duvar.png" in use("desktop_control", {"action": "current_wallpaper"}), "duvar kâğıdı okunmadı")
        use("desktop_control", {"action": "clean"})
        need(len([p for p in desk.rglob("*") if p.is_file()]) == 2, "temizlerken dosya kayboldu")
        bad = use("desktop_control", {"action": "wallpaper_url", "url": "https://ornek.test/yok.jpg"})
        need("failed" in bad and not applied, f"inmeyen resmi duvar kâğıdı yaptı: {bad[:120]}")
    home = tmp / "Belgeler"
    home.mkdir()
    (home / "buyuk.bin").write_bytes(b"x" * 90000)
    (home / "kucuk.txt").write_text("a", encoding="utf-8")
    from actions import file_controller as fc
    with patch.object(fc, "_SAFE_ROOTS", [tmp]):
        need("kucuk.txt" in use("file_controller", {"action": "list", "path": str(home)}), "klasör listelenmedi")
        use("file_controller", {"action": "create_folder", "path": str(home), "name": "Kesitler"})
        need((home / "Kesitler").is_dir(), "klasör açılmadı")
        big = use("file_controller", {"action": "largest", "path": str(home)})
        need("buyuk.bin" in big and big.find("buyuk.bin") < (big.find("kucuk.txt") if "kucuk.txt" in big else 10 ** 6), f"en büyük dosya yanlış: {big}")
        need("GB" in use("file_controller", {"action": "disk_usage", "path": str(home)}), "disk okunmadı")
        need("kucuk" in use("file_controller", {"action": "info", "path": str(home / "kucuk.txt")}), "dosya bilgisi okunmadı")
        with patch.object(fc, "_get_desktop", lambda: desk, create=True):
            use("file_controller", {"action": "organize_desktop"})
    need(wall.is_file(), "deneme resmi kayboldu")
    return True, "listeledi, saydı, en büyüğü ve boş yeri buldu, klasör açtı; hiçbir dosya kaybolmadı"


@trial("document_rest", "sahte model")
def _documents(tmp):
    """Every reading and rewriting action on a document really gets the document's own words; the original stays."""
    from actions import file_processor as fp
    asked = []

    class Model:
        def generate_content(self, parts, **_k):
            asked.append(parts if isinstance(parts, str) else " ".join(p for p in parts if isinstance(p, str)))
            return types.SimpleNamespace(text="düzeltilmiş metin: 5,20 m")
    txt = tmp / "rapor.txt"
    txt.write_text("Salon 5,20 m. Mutfak 3,10 m.", encoding="utf-8")
    js = tmp / "veri.json"
    js.write_text('[{"oda": "Salon", "alan": 24}, {"oda": "Mutfak", "alan": 11}]', encoding="utf-8")
    bad = tmp / "bozuk.json"
    bad.write_text('{"a": ', encoding="utf-8")
    py = tmp / "hesap.py"
    py.write_text("print(6*7)\n", encoding="utf-8")
    csv = tmp / "liste.csv"
    csv.write_text("oda,alan\nSalon,24\nMutfak,11\n", encoding="utf-8")
    before = {p: p.read_bytes() for p in (txt, js, py, csv)}
    with patch.object(fp, "_gemini_client", lambda *_a, **_k: Model()):
        for action in ("summarize", "fix", "reformat", "translate_hint", "to_bullet"):
            asked.clear()
            said = use("file_processor", {"file_path": str(txt), "action": action}, Screen())
            need(asked and "Mutfak 3,10" in asked[-1], f"{action}: belge modele gitmedi ({said[:80]})")
        need("geçerli" in use("file_processor", {"file_path": str(js), "action": "validate"}, Screen()).lower()
             or "valid" in use("file_processor", {"file_path": str(js), "action": "validate"}, Screen()).lower(), "geçerli JSON tanınmadı")
        broken = use("file_processor", {"file_path": str(bad), "action": "validate"}, Screen()).lower()
        need(any(w in broken for w in ("geçersiz", "invalid", "değil", "bozuk", "hata", "okunamadı")), f"bozuk JSON geçerli sayıldı: {broken}")
        use("file_processor", {"file_path": str(js), "action": "format"}, Screen())
        asked.clear()
        use("file_processor", {"file_path": str(csv), "action": "analyze"}, Screen())
        need(asked and "Mutfak" in asked[-1], "tablo modele gitmedi")
        need("2" in use("file_processor", {"file_path": str(csv), "action": "info"}, Screen()), "satır sayısı yanlış")
        for action in ("explain", "review", "fix", "optimize", "document", "test"):
            asked.clear()
            use("file_processor", {"file_path": str(py), "action": action}, Screen())
            need(asked and "6*7" in asked[-1], f"kod {action}: dosya modele gitmedi")
        with approve() as q:
            ran = use("file_processor", {"file_path": str(py), "action": "run"}, Screen())
        need(q and "42" in ran, f"kod onayla çalışmadı: {ran[:120]}")
    need({p: p.read_bytes() for p in before} == before, "asıl dosya değişti")
    return True, "14 işlem belgenin kendi metniyle yapıldı; bozuk JSON söylendi, kod ancak onayla çalıştı, asıllar değişmedi"


@trial("archive_media")
def _archive(tmp):
    """A zip is listed and opened where it stands; a clip gives its sound and one picture; nothing climbs out of the folder."""
    import shutil
    import subprocess
    import zipfile
    z = tmp / "teslim.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("çizim/plan.txt", "plan")
        f.writestr("not.txt", "not")
    need("plan.txt" in use("file_processor", {"file_path": str(z), "action": "list"}, Screen()), "arşiv listelenmedi")
    said = use("file_processor", {"file_path": str(z), "action": "extract"}, Screen())
    need("Extracted 2" in said and (tmp / "teslim/çizim/plan.txt").is_file(), f"arşiv açılmadı: {said[:120]}")
    # as Windows here writes one: names in the letters of DOS, and nothing said about it
    name = "Ödev çizimi ığ.txt".encode("cp857")
    with zipfile.ZipFile(tmp / "eski.zip", "w") as f:
        f.writestr("x" * len(name), "x")
    (tmp / "eski.zip").write_bytes((tmp / "eski.zip").read_bytes().replace(b"x" * len(name), name))
    use("file_processor", {"file_path": str(tmp / "eski.zip"), "action": "extract"}, Screen())
    need((tmp / "eski/Ödev çizimi ığ.txt").is_file(), f"Türkçe dosya adı bozuldu: {[p.name for p in (tmp / 'eski').glob('*')]}")
    with zipfile.ZipFile(tmp / "kotu.zip", "w") as f:
        f.writestr("iyi.txt", "x")
        f.writestr("../kacak.txt", "kaçak")
    said = use("file_processor", {"file_path": str(tmp / "kotu.zip"), "action": "extract"}, Screen())
    need("failed" in said and "dışına" in said and not (tmp / "kotu").exists() and not (tmp / "kacak.txt").exists() and not (tmp.parent / "kacak.txt").exists(), "dışarı kaçmak isteyen arşivi açtı")
    with zipfile.ZipFile(Path(__file__).with_name("samples.zip")) as f:
        f.extract("parolali.zip", tmp)
    locked = tmp / "parolali.zip"
    need("parolalı" in use("file_processor", {"file_path": str(locked), "action": "extract"}, Screen()), "parolayı sormadı")
    need("Extracted 1" in use("file_processor", {"file_path": str(locked), "action": "extract", "password": "1234"}, Screen()), "doğru parolayla açmadı")
    if not shutil.which("ffmpeg"):
        clip = tmp / "klip.mp4"
        clip.write_bytes(b"\0" * 64)
        for action in ("extract_audio", "extract_frame", "trim"):
            said = use("file_processor", {"file_path": str(clip), "action": action, "start": 0, "end": 1})
            need("ffmpeg" in said and "aved" not in said, f"ffmpeg yokken {action}: {said[:120]}")
        need([p.name for p in tmp.glob("klip*")] == ["klip.mp4"], "ffmpeg yokken yarım dosya bıraktı")
        return True, "arşivler Türkçe adlarıyla açıldı, parola soruldu, dışarı dosya kaçmadı (ses/görüntü: bu bilgisayarda ffmpeg yok)"
    clip = tmp / "klip.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=d=3:s=160x120:r=10", "-f", "lavfi", "-i", "sine=d=3", "-shortest", str(clip)],
                   check=True, timeout=60, capture_output=True)
    size = clip.stat().st_size
    for action, extra in (("info", {}), ("extract_audio", {}), ("extract_frame", {"timestamp": "00:00:01"}), ("compress", {}), ("convert", {"format": "gif"})):
        said = use("file_processor", {"file_path": str(clip), "action": action, **extra}, Screen())
        need("❌" not in said and "failed" not in said.lower(), f"{action}: {said[:140]}")
    kinds = {p.suffix for p in tmp.iterdir()}
    need(kinds & {".mp3", ".m4a", ".wav", ".aac"} and kinds & {".jpg", ".png"} and clip.stat().st_size == size, f"ses ya da kare çıkmadı: {kinds}")
    return True, "arşivler Türkçe adlarıyla açıldı, parola soruldu, dışarı dosya kaçmadı; klipten ses ve kare çıktı, küçüldü; asıl klip aynı"


@trial("power_windows", "sahte Windows")
def _power(_tmp):
    """Power plan, mouse and keyboard speed are set, read back and taken back; what is unsure is asked, never repeated."""
    from actions import windows_power as wp
    from core import windows_executive as we
    now = {"plan": we.SCHEMES["balanced"], "p": "10", "s": "20", "d": "1"}

    def setting(kind):
        k = {"power_plan": "plan", "pointer_speed": "p", "keyboard_speed": "s", "keyboard_delay": "d"}[kind]
        return lambda: now[k], lambda v: now.update({k: v})
    with patch.object(wp.platform, "system", lambda: "Windows"), patch.object(we.platform, "system", lambda: "Windows"), patch.object(we, "_setting", setting), \
            patch.object(we, "available_guids", lambda: set(we.SCHEMES.values())), patch.object(we, "active_guid", lambda: now["plan"]):
        done = use("windows_power", {"action": "set", "mode": "high_performance"}, Screen())
        need(now["plan"] == we.SCHEMES["high_performance"] and "verified=true" in done.lower(), f"güç planı: {done[:160]}")
        for action, extra, k, v in (("pointer_speed", {"speed": 14}, "p", "14"), ("keyboard_speed", {"speed": 31}, "s", "31"), ("keyboard_delay", {"delay": 0}, "d", "0")):
            use("windows_power", {"action": action, **extra}, Screen())
            need(now[k] == v, f"{action} ayarlanmadı: {now}")
        need("failed" in use("windows_power", {"action": "pointer_speed", "speed": 99}, Screen()) and now["p"] == "14", "sınır dışı hız kabul edildi")
        ident = done.split("operation_id=")[1].split()[0].strip('"')
        need(ident in use("windows_power", {"action": "history"}, Screen()), "geçmişte yok")
        use("windows_power", {"action": "undo", "operation_id": ident}, Screen())
        need(now["plan"] == we.SCHEMES["balanced"], "geri alınmadı")
        need("No matching" in use("windows_power", {"action": "review", "operation_id": ident}, Screen()), "belirsiz olmayan iş belirsiz sayıldı")
    return True, "güç planı, fare ve klavye hızı ayarlandı, geri okundu, geri alındı; sınır dışı değer reddedildi"


@trial("window_layout", "sahte iki ekran")
def _layout(_tmp):
    """Design mode puts two named programs on two screens; game mode closes only what was named."""
    from core import appidentity as ai
    from plugins import workspace_mode as wm
    placed = {}
    api, con, gui = types.ModuleType("win32api"), types.ModuleType("win32con"), types.ModuleType("win32gui")
    screens = {1: {"Flags": 1, "Work": (0, 0, 1920, 1040), "Monitor": (0, 0, 1920, 1080)}, 2: {"Flags": 0, "Work": (1920, 0, 3840, 1040), "Monitor": (1920, 0, 3840, 1080)}}
    api.EnumDisplayMonitors = lambda: [(1,), (2,)]
    api.GetMonitorInfo = lambda m: screens[m]
    api.MonitorFromWindow = lambda h, _f: 1 if placed[h][0] < 1920 else 2
    con.SW_RESTORE, con.SWP_NOZORDER, con.SWP_NOACTIVATE, con.MONITOR_DEFAULTTONEAREST = 9, 4, 16, 2
    gui.ShowWindow = lambda *_a: None
    gui.SetWindowPos = lambda h, _z, x, y, w, t, _f: placed.update({h: (x, y, w, t)})
    apps = {"blender.exe": ai.Match(11, "blender.exe", 100, False, ["Blender"]), "firefox.exe": ai.Match(22, "firefox.exe", 100, False, ["Firefox"])}
    closed, scr = [], Screen()

    def wait(n):
        end = time.monotonic() + 5
        while len(scr.logs) < n and time.monotonic() < end:
            time.sleep(0.02)
    with patch.object(wm.sys, "platform", "win32"), patch.dict(sys.modules, {"win32api": api, "win32con": con, "win32gui": gui}), \
            patch.object(ai, "running", lambda n, **_k: [apps[n]] if n in apps else []), patch.object(ai, "_hwnds_for", lambda pid: [pid]), \
            patch.object(ai, "request_close", lambda m, *_a: closed.append(m.name) or (True, "")):
        use("workspace_mode", {"mode": "design", "main_app": "blender.exe", "reference_app": "firefox.exe"}, scr)
        wait(1)
        need(placed == {11: (0, 0, 1920, 1040), 22: (1920, 0, 1920, 1040)}, f"pencereler yerleşmedi: {placed} {scr.logs}")
        need("adlarını belirt" in use("workspace_mode", {"mode": "game"}, scr) and not closed, "ad söylenmeden kapattı")
        use("workspace_mode", {"mode": "game", "close_apps": ["firefox.exe", "yok.exe"]}, scr)
        wait(2)
        need(closed == ["firefox.exe"] and "bulunamadı" in scr.logs[-1], f"kapanan: {closed} {scr.logs}")
    return True, "iki program iki ekrana yerleşti; oyun modunda yalnız adı söylenen kapandı"


def _all_in(name, steps):
    """Each step: (arguments, words one of which the answer must have). Returns what did not answer as itself."""
    wrong = []
    for args, words in steps:
        said = use(name, args, Screen())
        if not any(w in said for w in words):
            wrong.append(f"{name} {args} → {said[:90]}")
    return wrong


@trial("switches", "sahte pil")
def _switches(_tmp):
    """What is only on or off says what it is now and stays as it was left; nothing running is said as nothing running."""
    from core import sentinel
    from plugins import laptop_battery as lb
    a = "action"
    wrong = _all_in("awareness", [({a: "off", "kind": "usb"}, ["Off: USB"]), ({a: "status"}, ["Off: USB"]), ({a: "on", "kind": "all"}, ["USB drives, the charger"]), ({a: "recent"}, ["Nothing noticed"])])
    need(sentinel.settings()["usb"] is True, "USB haberi açılmadı")
    wrong += _all_in("care_notes", [({a: "on"}, ["are on"]), ({a: "set", "hours": 2}, ["after 2 h"]), ({a: "status"}, ["after 2 h"]), ({a: "off"}, ["are off"]), ({a: "status"}, ["are off"])])
    wrong += _all_in("while_away", [({a: "welcome_off"}, ["No more"]), ({a: "welcome_on"}, ["is on"]), ({a: "push_off"}, ["No phone"]), ({a: "push_on"}, ["are on"])])
    wrong += _all_in("home_alerts", [({a: "off", "kind": "doors"}, ["off"]), ({a: "status"}, ["Doors/windows: off"]), ({a: "on", "kind": "all"}, ["on"])])
    wrong += _all_in("quiet_mode", [({a: "on"}, ["uiet"]), ({a: "status"}, ["on", "until"]), ({a: "off"}, ["uiet"]), ({a: "status"}, ["is off"])])
    wrong += _all_in("voice_volume", [({a: "set", "level": 100}, ["100%"]), ({a: "louder"}, ["120%"]), ({a: "status"}, ["120%"]), ({a: "softer"}, ["100%"])])
    wrong += _all_in("self_update", [({a: "auto_on"}, ["kendim kurup"]), ({a: "auto_off"}, ["önce sana soracağım"])])
    wrong += _all_in("full_authority", [({a: "off"}, ["kapalı"])])
    wrong += _all_in("system_alerts", [({a: "on"}, ["izliyorum"]), ({a: "status"}, ["açık"]), ({a: "off"}, ["kapatıldı"])])
    wrong += _all_in("screen_time", [({a: "start"}, ["takip ediyorum"]), ({a: "stop"}, ["kapatıldı"])])
    with patch.object(lb, "_battery", lambda: types.SimpleNamespace(percent=18, power_plugged=False, secsleft=1500)):
        wrong += _all_in("laptop_battery", [({a: "watch"}, ["%18"]), ({a: "unwatch"}, ["kapatıldı"])])
    for name, steps in (("dictation", [({a: "status"}, ["kapalı"])]), ("focus_mode", [({a: "status"}, ["kapalı"])]), ("night_shift", [({"mode": "show"}, ["henüz"])]),
                        ("screen_agent", [({a: "status"}, ["çalışmıyorum"]), ({a: "stop"}, ["yok"])]), ("web_agent", [({a: "status"}, ["yok"]), ({a: "stop"}, ["yok"])]),
                        ("job_control", [({a: "list"}, ["yok"]), ({a: "cancel"}, ["bulamadım"])]), ("application_learning", [({a: "status"}, ["Henüz"])]),
                        ("coding_setup", [({a: "metrics"}, ["ölçülmedi", "çağrı"]), ({a: "nvidia"}, ["anahtarı henüz"]), ({a: "model"}, ["kimliğini"])]),
                        ("holo_desk", [({"mode": "status"}, [""])])):
        wrong += _all_in(name, steps)
    need(not wrong, "; ".join(wrong)[:380])
    w = Mock()
    use("control_center", {a: "close"}, w)
    use("normal_map", {a: "close"}, w)
    need(w.show_control_center.call_args.args == (False,) and w.show_world_map.call_args.args == (False,), "pencereler kapanmadı")
    return True, "18 aracın aç, kapat ve durum sözleri doğru; süren iş yokken 'yok' dedi"


@trial("house_rest", "sahte Home Assistant ve ampul")
def _house(_tmp):
    """Toggle, state, list and status read the house as it is; the bulb's colours and scenes arrive as its own numbers."""
    from core.trials._kit import server
    from core.trials.home import House
    from plugins import smart_home as sh, wiz_light as w
    house = House()
    with server(house.answer) as (url, _seen), patch.object(sh, "CHECK_S", 0.5):
        use("smart_home", {"action": "setup", "url": url, "token": "deneme"})
        use("smart_home", {"action": "toggle", "target": "salon ışığı"})
        need(house.calls and house.calls[-1][2]["entity_id"] == "light.salon", f"ışık değişmedi: {house.calls}")
        said = use("smart_home", {"action": "state", "target": "salon klima"})
        need("21" in said, f"klima okunmadı: {said}")
        need("Mutfak" in use("smart_home", {"action": "list"}), "cihazlar sayılmadı")
        need("onnected" in use("smart_home", {"action": "status"}), "bağlantı durumu yanlış")
        with approve(False):
            use("smart_home", {"action": "setup", "url": "", "token": ""})
    bulb = {"state": True, "dimming": 80, "mac": "aa"}

    def ask(_ip, method, params=None):
        bulb.update(params or {})
        return {"success": True} if method == "setPilot" else dict(bulb)
    ip = {"ip": "192.168.1.5"}
    with patch.object(w, "_query", ask), patch.object(w.time, "sleep", lambda _s: None):
        need("açık" in use("wiz_light", {"action": "status", **ip}, Screen()), "ampul durumu yanlış")
        for action, extra, want in (("off", {}, {"state": False}), ("rgb", {"red": 200, "green": 10, "blue": 5}, {"r": 200, "g": 10, "b": 5}), ("white", {"kelvin": 4000}, {"temp": 4000}),
                                    ("film", {}, {"dimming": 20}), ("game", {}, {"b": 255}), ("sleep", {}, {"state": True})):
            said = use("wiz_light", {"action": action, **extra, **ip}, Screen())
            need("doğrulandı" in said and all(bulb.get(k) == v for k, v in want.items()), f"{action}: {said} {bulb}")
        need("0-255" in use("wiz_light", {"action": "rgb", "red": 900, "green": 0, "blue": 0, **ip}, Screen()), "geçersiz renk kabul edildi")
    return True, "aç/kapat, durum, liste; ampulün rengi, beyazı ve üç sahnesi ayarlandı ve geri okundu"


@trial("tv_rest", "sahte TV")
def _tv(_tmp):
    from core import remote_control
    from plugins import tv_screen as tv
    sent, opened = [], []
    srv = Mock(_screen_ws={"tv": 1}, send_to_screen=lambda *a: sent.append(a) or "gitti", _ssl_enabled=lambda: False)
    with patch.object(tv, "_server", lambda: srv), patch.object(remote_control, "open_screen_page", lambda u: opened.append(u) or (True, "açıldı")):
        use("tv_screen", {"action": "url", "value": "ornek.test"}, Screen())
        use("tv_screen", {"action": "clear"}, Screen())
        use("tv_screen", {"action": "open_screen"}, Screen())
        end = time.monotonic() + 3
        while not opened and time.monotonic() < end:
            time.sleep(0.02)
        need("Hangi adresi" in use("tv_screen", {"action": "url"}, Screen()), "adres olmadan gönderdi")
    need(sent == [("url", "https://ornek.test"), ("home",)] and opened and "/tv?local=1" in opened[0], f"TV'ye giden: {sent} {opened}")
    with patch.object(tv, "_server", lambda: None):
        need("kapalı" in use("tv_screen", {"action": "clear"}, Screen()), "bağlantı yokken gönderdi dedi")
    return True, "adres açıldı, ekran temizlendi, FRIDAY ekranı açıldı; bağlantı yokken söylendi"


@trial("calculators_rest")
def _calculators(_tmp):
    """Each remaining calculator on numbers whose answer is known."""
    cases = {
        "convert": ({"value": 2.5, "source": "m", "target": "cm"}, "250"), "compare": ({"before": 200, "after": 250}, {"difference": "50", "percentage_change": "25"}),
        "portions": ({"items": [{"name": "un", "amount": 500, "unit": "g"}], "old": 4, "new": 6}, [{"name": "un", "amount": "750", "unit": "g"}]),
        "split_cost": ({"amount": 100, "weights": [1, 1, 1]}, ["33.34", "33.33", "33.33"]),
        "conflicts": ({"events": [{"start": "2026-12-24T10:00+03:00", "end": "2026-12-24T11:00+03:00"}, {"start": "2026-12-24T10:30+03:00", "end": "2026-12-24T12:00+03:00"}]}, [[0, 1]]),
        "check_total": ({"values": [0.1, 0.2], "expected": 0.3}, {"actual": "0.3", "expected": "0.3", "difference": "0", "matches": True}),
        "formula": ({"kind": "SUM", "column": "b", "first": 2, "last": 9}, "=SUM(B2:B9)"),
    }
    for op, (args, want) in cases.items():
        said = use("studio_utilities", {"operation": op, "arguments": json.dumps(args)})
        need(said.startswith("status=done") and json.loads(said.split("\n", 1)[1]) == want, f"{op}: {said}")
    get = lambda op, a: json.loads(use("studio_utilities", {"operation": op, "arguments": json.dumps(a)}).split("\n", 1)[1])   # noqa: E731
    need(get("stats", {"values": [2, 4, 6]})["mean"] == 4, "ortalama yanlış")
    roll = get("dice", {"count": 5, "sides": 6})
    need(len(roll["rolls"]) == 5 and sum(roll["rolls"]) == roll["total"] and set(roll["rolls"]) <= set(range(1, 7)), f"zar: {roll}")
    need("-eski" in get("text_diff", {"before": "bir\neski", "after": "bir\nyeni"})["diff"], "metin farkı yanlış")
    need("2" in json.dumps(get("trend", {"values": [1, 3, 5, 7]})), "eğilim yanlış")
    need("alan" in json.dumps(get("data_quality", {"rows": [{"oda": "Salon", "alan": 24}, {"oda": "Mutfak", "alan": None}]})), "eksik değer bulunmadı")
    need("status=failed" in use("studio_utilities", {"operation": "convert", "arguments": '{"value": 1, "source": "m", "target": "kg"}'}), "metreyi kiloya çevirdi")
    return True, "12 hesap bilinen sonuçla karşılaştırıldı; uyumsuz birim reddedildi"


@trial("chess_rest")
def _chess(_tmp):
    use("chess", {"action": "new", "color": "white", "level": "kolay"}, Screen())
    use("chess", {"action": "move", "move": "e4"}, Screen())
    need("e4" in use("chess", {"action": "status"}, Screen()), "durum hamleyi göstermedi")
    need("moves=none" in use("chess", {"action": "undo"}, Screen()), "hamle geri alınmadı")
    w = Screen()
    use("chess", {"action": "open"}, w)
    need(any(n == "show_chess" for n, *_x in w.other), "tahta açılmadı")
    return True, "durum, geri alma ve tahtayı açma"


@trial("games_rest", "sahte Steam ve zamanlayıcı")
def _games(tmp):
    from actions import game_updater as gu
    ran, games = [], [{"id": "570", "name": "Dota 2", "state": "4"}]

    def run(cmd, **_k):
        ran.append(cmd)
        return types.SimpleNamespace(returncode=0, stdout="Next Run Time: 03:30", stderr="")
    with patch.object(gu, "_find_steam_path", lambda: tmp), patch.object(gu, "_get_steam_games", lambda _p: games), patch.object(gu, "_ensure_steam_running", lambda _p: True), \
            patch.object(gu, "_find_epic_exe", lambda: None), patch.object(gu.subprocess, "run", run), \
            patch.object(gu, "_schedule_daily_update", gu._schedule_windows), patch.object(gu, "_install_steam_game", lambda *_a, **_k: "Installing Dota 2"):
        need("Dota 2" in use("game_updater", {"action": "list", "platform": "steam"}), "oyunlar sayılmadı")
        need(use("game_updater", {"action": "download_status", "platform": "steam"}), "indirme durumu boş")
        need("Dota" in use("game_updater", {"action": "install", "platform": "steam", "game_name": "dota"}), "kurulum başlamadı")
        use("game_updater", {"action": "schedule", "hour": 3, "minute": 30})
        need(any("03:30" in " ".join(map(str, c)) for c in ran), f"saat kurulmadı: {ran}")
        use("game_updater", {"action": "schedule_status"})
        use("game_updater", {"action": "cancel_schedule"})
    return True, "oyun listesi, kurulum, 03:30'a zamanlama ve iptal"

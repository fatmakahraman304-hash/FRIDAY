"""The parts that work with other programs — the mouse, message programs, Steam, the projector's own commands, a WhatsApp call, the phone's
screens — against a stand-in of the program: every order they give is looked at."""
from __future__ import annotations

import asyncio
import base64
import json
import re
import threading
import time
import types
from pathlib import Path

from core.trials import need, trial
from core.trials._kit import Mock, patch, picture


def _wait(ready, seconds=10.0) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end and not ready():
        time.sleep(0.02)
    return bool(ready())


class _Hand:
    """pyautogui, written down."""
    FAILSAFE, PAUSE = True, 0

    def __init__(self):
        self.did = []

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: self.did.append((name, *a)) or {"position": (5, 5), "size": (1920, 1080)}.get(name)

    def names(self):
        return [d[0] for d in self.did]


@trial("mouse_rest", "sahte fare ve klavye")
def _mouse_rest(_tmp):
    """The rest of what the hand can do: double and right click, hover, drag, draw a line, turn the wheel four ways, hold a key, write — and what it refuses."""
    from core import appidentity, screenact as sa, screenview as sv
    hand, clip = _Hand(), ["eski"]
    button = sa.Point(100, 100, "Tamam", "element")
    with patch.object(sa, "pyautogui", hand), patch.object(sa, "_HAS_PYAUTOGUI", True), patch.object(sa, "_support", types.SimpleNamespace(can_control_input=True, notes=[])), \
            patch.object(sv, "virtual_rect", lambda: {"left": 0, "top": 0, "width": 1920, "height": 1080}), patch.object(sv, "window_pid_at", lambda *_a: 0), patch.object(sv, "foreground_pid", lambda: 0), \
            patch.object(sa, "_type_windows", lambda _t: "yok"), patch.object(sa, "_type_linux", lambda _t: "yok"), patch.object(sa, "_type_mac", lambda _t: "yok"), patch.object(sa, "_HAS_PYPERCLIP", True), \
            patch.object(sa, "pyperclip", types.SimpleNamespace(paste=lambda: clip[0], copy=lambda t: clip.__setitem__(0, t)), create=True), patch.object(sa, "_OS", "linux"):
        for what, act, sign in (("çift tık", lambda: sa.double_click(button), "click"), ("sağ tık", lambda: sa.right_click(button), "click"), ("üstüne gelme", lambda: sa.hover(button), "moveTo"),
                                ("sürükleme", lambda: sa.drag(button, sa.Point(400, 300, "", "element")), "mouseDown"), ("çizgi", lambda: sa.stroke([(10, 10), (60, 60), (120, 40)]), "mouseUp"),
                                ("aşağı kaydırma", lambda: sa.scroll("down", 3, target=button), "scroll"), ("sağa kaydırma", lambda: sa.scroll("right", 2), "hscroll"), ("yazı", lambda: sa.type_text("ağaç @ 5€"), "hotkey"),
                                ("tuş", lambda: sa.press("ctrl+s"), "")):
            hand.did.clear()
            done = act()
            need(done.ok if hasattr(done, "ok") else bool(done), f"{what} olmadı: {done}")
            need(not sign or sign in hand.names() or sign == "mouseDown" and any(n.startswith("drag") for n in hand.names()), f"{what}: fareye gitmedi: {hand.names()}")
        need(clip[0] == "eski", "yazı panodan gidince panodaki eski yazı geri konmadı")
        need(not sa.click(sa.Point(5000, 10, "dış", "element")), "ekranın dışına tıkladı")
        need(not sa.stroke([(10, 10), (9000, 10)]) and not sa.stroke([]), "ekranın dışına çizdi")
        with patch.object(sv, "window_pid_at", lambda *_a: 77), patch.object(sv, "is_own_pid", lambda p: p == 77):
            need(not sa.drag(button, button) and not sa.stroke([(10, 10), (20, 20)]), "FRIDAY'in kendi penceresine sürükledi")
        with patch.object(sa, "_support", types.SimpleNamespace(can_control_input=False, notes=["izin yok"])):
            refused = sa.hover(button)
            need(not refused and "izin yok" in str(refused), f"izinsizken nedenini söylemedi: {refused}")
        with patch.object(appidentity, "running", lambda _n: []):
            need(not sa.focus_app("Olmayan"), "açık olmayan programı öne getirdim dedi")
        sa.release_all()
    return True, "çift ve sağ tık, üstüne gelme, sürükleme, çizgi, dört yöne kaydırma ve Türkçe yazı fareye gitti; ekran dışı, kendi penceresi ve izinsiz iş reddedildi"


@trial("message_apps", "sahte programlar, fare ve klavye")
def _message_apps(_tmp):
    """Signal, Discord, Instagram and Messenger: the person is looked for, the words are written, and what is not seen to be sent is not said to be."""
    from actions import send_message as sm
    hand, clip = _Hand(), []
    fake = types.SimpleNamespace(copy=clip.append)
    with patch.object(sm, "pyautogui", hand, create=True), patch.object(sm, "_PYAUTOGUI", True), patch.object(sm, "pyperclip", fake, create=True), patch.object(sm, "_PYPERCLIP", True), \
            patch.object(sm, "time", types.SimpleNamespace(sleep=lambda _s: None, monotonic=time.monotonic, time=time.time)), patch.object(sm, "_open_browser_url", lambda _u: True):
        for name, send in (("Signal", sm._send_signal), ("Discord", sm._send_discord), ("Instagram", sm._send_instagram), ("Messenger", sm._send_messenger)):
            hand.did.clear()
            clip.clear()
            with patch.object(sm, "_open_app", lambda _a: True):
                said = send("Ayşe", "yarın geliyorum")
            need(clip == ["Ayşe", "yarın geliyorum"] and hand.did[-1] == ("press", "enter"), f"{name}: kişi ya da mesaj yazılmadı: {clip} {hand.did[-2:]}")
            need("status=done" not in said, f"{name}: gönderildiğini görmeden gönderdim dedi: {said[:120]}")
            if name in ("Signal", "Discord"):
                clip.clear()
                with patch.object(sm, "_open_app", lambda _a: False):
                    need("failed" in send("Ayşe", "x") and not clip, f"{name} açılmayınca yine de yazdı")
        with patch.object(sm, "_open_browser_url", lambda _u: False):
            need("failed" in sm._send_instagram("Ayşe", "x") and "failed" in sm._send_messenger("Ayşe", "x"), "sayfa açılmayınca olmadı demedi")
    return True, "dört programda kişi arandı, mesaj yazıldı; açılmayan programda hiçbir şey yazılmadı, görülmeyen gönderim yapıldı sayılmadı"


@trial("steam_library", "sahte Steam ve Epic klasörü")
def _steam_library(tmp):
    """The games of this computer read from Steam's and Epic's own files, on two disks; what is installed is not installed again, what waits for an update gets it."""
    from actions import game_updater as gu
    steam, second, epic = tmp / "Steam", tmp / "D", tmp / "epic"
    (steam / "steamapps").mkdir(parents=True)
    (second / "steamapps").mkdir(parents=True)
    epic.mkdir()
    (steam / "steamapps" / "libraryfolders.vdf").write_text(f'"libraryfolders" {{ "0" {{ "path" "{steam.as_posix()}" }} "1" {{ "path" "{second.as_posix()}" }} }}', encoding="utf-8")
    game = lambda i, n, s: f'"AppState" {{ "appid" "{i}" "name" "{n}" "StateFlags" "{s}" "SizeOnDisk" "1000" }}'                 # noqa: E731
    (steam / "steamapps" / "appmanifest_1.acf").write_text(game(1, "Cities", 4), encoding="utf-8")
    (second / "steamapps" / "appmanifest_2.acf").write_text(game(2, "Portal", 6), encoding="utf-8")
    (epic / "a.item").write_text(json.dumps({"DisplayName": "Fortnite", "AppName": "fn"}), encoding="utf-8")
    (epic / "b.item").write_text("{bozuk", encoding="utf-8")
    opened, pressed = [], []
    with patch.object(gu, "_ensure_steam_running", lambda _p: True), patch.object(gu, "_launch_steam_url", lambda _e, u: opened.append(u)), patch.object(gu, "_find_steam_path", lambda: steam), \
            patch.object(gu, "_epic_manifests_path", lambda: epic), patch.object(gu, "_handle_install_dialog", lambda *_a: ""):
        need({g["name"] for g in gu._get_steam_games(steam)} == {"Cities", "Portal"}, "iki diskteki oyunlar okunmadı")
        need([g["name"] for g in gu._get_epic_games()] == ["Fortnite"], "Epic oyunları okunmadı ya da bozuk dosyada durdu")
        need("up to date" in gu._install_steam_game(steam, "cities") and not opened, "kurulu oyunu yeniden kurdu")
        gu._install_steam_game(steam, "portal")
        gu._install_steam_game(steam, app_id="730")
        need(opened == ["steam://update/2", "steam://install/730"], f"Steam'e yanlış istek: {opened}")
        need(gu._search_steam_appid("portal") == ("2", "Portal"), "kütüphanedeki oyun adıyla bulunmadı")
        need("Which game" in gu._install_steam_game(steam), "adsız kurulum istedi")
    label = lambda t, seen=pressed: Mock(window_text=lambda: t, click_input=lambda: seen.append(t))                                 # noqa: E731
    dialog = Mock(descendants=lambda control_type: {"ListItem": [label("C: 10 GB"), label("D: 400 GB")], "Button": [label("Vazgeç"), label("Yükle")]}.get(control_type, []))
    need(gu._select_drive_in_dialog(dialog, "D") and gu._click_button(dialog, ["install", "yükle"]) and pressed == ["D: 400 GB", "Yükle"], f"kurulum penceresinde yanlış yere basıldı: {pressed}")
    need(not gu._click_button(dialog, ["olmayan"]) and len(pressed) == 2, "olmayan düğmeye bastım dedi")
    lines = []

    def cron(argv, **k):
        if argv[-1] == "-":
            lines.append(k["input"])
        return types.SimpleNamespace(stdout="0 1 * * * baska-is\n", stderr="", returncode=0)
    with patch.object(gu.subprocess, "run", cron):
        need("03:30" in gu._schedule_linux(3, 30) and "baska-is" in lines[0] and "30 3 * * *" in lines[0], f"gece güncellemesi yazılmadı ya da başka iş silindi: {lines}")
    return True, "iki diskteki Steam ve Epic oyunları okundu; kurulu olan kurulmadı, bekleyen güncellendi; doğru disk ve düğme seçildi, başkasının zamanlı işi korundu"


@trial("projector_rest", "sahte projeksiyon")
def _projector_rest(_tmp):
    """The projector's remaining orders: hold, drag, scroll, search, the store, FRIDAY's home and its own back, a picture of the screen, what plays."""
    from core import adb_control as a
    ran, png = [], b"\x89PNG" + bytes(20)

    def shell(cmd, name="", timeout=20):
        ran.append(cmd)
        return True, ("Physical size: 1920x1080" if "wm size" in cmd else "mResumedActivity: u0 com.google.android.youtube.tv/.Main" if "ResumedActivity" in cmd else
                      "com.android.settings/.FallbackHome\ncom.hy.launcher/.Home" if "query-activities" in cmd else "versionCode=51" if "versionCode" in cmd else "")
    with patch.object(a, "shell", shell), patch.object(a, "_target", lambda _n="": ("1.2.3.4:5555", "Salon")), patch.object(a, "_run", lambda *_a, **_k: (0, png)), \
            patch.object(a, "resolve", lambda _n="": ("Salon", {"apps": ["com.google.android.youtube.tv"]})), patch.object(a, "time", types.SimpleNamespace(sleep=lambda _s: None, monotonic=time.monotonic, time=time.time)):
        for act, sign in ((lambda: a.long_press(100, 100), "swipe 100 100 100 100 900"), (lambda: a.drag(10, 10, 500, 500), "draganddrop"), (lambda: a.scroll("up"), "input swipe"), (lambda: a.show_pointer(True), "show_touches 1"),
                          (lambda: a.search("barok mimari"), "barok"), (lambda: a.search("hava", "google"), "google.com/search"), (lambda: a.store("VLC"), "market://search?q=VLC"),
                          (lambda: a.friday_home(True), "friday_home true"), (lambda: a.friday_home(False), "com.hy.launcher/.Home")):
            ran.clear()
            ok = act()[0]
            need(ok and any(sign in c for c in ran), f"{sign}: {ran}")
        need(not a.store("")[0], "adsız mağaza araması yaptı")
        need(a.screenshot()[0] == png and a.now_playing() == "com.google.android.youtube.tv", "ekran resmi ya da açık uygulama okunmadı")
        with patch.object(a.urllib.request, "urlopen", side_effect=OSError("yok")):
            need(a.receiver_versions() == (51, 0), "kurulu alıcının sürümü okunmadı")
            path, why, _ok = a._fetch_alici()
            need(path is None and "indirilemedi" in why, "internet yokken nedenini söylemedi")
    with patch.object(a, "_target", lambda _n="": ("", "Bağlı değil")):
        need(a.screenshot() == (None, "Bağlı değil"), "bağlı olmayan cihazdan resim aldı")
    return True, "basılı tutma, sürükleme, kaydırma, arama, mağaza, FRIDAY ana ekranı ve eskisine dönüş, ekran resmi ve açık uygulama doğru komuta çevrildi"


@trial("call_line", "sahte WhatsApp penceresi ve ses modeli")
def _call_line(tmp):
    """A WhatsApp call's two ends: the call window through the Chrome extension, and the voice that hears, speaks, stops when spoken over and answers its own tools."""
    from core import whatsapp_call as wc
    asked, orders = [], []

    class Link:
        version, listeners = "99.0.0", {}

        def call(self, op, timeout=0, **a):
            orders.append((op, a))
            return {"wa_call_ready": {"ready": True}, "wa_call": [{"ok": True, "phase": "ringing" if a.get("cmd") == "state" else "", "name": "Ahmet", "joins": ["Şantiye"], "page": {"mic": 1, "heard": 2, "left": 0, "sound": "running"}}]}.get(op, True)
    link = Link()
    line = wc.CallLine(link, sleep=lambda _s: None)
    with patch.object(wc.CallLine, "ready", lambda *_a, **_k: None):
        line.prepare()
        link.version = "0.1"
        try:
            line.prepare()
            need(False, "eski uzantıyla aramaya girdi")
        except wc.WhatsAppError as exc:
            need("eski" in str(exc), "uzantının eski olduğunu söylemedi")
    link.listeners["wa_call_audio"](base64.b64encode(b"\x01\x02").decode())
    need(line.sound.get_nowait() == b"\x01\x02", "karşının sesi gelmedi")
    seen = line.look()
    need(seen["phase"] == "ringing" and seen["page"]["sound"] == "running" and line.press("answer")["ok"], "arama penceresi okunmadı")
    line.mute(True)
    line.leave()
    need([o for o, _a in orders[-2:]] == ["wa_mute", "wa_leave"], "sessize alma ya da çıkma gitmedi")

    part = types.SimpleNamespace(inline_data=types.SimpleNamespace(data=b"pcm"))
    content = lambda **k: types.SimpleNamespace(**{"interrupted": False, "input_transcription": None, "output_transcription": None, "model_turn": None, "turn_complete": False, **k})      # noqa: E731
    replies = [content(input_transcription=types.SimpleNamespace(text="Alo")), content(output_transcription=types.SimpleNamespace(text="Merhaba"), model_turn=types.SimpleNamespace(parts=[part])), content(interrupted=True), content(turn_complete=True)]

    class Live:
        sent = []

        async def receive(self):
            for c in replies:
                yield types.SimpleNamespace(server_content=c, tool_call=None)
            replies.clear()

        def __getattr__(self, name):
            async def send(**k):
                self.sent.append((name, k))
            return send

    class Door:
        async def __aenter__(self):
            return Live()

        async def __aexit__(self, *_a):
            asked.append("kapandı")
    client = types.SimpleNamespace(aio=types.SimpleNamespace(live=types.SimpleNamespace(connect=lambda **k: asked.append(k["model"]) or Door())))

    async def talk():
        got = []
        async with wc.LiveVoice("Kısa konuş.") as voice:
            await voice.hear(b"\x00\x00")
            await voice.tell("Merhaba de")
            await voice.answer("1", "end_call", "tamam")
            async for kind, what in voice.events():
                got.append(kind)
                if kind == "turn":
                    break
        return got
    from google import genai

    from core import gemini
    with patch.object(genai, "Client", lambda **_k: client), patch.object(gemini, "api_key", lambda: "deneme"):
        got = asyncio.run(talk())
    need(got == ["in", "out", "audio", "interrupted", "turn"], f"sesin olayları eksik: {got}")
    need({n for n, _k in Live.sent} == {"send_realtime_input", "send_client_content", "send_tool_response"} and asked[-1] == "kapandı", "söylenenler modele gitmedi ya da hat kapanmadı")

    looks = []
    watched = Mock(look=lambda: looks.append(1) or {"phase": "", "joins": ["Şantiye"]}, prepare=lambda **_k: None)
    desk = wc.CallDesk(line=watched, file=tmp / "arama.json", sleep=lambda _s: time.sleep(0.01), poll=0.01)
    desk.set_on(True, "Toplantıdayım de")
    need(_wait(lambda: len(looks) > 2) and "açık" in desk.status(), "aramalar izlenmiyor")
    need(desk.going_on() == ["Şantiye"], "süren grup araması görülmedi")
    desk.set_on(False)
    need(_wait(lambda: not (desk._thread and desk._thread.is_alive())) and "kapalı" in desk.status(), "izleme durmadı")
    again = wc.CallDesk(line=watched, file=tmp / "arama.json")
    need(again.goal == "Toplantıdayım de" and not again.on, "ayar saklanmadı")
    return True, "arama penceresi okundu, açıldı, sessize alındı; ses duydu, konuştu, sözü kesilince sustu; izleme açılıp kapandı, eski uzantıyla girmedi"


@trial("phone_answers", "sahte kodlama modeli; stüdyonun kendi listesi")
def _phone_answers(tmp):
    """What the phone's screens ask of the laptop, all the way: a job written, answered, stopped and judged; a film's text, a change, its files; and what is refused."""
    from code_chat import engine, hub
    from core import confirm, phone_camera, phone_panel as pp, sync_hub
    from plugins import youtube_studio as ys
    proj = tmp / "kafe"
    proj.mkdir()
    go = threading.Event()
    turns = [("", [{"id": "1", "name": "run", "args": {"command": "python -m pip install yok-boyle-paket"}}], None)]

    def turn(_h):
        go.wait(5)
        return turns.pop(0) if turns else ("Tamam.", [], None)
    brain = Mock(turn=turn)
    brain.name = "deneme"
    ask = lambda op, **a: pp.handle(op, a)                                                                       # noqa: E731
    with patch.object(engine, "data_dir", lambda: tmp / "kod"), patch.object(engine.Session, "_pool", lambda _s: [brain]), patch.object(confirm, "ask_and_wait", lambda *_a, stop=None, **_k: bool(stop and stop.wait(20)) and False):      # the same question stands on the laptop, and nobody is there
        s = hub.start(proj)
        s._item("user", text="site yap", files=[])
        s.save()
        need(ask("code.send", id=s.id)["ok"] is False, "boş istek kabul edildi")
        need(ask("code.send", id=s.id, text="başlığı büyüt")["ok"], "telefondan yazılan iş başlamadı")
        go.set()
        need(_wait(lambda: any(i.get("status") == "ask" for i in s.items), 20), "komuttan önce sorulmadı")
        item = next(i for i in s.items if i.get("status") == "ask")
        need(not ask("code.answer", id=s.id, item=item["id"], choice="belki")["ok"], "belirsiz yanıt kabul edildi")
        need(ask("code.answer", id=s.id, item=item["id"], choice="no")["ok"] and _wait(lambda: not s.busy, 20), "telefondan verilen yanıt işlemedi")
        need(ask("code.verdict", id=s.id, yes=True)["ok"] and _wait(lambda: not s.busy, 20), "beğendim gitmedi")
        need(ask("code.stop", id=s.id)["ok"] and not ask("code.shot", id=s.id, shot="yok")["ok"] and not ask("code.open", id="yok")["ok"], "olmayan resim ya da sohbet gösterildi")
        hub.forget(s.id)
    film = tmp / "film"
    film.mkdir()
    (film / "video.mp4").write_bytes(b"v" * 50)
    picture(film / "kapak.jpg")
    (film / "film.json").write_text(json.dumps({"scenes": [{"lines": [{"name": "Volkan", "text": "Merhaba."}]}]}), encoding="utf-8")
    row = {"folder": str(film), "title": "Volkan", "description": "Açıklama", "tags": [], "category": "27", "format": "", "tall": True, "kids": False, "realistic": False, "at": time.time(), "id": "", "privacy": "", "sent": 0.0, "views": 0, "made": {}}
    asked = []
    with patch.object(ys, "_book", lambda: {"films": [row]}), patch.object(ys, "run", lambda p, *_a, **_k: asked.append(p) or "[STARTED] Değiştiriyorum."):
        got = ask("yt.film", key=str(film))["got"]
        need(got["script"] == "Volkan: Merhaba." and got["cover"] and got["size"] == 50, f"filmin metni okunmadı: {got}")
        need(ask("yt.change", key=str(film), text="müziği kıs")["got"]["said"] == "Değiştiriyorum." and asked[0]["folder"] == str(film), "filmdeki değişiklik istenmedi")
        need(ask("yt.video", key=str(film))["path"].name == "video.mp4" and not ask("yt.change", key=str(film))["ok"] and not ask("yt.film", key="/etc")["ok"], "film dosyası gitmedi ya da listede olmayan verildi")
    shown = []
    with patch.object(phone_camera, "start", lambda: None), patch.object(phone_camera, "stop", lambda: None), patch.object(phone_camera, "latest", lambda: b"jpg"), patch.object(sync_hub, "_show", lambda *a: shown.append(a)):
        need(ask("eye", on=True)["ok"] and _wait(lambda: shown), "telefonun kamerası laptopta açılmadı")
        ask("eye", on=False)
        need(shown[-1] == ("camera", "", ""), "telefonun kamerası kapanmadı")
    need(not ask("yok.boyle")["ok"], "bilinmeyen istek yapıldı")
    return True, "telefondan iş yazıldı, yanıtlandı, beğenildi, durduruldu; filmin metni, değişikliği ve dosyası geldi; kamera açılıp kapandı; olmayan ve belirsiz istek reddedildi"


@trial("photoshop_rest", "sahte Photoshop ve resim modeli")
def _photoshop_rest(tmp):
    """Photoshop's document is read, a photo opened, a copy looked at, and what the picture model changed comes back as a layer; a failure keeps its own words."""
    from core import com_apps, image_studio
    from plugins import photoshop as ps
    photo, ran = picture(tmp / "foto.png"), []

    class App:
        ActiveDocument = Mock()

        def DoJavaScript(self, code):
            ran.append(code)
            for m in re.findall(r'new File\("([^"]+)"\)', code):
                if "saveAs" in code:
                    picture(Path(m))
            return "OK:" + (json.dumps({"name": "foto.png", "layers": 2}) if code.count("JSON") or "layers" in code and "saveAs" not in code else "tamam")

        def Open(self, path):
            ran.append("aç " + path)
            return Mock(Name="foto.png")
    fake = lambda _id, fn, timeout=0: fn(App())                                                                   # noqa: E731
    with patch.object(com_apps, "with_app", fake), patch.object(image_studio, "make", lambda *_a, **_k: (photo, "")), patch("tempfile.gettempdir", lambda: str(tmp)):
        need(isinstance(ps.doc_info(), dict), "belge okunmadı")
        need("açıldı" in ps.open_photo(str(photo)) and "bulunamadı" in ps.open_photo(str(tmp / "yok.png")), "fotoğraf açılmadı")
        seen = ps.preview()
        need(seen and seen.is_file(), "belgenin görüntüsü alınmadı")
        need(ps.generative_edit("gökyüzünü mavi yap", "blue sky").startswith("OK:"), "resim modelinin değişikliği katman olmadı")
        with patch.object(image_studio, "make", lambda *_a, **_k: (None, "hak doldu")):
            need("hak doldu" in ps.generative_edit("x", "x"), "modelin yapamadığı söylenmedi")
        ps._learn("gökyüzü", "app.x()")
        need(any(x["request"] == "gökyüzü" for x in ps._lessons()), "işe yarayan yol saklanmadı")
    need(ran, "Photoshop'a komut gitmedi")
    return True, "belge okundu, fotoğraf açıldı, görüntüsü alındı; model değişikliği katman oldu; olmayınca nedeni söylendi, işe yarayan yol saklandı"

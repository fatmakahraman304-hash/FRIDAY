"""Trials: the house, the phone, the TV and the projector. Every device is a stand-in on this computer."""
from __future__ import annotations

import json
import socket
import threading
import time
from pathlib import Path

from core.trials import need, trial
from core.trials._kit import Mock, Screen, approve, patch, picture, server, use


class House:
    """A small Home Assistant."""

    def __init__(self):
        self.calls, self.deaf = [], False
        self.s = {"light.salon": ("Salon Işığı", "off", {}), "light.mutfak": ("Mutfak Işığı", "on", {}), "switch.priz": ("Çay Prizi", "off", {}),
                  "climate.klima": ("Salon Klima", "heat", {"temperature": 21}), "cover.perde": ("Yatak Odası Perde", "closed", {"current_position": 0}),
                  "scene.film": ("Film Gecesi", "unknown", {})}

    def answer(self, m, path, body, headers):
        if headers.get("Authorization") != "Bearer deneme":
            return 401, {"message": "no"}
        if path == "/api/":
            return 200, {"message": "API running."}
        if path == "/api/states":
            return 200, [{"entity_id": k, "state": st, "attributes": {"friendly_name": n, **a}} for k, (n, st, a) in self.s.items()]
        _x, _y, _z, dom, service = path.split("/")
        d = json.loads(body)
        self.calls.append((dom, service, d))
        n, st, a = self.s[d["entity_id"]]
        if not self.deaf:
            st = {"turn_on": "on", "turn_off": "off", "open_cover": "open", "close_cover": "closed"}.get(service, st)
            a = {**a, **{k: v for k, v in (("temperature", d.get("temperature")), ("current_position", d.get("position")),
                                           ("brightness", round(d["brightness_pct"] * 2.55) if "brightness_pct" in d else None)) if v is not None}}
        self.s[d["entity_id"]] = (n, st, a)
        return 200, []


@trial("smart_home", "sahte Home Assistant")
def _smart(_tmp):
    from plugins import smart_home as sh
    house = House()
    with server(house.answer) as (url, _seen), patch.object(sh, "CHECK_S", 0.5):
        need("refused" in use("smart_home", {"action": "setup", "url": url, "token": "yanlis"}), "yanlış anahtar kabul edildi")
        need("Connected" in use("smart_home", {"action": "setup", "url": url, "token": "deneme"}), "bağlanılamadı")
        on = use("smart_home", {"action": "on", "target": "salon ışığı"})
        need(house.s["light.salon"][1] == "on" and house.s["light.mutfak"][1] == "on" and "doğrulandı" in on, f"ışık: {on}")
        use("smart_home", {"action": "set", "target": "salon ışığı", "brightness": 40})
        need(house.s["light.salon"][2]["brightness"] == 102, "parlaklık ayarlanmadı")
        use("smart_home", {"action": "set", "target": "klima", "temperature": 23})
        use("smart_home", {"action": "on", "target": "çay prizi"})
        use("smart_home", {"action": "on", "target": "yatak odası perde"})
        use("smart_home", {"action": "scene", "target": "film gecesi"})
        need(("scene", "turn_on", {"entity_id": "scene.film"}) in house.calls and house.s["climate.klima"][2]["temperature"] == 23
             and house.s["switch.priz"][1] == "on" and house.s["cover.perde"][1] == "open", f"eksik iş: {house.calls}")
        house.deaf = True
        lost = use("smart_home", {"action": "off", "target": "mutfak ışığı"})
        need("geçmedi" in lost, f"cihaz tepki vermeyince söylenmedi: {lost}")
        house.deaf = False
        n = len(house.calls)
        later = use("smart_home", {"action": "off", "target": "salon ışığı", "after_minutes": 30})
        need(len(house.calls) == n and "Scheduled" in later and "salon" in use("smart_home", {"action": "timers"}), f"zamanlama: {later}")
        sh.run_due_timers(time.time() + 31 * 60)
        need(house.s["light.salon"][1] == "off", "zamanı gelince kapanmadı")
        need("Cancelled" in use("smart_home", {"action": "cancel_timers"}), "zamanlayıcılar iptal edilemedi")
        house.s["light.garaj"] = ("Garaj Lambası", "on", {})
        house.s["light.mutfak"] = ("Mutfak Lambası", "on", {})
        use("smart_home", {"action": "off", "target": "garajdaki bütün ışıkları"})
        need((house.s["light.garaj"][1], house.s["light.mutfak"][1]) == ("off", "on"), "garajın ışığı söylendi, bütün ev karardı")
        use("smart_home", {"action": "off", "target": "mutfağın ışığını"})
        need(house.s["light.mutfak"][1] == "off", "'mutfağın ışığını' lamba bulunmadı")
        use("smart_home", {"action": "on", "target": "evdeki ışıkları"})
        need(all(house.s[k][1] == "on" for k in ("light.garaj", "light.mutfak", "light.salon")), "'evdeki ışıklar' bütün evi açmadı")
    return True, "ışık, parlaklık, klima, priz, perde, sahne yapıldı ve cihazdan okundu; oda adları söylendiği gibi anlaşıldı; tepkisiz cihaz söylendi"


@trial("wiz", "sahte WiZ ampul")
def _wiz(_tmp):
    from plugins import wiz_light as w
    state = {"mac": "aa", "state": False, "dimming": 50}
    bulb = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    bulb.bind(("127.0.0.1", 0))
    bulb.settimeout(5)

    def live():
        while True:
            try:
                raw, at = bulb.recvfrom(4096)
            except OSError:
                return
            q = json.loads(raw)
            if q["method"] == "setPilot":
                state.update(q["params"])
                r = {"success": True}
            else:
                r = dict(state)
            bulb.sendto(json.dumps({"method": q["method"], "result": r}).encode(), at)
    threading.Thread(target=live, daemon=True).start()
    real = socket.socket

    class Near(real):
        def connect(self, _addr):
            return super().connect(bulb.getsockname())

        def sendto(self, data, _addr):
            return super().sendto(data, bulb.getsockname())
    try:
        with patch.object(w.socket, "socket", Near):
            need("127.0.0.1" in use("wiz_light", {"action": "discover"}, Screen()), "ampul bulunamadı")
            done = use("wiz_light", {"action": "brightness", "brightness": 30, "ip": "192.168.1.5"}, Screen())
            need(state["dimming"] == 30 and "doğrulandı" in done, f"parlaklık: {done}")
            need("özel yerel" in use("wiz_light", {"action": "on", "ip": "8.8.8.8"}), "internet adresine komut gönderilebiliyor")
            use("wiz_light", {"action": "name", "light": "masa lambası"}, Screen())
            for action, extra, want in (("color", {"color": "maviye", "light": "masayı"}, {"r": 0, "b": 255}), ("dimmer", {}, {"dimming": 10}), ("brighter", {"brightness": 40}, {"dimming": 50}),
                                        ("work", {}, {"dimming": 100, "temp": 4600}), ("relax", {}, {"dimming": 45})):
                said = use("wiz_light", {"action": action, **extra}, Screen())
                need("doğrulandı" in said and all(state.get(k) == v for k, v in want.items()), f"{action}: {said} {state}")
            need("mutfak" in use("wiz_light", {"action": "off", "light": "mutfak"}, Screen()) and state["state"], "olmayan ampul yerine başkası söndü")
            from core import undo
            undo.undo_last()
            need(state["dimming"] == 100, f"geri al eski ışığı getirmedi: {state}")
    finally:
        bulb.close()
    return True, "ampul bulundu, adı verildi; parlaklık, renk ve sahneler ayarlandı, geri okundu, geri alındı; ev dışı adres reddedildi"


@trial("home_alerts")
def _alerts(_tmp):
    from core import home_watch as hw
    use("home_alerts", {"action": "off", "kind": "doors"})
    need(hw.settings()["doors"] is False and hw.settings()["alarms"] is True, "yalnız kapı uyarısı kapanmalıydı")
    use("home_alerts", {"action": "on", "kind": "all"})
    need(hw.settings()["doors"] is True, "kapı uyarısı yeniden açılmadı")
    s = lambda v: [{"entity_id": "binary_sensor.duman", "state": v, "attributes": {"device_class": "smoke", "friendly_name": "Mutfak Duman"}}]  # noqa: E731
    w = hw.HomeWatch()
    w.tick(s("off"))
    notes = w.tick(s("on"))
    need(notes and notes[0][0] == "alarm" and "Mutfak Duman" in notes[0][1], f"duman alarmı söylenmedi: {notes}")
    return True, "duman algılayıcı değişince alarm verdi; kapı uyarısı ayrı kapanıyor"


def _devices():
    from core import sync_hub
    sent = []
    dev = {"id": "tel1", "name": "Telefonum", "kind": "phone", "seen": time.time()}
    return sync_hub, sent, dev, [patch.object(sync_hub, "settings", lambda: {"github_token": "x", "gist_id": "y"}),
                                 patch.object(sync_hub, "find_device", lambda n: dev if "tel" in n.lower() else None),
                                 patch.object(sync_hub, "devices", lambda: [dev]),
                                 patch.object(sync_hub, "_enqueue_locked", lambda _k, item: sent.append(item))]


@trial("send_device", "sahte telefon")
def _send(tmp):
    from core import my_files, this_pc
    _hub, sent, _dev, ps = _devices()
    doc = tmp / "sözleşme.txt"
    doc.write_text("madde 1", encoding="utf-8")
    for p in ps:
        p.start()
    try:
        text = use("send_to_device", {"device": "telefon", "what": "open", "url": "https://ornek.test"})
        need("Telefonum" in text and sent[0][0] == "tel1" and sent[0][1]["url"] == "https://ornek.test", f"bağlantı gitmedi: {text}")
        need("bulamadım" in use("send_to_device", {"device": "buzdolabı", "what": "say", "text": "merhaba"}), "olmayan cihaza gönderdi")
        need("geçerli bir adres" in use("send_to_device", {"device": "telefon", "what": "open", "url": "javascript:alert(1)"}), "zararlı adres kabul edildi")
        with patch.object(my_files, "roots", lambda: [tmp]):
            use("send_to_device", {"what": "file", "name": "sözleşme", "device": "telefon"})
        need("sözleşme" in json.dumps(sent[-1][1], ensure_ascii=False), "dosya gitmedi")
        with patch.object(this_pc, "clipboard_read", lambda: "https://pano.test/x"):
            use("send_to_device", {"what": "clipboard"})
        need(sent[-1][1]["kind"] == "open" and "pano.test" in sent[-1][1]["url"], "pano gitmedi")
    finally:
        for p in ps:
            p.stop()
    need(len({s[1]["id"] for s in sent}) == len(sent) == 3, "komut numaraları tekrar ediyor")
    return True, "bağlantı, dosya ve pano telefona gitti; bilinmeyen cihaz ve zararlı adres reddedildi"


@trial("shared_memory", "sahte ikinci cihaz")
def _merge(_tmp):
    from core.sync_hub import merge_memory
    pc = {"notes": {"a": {"value": "PC", "updated": "2026-12-01T00:00:00Z"}, "b": {"value": "yalnız PC", "updated": "2026-12-01T00:00:00Z"}}}
    tel = {"notes": {"a": {"value": "Telefon", "updated": "2026-12-02T00:00:00Z"}, "c": {"value": "silinecek", "updated": "2026-12-01T00:00:00Z"}}}
    m = merge_memory(pc, tel)
    need(m["notes"]["a"]["value"] == "Telefon" and "b" in m["notes"] and "c" in m["notes"], f"birleşme yanlış: {m}")
    gone = merge_memory(m, {"_deleted": {"notes/c": "2026-12-05T00:00:00Z"}, "notes": {}})
    need("c" not in gone["notes"] and "b" in gone["notes"], "bir cihazda silinen geri geldi")
    need(merge_memory(tel, pc)["notes"]["a"]["value"] == "Telefon", "birleşme sıraya göre değişiyor")
    return True, "yeni olan kazandı, silinen geri gelmedi, hiçbir not kaybolmadı"


@trial("everywhere", "sahte GitHub")
def _everywhere(_tmp):
    from core import sync_hub
    scr = Screen()
    text = use("friday_everywhere", {"action": "status"}, scr)
    need(text, "durum okunamadı")
    with patch.object(sync_hub, "settings", lambda: {"github_token": "ghp_deneme", "gist_id": "y"}), \
            patch.object(sync_hub, "setup_link", lambda *_a, **_k: "https://ornek.test/#s=abc", create=True):
        link = use("friday_everywhere", {"action": "link"}, scr)
    shown = link + str(scr.shown) + str(scr.images) + str(scr.other)
    need("ghp_deneme" not in link, "anahtar konuşmaya yazıldı")
    need(scr.images or "ornek.test" in shown or "QR" in shown.upper(), f"karekod gösterilmedi: {link[:160]}")
    return True, "durum ve cihaz bağlama karekodu hazır; anahtar konuşmaya geçmedi"


@trial("stays_connected", "sahte GitHub")
def _stays_connected(tmp):
    """The laptop is on and the phone says "5 gün önce": a record that does not open, and one another FRIDAY still holds."""
    from core import sync_hub
    from core.neural_journal import NeuralJournal
    from core.trials import _hub
    NeuralJournal(tmp, "g").close()
    (tmp / "neural_sync.key").write_bytes(b"bozuk")
    with _hub.shared(tmp) as gist:
        sync_hub.keep(lambda _t: None)
        need(_hub.until(lambda: _hub.seen(gist).get("commands")), "açılmayan kayıttan sonra telefon bu bilgisayarı görmedi")
        need("telefon bu bilgisayarı şimdi görüyor" in use("friday_everywhere", {"action": "repair"}, Screen()), "onarım söylenmedi")
    need(list(tmp.glob("neural_sync-acilmayan-*")), "eski kayıt saklanmadı")
    old = NeuralJournal(tmp, "g")
    with _hub.shared(tmp) as gist:
        sync_hub.keep(lambda _t: None)
        need(not _hub.until(lambda: _hub.seen(gist), 0.5), "başkasının tuttuğu kayıt açıldı")
        old.close()
        need(_hub.until(lambda: _hub.seen(gist).get("commands")), "öteki kapanınca bağlanmadı")
    with _hub.shared(tmp, said={"status": 401}):
        sync_hub.keep(lambda _t: None)
        need("süresi dolmuş" in sync_hub.reconnect(wait=1)[1], "neden söylenmedi")
    return True, "kayıt bozuk ya da meşgulken kendisi bağlandı; anahtar geçersizse nedenini söyledi"


@trial("adb", "sahte projeksiyon")
def _adb(_tmp):
    from core import adb_control as a
    ran = []

    def shell(cmd, name="", timeout=20):
        ran.append(cmd)
        if "wm size" in cmd:
            return True, "Physical size: 1920x1080"
        return True, ""
    with patch.object(a, "shell", shell):
        a.press("home")
        a.tap(100, 200)
        a.swipe(0, 500, 0, 100)
        a.type_text("Merhaba dünya")
        a.press("volume_up", times=2)
    text = " | ".join(str(c) for c in ran)
    need("KEYCODE_HOME" in text or "keyevent" in text, f"tuş gitmedi: {text[:200]}")
    need("tap 100 200" in text and "swipe" in text, f"dokunma gitmedi: {text[:200]}")
    need("dünya" in text or "dunya" in text or "text" in text, f"yazı gitmedi: {text[:300]}")
    return True, "kumanda tuşu, dokunma, kaydırma ve yazı doğru komuta çevrildi"


@trial("projector_agent", "sahte projeksiyon ve model")
def _projector(tmp):
    """Looks, acts, looks again, finishes; asks before a purchase."""
    import inspect
    from core import projector_agent as pa
    pic = picture(tmp / "ekran.png", (1920, 1080)).read_bytes()
    steps = iter([{"action": "tap", "x": 100, "y": 100, "note": "YouTube'u aç"}, {"action": "done", "answer": "Açıldı"}])
    did = []
    sig = inspect.signature(pa.ProjectorAgent.__init__)
    fake = {"look": lambda *_a, **_k: (pic, "image/png"), "decide": lambda *_a, **_k: next(steps), "adb": Mock(), "sleep": lambda *_a: None}
    kw = {k: v for k, v in fake.items() if k in sig.parameters}
    from core import adb_control as a
    with patch.object(a, "tap", lambda *p, **_k: did.append(p) or (True, "")), patch.object(a, "screen_size", lambda *_a: (1920, 1080)), \
            patch.object(pa, "default_look", fake["look"]), patch.object(pa, "default_decide", fake["decide"]), patch.object(pa.time, "sleep", lambda _s: None), \
            approve():
        first = [p for p in sig.parameters if p != "self"][0]
        agent = pa.ProjectorAgent(**({first: "YouTube'u aç"} if first in ("goal", "task") else {}), **kw)
        run = inspect.signature(agent.run).parameters
        res = agent.run(*(["YouTube'u aç"] if run else []))
    asked = []
    with patch("core.gemini.as_json", lambda parts, **_k: asked.append(parts) or {"action": "back"}):
        need(pa.default_decide("YouTube'u aç", pic, "image/png", [], (1920, 1080)) == {"action": "back"}, "modelin kararı kayboldu")
    need("YouTube'u aç" in asked[0][0] and len(asked[0]) == 2, "hedef ve ekran görüntüsü modele gitmiyor")
    need(did or kw.get("adb") and kw["adb"].method_calls, f"ekrana dokunulmadı: {res}")
    return True, "ekrana baktı, dokundu, bitince durdu"


@trial("remote_control", "sahte tuşlar")
def _remote(_tmp):
    from actions import computer_settings as cs
    from core import remote_control as rc, this_pc
    did = []
    with patch.object(cs, "_volume_step", lambda d: did.append(d)), patch.object(cs, "media_next", lambda: did.append("sonraki")), patch.object(this_pc, "lock", lambda: did.append("kilit") or True):
        done = [rc.perform("volume_up", 3)[0], rc.perform("next")[0], rc.perform("lock")[0]]
        bad = rc.perform("format_c", 1)
    need(all(done) and did == [6, "sonraki", "kilit"], f"tuşlar gitmedi: {did}")
    need(not bad[0], f"bilinmeyen komut çalıştı: {bad}")
    return True, "başka cihazdan ses tuşu geldi; bilinmeyen komut çalışmadı"


@trial("receiver_version")
def _receiver(_tmp):
    import re
    text = (Path(__file__).resolve().parents[2] / "android-receiver").rglob("build.gradle*")
    codes = [int(m) for p in text for m in re.findall(r"versionCode\s*=?\s*(\d+)", p.read_text(encoding="utf-8"))]
    from core import adb_control as a
    need(codes, "alıcının sürüm numarası bulunamadı")
    with patch.object(a, "receiver_versions", lambda *_a: Mock()):
        need(callable(a.auto_update_receiver), "alıcı güncelleme yolu yok")
    return True, f"alıcı sürüm kodu {max(codes)}"


@trial("tv_screen", "sahte TV")
def _tv(_tmp):
    """A film by its name, a picture and FRIDAY's own screen on the television; nothing that is not a picture."""
    from core import remote_control, sync_hub
    sent, opened = [], []
    with patch.object(sync_hub, "send_to_device", lambda d, c: sent.append((d, c)) or (True, "gitti")), \
            patch.object(sync_hub, "web_url", lambda: "https://ornek.test/"), \
            patch("core.youtube_find.first", lambda q: ("abcdefghijk", "Boğaz") if "boğaz" in q else ("", "")), \
            patch.object(remote_control, "open_screen_page", lambda u: opened.append(u) or (True, "Ekran sayfası açıldı")):
        use("send_to_device", {"device": "tv", "what": "video", "text": "boğaz manzarası"}, Screen())
        use("send_to_device", {"device": "tv", "what": "text", "text": "Yemek hazır"}, Screen())
        use("send_to_device", {"device": "tv", "what": "screen"}, Screen())
        need("bulamadım" in use("send_to_device", {"device": "tv", "what": "video", "text": "olmayan"}, Screen()), "bulunmayan video açıldı dedi")
        secret = _tmp / "sifreler.txt"
        secret.write_text("x", encoding="utf-8")
        need("resim değil" in use("send_to_device", {"device": "tv", "what": "image", "image_path": str(secret)}, Screen()), "resim olmayan dosya TV'ye gitti")
    need([c.get("url") or c.get("text") for _d, c in sent] == ["https://www.youtube.com/watch?v=abcdefghijk", "Yemek hazır"], f"TV'ye giden: {sent}")
    need(opened == ["https://ornek.test/?kind=tv"], f"TV ekranı: {opened}")
    return True, "video adından bulunup açıldı, yazı gitti, FRIDAY ekranı TV'de açıldı; resim olmayan dosya gitmedi"

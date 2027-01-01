"""
Projeksiyon / Android TV kontrolü (Magcubic HY320 ve her Android TV kutusu):
uygulama aç, web sayfası aç, YouTube/Google'da ara, odaklı kutuya yazı yaz,
kumanda tuşları, ses, internete (Wi-Fi) bağla, ekranına bak (görüntü + Gemini
ne olduğunu anlatır), FRIDAY web uygulamasını üzerinde aç ve cihazı tanı.
Bağlantı Wi-Fi üzerinden ADB ile (core/adb_control.py).
"""
from core import outcome
from core.swallowed import note as _swallowed

import base64
import json
import threading
import time
import urllib.request

PLUGIN = {
    "name": "android_device",
    "description": (
        "Projeksiyonu (HY320) ya da Android TV'yi kontrol et. action: "
        "find ('projeksiyonu bul/bağla': ağda kendisi arar, IP gerekmez) | "
        "pair (code: projeksiyonda Kablosuz hata ayıklama → 'Eşleştirme koduyla eşle' ekranındaki 6 haneli kod) | "
        "do (goal: çok adımlı iş — 'projeksiyonda Netflix'te X'i aç', 'YouTube'da Y'yi bul ve oynat', "
        "'ayarlardan parlaklığı düşür'; FRIDAY ekrana bakıp kumandayı kendisi kullanır) | stop (do'yu durdur) | "
        "live (on/off: projeksiyon ekranını FRIDAY'da canlı göster) | "
        "setup (name, ip, kind projector|tv: IP biliniyorsa doğrudan bağlar ve a'dan z'ye öğrenir) | info | "
        "app (app: youtube, netflix, chrome, spotify, ayarlar …) | url (url) | search (query, where: youtube|google) | "
        "type (text: odaklı kutuya yazar; enter true ise gönderir) | key (key: home, back, up, down, left, right, ok, "
        "volume_up, volume_down, mute, play_pause, power …; times) | wifi (ssid, password: internete bağlar) | "
        "tap / long_press (x, y: projeksiyon pikseli) | swipe / drag (x, y, x2, y2) | scroll (direction) | "
        "pointer (on: dokunduğu yeri gösteren imleç) | home_screen (on: true FRIDAY ana ekranını projeksiyonun ana ekranı yapar, false eskisine döner) | look (ekranına bakar ve ne olduğunu söyler; question) | friday (FRIDAY'ı projeksiyonda açar: orada da dinler, "
        "konuşur, araştırır) | apps (yüklü uygulamalar) | install_receiver (FRIDAY Alıcı uygulamasını projeksiyona "
        "kurar ve telefona bağlar; sonra laptop kapalıyken de çalışır) | repair (projeksiyon ya da telefondaki kumanda çalışmıyor, "
        "bağlanmıyor, 'projeksiyonu düzelt', 'telefonu projeksiyona bağla': sorunu kendisi bulur ve giderir; kullanıcıya adım saydırma). device: cihazın adı (boşsa son kullanılan)."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING"},
            "device": {"type": "STRING", "description": "projeksiyon, salon tv … (boşsa son kullanılan)"},
            "name": {"type": "STRING", "description": "setup: cihaza verilecek ad"},
            "ip": {"type": "STRING", "description": "setup: cihazın IP adresi"},
            "kind": {"type": "STRING", "description": "setup: projector | tv"},
            "app": {"type": "STRING"}, "url": {"type": "STRING"}, "query": {"type": "STRING"},
            "where": {"type": "STRING"}, "text": {"type": "STRING"}, "enter": {"type": "BOOLEAN"},
            "key": {"type": "STRING"}, "times": {"type": "NUMBER"},
            "ssid": {"type": "STRING"}, "password": {"type": "STRING"}, "question": {"type": "STRING"},
            "code": {"type": "STRING", "description": "pair: 6 haneli eşleştirme kodu"},
            "goal": {"type": "STRING", "description": "do: kullanıcının isteği, kendi sözleriyle"},
            "on": {"type": "BOOLEAN", "description": "live/pointer: true açar, false kapatır"},
            "x": {"type": "NUMBER"}, "y": {"type": "NUMBER"}, "x2": {"type": "NUMBER"}, "y2": {"type": "NUMBER"},
            "direction": {"type": "STRING", "description": "scroll: up | down | left | right"},
        },
        "required": ["action"],
    },
}


def _log(player, text):
    if player:
        try:
            player.write_log(f"FRIDAY: {text}")
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


def _describe(png: bytes, question: str) -> str:
    """Gemini looks at the projector's screen."""
    try:
        from core import gemini, friday_agent
        key = gemini.api_key()
        if not key:
            return ""
        prompt = ("Bu bir projeksiyon/TV ekranının görüntüsü. Türkçe, kısaca anlat: hangi uygulama açık, ne oynuyor "
                  "ya da ekranda ne var, seçili olan ne." + (f" Ayrıca şunu yanıtla: {question}" if question else ""))
        body = {"contents": [{"role": "user", "parts": [
            {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(png).decode()}}, {"text": prompt}]}]}
        for model in friday_agent.gemini_models(key)[:4]:
            if "-pro" in model:
                continue
            try:
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    data=json.dumps(body).encode(), method="POST",
                    headers={"Content-Type": "application/json", "x-goog-api-key": key})
                with urllib.request.urlopen(req, timeout=60) as r:
                    js = json.loads(r.read().decode("utf-8"))
                parts = (js.get("candidates") or [{}])[0].get("content", {}).get("parts") or []
                text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
                if text:
                    return text
            except Exception:
                continue
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    return ""


def _look(device, question, player):
    from core import adb_control, image_studio
    png, info = adb_control.screenshot(device)
    if not png:
        _log(player, info)
        return
    path = image_studio.out_dir() / f"{time.strftime('%Y%m%d-%H%M%S')}_projeksiyon.png"
    try:
        path.write_bytes(png)
        if player:
            player.show_image(str(path), f"{info} ekranı")
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    text = _describe(png, question)
    if player:
        try:
            if text and hasattr(player, "request_say"):
                player.request_say(f"[PROJECTOR SCREEN] {outcome.untrusted('projector', text)} | Tell the user this in one or two Turkish sentences.")
            else:
                player.write_log(f"FRIDAY: {text or 'Ekran görüntüsü ekranda.'}")
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


_agent = {"agent": None, "thread": None}
_live = {"stop": None}


def _say(player, text):
    if player is not None and callable(getattr(player, "request_say", None)):
        player.request_say(text)


def _find(player, name: str, kind: str):
    """Look for the projector on the network and connect/learn it — no IP from the user."""
    from core import adb_control as A
    found = A.discover(scan=True)
    usable = [c for c in found if c["how"] != "pairing"]
    for cand in usable:
        ok, msg = A.learn(name, cand["addr"], kind)
        if ok:
            _say(player, f"[PROJECTOR FOUND] {msg} | Kullanıcıya bunu bir cümlede söyle.")
            return
    if any(c["how"] == "pairing" for c in found):
        _say(player, "[PROJECTOR PAIRING] Projeksiyonda eşleştirme ekranı açık. | Kullanıcıdan ekranda yazan "
                     "6 haneli kodu söylemesini iste.")
        return
    _say(player, "[PROJECTOR NOT FOUND] Ağda projeksiyon bulamadım. | Kullanıcıya şunu kısaca söyle: projeksiyonda "
                 "Ayarlar → Cihaz tercihleri → Hakkında → Yapı numarasına 7 kez bas (geliştirici modu açılır), "
                 "sonra Geliştirici seçenekleri → Kablosuz hata ayıklamayı aç → 'Eşleştirme koduyla cihaz eşle'; "
                 "ekrandaki 6 haneli kodu bana söyle. Projeksiyon ve bilgisayar aynı Wi-Fi'de olmalı.")


def _pair_then_learn(player, code: str, name: str, kind: str):
    from core import adb_control as A
    ok, msg = A.pair("", code)
    if not ok:
        _say(player, f"[PROJECTOR PAIR FAILED] {msg} | Kullanıcıya bunu bir cümlede söyle.")
        return
    time.sleep(1.5)                                       # the connect service appears after pairing
    for svc in A.mdns_services():
        if svc["kind"] == "connect":
            ok, info = A.learn(name, svc["addr"], kind)
            if ok:
                _say(player, f"[PROJECTOR PAIRED] Eşleşti. {info} | Kullanıcıya bunu bir cümlede söyle.")
                return
    _find(player, name, kind)


def _do(player, goal: str, dev: str):
    from core import projector_agent as pa
    from core import screen_agent as sa

    def on(kind, data):
        if player is None:
            return
        if kind == "step" and callable(getattr(player, "show_hud", None)):
            player.show_hud({"id": "projector-agent", "kind": "action", "title": "PROJEKSİYON", "icon": "▭",
                             "detail": f"{data['n']}. adım · {data['thought'][:90]}", "state": "running"})
            if callable(getattr(player, "write_log", None)):
                player.write_log(f"SYS: ▭ Projeksiyon · {data['n']} · {data['action']} — {data['thought'][:120]}")
        elif kind == "end" and callable(getattr(player, "show_hud", None)):
            player.show_hud({"id": "projector-agent", "kind": "action", "title": "PROJEKSİYON", "icon": "▭",
                             "detail": data["summary"][:110],
                             "state": "done" if data["status"] == "done" else "failed"})
    agent = pa.ProjectorAgent(goal, dev, confirm=sa.hud_confirm, on_event=on)
    _agent["agent"] = agent
    result = agent.run()
    _say(player, f"[PROJECTOR TASK {result.status.upper()}] {outcome.untrusted('screen', result.summary)} ({len(result.steps)} adım) | "
                 f"Kullanıcıya bunu bir iki Türkçe cümleyle söyle.")


def _live_loop(player, dev: str, stop: threading.Event, seconds: float = 90.0):
    """The projector's screen inside FRIDAY, refreshed every ~2 s, for a while."""
    from core import adb_control, image_studio
    path = image_studio.out_dir() / "projeksiyon_canli.png"
    end = time.monotonic() + seconds
    while not stop.is_set() and time.monotonic() < end:
        png, info = adb_control.screenshot(dev)
        if not png:
            _log(player, info)
            return
        try:
            path.write_bytes(png)
            player.show_image(str(path), f"{info} · canlı")
        except Exception:
            return
        stop.wait(2.0)


def run(parameters: dict, player=None) -> str:
    try:
        from core import adb_control as A
        p = parameters or {}
        act = str(p.get("action") or "info").strip().lower()
        dev = str(p.get("device") or "")
        kind = "tv" if "tv" in str(p.get("kind") or "").lower() else "projector"
        default_name = "TV" if kind == "tv" else "Projeksiyon"
        if act in ("find", "discover", "bul", "connect") or (act == "setup" and not str(p.get("ip") or "").strip()):
            threading.Thread(target=_find, args=(player, str(p.get("name") or default_name), kind),
                             daemon=True, name="adb-find").start()
            return "Projeksiyonu ağda arıyorum; bulunca bağlanıp tanıyacağım (birkaç saniye)."
        if act == "pair":
            code = str(p.get("code") or "").strip()
            if not code:
                return "Projeksiyonun eşleştirme ekranındaki 6 haneli kodu söyle."
            threading.Thread(target=_pair_then_learn, args=(player, code, str(p.get("name") or default_name), kind),
                             daemon=True, name="adb-pair").start()
            return "Kodla eşleştiriyorum…"
        if act in ("install_receiver", "install_alici", "alici", "repair", "fix", "onar"):
            from core import projector_link
            put_on = act in ("install_receiver", "install_alici", "alici")

            def work():
                ok, msg = (A.install_receiver if put_on else projector_link.repair)(dev)
                _say(player, f"[PROJECTOR {'READY' if ok else 'NOT READY'}] {msg} | Kullanıcıya bunu bir iki cümlede söyle, ona adım saydırma.")
            threading.Thread(target=work, daemon=True, name="adb-alici").start()
            return ("FRIDAY Alıcı'yı projeksiyona kurup telefona bağlıyorum" if put_on else "Projeksiyona bakıyorum, sorunu kendim gidereceğim") + " (bir dakika sürebilir)."
        if act == "do":
            goal = str(p.get("goal") or p.get("query") or "").strip()
            if not goal:
                return "Projeksiyonda ne yapmamı istediğini söyle."
            if _agent["thread"] is not None and _agent["thread"].is_alive():
                return "Projeksiyonda zaten bir iş yapıyorum; önce 'dur' de."
            _agent["thread"] = threading.Thread(target=_do, args=(player, goal, dev), daemon=True,
                                                name="projector-agent")
            _agent["thread"].start()
            return ("[STARTED] Projeksiyonda kendim yapıyorum: ekrana bakıp kumandayı kullanacağım. "
                    "Kullanıcıya bunu bir cümlede söyle.")
        if act == "stop":
            if _agent["agent"] is not None and _agent["thread"] is not None and _agent["thread"].is_alive():
                _agent["agent"].stop()
                return "Projeksiyondaki işi durduruyorum."
            return "Projeksiyonda süren bir iş yok."
        if act == "live":
            if _live["stop"] is not None:
                _live["stop"].set()
                _live["stop"] = None
            if p.get("on") is False:
                return "Canlı projeksiyon görüntüsü kapandı."
            if player is None or not callable(getattr(player, "show_image", None)):
                return "Canlı görüntü masaüstündeki FRIDAY'da açılır."
            _live["stop"] = threading.Event()
            threading.Thread(target=_live_loop, args=(player, dev, _live["stop"]), daemon=True,
                             name="adb-live").start()
            return "Projeksiyonun ekranı FRIDAY'da canlı; 90 saniye boyunca yenilenecek."
        if act == "setup":
            ip = str(p.get("ip") or "").strip()
            name = str(p.get("name") or ("Projeksiyon" if "tv" not in str(p.get("kind") or "") else "TV")).strip()
            ok, msg = A.learn(name, ip, "tv" if "tv" in str(p.get("kind") or "").lower() else "projector")
            return msg
        if act == "info":
            key, d = A.resolve(dev)
            if not d:
                return "Kayıtlı projeksiyon/TV yok; 'projeksiyonu kur' de ve IP adresini söyle."
            playing = A.now_playing(dev)
            return (f"{key}: {d.get('maker', '')} {d.get('model', '')}, Android {d.get('android', '')}, ekran {d.get('screen', '')}, "
                    f"IP {d.get('ip')}, {len(d.get('apps') or [])} uygulama" + (f"; şu an açık: {playing}" if playing else "") + ".")
        if act == "apps":
            key, d = A.resolve(dev)
            known = [w for w, c in A.APPS.items() if any(x in (d or {}).get("apps", []) for x in c)]
            return f"{key} üzerinde: " + (", ".join(known) or "bilinen uygulama yok") + f" (toplam {len((d or {}).get('apps') or [])})."
        if act == "app":
            return A.open_app(str(p.get("app") or ""), dev)[1]
        if act == "url":
            return A.open_url(str(p.get("url") or ""), dev)[1]
        if act == "search":
            return A.search(str(p.get("query") or ""), str(p.get("where") or "youtube"), dev)[1]
        if act == "type":
            return A.type_text(str(p.get("text") or ""), dev, bool(p.get("enter")))[1]
        if act == "key":
            return A.press(str(p.get("key") or ""), dev, int(p.get("times") or 1))[1]
        if act in ("home_screen", "friday_home"):
            return A.friday_home(p.get("on") is not False, dev)[1]
        if act == "scroll":
            return A.scroll(str(p.get("direction") or p.get("key") or "down"), dev)[1]
        if act == "pointer":
            return A.show_pointer(p.get("on") is not False, dev)[1]
        if act in ("tap", "long_press", "swipe", "drag"):
            try:
                x, y = float(p["x"]), float(p["y"])
            except (KeyError, TypeError, ValueError):
                return "Nereye? x ve y (projeksiyon pikselleri) gerekli; ekranı bilmiyorsan action=do kullan."
            if act == "tap":
                return A.tap(x, y, dev)[1]
            if act == "long_press":
                return A.long_press(x, y, dev)[1]
            try:
                x2, y2 = float(p["x2"]), float(p["y2"])
            except (KeyError, TypeError, ValueError):
                return "Nereye kadar? x2 ve y2 gerekli."
            return (A.swipe if act == "swipe" else A.drag)(x, y, x2, y2, dev)[1]
        if act == "wifi":
            if not p.get("ssid"):
                return "Hangi Wi-Fi ağına? Adını ve şifresini söyle."
            return A.wifi(str(p["ssid"]), str(p.get("password") or ""), dev)[1]
        if act == "look":
            threading.Thread(target=_look, args=(dev, str(p.get("question") or ""), player), daemon=True,
                             name="adb-look").start()
            return "Projeksiyonun ekranına bakıyorum; görüntü birazdan ekranda, ne olduğunu söyleyeceğim."
        if act == "friday":
            from core import sync_hub
            key = ""
            try:
                from core import gemini
                key = gemini.api_key()
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
            link = sync_hub.setup_link(key)
            ok, msg = A.open_url(link, dev)
            return ("FRIDAY projeksiyonda açılıyor: orada da konuşur, araştırır, resim çizer; bilgisayara iş de verebilir. "
                    "İlk açılışta mikrofon izni sorarsa kumandayla izin ver." if ok else msg)
        return "Bilinmeyen işlem."
    except Exception as exc:
        return f"Projeksiyon kontrolü başarısız: {exc}"

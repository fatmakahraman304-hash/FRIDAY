"""Televizyon, projeksiyon ve modem IP adresinden: FRIDAY cihazı tanır, kendini ona kurar, "hazır" der ve sonra kumandası olur.

The work is in core/home_devices.py; here a sentence becomes an order, and what takes long runs beside the conversation.
"""
import re
import threading

from core import outcome
from core.swallowed import note as _swallowed

ACTIONS = ["add", "scan", "list", "status", "on", "off", "volume", "volume_up", "volume_down", "mute", "unmute", "key", "app", "youtube", "input",
           "play", "pause", "stop", "clients", "page", "forget"]

PLUGIN = {
    "name": "home_devices",
    "description": (
        "Televizyon, projeksiyon ve modemi ev ağından kur ve yönet (Samsung, LG, Sony, Roku, Android TV/HY320, PJLink projeksiyon, DLNA televizyon, modem). "
        "add: kullanıcı IP adresi verince ('192.168.1.20 televizyon, buna bağlan', birkaç adres birden olabilir) cihazın markasını kendisi bulur, araştırır, bir yol olmazsa ötekini dener, kendini kurar, bitince haber verir; marka/model sorma; "
        "code: ekranda yazan eşleştirme kodu ya da cihazın anahtarı. scan: adres bilinmiyorsa ağı tara. Kurulu cihazda: on, off, volume (value 0-100), volume_up, volume_down, mute, unmute, "
        "key (key: home, back, up, down, left, right, ok, menu, settings, source, channel_up, channel_down, 0-9), app (value: youtube, netflix…), "
        "youtube (value: video adı ya da bağlantısı), input (value: hdmi 1), play, pause, stop, status, list, forget. Modem: status (internet), clients (ağda kim var), page (yönetim sayfası). "
        "Projeksiyonun ekranına bakarak çok adımlı iş için android_device action=do."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "enum": ACTIONS},
        "device": {"type": "STRING", "description": "Cihazın adı (salon tv, projeksiyon, modem). add: verilecek ad. Boşsa tek televizyon / projeksiyon"},
        "ip": {"type": "STRING", "description": "add: cihazın yerel IP adresi; birkaç tane virgülle"},
        "value": {"type": "STRING", "description": "volume: 0-100; volume_up/down: ne kadar; app: uygulama; youtube: video; input: hdmi 1"},
        "key": {"type": "STRING", "description": "key: kumanda tuşu"},
        "times": {"type": "INTEGER", "description": "key: kaç kez"},
        "code": {"type": "STRING", "description": "add: eşleştirme kodu ya da cihazın anahtarı"},
    }, "required": ["action"]},
}


def _tell(player, text: str) -> None:
    for way in ("request_say", "write_log"):
        say = getattr(player, way, None)
        if callable(say):
            try:
                say(text)
            except Exception as exc:                         # noqa: BLE001 - a window that is closing
                _swallowed(exc)
            return


def _which(said: str, known: dict, modem: bool = False) -> str:
    """The device meant; raises Trouble with the question when it is not clear."""
    from core.home_devices import Trouble
    from core.turkish import find, fold
    if not known:
        raise Trouble("Kurulu cihaz yok. Televizyonun, projeksiyonun ya da modemin IP adresini söyle; gerisini ben kurarım. Adresi bilmiyorsan “ağdaki cihazları tara” de.")
    hit = find(said, known) if fold(said) else []
    if not hit and fold(said):                               # "salon televizyonu" is "Salon TV"
        short = {re.sub(r"televizyon\w*", "tv", fold(n)): n for n in known}
        hit = [short[n] for n in find(re.sub(r"televizyon\w*", "tv", fold(said)), short)] if fold(said).split()[1:] else []
    if not hit and fold(said):
        words = fold(said)
        want = {"modem"} if re.search(r"modem|router|internet", words) else {"projector"} if "proje" in words else {"tv"} if re.search(r"\btv|televiz", words) else set()
        plain = re.fullmatch(r"(?:modem|router|internet|projeksiyon|projektor|tv|televizyon)\w*", words)         # "mutfak tv" is a name, and none has it
        hit = [n for n, r in known.items() if ("modem" if r["kind"] == "modem" else r.get("type")) in want] if plain else []
        if not hit:
            raise Trouble(f"“{said}” adında bir cihaz yok. Kurulu olanlar: {', '.join(known)}.")
    elif not hit:
        hit = [n for n, r in known.items() if (r["kind"] == "modem") is modem]
        if not hit:
            raise Trouble("Kurulu modem yok." if modem else "Kurulu televizyon ya da projeksiyon yok.")
    if len(hit) > 1:
        raise Trouble(f"Hangisi: {', '.join(hit)}?")
    return hit[0]


def _add(ips: list, name: str, code: str, player) -> str:
    from core import home_devices as H
    said, unknown = [], False
    for ip in ips:
        try:
            how, text = H.install(ip, name if len(ips) == 1 else "", code, lambda t: _tell(player, f"[DEVICE SETUP] {t} | Kullanıcıya bunu hemen, bir cümlede söyle."))
            unknown |= how == "unknown"
            said.append({"ready": "HAZIR — ", "needs": "EKSİK — ", "unknown": "TANINMADI — "}[how] + text)
        except H.Trouble as exc:
            said.append(f"KURULAMADI — {exc}")
        except Exception as exc:                             # noqa: BLE001 - told, never lost in a thread
            said.append(f"KURULAMADI — {ip}: {str(exc)[:160]}")
    return " ".join(said) + (" Kullanıcıya marka ya da model sorma: dev_agent'a bu bilgilerle 'bu cihaz için sürücü yaz' işini ver ve bunu söyle." if unknown else "")


def _scan(_player) -> str:
    from core import home_devices as H
    known = {r.get("ip"): n for n, r in H.devices().items()}
    rows = H.scan()
    if not rows:
        return "Ağda yönetebileceğim bir televizyon, projeksiyon ya da modem bulamadım. Cihazlar açık ve bu bilgisayarla aynı ağda olmalı."
    return "Bulduklarım: " + "; ".join(f"{ip} {H.KINDS[kind]}{f' ({model})' if model else ''}{f' — kurulu: {known[ip]}' if ip in known else ''}" for ip, kind, model in rows) + ". Kurulmamış olanları kurayım mı?"


def _beside(job, player, first: str, mark: str) -> str:
    """Runs beside the conversation when somebody is there to be told, else at once."""
    if not callable(getattr(player, "request_say", None)):
        return job()

    def work():
        try:
            text = job()
        except Exception as exc:                             # noqa: BLE001
            text = f"İş yarıda kaldı: {str(exc)[:160]}"
        _tell(player, f"[{mark}] {text} | Kullanıcıya sonucu kısaca söyle; yalnız HAZIR yazanlar kuruldu." if mark == "DEVICE SETUP" else f"[{mark}] {text} | Kullanıcıya kısaca söyle.")
    threading.Thread(target=work, daemon=True, name="home-devices").start()
    return f"[STARTED] {first}"


def _order(act: str, p: dict):
    """The order as a function of the device; raises Trouble when something is missing."""
    from core.home_devices import Trouble
    from core.turkish import number
    value = str(p.get("value") or "").strip()
    if act in ("volume", "volume_up", "volume_down"):
        n = number(value) if value else None
        if act == "volume":
            if n is None or not 0 <= n <= 100:
                raise Trouble("Ses kaç olsun? 0-100.")
            return lambda w: w.volume_to(int(n))
        return lambda w: w.step_volume(act == "volume_up", max(1, min(50, int(n or 5))))
    if act in ("mute", "unmute"):
        return lambda w: w.mute(act == "mute")
    if act in ("play", "pause", "stop"):
        return lambda w: w.media(act)
    if act == "key":
        from core.adb_control import KEY_WORDS
        said = str(p.get("key") or value).casefold().strip()
        key = {"kaynak": "source", "kanal yukarı": "channel_up", "kanal aşağı": "channel_down", "play_pause": "play", "enter": "ok"}.get(KEY_WORDS.get(said, said), KEY_WORDS.get(said, said))
        if not key:
            raise Trouble("Hangi tuş?")
        if key == "power":
            return lambda w: w.off() if w.alive() else w.on()
        return lambda w: w.press(key, int(p.get("times") or 1))
    if act in ("app", "input") and not value:
        raise Trouble("Hangi uygulama?" if act == "app" else "Hangi giriş? Örneğin HDMI 1.")
    if act == "youtube":
        from core import youtube_find
        video, title = youtube_find.first(value) if value else ("", "")
        if not video:
            raise Trouble(f"“{value}” için video bulamadım." if value else "Hangi video?")
        return lambda w: w.youtube(video) + (f" ({title[:80]})" if title else "")
    return {"on": lambda w: w.on(), "off": lambda w: w.off(), "app": lambda w: w.app(value), "input": lambda w: w.input(value)}[act]


def _status(way) -> str:
    if way.kind == "modem":
        return way.state()
    if not way.alive():
        return f"{way.name} kapalı ya da cevap vermiyor."
    try:
        return f"{way.name} açık, ses {way.volume()}."
    except Exception as exc:                                 # noqa: BLE001 - one that does not tell its sound
        _swallowed(exc)
        return f"{way.name} açık."


def run(parameters: dict, player=None) -> str:
    from core import home_devices as H
    try:
        p = parameters or {}
        act = str(p.get("action") or "list").strip().lower()
        said = str(p.get("device") or "").strip()
        if act not in ACTIONS:
            return f"Bilinmeyen işlem; şunlar var: {', '.join(ACTIONS)}."
        if act == "add":
            ips = H.addresses(str(p.get("ip") or "") or said)
            if not ips and p.get("code") and len(H.waiting) == 1:
                ips = list(H.waiting)                        # the code that stands on the screen of the one being set up
            if not ips:
                return "Cihazın IP adresini söyle (televizyonun ayarlarında Ağ → Ağ durumu'nda yazar). Bilmiyorsan “ağdaki cihazları tara” de."
            for ip in ips:
                H.private(ip)
            name = "" if H.addresses(said) else said
            return _beside(lambda: _add(ips, name, str(p.get("code") or ""), player), player,
                           f"{', '.join(ips)} adresine bakıyorum: cihazı tanıyıp araştıracağım ve kendimi kuracağım, hazır olunca söyleyeceğim. Daha kurulmadı.", "DEVICE SETUP")
        if act == "scan":
            return _beside(lambda: _scan(player), player, "Ağı tarıyorum; yarım dakika sürebilir, bulduklarımı söyleyeceğim.", "DEVICE SCAN")
        known = H.devices()
        if act == "list":
            return "Kurulu cihazlar: " + "; ".join(f"{n} ({r.get('model') or H.KINDS[r['kind']]}, {r.get('ip')})" for n, r in known.items()) + "." if known else _none(H)
        name = _which(said, known, modem=act in ("clients", "page"))
        if act == "forget":
            H.keep(name, None)
            if known[name]["kind"] == "android":
                from core import adb_control, statefile
                with statefile.changing(adb_control._STATE):
                    d = adb_control._load()
                    d.get("devices", {}).pop(name, None)
                    adb_control._save(d)
            return f"{name} silindi; yeniden kurmak için IP adresini söylemen yeter."
        if act == "clients":
            return _beside(lambda: _clients(H), player, "Ağdaki cihazları sayıyorum.", "NETWORK")
        if act == "page":
            if known[name]["kind"] != "modem":
                return f"{name} bir modem değil; yönetim sayfası yalnız modem için."
            return H.act(name, lambda w: w.page())
        order = _status if act == "status" else _order(act, p)
        try:
            return H.act(name, order)
        except H.Trouble as exc:                             # what was found out about this model when it was set up
            known_for = [str(t) for t in known[name].get("likely") or []]
            return str(exc) + (f" Bu modelde sık görülen: {outcome.untrusted('web', '; '.join(known_for))}" if known_for else "")
    except H.Trouble as exc:
        return str(exc)
    except Exception as exc:                                 # noqa: BLE001 - a tool never raises
        return f"Cihaz kontrolü başarısız: {exc}"


def _none(H) -> str:
    try:
        return _which("", {})
    except H.Trouble as exc:
        return str(exc)


def _clients(H) -> str:
    ips, names = H.sweep(), {r.get("ip"): n for n, r in H.devices().items()}
    return f"Ağda {len(ips)} cihaz cevap verdi: " + ", ".join(f"{ip}{f' ({names[ip]})' if ip in names else ''}" for ip in ips[:40]) + "." if ips else "Ağda cevap veren cihaz bulamadım."

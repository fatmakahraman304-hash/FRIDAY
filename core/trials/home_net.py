"""Trials: televisions, a projector and a modem by their address. Every one of them is a stand-in on this computer that speaks the real protocol."""
from __future__ import annotations

import contextlib
import hashlib
import json
import socket
import threading

from core.trials import need, trial
from core.trials._kit import Screen, patch, server, use

HOME = "127.0.0.1"


@contextlib.contextmanager
def sockets(talk):
    """A websocket server: talk(connection)."""
    from websockets.exceptions import ConnectionClosed
    from websockets.sync.server import serve

    def one(ws):
        with contextlib.suppress(ConnectionClosed):
            talk(ws)
    with serve(one, HOME, 0) as s:
        threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            yield s.socket.getsockname()[1]
        finally:
            s.shutdown()


class Lg:
    """A webOS television that asks its owner once."""

    def __init__(self):
        self.volume, self.muted, self.did, self.keys, self.allow, self.asked = 10, False, [], [], True, 0
        self.port = 0

    def talk(self, ws):
        if ws.request.path == "/pad":
            for m in ws:
                self.keys.append(m.split("name:")[1].strip())
            return
        for raw in ws:
            m = json.loads(raw)
            if m["type"] == "register":
                if m["payload"].get("client-key") != "anahtar1":
                    self.asked += 1
                    ws.send(json.dumps({"type": "response", "id": m["id"], "payload": {"pairingType": "PROMPT", "returnValue": True}}))
                    if not self.allow:
                        ws.send(json.dumps({"type": "error", "id": m["id"], "error": "403 User denied access"}))
                        continue
                ws.send(json.dumps({"type": "registered", "id": m["id"], "payload": {"client-key": "anahtar1"}}))
                continue
            what, p, back = m["uri"].removeprefix("ssap://"), m["payload"], {"returnValue": True}
            self.did.append((what, p))
            if what == "audio/setVolume":
                self.volume = p["volume"]
            elif what == "audio/getVolume":
                back["volumeStatus"] = {"volume": self.volume}
            elif what.endswith("getPointerInputSocket"):
                back["socketPath"] = f"ws://{HOME}:{self.port}/pad"
            ws.send(json.dumps({"type": "response", "id": m["id"], "payload": back}))


class Samsung:
    def __init__(self):
        self.keys, self.apps, self.power, self.tokens = [], [], "on", []

    def http(self, method, path, _body, _h):
        if path == "/api/v2/":
            return 200, {"device": {"modelName": "QE55", "wifiMac": "aa:bb:cc:dd:ee:01", "PowerState": self.power, "TokenAuthSupport": "false"}}
        if method == "POST" and path.endswith("/11101200001"):
            self.apps.append(path.rsplit("/", 1)[-1])
            return 200, {"ok": True}
        return 404, {}

    def talk(self, ws):
        self.tokens.append("token=77" in ws.request.path)
        ws.send(json.dumps({"event": "ms.channel.connect", "data": {"token": "77"}}))
        for raw in ws:
            key = json.loads(raw)["params"]["DataOfCmd"]
            self.keys.append(key)
            if key == "KEY_POWER":
                self.power = "standby"


class Sony:
    """A Bravia that shows a code on its screen; its leave ends when `forget` is set."""

    def __init__(self):
        self.volume, self.power, self.app, self.ircc, self.pin, self.leave, self.n = 10, "active", "", [], "", "", 0

    def http(self, _m, path, body, h):
        h = {k.lower(): v for k, v in h.items()}
        if path.endswith("/accessControl"):
            import base64
            known = self.leave and h.get("cookie") == "auth=" + str(self.n - 1)          # the one before may be renewed
            if h.get("authorization") == "Basic " + base64.b64encode(f":{self.pin}".encode()).decode() and self.pin or known:
                self.n += 1
                self.leave = f"auth={self.n}"
                return 200, {"result": []}, "application/json", {"Set-Cookie": self.leave + "; Path=/sony/; Max-Age=1209600"}
            self.pin = "4821"
            return 401, {"error": [401, "Unauthorized"]}
        ok = bool(self.leave) and h.get("cookie") == self.leave
        if path.endswith("/ircc"):
            if not ok:
                return 403, ""
            self.ircc.append(body.decode().split("<IRCCCode>")[1].split("<")[0])
            return 200, "<ok/>", "text/xml"
        q = json.loads(body)
        if q["method"] == "getInterfaceInformation":
            return 200, {"result": [{"modelName": "KD-55", "productName": "BRAVIA"}]}
        if q["method"] != "getPowerStatus" and not ok:
            return 403, {"error": [403, "Forbidden"]}
        p = (q["params"] or [{}])[0]
        if q["method"] == "setAudioVolume":
            self.volume = int(p["volume"])
        if q["method"] == "setPowerStatus":
            self.power = "active" if p["status"] else "standby"
        if q["method"] == "setActiveApp":
            self.app = p["uri"]
        return 200, {"result": {"getVolumeInformation": [[{"target": "speaker", "volume": self.volume}]], "getPowerStatus": [{"status": self.power}],
                                "getRemoteControllerInfo": [{}, [{"name": "Home", "value": "KOD=="}]], "getApplicationList": [[{"title": "YouTube", "uri": "yt://1"}]]}.get(q["method"], [])}


@contextlib.contextmanager
def beamer(password: str = ""):
    """A PJLink projector. Yields (port, state)."""
    state = {"POWR": "0", "INPT": "11", "AVMT": "30"}
    s = socket.create_server((HOME, 0))

    def live():
        while True:
            try:
                c, _at = s.accept()
            except OSError:
                return
            with c, contextlib.suppress(ConnectionError):        # somebody who only looked whether the door is open
                c.sendall(b"PJLINK 1 498e4a67\r" if password else b"PJLINK 0\r")
                got = c.recv(200).decode().strip()
                sign, _x, order = got.partition("%1")
                if not got:
                    continue
                if password and sign != hashlib.md5(("498e4a67" + password).encode(), usedforsecurity=False).hexdigest():
                    c.sendall(b"PJLINK ERRA\r")
                    continue
                what, value = order.split(" ", 1)
                if value == "?":
                    back = {"INF1": "EPSON", "INF2": "EB-X"}.get(what, state.get(what, "ERR1"))
                else:
                    state[what], back = value, "OK"
                c.sendall(f"%1{what}={back}\r".encode())
    threading.Thread(target=live, daemon=True).start()
    try:
        yield s.getsockname()[1], state
    finally:
        s.close()


@contextlib.contextmanager
def house(ports: dict, **more):
    """home_devices alone with its stand-ins: nothing real is asked, nothing of the owner's is read or written. Yields what was saved."""
    from core import adb_control as A, home_devices as H
    saved: dict = {}
    shut = {k: 1 for k in H.PORTS}
    with patch.dict(H.PORTS, {**shut, **ports}), patch.object(H, "private", lambda ip: ip), patch.object(H, "ssdp", more.get("ssdp", lambda *_a, **_k: {})), \
            patch.object(H, "gateway", lambda: more.get("gateway", "")), patch.object(H, "neighbours", lambda: {}), \
            patch.object(H, "_receivers", lambda: more.get("receivers", [])), patch.object(H, "waiting", {}), patch.object(H, "_looks_like", lambda _ip: dict(more.get("looks", {"open": [], "said": ""}))), \
            patch("core.device_research.ask", more.get("research", lambda *_a: {})), \
            patch.object(A, "devices", lambda: {}), patch.object(A, "mdns_services", lambda: []), patch.object(A, "adb_path", lambda **_k: ""), \
            patch("memory.config_manager.get_plugin_config", lambda _n: json.loads(json.dumps(saved))), patch("memory.config_manager.save_plugin_config", lambda _n, v: saved.update(v)):
        yield saved


@trial("home_devices", "sahte LG, Samsung televizyon ve PJLink projeksiyon")
def _televisions(_tmp):
    from core import home_devices as H
    lg = Lg()
    with sockets(lg.talk) as port:
        lg.port = port
        text = {"name": "LG webOS TV", "maker": "LG Electronics", "model": "OLED55", "services": {}}
        with house({"lg": port}) as saved, patch.object(H, "upnp", lambda _ip: dict(text)):
            need("Kurulu cihaz yok" in use("home_devices", {"action": "volume", "value": "20"}), "kurulu cihaz yokken komut verdi")
            scr = Screen()
            first = use("home_devices", {"action": "add", "ip": HOME, "device": "Salon TV"}, scr)
            need("STARTED" in first and "Daha kurulmadı" in first, f"kurulum başlamadan kuruldu dedi: {first}")
            for _ in range(100):
                if any("HAZIR" in s for s in scr.said):
                    break
                threading.Event().wait(0.1)
            need(any("HAZIR — Salon TV" in s for s in scr.said) and any("Evet" in s for s in scr.said), f"kurulum söylenmedi: {scr.said}")
            need(saved["devices"]["Salon TV"]["token"] == "anahtar1", "televizyonun verdiği anahtar saklanmadı")
            need("ses 20" in use("home_devices", {"action": "volume", "value": "yirmi", "device": "salon televizyonu"}), "ses ayarlanmadı")
            use("home_devices", {"action": "volume_down", "value": "5"})
            use("home_devices", {"action": "app", "value": "netflix"})
            use("home_devices", {"action": "input", "value": "hdmi 2"})
            use("home_devices", {"action": "key", "key": "ana ekran"})
            for action in ("mute", "unmute", "play", "pause", "stop"):
                use("home_devices", {"action": action})
            with patch("core.youtube_find.first", lambda _q: ("abcdefghijk", "Boğaz")):
                need("Boğaz" in use("home_devices", {"action": "youtube", "value": "boğaz"}), "video açılmadı")
            need([p["mute"] for w, p in lg.did if w == "audio/setMute"] == [True, False] and {"media.controls/play", "media.controls/pause", "media.controls/stop"} <= {w for w, _p in lg.did}
                 and "abcdefghijk" in str(lg.did), f"sessiz, oynatma ya da video gitmedi: {lg.did}")
            need("Salon TV" in use("home_devices", {"action": "list"}), "kurulu cihaz listede yok")
            use("home_devices", {"action": "off", "device": "televizyon"})
            did = dict(lg.did)
            need(lg.volume == 15 and ("system.launcher/launch", {"id": "netflix"}) in lg.did and did["tv/switchInput"] == {"inputId": "HDMI_2"} and "system/turnOff" in did and lg.keys == ["HOME"],
                 f"LG komutları: {lg.did} {lg.keys} {lg.volume}")
            need(lg.asked == 1, "televizyon her komutta yeniden izin istedi")
    sam = Samsung()
    with server(sam.http) as (url, _seen), sockets(sam.talk) as port:
        with house({"samsung": int(url.rsplit(":", 1)[1])}) as saved, patch.object(H, "_socket", _to(H._socket, port)), patch.object(H.time, "sleep", lambda _s: None):
            need("HAZIR" in use("home_devices", {"action": "add", "ip": HOME}), "Samsung kurulmadı")
            need("sayıyla" in use("home_devices", {"action": "volume", "value": "20"}), "okunamayan ses ayarlandı dedi")
            use("home_devices", {"action": "volume_up", "value": "3"})
            use("home_devices", {"action": "app", "value": "netflix"})
            need("kapandı" in use("home_devices", {"action": "off"}) and sam.keys == ["KEY_VOLUP"] * 3 + ["KEY_POWER"] and sam.apps == ["11101200001"], f"Samsung: {sam.keys} {sam.apps}")
            need("zaten kapalı" in use("home_devices", {"action": "off"}) and sam.keys.count("KEY_POWER") == 1, "kapalı televizyona kapat denince açtı")
            need(sam.tokens[0] is False and all(sam.tokens[1:]), "izin anahtarı sonraki komutlarda kullanılmadı")
    sony = Sony()
    with server(sony.http) as (url, _seen), house({"sony": int(url.rsplit(":", 1)[1])}) as saved, patch.object(H.time, "sleep", lambda _s: None):
        need("4 haneli" in use("home_devices", {"action": "add", "ip": HOME, "device": "Sony"}) and not saved, "Sony kod çıkarmadan kuruldu")
        need("HAZIR — Sony" in use("home_devices", {"action": "add", "code": "4821"}), "ekrandaki kodla kurulmadı")
        sony.leave, sony.n = f"auth={sony.n + 1}", sony.n + 1                     # some weeks later
        need("ses 25" in use("home_devices", {"action": "volume", "value": "25"}) and sony.volume == 25, "izni biten Sony yeniden tanışmadı")
    told = []
    with server(lambda *_a: (200, "<html><title>Vestel 43</title></html>", "text/html")) as (url, _seen), \
            house({}, looks={"open": [8080], "said": "Vestel 43"}, research=lambda *a: told.append(a) or {"way": "dlna", "step": "", "likely": []}):
        need("TANINMADI" not in use("home_devices", {"action": "add", "ip": HOME}) and told and "Vestel" in told[0][0], f"tanımadığını araştırmadı: {told}")
    with beamer("sifre") as (port, state), house({"pjlink": port}) as saved:
        need("KURULAMADI" in use("home_devices", {"action": "add", "ip": HOME}) and not saved, "şifresi bilinmeyen projeksiyon kuruldu")
        need("HAZIR — Projeksiyon" in use("home_devices", {"action": "add", "ip": HOME, "code": "sifre"}), "projeksiyon kurulmadı")
        use("home_devices", {"action": "on", "device": "projeksiyonu"})
        use("home_devices", {"action": "input", "value": "hdmi 2"})
        need(state["POWR"] == "1" and state["INPT"] == "32", f"projeksiyon: {state}")
        need("silindi" in use("home_devices", {"action": "forget"}) and not saved["devices"], "cihaz unutulmadı")
    need("ev ağının adresi değil" in use("home_devices", {"action": "add", "ip": "8.8.8.8"}), "internet adresine bağlanmaya kalktı")
    return True, "adresten tanıdı, izin istedi, kuruldu ve söyledi; ses cihazdan okundu, uygulama, HDMI, tuş ve kapatma gitti; ev dışı adres reddedildi"


def _to(real, port):
    return lambda url, timeout=5: real(f"ws://{HOME}:{port}/" + url.split("/", 3)[3], timeout)


_MODEM = """<?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0"><device><friendlyName>Ev Modemi</friendlyName><manufacturer>Huawei</manufacturer><modelName>HG</modelName>
<deviceList><device><serviceList><service><serviceType>urn:schemas-upnp-org:service:WANPPPConnection:1</serviceType><controlURL>/ctl</controlURL></service></serviceList></device></deviceList></device></root>"""


@trial("home_modem", "sahte modem")
def _modem(_tmp):
    from core import home_devices as H, open_page
    opened = []

    def answer(_m, path, body, _h):
        if path == "/desc.xml":
            return 200, _MODEM, "text/xml"
        need(b"GetStatusInfo" in body, "modeme beklenmeyen komut gitti")
        return 200, ('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><u:R xmlns:u="x"><NewConnectionStatus>Connected</NewConnectionStatus>'
                     "<NewUptime>100800</NewUptime></u:R></s:Body></s:Envelope>"), "text/xml"
    with server(answer) as (url, _seen), house({}, gateway=HOME, ssdp=lambda *_a, **_k: {HOME: {url + "/desc.xml"}}), patch.object(H.Modem, "alive", lambda _s: True), \
            patch.object(open_page, "page", lambda u: opened.append(u) or True), patch.object(H, "sweep", lambda: [HOME, "192.168.1.7"]):
        need("HAZIR — Modem" in use("home_devices", {"action": "add", "ip": HOME}), "modem kurulmadı")
        said = use("home_devices", {"action": "status", "device": "modem"})
        need("internet bağlı" in said and "1 gün 4 saat" in said, f"modem durumu: {said}")
        need("2 cihaz" in use("home_devices", {"action": "clients"}) and "127.0.0.1 modem" in use("home_devices", {"action": "scan"}), "ağdaki cihazlar sayılmadı")
        use("home_devices", {"action": "page"})
        need(opened and HOME in opened[0], "modem sayfası açılmadı")
        need("kapatılamaz" in use("home_devices", {"action": "off", "device": "modem"}), "modemi kapattı dedi")
        need("televizyon ya da projeksiyon yok" in use("home_devices", {"action": "volume", "value": "20"}), "ses komutu modeme gitti")
    return True, "modem tanındı; internet durumu okundu, cihazlar sayıldı, sayfası açıldı; kapatma reddedildi"


@trial("home_research", "sahte arama ve model")
def _research(_tmp):
    """What is found out about a device by itself, and the devices handed to the projector for the time this computer is off."""
    from core import device_research as R, home_devices as H
    asked, sent = [], []
    with patch("actions.web_search.web_search", lambda p: asked.append(p["query"]) or "LG webOS: SSAP"), \
            patch("core.gemini.as_json", lambda *_a, **_k: {"way": "lg", "step": "Ekrandaki soruya Evet de", "likely": ["Uykudayken duymaz"]}):
        got = R.ask("LG OLED55", "eşleşmedi", tuple(H.WAYS))
    need(got["way"] == "lg" and "LG OLED55" in asked[0], f"cihaz araştırılmadı: {asked} {got}")
    hub = {"id": "rx1", "home": [{"name": "Mutfak TV", "kind": "roku", "ip": "192.168.1.7", "model": "Roku"}]}
    with house({}, receivers=[hub]) as saved, patch("core.sync_hub.send_home", lambda d, a: sent.append(json.loads(a))), patch("core.sync_hub.memory_key", lambda: ""):
        H.keep("Salon TV", {"kind": "lg", "ip": "192.168.1.5", "token": "gizli"})
        need("Mutfak TV" in H.catch_up() and len(saved["devices"]) == 2, "telefondan kurulan televizyon bilgisayarda bilinmiyor")
    need(sent and "Salon TV" in sent[0]["devices"] and "gizli" not in str(sent), f"projeksiyona giden: {sent}")
    return True, "marka ve sık arızaları kendisi araştırdı; cihazlar projeksiyona iletildi, şifresiz hafızaya anahtar yazılmadı, telefondan kurulan burada da bilindi"

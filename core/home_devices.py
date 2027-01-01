"""Televisions, projectors and the modem on the owner's own network: from an address to a device that obeys.

The owner gives an IP address and nothing else. `identify` asks the address what it is, `install` sets up the way to talk to it
(pairing, the key the television gives out, ADB and the Alıcı on an Android one) and looks whether it answers, and `act` gives it
orders. Ways, each the device's own local one, without a cloud account:

    samsung   Tizen televisions (2016 on): websocket remote, apps over REST
    lg        webOS televisions: SSAP websocket, the owner presses "allow" once
    sony      Bravia: REST with the pre-shared key the owner set on the television
    roku      Roku boxes and televisions: ECP
    pjlink    office and cinema projectors: PJLink
    android   Android / Google TV and projectors (HY320): core/adb_control.py does the work
    dlna      any other television: sound and playing through UPnP
    modem     the router: state, its page, who is at home on the network

Only private addresses are ever spoken to. What was ordered is read back where the device can tell; where it cannot, the answer
says so. Trouble carries a sentence for the owner.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import http.client
import ipaddress
import json
import re
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urljoin, urlsplit
from xml.sax.saxutils import escape

from core.swallowed import note as _swallowed

NS = "home_devices"
PORTS = {"samsung": 8001, "samsung_tls": 8002, "lg_tls": 3001, "lg": 3000, "roku": 8060, "pjlink": 4352, "sony": 80, "adb": 5555,
         "androidtv": 6466, "ssdp": 1900}
KINDS = {"samsung": "Samsung televizyon", "lg": "LG televizyon", "sony": "Sony televizyon", "roku": "Roku", "pjlink": "projeksiyon (PJLink)",
         "android": "Android TV / projeksiyon", "dlna": "televizyon (DLNA)", "modem": "modem"}
LIMIT = 512 * 1024
PAIR_S = 60                                                  # how long the owner has to press "allow" on the television
_lock = threading.RLock()


class Trouble(Exception):
    """What went wrong, as a sentence for the owner."""


class Denied(Trouble):
    """The device asks for a leave it has not given."""


# ── addresses ────────────────────────────────────────────────────────────────

def private(ip: str) -> str:
    """The address, when it is one of the home network; anything else is refused."""
    try:
        a = ipaddress.ip_address(str(ip).strip())
    except ValueError:
        raise Trouble(f"“{str(ip)[:40]}” bir IP adresi değil; 192.168.1.20 gibi olmalı.") from None
    if a.version != 4 or not any(a in ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        raise Trouble(f"{a} ev ağının adresi değil; yalnız özel yerel adreslere (192.168.…, 10.…) bağlanırım.")
    return str(a)


def addresses(text: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?!\.?\d)", str(text or ""))))


def is_open(ip: str, port: int, timeout: float = 0.6) -> bool:
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True
    except OSError:
        return False


def _said(cmd: list[str]) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=6, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError) as exc:
        _swallowed(exc)
        return ""


def gateway() -> str:
    """The modem's address, as this computer's own route says."""
    if sys.platform == "win32":
        m = re.search(r"\b0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)", _said(["route", "print", "-4", "0.0.0.0"]))
        return m.group(1) if m else ""
    m = re.search(r"default via (\d+\.\d+\.\d+\.\d+)", _said(["ip", "-4", "route"]))
    return m.group(1) if m else ""


def neighbours() -> dict:
    """{ip: mac} of whom this computer has spoken to lately."""
    out = {}
    for ip, mac in re.findall(r"(\d+\.\d+\.\d+\.\d+)\)?\s+(?:at\s+|dev\s+\S+\s+lladdr\s+)?((?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2})",
                              _said(["arp", "-a"] if sys.platform == "win32" else ["ip", "-4", "neigh"])):
        mac = mac.replace("-", ":").upper()
        if mac not in ("FF:FF:FF:FF:FF:FF", "00:00:00:00:00:00") and not mac.startswith("01:00:5E"):
            out[ip] = mac
    return out


def _mac(ip: str) -> str:
    return neighbours().get(ip, "")


# ── talking ──────────────────────────────────────────────────────────────────

class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_a, **_k):                   # a device never sends FRIDAY to another address
        return None


_WEB = urllib.request.build_opener(urllib.request.ProxyHandler({}), _Stay)


def _http(url: str, data: bytes | None = None, headers: dict | None = None, method: str | None = None, timeout: float = 4) -> tuple[bytes, dict]:
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    with _WEB.open(req, timeout=timeout) as r:               # noqa: S310 - http to a private address, checked by the callers
        return r.read(LIMIT), {k.lower(): v for k, v in r.headers.items()}


def _json(raw: bytes) -> dict:
    data = json.loads(raw.decode("utf-8", "replace"))
    if not isinstance(data, dict):
        raise ValueError("beklenmeyen cevap")
    return data


def _xml(raw: bytes) -> ET.Element:
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ValueError("beklenmeyen belge")
    root = ET.fromstring(raw)                                # noqa: S314 - no document type, no entities
    for e in root.iter():
        e.tag = str(e.tag).rsplit("}", 1)[-1]
    return root


def _clean(text, most: int = 50) -> str:
    """A name a device gives itself: somebody else's words, so letters, digits and little else."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w .+/()'&-]", " ", str(text or ""))).strip()[:most]


_LOST = (OSError, ValueError, KeyError, TypeError, AttributeError, ET.ParseError, http.client.HTTPException)


@contextlib.contextmanager
def _socket(url: str, timeout: float = 5):
    """A websocket to a device. Televisions sign their certificate themselves, so it proves nothing and is not asked for."""
    from websockets.exceptions import WebSocketException
    from websockets.sync.client import connect
    u = urlsplit(url)
    ctx = None
    if u.scheme == "wss":
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    try:
        raw = socket.create_connection((u.hostname, u.port), timeout=timeout)      # given ready, so no proxy is asked
        with connect(url, sock=raw, ssl=ctx, open_timeout=timeout, close_timeout=1, max_size=LIMIT) as ws:
            yield ws
    except WebSocketException as exc:
        raise OSError(f"bağlantı koptu ({type(exc).__name__})") from exc


def _hear(ws, until: float) -> dict:
    left = until - time.monotonic()
    if left <= 0:
        raise TimeoutError("zamanında cevap gelmedi")
    return _json(str(ws.recv(timeout=left)).encode())


# ── UPnP: what a device says about itself, and the services it has ───────────

def ssdp(ip: str = "", want: str = "ssdp:all", seconds: float = 1.5) -> dict:
    """{ip: {description addresses}}. With an `ip` only that one is asked."""
    found: dict = {}
    ask = f'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 1\r\nST: {want}\r\n\r\n'.encode()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        for to in ([ip] if ip else []) + ["239.255.255.250"]:
            try:
                s.sendto(ask, (to, PORTS["ssdp"]))
            except OSError as exc:
                _swallowed(exc)
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            s.settimeout(left)
            try:
                raw, at = s.recvfrom(8192)
            except TimeoutError:
                break
            except OSError:                                  # Windows says so when a device refused the port
                continue
            m = re.search(rb"(?im)^location:\s*(\S+)", raw)
            where = m.group(1).decode("ascii", "ignore") if m else ""
            if (not ip or at[0] == ip) and urlsplit(where).hostname == at[0]:          # a device speaks for itself only
                found.setdefault(at[0], set()).add(where)
    return found


def _describe(where: str) -> dict:
    """{"name", "maker", "model", "services": {short type: control address}} of one description."""
    root = _xml(_http(where)[0])
    dev = root.find(".//device")
    out = {"name": _clean(dev.findtext("friendlyName")), "maker": _clean(dev.findtext("manufacturer")), "model": _clean(dev.findtext("modelName")), "services": {}}
    for s in root.iter("service"):
        kind, control = str(s.findtext("serviceType") or ""), urljoin(where, str(s.findtext("controlURL") or ""))
        if urlsplit(control).hostname == urlsplit(where).hostname:
            out["services"][kind.split(":service:")[-1].split(":")[0]] = [kind, control]
    return out


def upnp(ip: str) -> dict:
    """Everything the device at `ip` describes, put together."""
    out = {"name": "", "maker": "", "model": "", "services": {}}
    for where in sorted(ssdp(ip).get(ip, ()))[:8]:
        try:
            d = _describe(where)
        except _LOST as exc:
            _swallowed(exc)
            continue
        out["services"].update(d.pop("services"))
        out.update({k: v for k, v in d.items() if v and not out[k]})
    return out


def _soap(service: list, action: str, **fields) -> dict:
    kind, url = service
    body = (f'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
            f'<s:Body><u:{action} xmlns:u="{escape(kind)}">' + "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in fields.items()) + f"</u:{action}></s:Body></s:Envelope>")
    raw, _h = _http(url, body.encode(), {"Content-Type": 'text/xml; charset="utf-8"', "SOAPACTION": f'"{kind}#{action}"'})
    return {e.tag: e.text or "" for e in _xml(raw).iter() if len(e) == 0}


# ── the devices that are known ───────────────────────────────────────────────

def _kept() -> dict:
    from memory.config_manager import get_plugin_config
    kept = get_plugin_config(NS).get("devices")
    return {str(k): v for k, v in kept.items() if isinstance(v, dict) and v.get("kind") in KINDS} if isinstance(kept, dict) else {}


def devices() -> dict:
    """{name: what is known}; a projector ADB has learned already is one of them without being added again."""
    from core import adb_control as A
    out = _kept()
    mine = {r.get("ip") for r in out.values()}
    for name, d in A.devices().items():
        ip = str(d.get("ip") or "").split(":")[0]
        if ip and name not in out and ip not in mine:
            out[name] = {"kind": "android", "ip": ip, "type": d.get("kind") or "projector", "model": _clean(f"{d.get('maker', '')} {d.get('model', '')}")}
    return out


def keep(name: str, rec: dict | None) -> None:
    """Saved with the keys (encrypted on Windows, memory/secret_storage.py); None forgets it."""
    from memory.config_manager import save_plugin_config
    with _lock:
        all_ = _kept()
        if rec is None:
            all_.pop(name, None)
        else:
            all_[name] = rec
        gone = [n for n in _gone() if n != name] + [name] * (rec is None)
        save_plugin_config(NS, {"devices": all_, "gone": gone[-40:]})
    share({name: rec})


def _gone() -> list:
    """Names the owner had forgotten: a projector that still knows one does not bring it back."""
    from memory.config_manager import get_plugin_config
    kept = get_plugin_config(NS).get("gone")
    return [str(n) for n in kept] if isinstance(kept, list) else []


# ── the projector's Alıcı knows the same devices, so the phone drives them while this computer is off ──

def _receivers() -> list:
    from core import sync_hub
    return [d for d in sync_hub.devices() if d.get("kind") == "receiver" and not d.get("carried") and "devices" in (d.get("caps") or [])]


def share(what: dict) -> int:
    """Tells every Alıcı about these devices ({name: record, or None to forget it}). How many were told. A device's key goes along only
    where the shared memory is sealed; else the Alıcı gets its own from the television."""
    from core import sync_hub
    try:
        sealed = bool(sync_hub.memory_key())
        out = {n: None if r is None else {k: v for k, v in r.items() if k in ("kind", "ip", "type", "model", "mac", "tls", "likely") or k == "token" and sealed}
               for n, r in what.items() if r is None or r.get("kind") != "android"}
        told = _receivers() if out else []
        for d in told:
            sync_hub.send_home(d["id"], json.dumps({"action": "share", "devices": out}, ensure_ascii=False))
        return len(told)
    except Exception as exc:                                 # noqa: BLE001 - the devices work from here all the same
        _swallowed(exc)
        return 0


def catch_up() -> str:
    """Now and then: what was set up from the phone is known here too, and a projector that was put on anew learns what this computer knows."""
    from memory.config_manager import save_plugin_config
    new, mine = [], _kept()
    for d in _receivers():
        theirs = [r for r in d.get("home") or [] if isinstance(r, dict) and r.get("kind") in KINDS and r.get("name")]
        for r in theirs:
            name = _clean(r["name"], 40)
            if name in mine or name in _gone() or any(m.get("ip") == r.get("ip") for m in mine.values()):
                continue
            try:
                mine[name] = {"kind": r["kind"], "ip": private(r.get("ip")), "type": "projector" if r.get("type") == "projector" else "tv", "model": _clean(r.get("model")),
                              **{k: str(r[k])[:600] for k in ("mac", "token") if r.get(k)}, **({"tls": False} if r.get("tls") is False else {})}
            except Trouble:
                continue
            new.append(name)
        if not theirs and mine:
            share(mine)
    if new:
        with _lock:
            save_plugin_config(NS, {"devices": {**_kept(), **{n: mine[n] for n in new}}})
    return f"Telefondan kurulan cihazlar burada da hazır: {', '.join(new)}." if new else ""

# ── the ways ─────────────────────────────────────────────────────────────────

YOUTUBE = "https://www.youtube.com/watch?v="
_APP_WORDS = {"prime video": "prime", "amazon": "prime", "disney plus": "disney", "disney+": "disney", "you tube": "youtube"}


class Way:
    """One kind of device. Every method may raise Trouble; what is not there falls back on UPnP."""
    kind = ""
    KEYS: dict = {}
    APPS: dict = {}

    def __init__(self, name: str, rec: dict):
        self.name, self.rec, self.ip = name, rec, str(rec.get("ip") or "")

    @classmethod
    def probe(cls, _ip: str) -> dict | None:
        return None

    def setup(self, _code: str, _tell) -> str:
        """Makes it ready and returns what is still missing ('' when nothing)."""
        return ""

    def alive(self) -> bool:
        return False

    def key(self, _key: str, _times: int = 1) -> str:
        raise Trouble(f"{self.name} kumanda tuşu almıyor; yalnız ses ve oynatma komutu alıyor.")

    def press(self, key: str, times: int) -> str:
        code = self.KEYS.get(key)
        if code is None:
            raise Trouble(f"{self.name} için “{key}” tuşu yok. Olanlar: {', '.join(self.KEYS)}.")
        return self.key(code, max(1, min(30, times)))

    def app(self, _name: str) -> str:
        raise Trouble(f"{self.name} uygulama açma komutu almıyor.")

    def off(self) -> str:
        raise Trouble(f"{self.name} ağdan kapatılamıyor.")

    def on(self) -> str:
        """Nobody answers while it is off, so it is woken by its network card's address."""
        if self.alive():
            return f"{self.name} zaten açık."
        mac = self.rec.get("mac") or _mac(self.ip)
        if not mac:
            raise Trouble(f"{self.name} kapalı ve ağ kartı adresini bilmiyorum; bir kez kumandayla aç, sonra hep ben açarım.")
        from plugins import wake_lan
        for _ in range(3):
            wake_lan.send(mac)
            time.sleep(0.3)
        for _ in range(8):
            if self.alive():
                return f"{self.name} açıldı."
            time.sleep(1)
        if _again(self) and self.alive():
            return f"{self.name} açıldı."
        raise Trouble(f"{self.name} için uyandırma sinyali gönderdim ama cevap vermedi. Cihazın ağ ayarlarında “ağdan açma” (Wake-on-LAN / mobil cihazla aç) açık olmalı.")

    def input(self, _what: str) -> str:
        raise Trouble(f"{self.name} ağdan kaynak (HDMI) değiştirmiyor.")

    def _service(self, name: str):
        kept = self.rec.get("services") or {}
        if name not in kept and not self.rec.get("_asked"):
            self.rec["_asked"] = True
            kept = self.rec["services"] = {**kept, **upnp(self.ip)["services"]}
        return kept.get(name)

    def _sound(self):
        s = self._service("RenderingControl")
        if not s:
            raise Trouble(f"{self.name} ses düzeyini sayıyla almıyor; “sesi aç” ya da “sesi kıs” de.")
        return s

    def volume(self) -> int:
        return int(_soap(self._sound(), "GetVolume", InstanceID=0, Channel="Master")["CurrentVolume"])

    def set_volume(self, n: int) -> None:
        _soap(self._sound(), "SetVolume", InstanceID=0, Channel="Master", DesiredVolume=n)

    def step_volume(self, up: bool, by: int) -> str:
        now = self.volume()
        return self.volume_to(max(0, min(100, now + (by if up else -by))))

    def volume_to(self, n: int) -> str:
        n = max(0, min(100, int(n)))
        self.set_volume(n)
        got = None
        for _ in range(4):                                   # the television turns its number up step by step
            time.sleep(0.25)
            got = self.volume()
            if got == n:
                return f"{self.name}: ses {n} (cihazdan okundu)."
        raise Trouble(f"{self.name} sesi {n} yapma komutunu aldı ama ses hâlâ {got}.")

    def mute(self, on: bool) -> str:
        s = self._sound()
        _soap(s, "SetMute", InstanceID=0, Channel="Master", DesiredMute=int(on))
        got = _soap(s, "GetMute", InstanceID=0, Channel="Master").get("CurrentMute")
        if str(got).lower() not in (("1", "true") if on else ("0", "false")):
            raise Trouble(f"{self.name} sessiz komutunu aldı ama uygulamadı.")
        return f"{self.name}: ses {'kapatıldı' if on else 'açıldı'}."

    def media(self, what: str) -> str:
        s = self._service("AVTransport")
        if not s:
            return self.press(what, 1)
        _soap(s, {"play": "Play", "pause": "Pause", "stop": "Stop"}[what], InstanceID=0, **({"Speed": 1} if what == "play" else {}))
        return f"{self.name}: {'oynatma' if what == 'play' else 'duraklatma' if what == 'pause' else 'durdurma'} komutu gitti."

    def youtube(self, video: str) -> str:
        """DIAL: the television's YouTube app is opened on that film."""
        for where in ssdp(self.ip, "urn:dial-multiscreen-org:service:dial:1").get(self.ip, ()):
            try:
                base = _http(where)[1].get("application-url", "")
                if urlsplit(base).hostname == self.ip:
                    _http(base.rstrip("/") + "/YouTube", f"v={video}".encode(), {"Content-Type": "text/plain;charset=utf-8"}, timeout=8)
                    return f"{self.name}: YouTube videoyu açıyor."
            except _LOST as exc:
                _swallowed(exc)
        raise Trouble(f"{self.name} YouTube videosunu ağdan açmıyor; YouTube uygulamasını açabilirim.")

    def _app_ids(self, name: str) -> list:
        from core.turkish import find, fold
        said = _APP_WORDS.get(fold(name), name)
        hit = find(said, self.APPS)
        if not hit:
            raise Trouble(f"{self.name} için “{name}” uygulamasını bilmiyorum. Bildiklerim: {', '.join(self.APPS)}.")
        return list(self.APPS[hit[0]])


class Samsung(Way):
    kind = "samsung"
    KEYS = {"home": "KEY_HOME", "back": "KEY_RETURN", "up": "KEY_UP", "down": "KEY_DOWN", "left": "KEY_LEFT", "right": "KEY_RIGHT", "ok": "KEY_ENTER",
            "volume_up": "KEY_VOLUP", "volume_down": "KEY_VOLDOWN", "mute": "KEY_MUTE", "play": "KEY_PLAY", "pause": "KEY_PAUSE", "stop": "KEY_STOP",
            "rewind": "KEY_REWIND", "fast_forward": "KEY_FF", "channel_up": "KEY_CHUP", "channel_down": "KEY_CHDOWN", "menu": "KEY_MENU", "settings": "KEY_MENU",
            "source": "KEY_SOURCE", **{str(n): f"KEY_{n}" for n in range(10)}}
    APPS = {"youtube": ["111299001912", "9Ur5IzDKqV.TizenYouTube"], "netflix": ["3201907018807", "11101200001"], "prime": ["3201910019365", "3201512006785"],
            "disney": ["3201901017640", "MCmYXNxgcu.DisneyPlus"], "spotify": ["3201606009684"]}

    @classmethod
    def _info(cls, ip: str) -> dict:
        return _json(_http(f"http://{ip}:{PORTS['samsung']}/api/v2/", timeout=3)[0])["device"]

    @classmethod
    def probe(cls, ip):
        if not is_open(ip, PORTS["samsung"]):
            return None
        d = cls._info(ip)
        return {"model": _clean(f"Samsung {d.get('modelName') or ''}"), "mac": str(d.get("wifiMac") or "").upper(), "tls": str(d.get("TokenAuthSupport")).lower() == "true"}

    def _power(self) -> str:
        return str(self._info(self.ip).get("PowerState") or "")

    def alive(self):
        try:
            return self._power() in ("", "on")
        except _LOST:
            return False

    @contextlib.contextmanager
    def _remote(self, wait: float = 6):
        name = base64.b64encode(b"FRIDAY").decode()
        tls = self.rec.get("tls", True)
        url = f"{'wss' if tls else 'ws'}://{self.ip}:{PORTS['samsung_tls' if tls else 'samsung']}/api/v2/channels/samsung.remote.control?name={name}"
        if self.rec.get("token"):
            url += "&token=" + quote(str(self.rec["token"]))
        with _socket(url, 8) as ws:
            end = time.monotonic() + wait
            while True:
                try:
                    said = _hear(ws, end)
                except TimeoutError:
                    raise Trouble(f"{self.name} ekranındaki izin sorusuna cevap verilmedi. Kumandayla “İzin ver” deyip yeniden dene.") from None
                event = said.get("event")
                if event == "ms.channel.unauthorized":
                    raise Trouble(f"{self.name} FRIDAY'e izin vermiyor. Televizyonun ayarlarında Genel → Harici Cihaz Yöneticisi → Cihaz Bağlantı Yöneticisi → Cihaz Listesi'nden FRIDAY'e izin ver.")
                if event == "ms.channel.connect":
                    token = (said.get("data") or {}).get("token")
                    if token and str(token) != str(self.rec.get("token") or ""):
                        self.rec["token"] = str(token)
                        self.rec["_changed"] = True
                    yield ws
                    return

    def setup(self, _code, tell):
        if not self.alive():                                 # asleep it listens, but shows no question
            tell("Televizyon uykuda; önce onu açıyorum.")
            self.on()
        tell("Televizyonun ekranında izin sorusu çıkacak: kumandayla “İzin ver”e bas.")
        with self._remote(PAIR_S):
            return ""

    def key(self, key, times=1):
        with self._remote() as ws:
            for i in range(times):
                if i:
                    time.sleep(0.12)
                ws.send(json.dumps({"method": "ms.remote.control", "params": {"Cmd": "Click", "DataOfCmd": key, "Option": "false", "TypeOfRemote": "SendRemoteKey"}}))
            time.sleep(0.25)                                 # closed at once, the last key is lost
        return f"{self.name}: tuşa basıldı."

    def step_volume(self, up, by):
        try:
            return super().step_volume(up, by)
        except (Trouble, *_LOST):
            self.key("KEY_VOLUP" if up else "KEY_VOLDOWN", max(1, min(30, by)))
            return f"{self.name}: ses tuşuna {max(1, min(30, by))} kez basıldı."

    def app(self, name):
        for i in self._app_ids(name):
            try:
                _http(f"http://{self.ip}:{PORTS['samsung']}/api/v2/applications/{i}", b"", method="POST", timeout=6)
                return f"{self.name}: {name} açma komutu kabul edildi."
            except urllib.error.HTTPError as exc:            # not installed under this number
                _swallowed(exc)
        raise Trouble(f"{self.name} üzerinde {name} bulunamadı; yüklü olmayabilir.")

    def off(self):
        if not self.alive():
            return f"{self.name} zaten kapalı görünüyor."
        self.key("KEY_POWER")                                # the same key switches it on, so it is pressed only when it is on
        for _ in range(6):
            time.sleep(1)
            try:
                if self._power() not in ("", "on"):
                    return f"{self.name} kapandı."
            except _LOST:
                return f"{self.name} kapandı."
        raise Trouble(f"{self.name} kapatma tuşunu aldı ama hâlâ açık görünüyor.")

    def input(self, what):
        raise Trouble(f"{self.name} (Samsung) HDMI'yı ağdan doğrudan seçtirmiyor. Kaynak menüsünü açabilirim: “kaynak tuşuna bas” de.")


class Lg(Way):
    kind = "lg"
    KEYS = {"home": "HOME", "back": "BACK", "up": "UP", "down": "DOWN", "left": "LEFT", "right": "RIGHT", "ok": "ENTER", "menu": "MENU", "settings": "QMENU",
            "volume_up": "VOLUMEUP", "volume_down": "VOLUMEDOWN", "mute": "MUTE", "play": "PLAY", "pause": "PAUSE", "stop": "STOP", "rewind": "REWIND",
            "fast_forward": "FASTFORWARD", "channel_up": "CHANNELUP", "channel_down": "CHANNELDOWN", "source": "INPUT_HUB", **{str(n): str(n) for n in range(10)}}
    APPS = {"youtube": ["youtube.leanback.v4"], "netflix": ["netflix"], "prime": ["amazon"], "disney": ["com.disney.disneyplus-prod"], "spotify": ["spotify-beehive"],
            "tarayıcı": ["com.webos.app.browser"], "ayarlar": ["com.palm.app.settings"], "canlı yayın": ["com.webos.app.livetv"]}
    WANTS = ["LAUNCH", "LAUNCH_WEBAPP", "CONTROL_AUDIO", "CONTROL_DISPLAY", "CONTROL_INPUT_JOYSTICK", "CONTROL_INPUT_MEDIA_PLAYBACK", "CONTROL_INPUT_TV", "CONTROL_POWER",
             "CONTROL_MOUSE_AND_KEYBOARD", "READ_INSTALLED_APPS", "READ_RUNNING_APPS", "READ_INPUT_DEVICE_LIST", "READ_TV_CURRENT_CHANNEL", "READ_POWER_STATE"]

    @classmethod
    def probe(cls, ip):
        if not (is_open(ip, PORTS["lg_tls"]) or is_open(ip, PORTS["lg"])):
            return None
        d = upnp(ip)
        said = f"{d['maker']} {d['name']} {d['model']}".lower()
        return {"model": _clean(f"LG {d['model']}"), "services": d["services"]} if re.search(r"\blg\b|webos", said) else None

    @contextlib.contextmanager
    def _tv(self, wait: float = 6, tell=None):
        """Registered with the television; yields ask(uri, payload)."""
        tls = is_open(self.ip, PORTS["lg_tls"])
        with _socket(f"wss://{self.ip}:{PORTS['lg_tls']}/" if tls else f"ws://{self.ip}:{PORTS['lg']}/") as ws:
            hello = {"forcePairing": False, "pairingType": "PROMPT", "manifest": {"manifestVersion": 1, "appVersion": "1.0", "permissions": self.WANTS}}
            if self.rec.get("token"):
                hello["client-key"] = self.rec["token"]
            ws.send(json.dumps({"type": "register", "id": "register_0", "payload": hello}))
            end, n = time.monotonic() + wait, 0
            while True:
                try:
                    said = _hear(ws, end)
                except TimeoutError:
                    raise Trouble(f"{self.name} ekranındaki eşleştirme sorusuna cevap verilmedi. Kumandayla “Evet” deyip yeniden dene.") from None
                if said.get("type") == "registered":
                    got = (said.get("payload") or {}).get("client-key")
                    if got and got != self.rec.get("token"):
                        self.rec["token"], self.rec["_changed"] = str(got), True
                    break
                if said.get("type") == "error":
                    raise Trouble(f"{self.name} eşleşmeyi reddetti ({_clean(said.get('error'))}). Televizyonun ayarlarında Bağlantı → “Mobil uygulamalarla bağlan” açık olmalı.")
                if tell and (said.get("payload") or {}).get("pairingType"):
                    tell("Televizyonun ekranında eşleştirme sorusu var: kumandayla “Evet”e bas.")
                    tell = None

            def ask(uri, payload=None):
                nonlocal n
                n += 1
                ws.send(json.dumps({"type": "request", "id": f"f{n}", "uri": f"ssap://{uri}", "payload": payload or {}}))
                until = time.monotonic() + 5
                while (r := _hear(ws, until)).get("id") != f"f{n}":
                    pass
                back = r.get("payload") or {}
                if r.get("type") == "error" or back.get("returnValue") is False:
                    raise Trouble(f"{self.name} komutu kabul etmedi ({_clean(r.get('error') or back.get('errorText'))}).")
                return back
            yield ask

    def alive(self):
        return is_open(self.ip, PORTS["lg_tls"]) or is_open(self.ip, PORTS["lg"])

    def setup(self, _code, tell):
        with self._tv(PAIR_S, tell):
            return ""

    def key(self, key, times=1):
        with self._tv() as ask:
            path = str(ask("com.webos.service.networkinput/getPointerInputSocket").get("socketPath") or "")
            if urlsplit(path).hostname != self.ip:
                raise Trouble(f"{self.name} kumanda kanalını açmadı.")
            with _socket(path) as pad:
                for i in range(times):
                    if i:
                        time.sleep(0.12)
                    pad.send(f"type:button\nname:{key}\n\n")
                time.sleep(0.2)
        return f"{self.name}: tuşa basıldı."

    def volume(self):
        with self._tv() as ask:
            r = ask("audio/getVolume")
        return int((r.get("volumeStatus") or r)["volume"])

    def set_volume(self, n):
        with self._tv() as ask:
            ask("audio/setVolume", {"volume": n})

    def mute(self, on):
        with self._tv() as ask:
            ask("audio/setMute", {"mute": on})
        return f"{self.name}: ses {'kapatıldı' if on else 'açıldı'}."

    def media(self, what):
        with self._tv() as ask:
            ask(f"media.controls/{what}")
        return f"{self.name}: komutu aldı."

    def app(self, name):
        with self._tv() as ask:
            ask("system.launcher/launch", {"id": self._app_ids(name)[0]})
        return f"{self.name}: {name} açıldı."

    def youtube(self, video):
        with self._tv() as ask:
            ask("system.launcher/launch", {"id": "youtube.leanback.v4", "params": {"contentTarget": f"https://www.youtube.com/tv?v={video}"}})
        return f"{self.name}: YouTube videoyu açıyor."

    def off(self):
        if not self.alive():
            return f"{self.name} zaten kapalı görünüyor."
        with self._tv() as ask:
            ask("system/turnOff")
        return f"{self.name} kapatma komutunu kabul etti."

    def input(self, what):
        n = re.search(r"\d", what)
        if not n:
            raise Trouble("Hangi HDMI? 1, 2, 3 ya da 4.")
        with self._tv() as ask:
            ask("tv/switchInput", {"inputId": f"HDMI_{n.group()}"})
        return f"{self.name}: HDMI {n.group()} açıldı."


class Sony(Way):
    kind = "sony"
    NAMES = {"home": "Home", "back": "Return", "up": "Up", "down": "Down", "left": "Left", "right": "Right", "ok": "Confirm", "volume_up": "VolumeUp",
             "volume_down": "VolumeDown", "mute": "Mute", "play": "Play", "pause": "Pause", "stop": "Stop", "rewind": "Rewind", "fast_forward": "Forward",
             "channel_up": "ChannelUp", "channel_down": "ChannelDown", "menu": "ActionMenu", "settings": "ActionMenu", "source": "Input", **{str(n): f"Num{n}" for n in range(10)}}
    APPS = {"youtube": ["youtube"], "netflix": ["netflix"], "prime": ["prime video"], "disney": ["disney"], "spotify": ["spotify"]}

    def _proof(self) -> dict:
        """What shows the television who asks: the leave it gave after the code on its screen, or the owner's pre-shared key."""
        token = str(self.rec.get("token") or "")
        return {"Cookie": token} if token.startswith("auth=") else {"X-Auth-PSK": token} if token else {}

    def _register(self, pin: str = "") -> str:
        """Asks for leave. '' when it was given, else what is missing; without a pin the television puts a code on its screen."""
        body = json.dumps({"method": "actRegister", "id": 8, "version": "1.0",
                           "params": [{"clientid": "FRIDAY:1", "nickname": "FRIDAY", "level": "private"}, [{"value": "yes", "function": "WOL"}]]}).encode()
        proof = {"Authorization": "Basic " + base64.b64encode(f":{pin}".encode()).decode()} if pin else self._proof()
        try:
            _raw, heads = _http(f"http://{self.ip}:{PORTS['sony']}/sony/accessControl", body, {"Content-Type": "application/json", **proof})
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                return "Kod tutmadı; ekrandaki yeni 4 haneli kodu söyle." if pin else "Televizyonun ekranında 4 haneli bir kod çıktı; o kodu söyle."
            raise Trouble(f"{self.name} eşleşmeyi kabul etmedi ({exc.code}).") from None
        m = re.search(r"auth=[^;\s]+", heads.get("set-cookie", ""))
        if not m:
            return "Televizyon izin vermedi; ekranındaki soruyu onayla."
        self.rec["token"], self.rec["_changed"] = m.group(0), True
        return ""

    def _ask(self, service: str, method: str, *params, version: str = "1.0", again: bool = False):
        body = json.dumps({"method": method, "id": 1, "params": list(params), "version": version}).encode()
        try:
            r = _json(_http(f"http://{self.ip}:{PORTS['sony']}/sony/{service}", body, {"Content-Type": "application/json", **self._proof()})[0])
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                if not again and str(self.rec.get("token") or "").startswith("auth=") and self._register() == "":      # the television's leave ends after some weeks
                    return self._ask(service, method, *params, version=version, again=True)
                raise Denied(f"{self.name} beni tanımıyor; adresini yeniden söyle, ekranına bir kod çıkaracağım.") from None
            raise
        if "error" in r:
            code = (r["error"] or [0])[0]
            raise Denied(f"{self.name} izin vermedi.") if code in (401, 403) else Trouble(f"{self.name} komutu kabul etmedi ({code}).")
        return (r.get("result") or r.get("results") or [None])

    @classmethod
    def probe(cls, ip):
        if not is_open(ip, PORTS["sony"]):
            return None
        r = cls("", {"ip": ip})._ask("system", "getInterfaceInformation")[0]
        return {"model": _clean(f"Sony {r['modelName']}")} if r.get("modelName") else None

    def alive(self):
        try:
            return self._ask("system", "getPowerStatus")[0].get("status") == "active"
        except (Trouble, *_LOST):
            return False

    def setup(self, code, _tell):
        if re.fullmatch(r"\d{4}", code) and (missing := self._register(code)):
            self.rec["token"] = code                         # a pre-shared key may be four digits as well
            try:
                self._ask("system", "getSystemInformation")
                return ""
            except Denied:
                self.rec.pop("token")
                return missing
        if code and not self.rec.get("token"):
            self.rec["token"] = code
        try:
            self._ask("system", "getSystemInformation")
            return ""
        except Denied:
            self.rec.pop("token", None)
            return self._register()

    def press(self, key, times):
        name = self.NAMES.get(key)
        codes = {c.get("name"): c.get("value") for c in (self._ask("system", "getRemoteControllerInfo") + [None, None])[1] or []} if name else {}
        if not codes.get(name):
            raise Trouble(f"{self.name} için “{key}” tuşu yok.")
        for _ in range(max(1, min(30, times))):
            body = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
                    f'<u:X_SendIRCC xmlns:u="urn:schemas-sony-com:service:IRCC:1"><IRCCCode>{escape(codes[name])}</IRCCCode></u:X_SendIRCC></s:Body></s:Envelope>')
            _http(f"http://{self.ip}:{PORTS['sony']}/sony/ircc", body.encode(), {"Content-Type": "text/xml; charset=UTF-8", **self._proof(),
                                                                               "SOAPACTION": '"urn:schemas-sony-com:service:IRCC:1#X_SendIRCC"'})
        return f"{self.name}: tuşa basıldı."

    def volume(self):
        rows = self._ask("audio", "getVolumeInformation")[0] or []
        return int(next((r for r in rows if r.get("target") == "speaker"), rows[0])["volume"])

    def set_volume(self, n):
        self._ask("audio", "setAudioVolume", {"target": "speaker", "volume": str(n)})

    def mute(self, on):
        self._ask("audio", "setAudioMute", {"status": on})
        return f"{self.name}: ses {'kapatıldı' if on else 'açıldı'}."

    def media(self, what):
        return self.press(what, 1)

    def app(self, name):
        from core.turkish import fold
        want = self._app_ids(name)[0]
        for a in self._ask("appControl", "getApplicationList")[0] or []:
            if want in fold(a.get("title")):
                self._ask("appControl", "setActiveApp", {"uri": a["uri"]})
                return f"{self.name}: {name} açıldı."
        raise Trouble(f"{self.name} üzerinde {name} yüklü değil.")

    def _switch(self, on: bool) -> str:
        self._ask("system", "setPowerStatus", {"status": on})
        for _ in range(8):
            time.sleep(0.7)
            if self.alive() is on:
                return f"{self.name} {'açıldı' if on else 'kapandı'}."
        raise Trouble(f"{self.name} komutu aldı ama hâlâ {'kapalı' if on else 'açık'} görünüyor.")

    def off(self):
        return self._switch(False)

    def on(self):
        try:
            return self._switch(True)
        except _LOST:                                        # deep asleep: only the network card listens
            return super().on()

    def input(self, what):
        n = re.search(r"\d", what)
        if not n:
            raise Trouble("Hangi HDMI? 1, 2, 3 ya da 4.")
        self._ask("avContent", "setPlayContent", {"uri": f"extInput:hdmi?port={n.group()}"})
        return f"{self.name}: HDMI {n.group()} açıldı."


class Roku(Way):
    kind = "roku"
    KEYS = {"home": "Home", "back": "Back", "up": "Up", "down": "Down", "left": "Left", "right": "Right", "ok": "Select", "volume_up": "VolumeUp", "volume_down": "VolumeDown",
            "mute": "VolumeMute", "play": "Play", "pause": "Play", "rewind": "Rev", "fast_forward": "Fwd", "channel_up": "ChannelUp", "channel_down": "ChannelDown", "menu": "Info"}
    APPS = {"youtube": ["837"], "netflix": ["12"], "prime": ["13"], "disney": ["291097"], "spotify": ["22297"]}

    def _post(self, path: str) -> None:
        try:
            _http(f"http://{self.ip}:{PORTS['roku']}/{path}", b"", method="POST")
        except urllib.error.HTTPError as exc:
            raise Trouble(f"{self.name} komutu kabul etmedi ({exc.code}). Roku'nun ayarlarında Sistem → Gelişmiş → “Mobil uygulamalarla denetim” açık olmalı.") from None

    @classmethod
    def _info(cls, ip):
        return {e.tag: e.text or "" for e in _xml(_http(f"http://{ip}:{PORTS['roku']}/query/device-info")[0])}

    @classmethod
    def probe(cls, ip):
        if not is_open(ip, PORTS["roku"]):
            return None
        d = cls._info(ip)
        return {"model": _clean(f"Roku {d.get('model-name', '')}"), "mac": str(d.get("wifi-mac") or "").upper()} if "model-name" in d else None

    def alive(self):
        try:
            return self._info(self.ip).get("power-mode", "PowerOn") == "PowerOn"
        except _LOST:
            return False

    def key(self, key, times=1):
        for _ in range(times):
            self._post(f"keypress/{key}")
        return f"{self.name}: tuşa basıldı."

    def step_volume(self, up, by):
        self.key("VolumeUp" if up else "VolumeDown", max(1, min(30, by)))
        return f"{self.name}: ses tuşuna {max(1, min(30, by))} kez basıldı."

    def media(self, what):
        return self.press(what, 1)

    def app(self, name):
        self._post(f"launch/{self._app_ids(name)[0]}")
        return f"{self.name}: {name} açma komutu kabul edildi."

    def youtube(self, video):
        self._post(f"launch/837?contentId={video}")
        return f"{self.name}: YouTube videoyu açıyor."

    def off(self):
        return self.key("PowerOff").replace("tuşa basıldı", "kapatma komutu kabul edildi")

    def on(self):
        try:
            return self.key("PowerOn").replace("tuşa basıldı", "açma komutu kabul edildi")
        except OSError:
            return super().on()

    def input(self, what):
        n = re.search(r"\d", what)
        if not n:
            raise Trouble("Hangi HDMI? 1, 2, 3 ya da 4.")
        return self.key(f"InputHDMI{n.group()}").replace("tuşa basıldı", f"HDMI {n.group()} komutu kabul edildi")


class PjLink(Way):
    kind = "pjlink"
    ERR = {"ERRA": "şifreyi kabul etmedi; projeksiyonun PJLink şifresini söyle", "ERR1": "bu komutu tanımıyor", "ERR2": "bu değeri kabul etmiyor",
           "ERR3": "şu anda yapamıyor (ısınıyor, soğuyor ya da kapalı)", "ERR4": "arıza bildiriyor"}

    def _ask(self, order: str) -> str:
        with socket.create_connection((self.ip, PORTS["pjlink"]), timeout=5) as s:
            f = s.makefile("rwb")

            def line() -> str:
                raw = b""
                while not raw.endswith(b"\r") and len(raw) < 256:
                    c = f.read(1)
                    if not c:
                        break
                    raw += c
                return raw.decode("utf-8", "replace").strip()
            hello = line().split()
            if not hello or hello[0] != "PJLINK":
                raise ValueError("PJLink değil")
            sign = ""
            if hello[1:2] == ["1"]:
                sign = hashlib.md5((hello[2] + str(self.rec.get("token") or "")).encode(), usedforsecurity=False).hexdigest()      # what PJLink asks for
            f.write(f"{sign}%1{order}\r".encode())
            f.flush()
            said = line()
        back = said.split("=", 1)[-1].strip()
        bad = next((e for e in self.ERR if e in said), "")
        if bad:
            raise Trouble(f"{self.name or 'Projeksiyon'} {self.ERR[bad]}.")
        return back

    @classmethod
    def probe(cls, ip):
        if not is_open(ip, PORTS["pjlink"]):
            return None
        try:
            p = cls("", {"ip": ip})
            return {"model": _clean(f"{p._ask('INF1 ?')} {p._ask('INF2 ?')}")}
        except Trouble:                                      # a password is wanted: it is one all the same
            return {"model": "PJLink projeksiyon"}

    def setup(self, code, _tell):
        if code:
            self.rec["token"] = code
        self._ask("POWR ?")
        return ""

    def alive(self):
        try:
            return self._ask("POWR ?") in ("1", "3")
        except (Trouble, *_LOST):
            return False

    def _switch(self, on: bool) -> str:
        self._ask(f"POWR {int(on)}")
        return f"{self.name}: {'açılıyor, ısınması yarım dakika sürebilir' if on else 'kapanıyor, soğuması bir iki dakika sürebilir'}."

    def on(self):
        return self._switch(True)

    def off(self):
        return self._switch(False)

    def mute(self, on):
        self._ask(f"AVMT 2{int(on)}")                        # 2x: the sound alone, the picture stays
        return f"{self.name}: ses {'kapatıldı' if on else 'açıldı'}."

    def input(self, what):
        n = re.search(r"\d", what)
        self._ask(f"INPT 3{n.group() if n else 1}")          # 3x: digital inputs
        return f"{self.name}: dijital giriş {n.group() if n else 1} seçildi."


class Android(Way):
    kind = "android"

    @classmethod
    def probe(cls, ip):
        adb = is_open(ip, PORTS["adb"])
        if not adb:
            from core import adb_control as A
            adb = bool(A.adb_path(download=False)) and any(s["addr"].startswith(ip + ":") for s in A.mdns_services())
        return {"model": "Android TV / projeksiyon"} if adb or is_open(ip, PORTS["androidtv"]) else None

    def _did(self, answer: tuple) -> str:
        ok, text = answer
        if not ok:
            raise Trouble(f"{self.name}: {text}")
        return f"{self.name}: {text}"

    def _adb(self):
        from core import adb_control as A
        if self.name not in A.devices():                     # without this ADB would take the last device it knew
            raise Trouble(f"{self.name} henüz eşleşmedi; “{self.ip} adresini yeniden ekle” de.")
        return A

    def setup(self, code, tell):
        from core import adb_control as A
        if not A.adb_path():
            raise Trouble("Google'ın ADB aracını indiremedim; internet bağlantısına bak.")
        if code:
            ok, msg = A.pair("", code)
            if not ok:
                raise Trouble(msg)
            time.sleep(1.5)
        end, told = time.monotonic() + PAIR_S, False
        while True:
            at = next((s["addr"] for s in A.mdns_services() if s["kind"] == "connect" and s["addr"].startswith(self.ip + ":")), "")
            if not at and not is_open(self.ip, PORTS["adb"]):
                return ("Cihazın ayarlarında Hakkında → “Yapı numarası”na 7 kez bas, sonra Geliştirici seçenekleri → “Kablosuz hata ayıklama”yı (yoksa “USB / ağ hata ayıklama”yı) aç. "
                        "“Eşleştirme koduyla eşle” ekranındaki 6 haneli kodu bana söyle.")
            ok, msg = A.learn(self.name, at or self.ip, self.rec.get("type") or "tv")
            if ok:
                break
            if "izin" not in msg:
                raise Trouble(f"ADB bağlanamadı: {msg[:160]}")
            if not told:
                tell("Cihazın ekranında “Hata ayıklamaya izin verilsin mi?” sorusu var: “Her zaman izin ver”i işaretleyip Tamam'a bas.")
                told = True
            if time.monotonic() > end:
                raise Trouble("Cihazın ekranındaki izin sorusuna cevap verilmedi. Onaylayıp yeniden dene.")
            time.sleep(3)
        self.rec["model"] = _clean(f"{A.devices()[self.name].get('maker', '')} {A.devices()[self.name].get('model', '')}") or self.rec.get("model", "")
        tell("Cihazı tanıdım; şimdi FRIDAY Alıcı'yı üstüne kurup telefonuna bağlıyorum.")
        from core import projector_link
        ok, msg = projector_link.repair(self.name)
        self.rec["note"] = msg[:300] if ok else f"bilgisayardan kumanda çalışıyor; telefondan kumanda henüz değil: {msg[:200]}"
        return ""

    def alive(self):
        try:
            ok, out = self._adb().shell("dumpsys power | grep mWakefulness=", self.name, timeout=6)
        except Trouble:
            return False
        return ok and "Asleep" not in out

    def press(self, key, times):
        return self._did(self._adb().press(key, self.name, times))

    def app(self, name):
        return self._did(self._adb().open_app(name, self.name))

    def youtube(self, video):
        return self._did(self._adb().open_url(YOUTUBE + video, self.name))

    def off(self):
        self._did(self._adb().press("sleep", self.name))
        time.sleep(1)
        if self.alive():
            raise Trouble(f"{self.name} kapatma komutunu aldı ama hâlâ açık.")
        return f"{self.name} uyku moduna geçti."

    def on(self):
        try:
            self._did(self._adb().press("wake", self.name))
            return f"{self.name} açıldı."
        except Trouble:
            return super().on()

    def _level(self) -> tuple[int, int]:
        ok, out = self._adb().shell("cmd media_session volume --stream 3 --get", self.name)
        m = re.search(r"volume is (\d+) in range \[\d+\.\.(\d+)\]", out or "")
        if not ok or not m or not int(m.group(2)):
            raise Trouble(f"{self.name} ses düzeyini sayıyla almıyor; “sesi aç” ya da “sesi kıs” de.")
        return int(m.group(1)), int(m.group(2))

    def step_volume(self, up, by):
        return self.press("volume_up" if up else "volume_down", max(1, min(20, round(by / 7) or 1)))

    def volume(self):
        now, top = self._level()
        return round(now * 100 / top)

    def volume_to(self, n):
        _now, top = self._level()
        want = round(max(0, min(100, n)) * top / 100)
        self._did(self._adb().shell(f"cmd media_session volume --stream 3 --set {want}", self.name))
        if self._level()[0] != want:
            raise Trouble(f"{self.name} ses komutunu aldı ama düzey değişmedi.")
        return f"{self.name}: ses %{round(want * 100 / top)} (cihazdan okundu)."

    def mute(self, on):
        before = self._level()[0]
        if on and before:
            self.rec["was"], self.rec["_changed"] = before, True
        self._did(self._adb().shell(f"cmd media_session volume --stream 3 --set {0 if on else before or int(self.rec.get('was') or 5)}", self.name))
        return f"{self.name}: ses {'kapatıldı' if on else 'açıldı'}."

    def media(self, what):
        return self.press(what, 1)

    def input(self, what):
        raise Trouble(f"{self.name} için HDMI'yı ekranına bakarak seçebilirim: “projeksiyonda {what} aç” de.")


class Dlna(Way):
    kind = "dlna"

    @classmethod
    def probe(cls, ip):
        d = upnp(ip)
        return {"model": _clean(f"{d['maker']} {d['model'] or d['name']}"), "services": d["services"]} if "RenderingControl" in d["services"] or "AVTransport" in d["services"] else None

    def alive(self):
        try:
            self.volume()
            return True
        except (Trouble, *_LOST):
            return False


class Modem(Way):
    kind = "modem"
    WAN = ("WANIPConnection", "WANPPPConnection")

    @classmethod
    def probe(cls, ip):
        if ip != gateway():
            return None
        d = upnp(ip)
        return {"model": _clean(f"{d['maker']} {d['model'] or d['name']}") or "modem", "services": d["services"]}

    def alive(self):
        return any(is_open(self.ip, p) for p in (80, 443, 53))

    def state(self) -> str:
        if not self.alive():
            raise Trouble(f"{self.name} ({self.ip}) cevap vermiyor.")
        for s in filter(None, map(self._service, self.WAN)):
            try:
                r = _soap(s, "GetStatusInfo")
            except _LOST as exc:
                _swallowed(exc)
                continue
            h = int(r.get("NewUptime") or 0) // 3600
            up = r.get("NewConnectionStatus") == "Connected"
            return f"{self.name}: internet {'bağlı' if up else 'BAĞLI DEĞİL'}" + (f", {h // 24} gün {h % 24} saattir" if up and h else "") + "."
        return f"{self.name} çalışıyor; internet bağlantısının ayrıntısını dışarı vermiyor (UPnP kapalı)."

    def page(self) -> str:
        from core import open_page
        scheme = "http" if is_open(self.ip, 80) else "https"
        if not open_page.page(f"{scheme}://{self.ip}/"):
            raise Trouble("Modemin sayfasını açamadım.")
        return f"{self.name} sayfası Chrome'da açık. Kullanıcı adı ve şifreyi kendin gir; ben şifre yazmam."

    def off(self):
        raise Trouble(f"{self.name} ağdan kapatılamaz; kapansaydı ben de ona ulaşıp geri açamazdım.")

    def _no(self, *_a):
        raise Trouble(f"{self.name} bir modem; ses, uygulama ve kumanda komutu almaz. Durumunu söyleyebilir, bağlı cihazları sayabilir, sayfasını açabilirim.")

    press = app = input = step_volume = volume_to = mute = media = youtube = _no


WAYS = {w.kind: w for w in (Samsung, Lg, Sony, Roku, PjLink, Android, Dlna, Modem)}
_ORDER = ("modem", "samsung", "lg", "roku", "pjlink", "sony", "android", "dlna")


# ── from an address to a device ──────────────────────────────────────────────

def candidates(ip: str) -> list[tuple[str, dict]]:
    """[(kind, what it said about itself)] of every way the device at `ip` answers in, the best first."""
    ip = private(ip)

    def ask(kind):
        try:
            return WAYS[kind].probe(ip)
        except (Trouble, *_LOST):
            return None
    with ThreadPoolExecutor(len(_ORDER)) as pool:
        return [(kind, about) for kind, about in zip(_ORDER, pool.map(ask, _ORDER)) if about is not None]


def identify(ip: str) -> tuple[str, dict]:
    return (candidates(ip) or [("", {})])[0]


def _looks_like(ip: str) -> dict:
    """What a device that answers in no known way shows of itself: its open doors, its page's title, its name."""
    ports = (22, 80, 443, 554, 1400, 1925, 1926, 5000, 7000, 8008, 8009, 8080, 8443, 9100, 55000, 55443)
    with ThreadPoolExecutor(16) as pool:
        doors = [p for p, up in zip(ports, pool.map(lambda p: is_open(ip, p), ports)) if up]
    words = []
    for port in (p for p in doors if p in (80, 8080, 5000)):
        try:
            raw, heads = _http(f"http://{ip}:{port}/")
            m = re.search(r"(?is)<title[^>]*>(.*?)</title>", raw.decode("utf-8", "replace"))
            words += [_clean(m.group(1)) if m else "", _clean(heads.get("server"), 40)]
        except _LOST as exc:
            _swallowed(exc)
    d = upnp(ip)
    return {"open": doors, "said": " ".join(dict.fromkeys(w for w in [d["maker"], d["model"], d["name"], *words] if w))}


def _free_name(want: str, ip: str) -> str:
    """The name, or the name with a number when another device has it already."""
    known, n, name = devices(), 2, want
    while name in known and known[name].get("ip") != ip:
        name, n = f"{want} {n}", n + 1
    return name


waiting: dict = {}                                           # {address: name} of those whose one missing step the owner was told


def install(ip: str, name: str = "", code: str = "", tell=lambda _t: None) -> tuple[str, str]:
    """("ready" | "needs" | "unknown", a sentence). Takes up to a minute while the owner presses "allow"; `tell` is called in the middle.

    The owner is asked for nothing that can be found out: the device is looked at, looked up, and every way it answers in is tried, the
    next one when one fails. What is left is the one thing only a hand at the device can do."""
    from core import device_research
    ip, code = private(ip), str(code or "").strip()
    name = _clean(name, 40) or waiting.get(ip, "")
    ways = candidates(ip)
    if not ways and not is_open(ip, 80):                     # one that was just switched on, or is asleep
        time.sleep(2)
        ways = candidates(ip)
    seen = {} if ways else _looks_like(ip)
    if not ways:
        if not seen["open"] and ip not in neighbours():
            raise Trouble(f"{ip} cevap vermiyor. Cihaz kapalı ya da başka bir ağda; açılınca adresini yeniden söylemen yeter.")
        if re.search(r"(?i)proje|android|hy ?320", name) or re.fullmatch(r"\d{6}", code):
            ways = [("android", {})]                         # with its debugging switched off a projector like the HY320 tells nobody what it is
    about = f"{(ways[0][1].get('model') or KINDS[ways[0][0]]) if ways else seen['said']} {name}".strip()
    looked_up = device_research.ask(about, "" if ways else f"open ports {seen['open']}", tuple(WAYS))
    if not ways:
        if looked_up.get("way") in WAYS and looked_up["way"] != "modem":
            ways = [(looked_up["way"], {"model": seen["said"][:50], "_guess": True})]
        else:
            return "unknown", (f"{ip} ağda" + (f", kendini “{seen['said'][:80]}” diye tanıtıyor" if seen["said"] else "") + ", ama bildiğim hiçbir yolla komut almıyor"
                               + (f" (açık kapıları: {', '.join(map(str, seen['open']))})" if seen["open"] else "") + ".")
    needs, why = "", ""
    for kind, said in ways:
        try:
            done, text = _try(ip, kind, said, name, code, tell, looked_up.get("likely") or [], needs or why)
        except Trouble as exc:
            why = why or str(exc)
            continue
        except _LOST as exc:
            why = why or f"{ip} cevabı yarım bıraktı ({type(exc).__name__})."
            continue
        if done:
            waiting.pop(ip, None)
            return "ready", text
        needs = needs or text
    if needs:
        waiting[ip] = name
        return "needs", needs
    more = device_research.ask(about, why, tuple(WAYS)).get("step")
    raise Trouble(why + (f" Araştırdım: {more}" if more else ""))


def _try(ip: str, kind: str, about: dict, name: str, code: str, tell, likely: list, before: str) -> tuple[bool, str]:
    """One way: (True, what it can do now) or (False, the one step that is missing)."""
    known = next((n for n, r in devices().items() if r.get("ip") == ip), "")
    old = devices().get(known) or {}
    final = _free_name(name or known or {"modem": "Modem", "pjlink": "Projeksiyon"}.get(kind, "Televizyon"), ip)
    rec = {**(old if old.get("kind") == kind else {}), **{k: v for k, v in about.items() if v not in ("", None)}, "kind": kind, "ip": ip, "likely": likely,
           "type": "projector" if kind == "pjlink" or re.search(r"(?i)proje", final) else "tv"}
    rec["mac"] = rec.get("mac") or old.get("mac") or _mac(ip)
    way = WAYS[kind](final, rec)
    missing = way.setup(code, tell)
    if missing:
        return False, f"{final} ({rec.get('model') or KINDS[kind]}): {missing}"
    if about.get("_guess") and not way.alive():
        raise Trouble(f"{ip} için bulduğum yol ({KINDS[kind]}) çalışmadı.")
    if known and known != final:
        keep(known, None)
    keep(final, {k: v for k, v in rec.items() if not k.startswith("_") and k != "note"})
    note = rec.get("note") or (f"tam kumandası için bir şey eksik: {before}" if before else "")
    return True, f"{final}: {rec.get('model') or KINDS[kind]} kuruldu ve cevap veriyor; yapabildiklerim: {abilities(kind)}." + (f" ({note})" if note else "")


def abilities(kind: str) -> str:
    return {"modem": "internet durumu, bağlı cihazlar, yönetim sayfası", "pjlink": "açma, kapama, giriş seçme, ses kesme", "dlna": "ses, sessiz, oynat, duraklat",
            "samsung": "açma, kapama, ses, uygulama, kumanda tuşları, YouTube videosu",
            "android": "açma, kapama, ses, uygulama, kumanda tuşları, YouTube videosu, ekranına bakarak iş yapma"}.get(kind, "açma, kapama, ses, uygulama, HDMI, kumanda tuşları, YouTube videosu")


def sweep() -> list[str]:
    """Everybody who answers on the home network (asking them also fills this computer's list of neighbours)."""
    from core import adb_control as A
    prefixes = A._local_subnets()
    found = set()

    def ask(ip):
        return ip if any(is_open(ip, p, 0.35) for p in (80, 8001, 3000, 3001, 8060, 4352, 5555, 6466, 8009)) else None
    with ThreadPoolExecutor(96) as pool:
        for prefix in prefixes:
            found.update(filter(None, pool.map(ask, [f"{prefix}{i}" for i in range(1, 255)])))
    found.update(ip for ip in [*ssdp(seconds=2), *neighbours()] if any(ip.startswith(p) for p in prefixes) and not ip.endswith(".255"))
    return sorted(found, key=lambda ip: int(ip.rsplit(".", 1)[-1]))


def scan() -> list[tuple[str, str, str]]:
    """[(ip, kind, model)] of the devices on the network FRIDAY could drive."""
    with ThreadPoolExecutor(8) as pool:
        ips = sweep()
        return [(ip, kind, str(about.get("model") or "")) for ip, (kind, about) in zip(ips, pool.map(identify, ips)) if kind]


def _again(way: Way) -> bool:
    """The router gave it another address: looked for by its network card. True when it was found somewhere else."""
    mac = way.rec.get("mac")
    if not mac:
        return False
    sweep()
    at = next((ip for ip, m in neighbours().items() if m == mac and ip != way.ip), "")
    if not at:
        return False
    way.ip = way.rec["ip"] = private(at)
    way.rec.pop("services", None)
    way.rec["_changed"] = True
    return True


def act(name: str, order) -> str:
    """`order(way)` on a known device; a new address is found, and a new key from the device is kept."""
    rec = dict(devices()[name])
    private(rec.get("ip", ""))
    way = WAYS[rec["kind"]](name, rec)
    try:
        try:
            return order(way)
        except _LOST as exc:
            if isinstance(exc, urllib.error.HTTPError):
                raise Trouble(f"{name} komutu kabul etmedi ({exc.code}).") from None
            if not _again(way):
                raise Trouble(f"{name} ({way.ip}) cevap vermiyor; kapalı ya da ağdan düşmüş. Ev ağının tamamına baktım, başka adreste de yok.") from None
            try:
                return order(way)
            except _LOST:
                raise Trouble(f"{name} ({way.ip}) cevap vermiyor.") from None
    finally:
        if rec.get("_changed"):
            keep(name, {k: v for k, v in rec.items() if not k.startswith("_")})

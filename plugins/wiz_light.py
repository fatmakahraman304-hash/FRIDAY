"""WiZ bulbs on the user's own Wi-Fi; no cloud, no password, no extra package.

A bulb is known by its MAC address (its IP changes when the router restarts), so a name given once — "masa lambası" —
stays with the bulb. Every command is read back from the bulb before it is called done, and "geri al" puts the old light back.
"""
import ipaddress
import json
import re
import socket
import time

COLOURS = {"kırmızı": (255, 0, 0), "yeşil": (0, 255, 0), "mavi": (0, 0, 255), "sarı": (255, 190, 0), "turuncu": (255, 90, 0), "mor": (140, 0, 255), "pembe": (255, 50, 130),
           "turkuaz": (0, 220, 200), "camgöbeği": (0, 255, 255), "lacivert": (0, 0, 120), "eflatun": (200, 80, 255), "altın": (255, 160, 30), "amber": (255, 130, 0), "kehribar": (255, 130, 0), "lavanta": (170, 110, 255), "bordo": (150, 0, 30), "fuşya": (255, 0, 140),
           "limon": (230, 255, 0), "mercan": (255, 90, 60), "zümrüt": (0, 200, 90), "gül": (255, 70, 100), "red": (255, 0, 0), "green": (0, 255, 0),
           "blue": (0, 0, 255), "yellow": (255, 190, 0), "orange": (255, 90, 0), "purple": (140, 0, 255), "pink": (255, 50, 130)}
WHITES = {"sıcak beyaz": 2700, "sıcak": 2700, "gün ışığı": 5500, "gündüz": 5500, "soğuk beyaz": 6200, "soğuk": 6200, "beyaz": 4200, "doğal beyaz": 4200, "nötr beyaz": 4200, "krem": 3000, "bej": 3000, "fildişi": 3400}
PRESETS = {"film": {"state": True, "dimming": 20, "temp": 2700}, "game": {"state": True, "dimming": 50, "r": 0, "g": 0, "b": 255}, "sleep": {"state": True, "dimming": 10, "temp": 2700},
           "work": {"state": True, "dimming": 100, "temp": 4600}, "relax": {"state": True, "dimming": 45, "temp": 2700}}
DONE = {"on": "açıldı", "off": "kapandı", "brightness": "parlaklık %{dimming}", "brighter": "parlaklık %{dimming}", "dimmer": "parlaklık %{dimming}", "film": "film ışığı", "game": "oyun ışığı",
        "sleep": "uyku ışığı", "work": "çalışma ışığı", "relax": "dinlenme ışığı", "rgb": "rengi değişti", "color": "rengi değişti", "white": "beyaz ışık, {temp} K", "scene": "sahne açıldı"}
STEP = 25
# The bulb's own moving lights, by the number it knows them under
SCENES = {"okyanus": 1, "romantik": 2, "gün batımı": 3, "parti": 4, "şömine": 5, "sıcacık": 6, "orman": 7, "pastel": 8, "uyanma": 9, "yatma": 10, "sıcak beyaz": 11, "gün ışığı": 12, "soğuk beyaz": 13, "gece lambası": 14, "odak": 15,
          "dinlenme": 16, "gerçek renkler": 17, "televizyon": 18, "bitki": 19, "bahar": 20, "yaz": 21, "sonbahar": 22, "derin deniz": 23, "yılbaşı": 27, "cadılar": 28, "mum": 29, "altın": 30, "nabız": 31}

PLUGIN = {
    "name": "wiz_light",
    "description": "The user's WiZ bulbs (ampul, oda ışığı, masa lambası): 'ışığı aç/kapat' on, off; 'yüzde 30 yap' brightness; 'biraz kıs / biraz aç' dimmer, brighter; 'ışığı mavi yap', 'sıcak beyaz' "
                   "color; film, game, sleep, work (çizim/çalışma), relax presets; 'şömine gibi yap', 'gün batımı', 'mum ışığı', 'parti' scene; discover, status; 'bu ampulün adı masa olsun' name. No light = every bulb. Only when the user asks for the light.",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "enum": ["discover", "status", "on", "off", "brightness", "brighter", "dimmer", "color", "rgb", "white", "scene", "film", "game", "sleep", "work", "relax", "name"]},
        "light": {"type": "STRING", "description": "Which bulb, by the name the user gave it; empty = all. For name: the new name"},
        "ip": {"type": "STRING", "description": "Local IPv4 address of one bulb; only needed to name one of several"},
        "brightness": {"type": "INTEGER", "description": "brightness: 0-100; brighter/dimmer: by how much, default 25"},
        "color": {"type": "STRING", "description": "color: its name (kırmızı, mavi, turuncu, sıcak beyaz, gün ışığı …) or #RRGGBB"},
        "scene": {"type": "STRING", "description": "scene: şömine | gün batımı | mum | okyanus | orman | parti | romantik | odak | gece lambası | yılbaşı …"},
        "red": {"type": "INTEGER"}, "green": {"type": "INTEGER"}, "blue": {"type": "INTEGER"},
        "kelvin": {"type": "INTEGER", "description": "white: 2200 (warm) - 6500 (cold)"}
    }, "required": ["action"]}
}


def _packet(method, params=None):
    return json.dumps({"method": method, "params": params or {}}).encode()


def _query(ip, method, params=None):
    """One question to one bulb. UDP loses packets, so it is asked up to three times; every command sets a state, so twice does no harm."""
    for turn in range(3):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(0.5 + 0.3 * turn)
            s.connect((ip, 38899))
            s.send(_packet(method, params))
            try:
                reply = json.loads(s.recv(4096))
            except (socket.timeout, ConnectionError):
                if turn == 2:
                    raise
                continue
        if reply.get("method") != method or "error" in reply:
            raise ValueError("Ampul komutu reddetti.")
        return reply["result"]


def _discover():
    found = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        start = time.monotonic()
        asked = 0
        while (now := time.monotonic()) < start + 1.2:
            if now >= start + asked * 0.35 and asked < 3:                         # a lost question is asked again
                s.sendto(_packet("getPilot"), ("255.255.255.255", 38899))
                asked += 1
            s.settimeout(0.12)
            try:
                raw, addr = s.recvfrom(4096)
            except socket.timeout:
                continue
            except ConnectionError:                                               # Windows says so when some device refused the port
                continue
            try:
                msg = json.loads(raw)
                data = msg["result"]
                if msg.get("method") == "getPilot" and "mac" in data and "state" in data:
                    found[addr[0]] = data
            except (ValueError, KeyError, TypeError):
                continue
    return found


def _file():
    from core.identity import data_home
    return data_home() / "wiz.json"


def _known() -> dict:
    """{mac: {"name": …, "ip": where it was last}}"""
    from core import statefile
    return statefile.read(_file(), {}, {"*": {"name": statefile.Maybe(""), "ip": statefile.Maybe("")}})


def _keep(found: dict) -> None:
    from core import statefile
    known = _known()
    new = {**known, **{str(d["mac"]): {**known.get(str(d["mac"]), {}), "ip": ip} for ip, d in found.items() if d.get("mac")}}
    if new != known:
        statefile.write(_file(), new)


def _bulbs() -> dict:
    """{ip: state}: the known bulbs are asked directly, which takes a moment; the network is searched only when one of them does not answer."""
    from concurrent.futures import ThreadPoolExecutor
    known = {str(v.get("ip")): mac for mac, v in _known().items() if v.get("ip")}

    def ask(ip):
        try:
            data = _query(ip, "getPilot")
            return ip, data if str(data.get("mac")) == known[ip] else None        # another bulb got this address
        except (OSError, ValueError, KeyError, TypeError):
            return ip, None
    if known:
        with ThreadPoolExecutor(8) as pool:
            got = dict(pool.map(ask, known))
        if all(got.values()):
            return got
    found = _discover()
    _keep(found)
    return found


def _number(p, key, low, high):
    n = p[key]
    if type(n) is not int or not low <= n <= high:
        raise ValueError(f"{key}: {low}-{high} arasında tam sayı gerekli.")
    return n


def _colour(said: str) -> dict:
    from core.turkish import alike, find, fold
    text = str(said or "").strip()
    if len(text) == 7 and text[0] == "#":
        return dict(zip("rgb", (int(text[i:i + 2], 16) for i in (1, 3, 5))))
    text = " ".join(w for w in text.split() if not re.fullmatch(r"\w{2,}[dt][ae]n", fold(w))) or text               # "maviden sarıya": to yellow, not blue
    whites = find(text, WHITES) if fold(text) else []
    if "beyaz" in fold(text) or whites and any(alike(text, w) for w in WHITES):
        return {"temp": WHITES[whites[0]] if whites else 4200}
    words = fold(text).split()
    at = {c: i for c in COLOURS for i, w in enumerate(words) if alike(w, c) or w.startswith(fold(c)) and len(fold(c)) > 3}
    hits = sorted(at, key=at.get, reverse=True)                                            # "gece mavisi", "altın sarısı": the last word is the colour
    if len({COLOURS[c] for c in hits}) > 1 and {"ve", "ile", "and"} & set(words):
        raise ValueError(f"Bir ampul aynı anda tek renk yanar: {' mi, '.join(reversed(hits))} mi?")
    if hits and {"acik", "soluk", "pastel", "ucuk"} & set(words):
        return dict(zip("rgb", (round(v + (255 - v) * 0.4) for v in COLOURS[hits[0]])))
    if not hits:
        raise ValueError("Bu rengi bilmiyorum. Bildiklerim: " + ", ".join(c for c in COLOURS if not c.isascii() or c in ("mavi", "turuncu", "mor", "pembe", "turkuaz", "lacivert", "eflatun")) + ", sıcak beyaz, gün ışığı.")
    return dict(zip("rgb", COLOURS[hits[0]]))


def _values(action: str, p: dict, now: dict) -> dict:
    if action in PRESETS:
        return dict(PRESETS[action])
    if action in ("on", "off"):
        return {"state": action == "on"}
    if action == "brightness":
        n = _number(p, "brightness", 0, 100)
        return {"state": False} if n == 0 else {"state": True, "dimming": max(10, n)}
    if action in ("brighter", "dimmer"):
        by = abs(_number(p, "brightness", -100, 100)) if p.get("brightness") else STEP
        was = int(now.get("dimming") or 50) if now.get("state") else 0
        return {"state": True, "dimming": min(100, max(10, was + (by if action == "brighter" else -by)))}
    if action == "rgb":
        return {"state": True, **{k: _number(p, name, 0, 255) for k, name in zip("rgb", ("red", "green", "blue"))}}
    if action == "scene":
        from core.turkish import find
        hits = find(str(p.get("scene") or ""), SCENES)
        if not hits:
            raise ValueError("Bu sahneyi bilmiyorum. Olanlar: " + ", ".join(list(SCENES)[:16]) + "…")
        return {"state": True, "sceneId": SCENES[hits[0]], "speed": 100}
    if action == "color":
        return {"state": True, **_colour(p.get("color"))}
    return {"state": True, "temp": _number(p, "kelvin", 2200, 6500)}


def _same(actual: dict, values: dict) -> bool:
    """A bulb rounds: 4200 K may come back as 4201, 30 % as 31."""
    near = {"temp": 100, "dimming": 2, "r": 3, "g": 3, "b": 3}
    return all(k == "speed" or actual.get(k) == v or k in near and isinstance(actual.get(k), (int, float)) and abs(actual[k] - v) <= near[k] for k, v in values.items())


def _set(ip: str, values: dict) -> bool:
    if _query(ip, "setPilot", values).get("success") is not True:
        raise ValueError("Ampul komutu onaylamadı.")
    for _ in range(4):                                                            # it fades to the new light; the reading follows a little later
        time.sleep(0.15)
        if _same(_query(ip, "getPilot"), values):
            return True
    return False


def _before(now: dict) -> dict:
    """What brings this light back."""
    if not now.get("state"):
        return {"state": False}
    keep = {k: now[k] for k in ("dimming", "temp", "r", "g", "b", "c", "w") if k in now}
    if now.get("sceneId"):
        keep = {"sceneId": now["sceneId"], **({"dimming": now["dimming"]} if "dimming" in now else {})}
    return {"state": True, **keep}


def run(parameters, player=None, session_memory=None):
    try:
        p = parameters or {}
        action = str(p.get("action") or "status")
        ip = str(p.get("ip") or "").strip()
        if action not in PLUGIN["parameters"]["properties"]["action"]["enum"]:
            return "Bilinmeyen WiZ işlemi."
        if ip:
            addr = ipaddress.IPv4Address(ip)
            if not any(addr in ipaddress.IPv4Network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
                return "Yalnızca özel yerel ağ IP adresleri desteklenir."
            bulbs = {str(addr): _query(str(addr), "getPilot")}
        else:
            bulbs = _discover() if action == "discover" else _bulbs()
            if action == "discover":
                _keep(bulbs)
        if not bulbs:
            return "WiZ ampul bulunamadı. Aynı Wi-Fi ağına, yerel iletişim ayarına ve ampulün elektriğine bak."
        known = _known()
        named = {i: str((known.get(str(d.get("mac"))) or {}).get("name") or "") for i, d in bulbs.items()}
        called = lambda i: named[i] or (f"ampul {i}" if len(bulbs) > 1 else "Ampul")                       # noqa: E731
        light = str(p.get("light") or "").strip()
        if action == "name":
            if not light:
                return "Adı ne olsun?"
            lit = {i: d for i, d in bulbs.items() if d.get("state")}
            bulbs = lit if len(bulbs) > 1 and len(lit) == 1 else bulbs                  # the only one that is on is the one meant
            if len(bulbs) > 1:
                return "Hangisi? IP'sini söyle ya da yalnız onu açık bırak: " + ", ".join(f"{i} ({'açık' if d.get('state') else 'kapalı'}{', ' + named[i] if named[i] else ''})" for i, d in bulbs.items()) + "."
            from core import statefile
            i, data = next(iter(bulbs.items()))
            statefile.write(_file(), {**known, str(data.get("mac")): {"name": light[:40], "ip": i}})
            return f"Bu ampulün adı artık {light[:40]}."
        if action == "discover":
            result = "Bulunan WiZ cihazları: " + ", ".join(f"{i}{' (' + named[i] + ')' if named[i] else ''}" for i in sorted(bulbs))
            if player:
                player.show_content("AMPULLER", result)
            return result
        if light:
            from core.turkish import find
            hits = find(light, [n for n in named.values() if n])
            if hits:
                bulbs = {i: d for i, d in bulbs.items() if named[i] in hits}
            elif any(named.values()):
                return f"'{light}' adında bir ampul yok. Olanlar: {', '.join(n for n in named.values() if n)}."
        if action == "status":
            return "\n".join(f"{called(i)}: {'açık, parlaklık %' + str(d.get('dimming', '?')) if d.get('state') else 'kapalı'}." for i, d in bulbs.items())
        done, not_sure, failed, back = [], [], [], {}
        for i, now in bulbs.items():
            values = _values(action, p, now)
            try:
                (done if _set(i, values) else not_sure).append((i, values))
                back[i] = _before(now)
            except (OSError, ValueError) as exc:
                failed.append(f"{called(i)} ({'yanıt vermedi' if isinstance(exc, OSError) else exc})")
        if back:
            from core.undo import push_undo
            push_undo(f"ışık: {action}", lambda old=back: ("Işık eski hâline döndü." if all([_set(i, v) for i, v in old.items()]) else "Eski hâl gönderildi ama ampulden doğrulanamadı."))
        said = []
        if done:
            what = " ve ".join(dict.fromkeys(DONE[action].format(**{"dimming": "", "temp": "", **v}) if v.get("state", True) or action == "off" else "kapandı" for _i, v in done))
            said.append((f"{len(done)} ampul" if len(done) > 1 else called(done[0][0])) + f": {what}; ampulden okunup doğrulandı.")
        if not_sure:
            said.append(f"{', '.join(called(i) for i, _v in not_sure)}: komut gitti, istenen durum henüz doğrulanamadı.")
        if failed:
            said.append("Olmadı: " + ", ".join(failed) + ".")
        result = " ".join(said)
        if player:
            player.write_log(result)
        return result
    except (socket.timeout, OSError):
        return "WiZ ampule erişilemiyor. Aynı ağda olduğundan ve yerel kontrollerin açık olduğundan emin ol."
    except Exception as exc:
        return f"WiZ işlemi tamamlanamadı: {exc}"

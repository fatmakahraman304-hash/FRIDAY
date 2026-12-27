"""
Smart home through Home Assistant — "FRIDAY, salonun ışığını aç", "klimayı 22 dereceye ayarla",
"film sahnesini başlat", "kapı kilitli mi?".

Home Assistant is the hub most smart devices already talk to (Hue, Tuya, Xiaomi, Shelly,
Sonoff, TVs, thermostats …), so one connection covers them all. FRIDAY uses its REST API
with a long-lived access token the user creates in Home Assistant (Profile → Security →
Long-lived access tokens). Both are stored through memory/config_manager like every other
setting; nothing leaves the home network.

Devices are found by the names the user calls them (friendly names, area names, Turkish
or not), never by raw entity ids. Locks and alarms are read freely but only changed when
the user names them explicitly — a fuzzy match never unlocks a door.
"""
from __future__ import annotations

import json
import re
import time
import unicodedata
import urllib.error
import urllib.request

PLUGIN = {
    "name": "smart_home",
    "description": (
        "Control and check smart home devices through Home Assistant: lights, plugs/switches, climate/AC, "
        "covers/blinds, fans, media players, scenes, scripts, locks, sensors. 'salonun ışığını aç', 'bütün "
        "ışıkları kapat', 'yatak odası lambasını yüzde 30 yap', 'klimayı 22 derece yap', 'perdeyi kapat', 'film "
        "sahnesini başlat', 'kapı kilitli mi', 'evde hangi ışıklar açık', 'içerisi kaç derece', "
        "'evden çıkıyorum, açık bir şey kaldı mı', 'yatmadan evi kontrol et' → check (only looks: what is on, open or unlocked). "
        "action: on | off | toggle | set | scene | state | list | check | setup | status. target: the device/room/scene "
        "as the user said it ('salon ışığı', 'yatak odası', 'film'). brightness: 0–100. temperature: degrees. "
        "position: 0–100 for covers. after_minutes / at (HH:MM): do it later ('yarım saat sonra ışıkları kapat', "
        "'saat 7'de perdeyi aç'); action=timers lists them, action=cancel_timers clears them. For setup: url (e.g. "
        "http://homeassistant.local:8123) and token."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "on | off | toggle | set | scene | state | list | check | setup | status | timers | cancel_timers"},
        "target": {"type": "STRING", "description": "device, room or scene name as the user said it; 'all lights' allowed"},
        "brightness": {"type": "NUMBER", "description": "light brightness percent 0–100"},
        "temperature": {"type": "NUMBER", "description": "climate target temperature"},
        "position": {"type": "NUMBER", "description": "cover position percent (0 closed, 100 open)"},
        "after_minutes": {"type": "NUMBER", "description": "do it later: in this many minutes ('10 dakika sonra kapat')"},
        "at": {"type": "STRING", "description": "do it later: at this time today/tomorrow, HH:MM ('saat 23'te kapat')"},
        "url": {"type": "STRING", "description": "setup: Home Assistant address"},
        "token": {"type": "STRING", "description": "setup: long-lived access token"},
    }, "required": ["action"]},
}

NS = "home_assistant"
MOST = 60                    # devices changed by one sentence
CHECK_S = 3.0                # how long the device gets to report that it did what was asked
TIMEOUT = 8
SENSITIVE = ("lock", "alarm_control_panel")
CONTROLLABLE = ("light", "switch", "fan", "climate", "cover", "media_player", "scene", "script",
                "input_boolean", "lock", "humidifier", "vacuum", "water_heater")
DOMAIN_WORDS = {
    "light": ("isik", "isig", "lamba", "ampul", "light", "lamp", "avize", "abajur", "led"),
    "switch": ("priz", "plug", "switch", "anahtar", "fis", "soket"),
    "climate": ("klima", "kombi", "termostat", "isitici", "ac", "thermostat", "heater"),
    "cover": ("perde", "panjur", "stor", "blind", "cover", "curtain", "garaj"),
    "fan": ("fan", "vantilator", "pervane"),
    "media_player": ("tv", "televizyon", "hoparlor", "speaker", "muzik", "calar", "radyo"),
    "lock": ("kilit", "kilid", "lock"),
    "vacuum": ("supurge", "vacuum", "robot"),
}
ALL_WORDS = ("hepsi", "hepsini", "butun", "tum", "all", "every", "tamami", "tamamini")
_HOME = re.compile(r"(?:ev|daire)(?:im|imiz|m|miz)?(?:in|i|e|de|deki|den|nin|yi|ye)?")         # "evdeki", "evimin": everything in it
# Words that say the kind of device only when no other word does: "garaj ışığı" is a light, "garajı aç" is its door.
_WEAK = ("garaj", "ac", "robot", "muzik")
# What people add to a device's name; dropped when nothing at home carries it ("elektrikli süpürge" for the only vacuum).
_ADDED = ("akilli", "elektrikli", "elektrik", "wifi", "wemo", "temizlik", "robot", "makine")
_SAME_ROOM = (("hol", "koridor", "antre"), ("salon", "oturma"), ("ofis", "calisma"))


# ── settings and HTTP ─────────────────────────────────────────────────────────

def _cfg() -> dict:
    try:
        from memory.config_manager import get_plugin_config
        return get_plugin_config(NS) or {}
    except Exception:
        return {}


def _request(method: str, path: str, body: dict | None = None, cfg: dict | None = None):
    cfg = cfg or _cfg()
    url, token = str(cfg.get("url") or "").rstrip("/"), str(cfg.get("token") or "")
    if not url or not token:
        raise LookupError("not set up")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url + path, data=data, method=method, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        raw = resp.read().decode("utf-8", "replace")
    return json.loads(raw) if raw.strip() else None


CANDIDATES = ("http://homeassistant.local:8123", "http://homeassistant:8123")


def discover(timeout: float = 2.5) -> str | None:
    """Home Assistant's address on this network, if it answers at a usual one (no token needed:
    its /manifest.json is public)."""
    for base in CANDIDATES:
        try:
            with urllib.request.urlopen(base + "/manifest.json", timeout=timeout) as resp:
                if resp.status == 200 and b"Home Assistant" in resp.read(4096):
                    return base
        except Exception:
            continue
    return None


def connect(url: str, token: str) -> tuple[bool, str]:
    """For the settings page: try, save on success. (ok, message)."""
    out = run({"action": "setup", "url": url, "token": token})
    return out.startswith("Connected"), out


def _states(cfg: dict | None = None) -> list[dict]:
    out = _request("GET", "/api/states", cfg=cfg)
    return out if isinstance(out, list) else []


def _call(domain: str, service: str, data: dict, cfg: dict | None = None):
    return _request("POST", f"/api/services/{domain}/{service}", data, cfg=cfg)


# ── finding what the user means ───────────────────────────────────────────────

def norm(text: str) -> str:
    t = str(text or "").replace("ı", "i").replace("İ", "i").lower()
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"(?<=[\w.])['’][a-z]{1,6}\b", "", t)                      # "Roomba'yı", "T.V.'yi"
    return re.sub(r"\bt v\b", "tv", " ".join(re.sub(r"[^a-z0-9 ]", " ", t).split()))


def _stem(word: str) -> str:
    """Turkish endings off: 'salonun', 'salondaki', 'lambasını' → 'salo', 'lamb' (compared by prefix)."""
    return word[:max(3, len(word) - 3)] if len(word) > 4 else word


def _same(a: str, b: str) -> bool:
    if a == b:
        return True
    a, b = _stem(a), _stem(b)
    return len(min(a, b, key=len)) >= 3 and (a.startswith(b) or b.startswith(a))


def name_of(entity: dict) -> str:
    a = entity.get("attributes") or {}
    return str(a.get("friendly_name") or entity.get("entity_id", ""))


def domain_of(entity: dict) -> str:
    return str(entity.get("entity_id", "")).split(".", 1)[0]


def _is_type_word(w: str) -> str:
    """The domain a word names ('ışığı' → light), or ''."""
    for dom, keys in DOMAIN_WORDS.items():
        if any(w.startswith(k) for k in keys if len(k) >= 3) or w in keys:
            return dom
    return ""


def _weak(word: str) -> bool:
    return word == "ac" or any(word.startswith(k) for k in _WEAK if len(k) > 2)


def wanted_domains(target: str) -> set[str]:
    said = [(w, _is_type_word(w)) for w in norm(target).split()]
    return {d for w, d in said if d and not _weak(w)} or {d for _w, d in said if d}


_FILLER = {"the", "ve", "and", "bir", "de", "da", "mi", "mu", "acik", "kapali", "kalan", "olan", "bu", "su", "benim", "bizim"}


def _all_said(target: str) -> bool:
    """"Bütün ışıklar", "evdeki ışıklar", "açık kalan ışıklar", and the plural with its room: "salondaki ışıkları"."""
    words = norm(target).split()
    if any(w in ALL_WORDS or _HOME.fullmatch(w) for w in words) or "acik" in words and ("kalan" in words or "olan" in words) or "left on" in norm(target):
        return True
    many = [w for w in words if _is_type_word(w) and re.search(r"(?:lar|ler)(?:i|in|ini|a|e)?$", w)]
    return bool(many) and any(w not in many and w not in _FILLER and not _is_type_word(w) and not re.fullmatch(r"oda(?:m|n|yi|da|daki|nin|min|mdaki|si)?", w) for w in words)


def match(target: str, entities: list[dict], domains: tuple[str, ...] = CONTROLLABLE) -> list[dict]:
    """The entities the user means, best first. 'Bütün ışıklar' → every light (optionally in a room)."""
    words = norm(target).split()
    if not words:
        return []
    only_on = "acik" in words and ("kalan" in words or "olan" in words) or "left on" in norm(target)
    every = _all_said(target)                    # 'açık kalan ışıklar' = every light that is on
    doms = wanted_domains(target) & set(domains)
    content = [w for w in words if w not in ALL_WORDS and w not in _FILLER and not _HOME.fullmatch(w) and (not _is_type_word(w) or _weak(w) and w != "ac")]
    pool = [e for e in entities if domain_of(e) in domains and (not doms or domain_of(e) in doms)
            and (not only_on or e.get("state") == "on")]
    t = norm(target)
    exact = [e for e in pool if t in (norm(name_of(e)), norm(e.get("entity_id", "")))]
    if exact:
        return exact
    if not content:
        if not doms:
            return []
        return pool
    hits = _named(content, pool)
    if not hits:                                 # "elektrikli süpürge" when it is called "Robot süpürge"; "robotu" when it is called "Roborock"
        known = [w for w in content if not (any(w.startswith(k) for k in _ADDED) or _weak(w)) or _named([w], pool)]
        hits = (_named(known, pool) if known else pool if doms else []) if known != content else []
    if not hits:                                 # "hol" and "koridor" are one place
        for row in _SAME_ROOM:
            for w in (w for w in content if any(_same(w, r) for r in row)):
                hits = hits or next((got for r in row if (got := _named([r if x == w else x for x in content if x == w or not x.startswith("oda")], pool))), [])
    return hits


def _words_of(e: dict) -> list[str]:
    return norm(name_of(e)).split() + norm(e.get("entity_id", "").replace("_", " ").replace(".", " ")).split()


def _named(content: list[str], pool: list[dict]) -> list[dict]:
    """The devices whose name holds every one of these words, the shortest name first."""
    return sorted((e for e in pool if all(any(_same(w, x) for x in _words_of(e)) for w in content)), key=lambda e: len(name_of(e)))


def _like(target: str, entities: list[dict]) -> list[str]:
    """What the user may have meant when no device has all the words said."""
    doms = wanted_domains(target)
    words = [w for w in norm(target).split() if len(w) > 2 and w not in ALL_WORDS and w not in _FILLER and not _HOME.fullmatch(w) and not _is_type_word(w)]
    pool = [e for e in entities if domain_of(e) in (doms or CONTROLLABLE)]
    count = {name_of(e): sum(any(_same(w, x) for x in _words_of(e)) for w in words) for e in pool}
    return [n for n, c in sorted(count.items(), key=lambda x: -x[1]) if c][:4]


# ── what to say back ──────────────────────────────────────────────────────────

def describe(e: dict) -> str:
    a = e.get("attributes") or {}
    st = e.get("state")
    dom = domain_of(e)
    bits = [f"{name_of(e)}: {st}"]
    if dom == "light" and st == "on" and a.get("brightness") is not None:
        bits.append(f"{round(int(a['brightness']) * 100 / 255)}%")
    if dom == "climate":
        if a.get("current_temperature") is not None:
            bits.append(f"inside {a['current_temperature']}°")
        if a.get("temperature") is not None:
            bits.append(f"set to {a['temperature']}°")
    if dom == "cover" and a.get("current_position") is not None:
        bits.append(f"position {a['current_position']}%")
    if dom == "sensor" and a.get("unit_of_measurement"):
        bits[0] = f"{name_of(e)}: {st} {a['unit_of_measurement']}"
    return ", ".join(bits)


def _service_for(action: str, dom: str, params: dict) -> tuple[str, str, dict]:
    """(domain, service, extra data) for an on/off/toggle/set on an entity of `dom`."""
    if dom in ("scene",):
        return "scene", "turn_on", {}
    if dom == "script":
        return "script", "turn_on", {}
    if dom == "lock":
        return "lock", ("unlock" if action in ("off", "open") else "lock"), {}
    if dom == "cover":
        if params.get("position") is not None:
            return "cover", "set_cover_position", {"position": int(params["position"])}
        return "cover", {"on": "open_cover", "off": "close_cover"}.get(action, "toggle"), {}
    if dom == "climate":
        if params.get("temperature") is not None:
            return "climate", "set_temperature", {"temperature": float(params["temperature"])}
        return "climate", {"on": "turn_on", "off": "turn_off"}.get(action, "toggle"), {}
    if dom == "light" and params.get("brightness") is not None and action != "off":
        return "light", "turn_on", {"brightness_pct": max(0, min(100, int(params["brightness"])))}
    if dom == "vacuum":
        return "vacuum", ("start" if action == "on" else "return_to_base"), {}
    service = {"on": "turn_on", "off": "turn_off", "toggle": "toggle", "set": "turn_on"}.get(action, "toggle")
    return (dom if dom != "input_boolean" else "input_boolean"), service, {}


# ── later: "yarım saat sonra ışıkları kapat" ─────────────────────────────────
# Kept on disk and run by FRIDAY's background loop (main._watch_sentinel → run_due_timers),
# so a restart in between does not lose them.

def _timers_path():
    from pathlib import Path
    return Path(__file__).resolve().parent.parent / "memory" / "home_timers.json"


def _load_timers() -> list[dict]:
    from core import statefile
    return statefile.read(_timers_path(), [], [{"at": statefile.Must(0.0), "params": statefile.Must({"action": statefile.Must("")})}])


def _save_timers(items: list[dict]) -> bool:
    from core import statefile
    return statefile.write(_timers_path(), items)


TIMER_GRACE = 30 * 60


def home_summary(states: list[dict] | None = None) -> str:
    """The house in a few lines, for the status report: lights on, open doors/windows, climate."""
    states = _states() if states is None else states
    lights = [name_of(e) for e in states if domain_of(e) == "light" and e.get("state") == "on"]
    opened = [name_of(e) for e in states if domain_of(e) == "binary_sensor"
              and (e.get("attributes") or {}).get("device_class") in ("door", "window", "garage_door", "opening")
              and e.get("state") == "on"]
    climate = [describe(e) for e in states if domain_of(e) == "climate"]
    locks = [describe(e) for e in states if domain_of(e) == "lock"]
    lines = ["- açık ışıklar: " + (", ".join(lights) if lights else "yok"),
             "- açık kapı/pencere: " + (", ".join(opened) if opened else "yok")]
    if climate:
        lines.append("- iklim: " + "; ".join(climate))
    if locks:
        lines.append("- kilitler: " + "; ".join(locks))
    return "\n".join(lines)


def left_open(states: list[dict]) -> str:
    """Before leaving the house or going to bed: what is still on, open or unlocked, and what does not answer."""
    def named(rows):
        names = list(dict.fromkeys(name_of(e) for e in rows))
        return ", ".join(names[:10]) + (f" ve {len(names) - 10} tane daha" if len(names) > 10 else "")

    def kind(e):
        return (e.get("attributes") or {}).get("device_class")
    opening = ("door", "window", "garage_door", "opening")
    found = [("Açık kapı ve pencere", [e for e in states if domain_of(e) == "binary_sensor" and kind(e) in opening and e.get("state") == "on"]
              + [e for e in states if domain_of(e) == "cover" and kind(e) in ("door", "garage", "gate", "window") and e.get("state") in ("open", "opening")]),
             ("Kilitli olmayan", [e for e in states if domain_of(e) == "lock" and e.get("state") in ("unlocked", "open", "jammed", "unlocking")]),
             ("Alarm veren", [e for e in states if domain_of(e) == "binary_sensor" and kind(e) in ("smoke", "gas", "moisture", "carbon_monoxide") and e.get("state") == "on"]),
             ("Yanan ışık", [e for e in states if domain_of(e) == "light" and e.get("state") == "on"]),
             ("Açık cihaz", [e for e in states if domain_of(e) in ("switch", "fan") and e.get("state") == "on"] + [e for e in states if domain_of(e) == "media_player" and e.get("state") == "playing"]),
             ("Çalışan klima", [e for e in states if domain_of(e) == "climate" and e.get("state") not in ("off", "unavailable", "unknown", None)])]
    lines = [f"{word}: {named(rows)}" for word, rows in found if rows]
    silent = [e for e in states if e.get("state") in ("unavailable", "unknown") and (domain_of(e) in ("lock", "climate", "light", "switch") or (domain_of(e) == "binary_sensor" and kind(e) in opening))]
    watched = [e for e in states if domain_of(e) == "lock" or (domain_of(e) == "binary_sensor" and kind(e) in opening)]
    out = "\n".join(lines) or "Açık ışık, cihaz, kapı ya da pencere görünmüyor."
    if silent:
        out += f"\nCevap vermeyen, durumu bilinmeyen: {named(silent)}."
    if not watched:
        out += "\nKapı ve pencere algılayıcısı bağlı değil; onları ben göremem."
    return out + ("\nKapatmamı istersen hangilerini söyle." if lines else "")


def _clock(ts: float) -> str:
    """HH:MM, with the day when it is not today."""
    from datetime import datetime
    t = datetime.fromtimestamp(ts)
    return f"{t:%H:%M}" if t.date() == datetime.now().date() else f"{t:%d.%m %H:%M}"


def when_from(p: dict, now: float | None = None) -> float | None:
    """The time a delayed command should run, or None to run it now."""
    import time as _t
    from datetime import datetime
    now = _t.time() if now is None else now
    if p.get("after_minutes") not in (None, ""):
        return now + max(0.0, float(p["after_minutes"])) * 60
    at = str(p.get("at") or "").strip()
    if not at:
        return None
    from core import turkish
    target = turkish.when(at, datetime.fromtimestamp(now))
    if target is None or target.timestamp() <= now:                # it was said for later: never done now instead
        raise ValueError(f"'{at}' zamanını anlayamadım ya da geçti; hiçbir şey yapmadım. Hangi gün, saat kaçta?")
    return target.timestamp()


def run_due_timers(now: float | None = None) -> list[str]:
    """Run every delayed command whose time has come; what each did."""
    import time as _t
    from core import hold
    if hold.on():
        return []                        # they stay on the list; one that is long past when the hold ends is skipped, as after a night off
    now = _t.time() if now is None else now
    from core import statefile
    with statefile.changing(_timers_path()):     # one that is being added meanwhile is neither lost nor run twice
        items = _load_timers()
        due = [t for t in items if float(t.get("at", 0)) <= now]
        if not due:
            return []
        _save_timers([t for t in items if float(t.get("at", 0)) > now])
    out = []
    for t in due:
        if now - float(t.get("at", 0)) > TIMER_GRACE:
            # FRIDAY was off at that time: switching lights at a random later hour helps nobody
            out.append(f"Skipped (missed by {int((now - float(t['at'])) // 60)} min while FRIDAY was off): "
                       f"{t['params'].get('action')} {t['params'].get('target', '')}")
            continue
        params = dict(t.get("params") or {})
        params.pop("after_minutes", None)
        params.pop("at", None)
        out.append(run(params))
    return out


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        return _run(parameters or {})
    except LookupError:
        return ("Home Assistant is not connected yet. To connect: in Home Assistant open Profile → Security → "
                "Long-lived access tokens, create one, then give me the address (e.g. http://homeassistant.local:8123) "
                "and the token — typed, not spoken.")
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            return "Home Assistant refused the token (401). It may have been deleted; set it up again with a new one."
        return f"Home Assistant answered with an error ({exc.code})."
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return f"Could not reach Home Assistant ({getattr(exc, 'reason', exc)}). Is it on, and on this network?"
    except Exception as exc:
        return f"Smart home error: {exc}"


def _goal(entity: dict, service: str, extra: dict):
    """What Home Assistant should report once the device has done it: (attribute or "state", value), or None."""
    if "brightness_pct" in extra:
        return ("brightness", round(extra["brightness_pct"] * 255 / 100)) if extra["brightness_pct"] else ("state", "off")
    if "temperature" in extra:
        return "temperature", extra["temperature"]
    if "position" in extra:
        return "current_position", extra["position"]
    if service == "toggle":
        now = entity.get("state")
        return ("state", "off" if now == "on" else "on") if now in ("on", "off") else None
    if domain_of(entity) in ("climate", "media_player", "vacuum"):       # many states mean "on" for these
        return ("state", "off") if service == "turn_off" else None
    return {"turn_on": ("state", "on"), "turn_off": ("state", "off"), "open_cover": ("state", "open"),
            "close_cover": ("state", "closed"), "lock": ("state", "locked"), "unlock": ("state", "unlocked")}.get(service)


def _reached(entity: dict, goal) -> bool:
    what, value = goal
    if what == "state":
        return entity.get("state") == value
    try:
        return abs(float((entity.get("attributes") or {}).get(what)) - float(value)) <= (3 if what != "temperature" else 0.05)
    except (TypeError, ValueError):
        return False


def _seen(wanted: dict, sent: int) -> str:
    """Read the devices back (a few looks within CHECK_S): done is said only for what was seen."""
    if not wanted:
        return "Cihazın son durumu doğrulanmadı."
    left, end = dict(wanted), time.monotonic() + CHECK_S
    while True:
        try:
            for e in _states():
                goal = left.get(e.get("entity_id"))
                if goal is not None and _reached(e, goal):
                    left.pop(e["entity_id"])
        except (OSError, ValueError) as exc:
            return f"Cihazın son durumu okunamadı ({type(exc).__name__}); doğrulanmadı."
        if not left or time.monotonic() >= end:
            break
        time.sleep(0.4)
    if not left and len(wanted) == sent:
        return "Yapıldığı cihazdan okunarak doğrulandı."
    if not left:
        return "Okunabilenler doğrulandı; diğerlerinin son durumu doğrulanmadı."
    return f"{len(wanted) - len(left)} cihaz doğrulandı; şunlar istenen duruma geçmedi, doğrulanmadı: " + ", ".join(left)


def _ambiguous(hits: list[dict], target: str) -> bool:
    return len(hits) > 1 and not _all_said(target)


def _choose_device(hits: list[dict]) -> str:
    return "Birden fazla cihaz eşleşti; hangisini istiyorsun? " + ", ".join(
        f"{name_of(e)} ({e.get('entity_id', '')})" for e in hits[:10])


def _run(p: dict) -> str:
    action = str(p.get("action") or "status").strip().lower()
    target = str(p.get("target") or "").strip()

    if action == "timers":
        items = _load_timers()
        if not items:
            return "No delayed smart-home commands."
        return "\n".join(f"- {_clock(float(t['at']))}: {t['params'].get('action')} "
                         f"{t['params'].get('target', '')}" for t in sorted(items, key=lambda t: t["at"]))
    if action == "cancel_timers":
        from core import statefile
        with statefile.changing(_timers_path()):
            n = len(_load_timers())
            _save_timers([])
        return f"Cancelled {n} delayed smart-home command(s)."
    if action in ("on", "off", "toggle", "set", "scene"):
        try:
            later = when_from(p)
        except ValueError as exc:
            return str(exc)
        if later is not None:
            _cfg_ok = _cfg()
            if not (_cfg_ok.get("url") and _cfg_ok.get("token")):
                raise LookupError
            from core import statefile
            with statefile.changing(_timers_path()):
                items = _load_timers()
                items.append({"at": later, "params": {k: v for k, v in p.items() if k not in ("token", "url")}})
                kept = _save_timers(items)
            if not kept:
                return "Zamanlama diske kaydedilemedi (disk dolu olabilir); kurulmadı."
            return f"Scheduled: {action} {target} at {_clock(later)}."

    if action == "setup":
        url = str(p.get("url") or "").strip().rstrip("/")
        token = str(p.get("token") or "").strip()
        if not token:
            raise LookupError
        if not token.isascii() or any(c.isspace() for c in token):
            return "That does not look like a Home Assistant token (it has letters or spaces a token never has). Copy it again."
        if not url:
            url = discover() or ""
            if not url:
                return ("I could not find Home Assistant on this network by itself "
                        "(tried homeassistant.local:8123). Give me its address, e.g. http://192.168.1.20:8123.")
        if not re.match(r"^https?://", url):
            url = "http://" + url
        cfg = {"url": url, "token": token}
        info = _request("GET", "/api/", cfg=cfg)          # proves address and token before saving
        from memory.config_manager import save_plugin_config
        save_plugin_config(NS, cfg)
        n = len(_states(cfg))
        return f"Connected to Home Assistant ({(info or {}).get('message', 'API running')}); {n} entities found."

    if action == "status":
        states = _states()
        on = [name_of(e) for e in states if domain_of(e) == "light" and e.get("state") == "on"]
        return (f"Home Assistant connected, {len(states)} entities. Lights on: "
                + (", ".join(on) if on else "none") + ".")

    states = _states()

    if action == "check":
        return left_open(states)

    if action == "list":
        doms = wanted_domains(target) or {"light", "switch", "climate", "cover", "fan", "media_player", "lock"}
        rows = [describe(e) for e in states if domain_of(e) in doms]
        if target and not wanted_domains(target):
            rows = [describe(e) for e in match(target + " hepsi", states, tuple(doms))] or rows
        return ("\n".join(rows[:40]) + (f"\n… and {len(rows) - 40} more" if len(rows) > 40 else "")) or "No such devices."

    if action == "state":
        hits = match(target, states, CONTROLLABLE + ("sensor", "binary_sensor", "alarm_control_panel",
                                                      "weather", "person", "device_tracker"))
        if not hits:
            return f"No device called '{target}' in Home Assistant."
        return "\n".join(describe(e) for e in hits[:15])

    if action == "scene":
        hits = match(target, states, ("scene", "script"))
        if not hits:                                                # "film modu" for the scene "Film Gecesi": the one scene that shares a word that says something
            words = [w for w in norm(target).split() if len(w) > 2 and w not in ("mod", "modu", "moduna", "sahne", "sahnesi", "sahnesini", "gecesi")]
            near = [e for e in states if domain_of(e) in ("scene", "script") and any(_same(w, x) for w in words for x in norm(name_of(e)).split())]
            hits = near if len(near) == 1 else []
        if not hits:
            have = ", ".join(name_of(e) for e in states if domain_of(e) in ("scene", "script"))
            return f"No scene or script called '{target}'." + (f" There are: {have}." if have else "")
        if len(hits) > 1:
            return _choose_device(hits)
        e = hits[0]
        _call(domain_of(e), "turn_on", {"entity_id": e["entity_id"]})
        return f"Sahne komutu gönderildi: {name_of(e)}; sonuç doğrulanmadı."

    if action not in ("on", "off", "toggle", "set"):
        return "Unknown action; use on, off, toggle, set, scene, state, list, check, setup or status."
    hits = match(target, states)
    if not hits:
        like, doms = _like(target, states), wanted_domains(target)
        there = [name_of(e) for e in states if domain_of(e) in doms][:8]
        return f"No device called '{target}' in Home Assistant; nothing was changed. " + (f"Did they mean: {', '.join(like)}? Ask." if like else f"There are: {', '.join(there)}." if there else "Say 'evdeki cihazları listele' to hear the names.")
    if _ambiguous(hits, target):
        on = [e for e in hits if domain_of(e) in ("light", "switch", "fan", "input_boolean") and e.get("state") == "on"]
        if action != "off" or len(on) != 1 or len({domain_of(e) for e in hits}) > 1:
            return _choose_device(hits)
        hits = on                                                    # two lamps in the room and only one of them burns: that one
    done, wanted = [], {}
    for e in hits[:MOST]:
        dom = domain_of(e)
        if dom in SENSITIVE:
            # a door is unlocked only when the user named that very lock, never by a loose match
            if norm(target) not in (norm(name_of(e)), norm(e["entity_id"])) and len(hits) != 1:
                continue
            if action in ("off", "toggle") and not wanted_domains(target) & {"lock"}:
                continue
        domain, service, extra = _service_for(action, dom, p)
        _call(domain, service, {"entity_id": e["entity_id"], **extra})
        goal = _goal(e, service, extra)
        if goal is not None:
            wanted[e["entity_id"]] = goal
        done.append(f"{name_of(e)} → {service.replace('_', ' ')}"
                    + (f" {extra.get('brightness_pct', extra.get('temperature', extra.get('position', '')))}"
                       if extra else ""))
    if not done:
        return "Nothing changed: locks and alarms are only changed when you name them exactly."
    left = f" {len(hits) - MOST} cihaz daha vardı; onlara dokunulmadı." if len(hits) > MOST else ""
    return "Komut gönderildi: " + "; ".join(done) + ". " + _seen(wanted, len(done)) + left

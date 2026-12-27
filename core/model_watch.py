"""What FRIDAY knows of her thinking models from day to day: which are resting and until when, which exist at all, how quick each one is, and —
when the user asks for the exam — which answers best.

core/gemini.py walks a ladder of names written down at one point in time. Names go away and new ones come; a model out of its daily quota
stays so till midnight in California, and each start used to find that out again, one refusal after the other, before the first answer.
So the resting times are kept over a restart, and once a day the list of the key's own models is read (it asks no model and costs no quota):
a name Google no longer lists is not asked, a new Flash model joins the ladder's end by itself, and the exam can move it up.

Kept: model names, times and marks. Never a question, an answer or a key (only a short print of the key, to know another one).
Nothing is written until main.py calls begin(): trials and tests leave no trace.
"""
from __future__ import annotations

import hashlib
import re
import statistics
import threading
import time
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path

from core.swallowed import note as _swallowed

NS = "models"
DAY_S = 86400
KEEP_FROM_S = 600                                        # a shorter rest is over before anyone starts again
_FLASH = re.compile(r"^gemini-(\d+(?:\.\d+)?)-flash(-lite)?(?:-preview(?:-[\d-]+)?)?$")
_file: Path | None = None
_lock = threading.Lock()
_known: dict = {"key": "", "rest": {}, "names": [], "listed": 0.0}
_times: dict[str, deque] = {}
_bad: dict[str, int] = {}


# ── kept over a restart ──────────────────────────────────────────────────────

def _print_of(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:10] if key else ""


def begin(key: str, path: Path | None = None) -> None:
    """At the start of the app: what the last run learned of this key's models."""
    global _file
    from core import gemini, statefile
    if path is None:
        from core.identity import data_home
        path = data_home() / "modeller.json"
    _file = path
    got = statefile.read(path, {}, {"key": "", "rest": {"*": 0.0}, "names": [""], "listed": 0.0})
    if got.get("key") != _print_of(key):
        got = {}
    with _lock:
        _known.update(key=_print_of(key), rest={}, names=list(got.get("names") or []), listed=float(got.get("listed") or 0))
    for model, until in (got.get("rest") or {}).items():
        left = min(until - time.time(), DAY_S)
        if left > 5:
            gemini._cool(model, left, keep=False)
            with _lock:
                _known["rest"][model] = time.time() + left


def start(log=lambda t: None) -> None:
    """In the background for as long as the app runs: the last run's knowledge, then a look at the list of models once a day."""
    def work():
        from core import gemini
        begin(gemini.api_key())
        while True:
            try:
                fresh = refresh() if gemini.api_key() else []
                if fresh:
                    log(f"SYS: Google yeni model çıkarmış: {', '.join(fresh)}. Yedeklere ekledim; 'zekâ sınavı yap' dersen denerim.")
            except Exception as exc:                     # noqa: BLE001 - this must never end the app or stop the next look
                _swallowed(exc)
            time.sleep(3600)
    threading.Thread(target=work, daemon=True, name="friday-models").start()


def _write() -> None:
    if _file is None:
        return
    from core import statefile
    with _lock:
        now = time.time()
        _known["rest"] = {m: t for m, t in _known["rest"].items() if t > now}
        data = {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v) for k, v in _known.items()}
    try:
        statefile.write(_file, data)
    except OSError as exc:
        _swallowed(exc)


def rested(model: str, seconds: float) -> None:
    """gemini.py put a model aside; a long rest is worth remembering."""
    if _file is None or seconds < KEEP_FROM_S:
        return
    with _lock:
        _known["rest"][model] = time.time() + seconds
    _write()


def new_key(key: str) -> None:
    """Another key: nothing learned with the old one counts."""
    with _lock:
        if _known["key"] == _print_of(key):
            return
        _known.update(key=_print_of(key), rest={}, names=[], listed=0.0)
    _write()


# ── how long a refusal lasts ─────────────────────────────────────────────────

def quota_rest(err: str, usual: float) -> float:
    """Seconds to leave a model alone after "429": what Google says itself, till its new day for a daily quota, else the usual."""
    m = re.search(r"(?i)retry(?:Delay)?['\"]?\s*(?::|in)\s*['\"]?(\d+(?:\.\d+)?)\s*s", err)
    said = float(m[1]) + 1 if m else 0.0
    if re.search(r"(?i)per\s?day|PerDay|daily", err):
        return max(said, min(_till_new_day(), DAY_S))
    return min(max(said, 5.0), 3600.0) if said else usual


def _till_new_day(now: datetime | None = None) -> float:
    """Google's free day begins at midnight in California."""
    now = now or datetime.now().astimezone()
    try:
        from zoneinfo import ZoneInfo
        there = now.astimezone(ZoneInfo("America/Los_Angeles"))
    except Exception:                                    # noqa: BLE001 - Windows without the zone list: eight hours behind Greenwich, an hour late in summer
        from datetime import timezone
        there = now.astimezone(timezone(timedelta(hours=-8)))
    return ((there + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0) - there).total_seconds() + 60


# ── which models there are ───────────────────────────────────────────────────

def refresh(cl=None, force: bool = False) -> list[str]:
    """Once a day: the key's own list. Returns the Flash models that are new since the last look; [] when there is nothing to say."""
    from core import gemini
    with _lock:
        if not force and time.time() - _known["listed"] < DAY_S:
            return []
        before = set(_known["names"])
    try:
        cl = cl or gemini.client(timeout_ms=15_000)
        names = []
        for m in cl.models.list():
            does = getattr(m, "supported_actions", None) or getattr(m, "supported_generation_methods", None) or ()
            if "generateContent" in does:
                names.append(str(getattr(m, "name", "")).split("/")[-1])
    except Exception as exc:                             # noqa: BLE001 - no internet, no key: the names written in the code stand
        print(f"[Modeller] liste alınamadı: {type(exc).__name__}")
        return []
    if len(names) < 3:                                   # half an answer must not empty the ladder
        return []
    with _lock:
        _known.update(names=sorted(set(names)), listed=time.time())
    _write()
    known = {m for row in gemini._LADDERS.values() for m in row}
    return sorted(n for n in set(names) - before if _FLASH.match(n) and n not in known) if before else []


def ladder(tier: str, written: tuple) -> tuple:
    """The ladder as it should be walked today: names Google no longer lists left out, new Flash models at the end, the exam's order when there is one."""
    from core import gemini
    with _lock:
        names = set(_known["names"])
    row = [m for m in written if m == gemini.LIVE or not names or m in names] or list(written)
    fresh = sorted((n for n in names if _FLASH.match(n) and n not in written), key=lambda n: (-float(_FLASH.match(n)[1]), bool(_FLASH.match(n)[2]), n))
    row += [n for n in fresh if tier != gemini.SEARCH or not _FLASH.match(n)[2]]
    best = _order().get("fast" if tier == gemini.FAST else "smart") if tier in (gemini.FAST, gemini.SMART) else None
    if best:
        place = {m: i for i, m in enumerate(best)}
        live = [m for m in row if m == gemini.LIVE]       # it leads for its own, separate quota, not for its speed
        row = live + sorted((m for m in row if m != gemini.LIVE), key=lambda m: place.get(m, 99))
    return tuple(row)


def _order() -> dict:
    try:
        from memory.config_manager import get_plugin_config
        got = get_plugin_config(NS)
    except Exception as exc:                             # noqa: BLE001 - settings unreadable: the written order
        _swallowed(exc)
        return {}
    return {k: [str(m) for m in got[k]] for k in ("fast", "smart") if isinstance(got.get(k), list)}


# ── how quick they are ───────────────────────────────────────────────────────

def took(model: str, seconds: float) -> None:
    with _lock:
        _times.setdefault(model, deque(maxlen=20)).append(seconds)


def failed(model: str) -> None:
    with _lock:
        _bad[model] = _bad.get(model, 0) + 1


def say(model: str) -> str:
    """A model's name for a person."""
    if model == "live":
        return "canlı ses modeli"
    if model.startswith("prov:"):
        from core import brains
        service, _, name = model[5:].partition(":")
        return f"{brains.BY_ID[service].name if service in brains.BY_ID else service} ({name.split('/')[-1]})"
    return model.split("/")[-1]


def _seconds(s: float) -> str:
    return f"{s:.1f} saniye".replace(".", ",")


def lines() -> list[str]:
    """What answered since the start, the busiest first, and who is resting for how long."""
    from core import gemini
    with _lock:
        rows = sorted(((m, len(t), statistics.median(t), _bad.get(m, 0)) for m, t in _times.items() if t), key=lambda r: -r[1])
    out = [f"{say(m)}: {n if n < 20 else '20+'} cevap, ortası {_seconds(s)}" + (f", {bad} kez cevap vermedi" if bad else "") for m, n, s, bad in rows[:8]]
    resting = []
    now = time.monotonic()
    with gemini._cool_lock:
        rest = {m: t - now for m, t in gemini._cooldown.items() if t > now}
    for m, left in sorted(rest.items(), key=lambda kv: kv[1])[:8]:
        resting.append(f"{say(m)} ({f'{left / 3600:.0f} saat' if left >= 5400 else f'{max(1, left / 60):.0f} dakika'})")
    if resting:
        out.append("Dinlenen (kotası dolu ya da cevap vermiyor): " + ", ".join(resting) + ".")
    return out


# ── the exam ─────────────────────────────────────────────────────────────────
QUESTIONS = """Aşağıdaki beş soruyu cevapla. Yalnız JSON ver, açıklama yazma: {"a": sayı, "b": sayı, "c": "kelime", "d": "evet" ya da "hayır", "e": [sayı, sayı, sayı]}
a) 12,5 m × 8 m bir zemin, 60 × 60 cm seramikle kaplanacak. %10 fire ile kaç m² seramik alınır?
b) 1/50 ölçekli planda 7,4 cm ölçülen duvar gerçekte kaç metredir?
c) "Işığı kapatma, sadece biraz kıs." cümlesinde ışığa ne yapılması isteniyor? Tek fiil: kapat, aç ya da kıs.
d) Kat yüksekliği 3,06 m, rıht yüksekliği 17 cm ise basamak sayısı 18 midir?
e) 27 Aralık 2026 Pazar günüdür. "Haftaya cuma" hangi gündür? [gün, ay, yıl]"""


def mark(answer) -> int:
    """How many of the five are right; the exam's own answers are worked out here, not taken from a model."""
    if not isinstance(answer, dict):
        return 0

    def number(x):
        try:
            return float(str(x).replace("m²", "").replace("m", "").strip().replace(",", "."))
        except ValueError:
            return -1.0
    from core.turkish import fold
    date = answer.get("e")
    right = [abs(number(answer.get("a")) - 12.5 * 8 * 1.1) < 0.6, abs(number(answer.get("b")) - 0.074 * 50) < 0.011, fold(answer.get("c")).startswith("kis"), fold(answer.get("d")).startswith("evet"),
             isinstance(date, list) and [int(number(x)) for x in date] in ([8, 1, 2027], [1, 1, 2027])]       # people mean either Friday by it
    return sum(right)


def _ask(model: str, key: str) -> tuple[int, float, str]:
    """(right answers, seconds, why not) of one model, asked past the ladder."""
    from core import gemini
    begin_at = time.monotonic()
    try:
        if model.startswith(gemini.PROVIDER_PREFIX):
            reply = gemini._provider_call(model, QUESTIONS, None, 40_000)
        else:
            reply = gemini.client(timeout_ms=40_000, key=key).models.generate_content(model=model, contents=QUESTIONS)
        text = getattr(reply, "text", None) or ""
    except Exception as exc:                             # noqa: BLE001 - said in the report
        msg = str(exc)
        why = ("anahtar kabul edilmedi" if gemini.is_key_error(msg) else "kotası dolu" if gemini.is_quota_error(msg) else "bu anahtara kapalı" if gemini.is_gone_error(msg) else "cevap vermedi")
        gemini.note_failure(model, msg, exc)
        return 0, 0.0, why
    return mark(gemini.parse_json(text)), time.monotonic() - begin_at, ""


def exam(told=lambda t: None, ask=_ask, stop=None) -> dict:
    """Every reachable model answers the same five questions once. {"rows": [(model, right, seconds, why)], "fast": [...], "smart": [...]}"""
    from core import brains, gemini
    key = gemini.api_key()
    names = [m for m in dict.fromkeys(ladder(gemini.SMART, gemini._LADDERS[gemini.SMART]) + ladder(gemini.FAST, gemini._LADDERS[gemini.FAST])) if m != gemini.LIVE] if key else []
    names += list(dict.fromkeys(brains.rung(x) for job in ("fast", "smart") for x in brains.specs(job)))
    rows = []
    for i, model in enumerate(names, 1):
        if stop is not None and stop.is_set():
            return {"rows": rows, "fast": [], "smart": [], "stopped": True}
        told(f"{i} / {len(names)}   {say(model)}")
        rows.append((model, *ask(model, key)))
    mine = [r for r in rows if not r[3] and not r[0].startswith(gemini.PROVIDER_PREFIX)]
    best = max((r[1] for r in mine), default=0)
    out = {"rows": rows, "fast": [], "smart": []}
    if best >= 3:                                        # nobody passes when the questions or the net were the trouble
        out["fast"] = [r[0] for r in sorted(mine, key=lambda r: (r[1] < best - 1, r[2]))]          # good enough, then the quickest
        out["smart"] = [r[0] for r in sorted(mine, key=lambda r: (-r[1], r[2]))]
    return out


def report(got: dict) -> str:
    good = sorted((r for r in got["rows"] if not r[3]), key=lambda r: (-r[1], r[2]))
    out = [f"{say(m)}: 5'te {n}, {_seconds(s)}" for m, n, s, _w in good]
    bad: dict[str, list] = {}
    for m, _n, _s, why in got["rows"]:
        if why:
            bad.setdefault(why, []).append(say(m))
    return "\n".join(out + [f"{why[:1].upper() + why[1:]}: {', '.join(names)}" for why, names in bad.items()])


def keep_order(got: dict | None, text: str = "") -> None:
    from memory.config_manager import save_plugin_config
    if got is None:
        save_plugin_config(NS, {"fast": None, "smart": None, "exam": None})
        return
    save_plugin_config(NS, {**({"fast": got["fast"], "smart": got["smart"]} if got["fast"] else {}), "exam": {"at": time.strftime("%d.%m.%Y %H:%M"), "text": text}})

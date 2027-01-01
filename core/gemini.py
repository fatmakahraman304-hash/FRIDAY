"""Every question the app asks a model, except the conversation itself. A file that needs an answer calls `text`, `as_json`, `stream` or `call` here and never
builds a client of its own, so that each question has a time limit, and a next model when the first one is out of quota, gone or silent.

The models stand in a row (`_LADDERS`) and are asked from left to right; one that refused rests for as long as its refusal lasts. The services the user has
connected (core/brains.py) stand before Google's. Two kinds of rung are not a Google text model: "live" is a short voice session of its own, which draws on
another quota than the text models, and "prov:…" is one of the user's services. Neither can take a recording, so a recording goes to the text models only.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import io
import json
import re
import sys
import threading
import time

from core.swallowed import note as _swallowed

FAST, SMART, SEARCH = "fast", "smart", "search"  # a quick decision; thinking, writing, pictures; an answer with Google's own sources under it
LONG = "long"                                     # the thinking ones without the voice session: a long answer in an exact form is written, never spoken and heard again
LIVE = "live"
PROVIDER_PREFIX = "prov:"

# In the order in which they answered this user's key soonest and most surely (core/model_watch.py puts them in today's order). The ones that are often down stand
# last and are not left out: on a good day their quota counts too.
_LADDERS = {
    FAST: (LIVE, "gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.1-flash-lite", "gemini-3.5-flash", "gemini-3.6-flash", "gemini-3.8-flash", "gemini-flash-latest",
           "gemini-3-flash-preview", "gemini-2.5-flash-lite", "gemini-2.5-flash"),
    SMART: (LIVE, "gemini-4-hydrogen", "gemini-3.5-flash", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-flash-latest", "gemini-3.7-flash", "gemini-3.5-flash-lite",
            "gemini-flash-lite-latest", "gemini-3.1-flash-lite", "gemini-3-flash-preview", "gemini-2.5-flash", "gemini-2.5-flash-lite"),
    # a voice session gives no sources, so it is not asked for a search
    SEARCH: ("gemini-3.5-flash", "gemini-flash-latest", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-2.5-flash", "gemini-2.5-flash-lite"),
}

# The conversation's own model and the ones that may stand in for it. Few on purpose: they differ in what they understand and which settings they take.
LIVE_MODELS = ("models/gemini-3.1-flash-live-preview", "models/gemini-2.5-flash-native-audio-preview-12-2025", "models/gemini-4-live", "models/gemini-3.8-live")
# The two newer ones (free as well) stand last on purpose. In December 2026 each had open reports of its own: 4-live writes its own draft
# down as the user's words, 3.8-live sometimes does not hear at all; 3.1 ends the turn while the user still speaks. Which of
# them understands this user is measured with his own voice (core/hearing.py), and the winner goes to the front.
_NEW_EARS = ("gemini-4-live", "gemini-3.8-live")
WORDS = ("FRIDAY", "Skydive", "Blender", "AutoCAD", "Revit", "SketchUp", "Lumion", "Photoshop", "ArchiCAD", "D5 Render", "WhatsApp", "Spotify", "render", "cephe",
         "kesit", "vaziyet planı", "ruhsat projesi", "aplikasyon", "merdiven", "parapet", "saçak", "metrekare")


def new_ears(model: str) -> bool:
    """These judge by themselves whether they are spoken to (saying so is an error), take no thinking budget and do not wait for a
    tool unless told to."""
    return str(model).split("/")[-1].startswith(_NEW_EARS)


def live_tools(model: str, decls: list) -> list:
    """The declarations as this Live model needs them: a newer one goes on talking before the tool has answered unless it is told to wait."""
    if not new_ears(model):
        return decls
    return [{**d, "behavior": d.get("behavior") or "BLOCKING"} if isinstance(d, dict) else d for d in decls]


def ears(model: str):
    """How the user's words are written down: Turkish first, and for the models that take a word list, the words of his work."""
    from google.genai import types
    known = getattr(types.AudioTranscriptionConfig, "model_fields", {})
    out = {"language_codes": ["tr-TR", "en-US"]} if "language_codes" in known else {}
    if new_ears(model) and "custom_vocabulary" in known:
        try:
            from core import my_words
            mine = my_words.words()
        except Exception as exc:
            _swallowed(exc)
            mine = []
        out["custom_vocabulary"] = list(dict.fromkeys([*mine[-80:], *WORDS]))
    return types.AudioTranscriptionConfig(**out)


# ── the key ──────────────────────────────────────────────────────────────────
MIN_TIMEOUT_MS = DEFAULT_TIMEOUT_MS = 10_000     # Google takes no shorter one
_cached_key: str | None = None                   # None: not read yet
_reading_key = threading.Lock()


def api_key(refresh: bool = False) -> str:
    """The user's Gemini key, "" when there is none. Read once; `refresh` after it was changed."""
    global _cached_key
    with _reading_key:
        if _cached_key is None or refresh:
            try:
                from memory.config_manager import read_config
                now = str(read_config().get("gemini_api_key") or "")
            except Exception as exc:             # noqa: BLE001
                _swallowed(exc)
                now = ""
            if _cached_key not in (None, now):   # what a model answered to the old key says nothing about the new one
                from core import model_watch
                with _cool_lock:
                    for known in (_cooldown, _gone):
                        known.clear()
                model_watch.new_key(now)
            _cached_key = now
        return _cached_key


def client(timeout_ms: int = DEFAULT_TIMEOUT_MS, key: str = ""):
    from google import genai
    from google.genai import types
    secret = key or api_key()
    if not secret:
        raise RuntimeError("no Gemini API key is configured")
    return genai.Client(api_key=secret, http_options=types.HttpOptions(timeout=max(MIN_TIMEOUT_MS, int(timeout_ms))))


# ── why a model did not answer ───────────────────────────────────────────────
def is_key_error(err: str) -> bool:
    """The key itself was refused: no model is to blame, and none may rest for it."""
    return bool(re.search(r"(?i)api key (?:not valid|expired)|api_key_invalid|invalid api key|unauthenticated|\b401\b", err))


def is_quota_error(err: str) -> bool:
    """The free questions of this minute, or of the day, are used up."""
    return any(sign in err for sign in ("RESOURCE_EXHAUSTED", "429"))


def is_gone_error(err: str) -> bool:
    """The model does not exist, or not for this key."""
    return bool(re.search(r"(?i)403|404|not found|is not supported|permission", err))


def is_unavailable_error(err: str) -> bool:
    """It is there and does not answer: too many ask it, or its time ran out."""
    return bool(re.search(r"(?i)503|504|unavailable|deadline_exceeded", err))


# ── resting ──────────────────────────────────────────────────────────────────
_COOLDOWN_SECONDS, _UNAVAILABLE_SECONDS, _GONE_SECONDS = 300, 30 * 60, 6 * 60 * 60        # out of quota, silent, not there for this key
_cooldown: dict[str, float] = {}                 # model -> when it may be asked again
_gone: set[str] = set()                          # the ones that rest because they are not there, and not because they are busy
_cool_lock = threading.Lock()


def _cool(model: str, seconds: float = _COOLDOWN_SECONDS, *, gone: bool = False, keep: bool = True) -> None:
    with _cool_lock:
        _cooldown[model] = time.monotonic() + seconds
        (_gone.add if gone or seconds == _GONE_SECONDS else _gone.discard)(model)
    if keep:
        from core import model_watch
        model_watch.rested(model, seconds)


def _cooling(model: str) -> bool:
    with _cool_lock:
        rests = _cooldown.get(model, 0.0) > time.monotonic()
        if not rests:
            _gone.discard(model)
            _cooldown.pop(model, None)
        return rests


def _soonest(models) -> list:
    """Of models that all rest, the ones that will be back, the soonest first."""
    with _cool_lock:
        return sorted((m for m in models if m not in _gone), key=lambda m: _cooldown.get(m, 0.0))


def note_failure(model: str, msg: str, exc: BaseException | None = None) -> str:
    """Put a model aside for as long as its refusal lasts; what kind it was: quota | gone | silent | other."""
    from core import model_watch
    model_watch.failed(model)
    if is_quota_error(msg):
        rest = model_watch.quota_rest(msg, _COOLDOWN_SECONDS)
        _cool(model, rest)
        print(f"[Gemini] {model}: out of quota — skipping it for " + (f"{rest / 3600:.0f} hours" if rest > 5400 else f"{max(1, rest / 60):.0f} minutes"))
        return "quota"
    if is_gone_error(msg):
        _cool(model, _GONE_SECONDS)
        print(f"[Gemini] {model}: not for this key; left aside")
        return "gone"
    if isinstance(exc, TimeoutError) or "timeout" in type(exc).__name__.lower() or is_unavailable_error(msg):
        _cool(model, _UNAVAILABLE_SECONDS)
        print(f"[Gemini] {model}: not answering — resting it for {_UNAVAILABLE_SECONDS // 60} minutes")
        return "silent"
    return "other"


def usable_rungs(ladder) -> list:
    """The ones worth asking now. When all of them rest, those that rest for a passing reason; the ones that are gone only when there is nothing else, since the
    key may have changed."""
    ladder = list(ladder)
    return [m for m in ladder if not _cooling(m)] or _soonest(ladder) or ladder


# ── the conversation's model ─────────────────────────────────────────────────
def live_model() -> str:
    """The one to talk with: the one that understood the user best (core/hearing.py) or the first, unless it rests. When all rest, the one that is back first: not
    to connect at all is never better."""
    order = LIVE_MODELS
    try:
        from memory.config_manager import get_plugin_setting
        mine = get_plugin_setting("hearing", "model", "")
        order = (mine, *(m for m in LIVE_MODELS if m != mine)) if mine in LIVE_MODELS else order
    except Exception as exc:                     # noqa: BLE001
        _swallowed(exc)
    return next((m for m in order if not _cooling(m)), None) or next(iter(_soonest(order)), order[0])


_live_down: list = ["", 0, 0.0]                  # (model, times in a row, when): the server's own trouble, not the line's
_SERVER_TROUBLE = re.compile(r"\b(?:1011|500|503)\b|(?i:internal error|overloaded|unavailable)")
_LINE_TROUBLE = re.compile(r"(?i)getaddrinfo|name resolution|unreachable|no route")


def note_live_failure(model: str, err: str) -> bool:
    """Whether the next model should be tried. Only for what is the model's own trouble: with a wrong key or without internet all of them would fail alike."""
    if is_quota_error(err):
        from core import model_watch
        rest, why = model_watch.quota_rest(err, _COOLDOWN_SECONDS), "hakkı doldu"
    elif is_gone_error(err):
        rest, why = _GONE_SECONDS, "bu anahtara kapalı"
    elif _SERVER_TROUBLE.search(err) and not _LINE_TROUBLE.search(err):
        now = time.monotonic()                   # once is nothing; the third time within five minutes the next one speaks
        times = _live_down[1] + 1 if _live_down[0] == model and now - _live_down[2] < 300 else 1
        _live_down[:] = [model, times, now]
        if times < 3:
            return False
        _live_down[:] = ["", 0, 0.0]
        rest, why = _COOLDOWN_SECONDS, "üst üste hata verdi"
    else:
        return False
    _cool(model, rest)
    print(f"[Gemini] konuşma modeli {model}: {why}; {max(1, rest / 60):.0f} dakika sıradaki konuşacak")
    return True


# ── what is asked: words, pictures, recordings ───────────────────────────────
MAX_IMAGE_SIDE = 2048


def _is_pil(item) -> bool:
    return type(item).__module__.startswith("PIL.") and hasattr(item, "mode") and hasattr(item, "size")


def to_rgb(img):
    """Any picture as an upright one in plain colours: a phone's turned the way it was held, a see-through one on white, 16 bits and CMYK brought down."""
    from core.pictures import flat
    return flat(img)


def image_part(img):
    """An opened picture as the piece that every rung takes. (Handed over as it is, only the text models saw it, and the others called it black.)"""
    from google.genai import types
    small, held = to_rgb(img), io.BytesIO()
    if max(small.size) > MAX_IMAGE_SIDE:
        small = small.copy()
        small.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    small.save(held, "JPEG", quality=90)
    return types.Part.from_bytes(data=held.getvalue(), mime_type="image/jpeg")


def _items(contents) -> list:
    return list(contents) if isinstance(contents, (list, tuple)) else [contents]


def normalize_media(contents):
    items = _items(contents)
    return [image_part(item) if _is_pil(item) else item for item in items] if any(map(_is_pil, items)) else contents


def _field(item, *names):
    """A piece may be the SDK's own object or a dict, written in either of two spellings."""
    return next((value for name in names if (value := item.get(name) if isinstance(item, dict) else getattr(item, name, None)) is not None), None)


def _kinds(contents) -> list[str]:
    """What the pieces that are no words are: "image/png", "audio/mp3"; "file" for one that is only named by its address."""
    out = []
    for item in _items(contents):
        if isinstance(item, str):
            continue
        if _is_pil(item):
            out.append("image/")
        elif _field(item, "file_data", "fileData") is not None:
            out.append("file")
        elif (blob := _field(item, "inline_data", "inlineData")) is not None:
            out.append(str(_field(blob, "mime_type", "mimeType") or ""))
    return out


def has_image(contents) -> bool:
    return any(kind.startswith("image/") for kind in _kinds(contents))


def _carries_recording(contents) -> bool:
    """A sound or a film, also one named by its address (core/youtube_watch.py): only Google's text models can take one."""
    return any(kind == "file" or kind.startswith(("audio/", "video/")) for kind in _kinds(contents))


def _setting(config, name: str):
    return _field(config, name) if config is not None else None


# ── the rung "live" ──────────────────────────────────────────────────────────
class _Reply:
    """An answer that is no Google object, with the one thing every caller reads."""

    __slots__ = ("text",)

    def __init__(self, text: str):
        self.text = text


_LIVE_SLOTS, _LIVE_SLOT_WAIT = threading.BoundedSemaphore(3), 3.0        # sessions beside the user's own; whoever finds none free asks a text model
# They are made for talking, and asked for one word they say "Understood." first.
_NO_TALK = ("You are a function, not an assistant: nobody hears you and this is no conversation. Give exactly what is asked for and nothing around it: no greeting, no \"understood\", "
            "no explanation, no question back. Asked for JSON or code, give only that; asked for one word, that word. What you are to copy, copy letter by letter.")


def _live_model() -> str:
    """The one the conversation runs on (main.py), else the first."""
    return getattr(sys.modules.get("main"), "LIVE_MODEL", None) or LIVE_MODELS[0]


def _to_live_parts(contents) -> list:
    """What is asked in the form a voice session takes: words and bytes written as text."""
    out = []
    for item in _items(contents):
        item = image_part(item) if _is_pil(item) else item
        blob = None if isinstance(item, (str, dict)) else _field(item, "inline_data")
        if isinstance(item, str):
            out.append({"text": item})
        elif isinstance(item, dict):
            out.append(item)
        elif blob is not None:
            data = _field(blob, "data")
            out.append({"inline_data": {"mime_type": _field(blob, "mime_type") or "application/octet-stream",
                                        "data": base64.b64encode(data).decode("ascii") if isinstance(data, bytes) else data}})
        elif _field(item, "text"):
            out.append({"text": item.text})
        else:
            print(f"[Gemini] ⚠ Live'a gönderilemeyen içerik atlandı: {type(item).__name__}")
    return out


async def _live_turn(parts: list, system: str, key: str, seconds: float) -> str:
    """One question in a session of its own. These models only speak; what they say is read from the words that come with their sound."""
    from google import genai
    from google.genai import types
    line = genai.Client(api_key=key, http_options={"api_version": "v1beta"}).aio.live.connect(model=_live_model(), config=types.LiveConnectConfig(
        response_modalities=["AUDIO"], output_audio_transcription={}, system_instruction="\n\n".join(filter(None, (_NO_TALK, system)))))
    said: list[str] = []
    session = await asyncio.wait_for(line.__aenter__(), 30)

    async def hear():
        async for piece in session.receive():
            words = getattr(getattr(piece, "server_content", None), "output_transcription", None)
            if words and words.text:
                said.append(words.text)
    try:
        await session.send_client_content(turns={"role": "user", "parts": parts}, turn_complete=True)
        await asyncio.wait_for(hear(), seconds)
        try:
            await asyncio.wait_for(hear(), 1.5)  # the last words may come a moment after the turn has ended
        except asyncio.TimeoutError as exc:
            _swallowed(exc)
    finally:
        try:
            await line.__aexit__(None, None, None)
        except Exception as exc:                 # noqa: BLE001
            _swallowed(exc)
    return "".join(said).strip()


def _live_call(contents, config, timeout_ms: int, key: str):
    """The same for a caller that waits. On a thread with a loop of its own: the caller may be on one that has a loop already."""
    parts, seconds, got = _to_live_parts(contents), timeout_ms / 1000, {}
    if not parts:                                # something that cannot be said over that line
        return None
    if not _LIVE_SLOTS.acquire(timeout=_LIVE_SLOT_WAIT):
        raise RuntimeError("the Live lines are kept for the conversation")

    def ask():
        try:
            got["said"] = asyncio.run(_live_turn(parts, str(_setting(config, "system_instruction") or ""), key, max(10.0, seconds)))
        except BaseException as exc:             # noqa: BLE001 - raised again where it was asked
            got["wrong"] = exc
    try:
        asking = threading.Thread(target=ask, name="gemini-live-question", daemon=True)
        asking.start()
        asking.join(max(15.0, seconds + 20.0))
    finally:
        _LIVE_SLOTS.release()
    if "wrong" in got:
        raise got["wrong"]
    return _Reply(got["said"]) if got.get("said") else None


# ── the rungs "prov:…" ───────────────────────────────────────────────────────
def _provider_call(model: str, contents, config, timeout_ms: int):
    from core import brains
    spec = brains.spec_of(model)
    if spec is None:
        raise RuntimeError("404 service not connected")
    system, heat = _setting(config, "system_instruction"), _setting(config, "temperature")
    messages = [{"role": "system", "content": str(system)}] if system else []
    said, _tools = brains.complete(spec, [*messages, {"role": "user", "content": brains.to_content(_items(contents))}], timeout=max(MIN_TIMEOUT_MS, int(timeout_ms)) / 1000,
                                   temperature=None if heat is None else float(heat))
    if not (said or "").strip():
        raise RuntimeError("the answer was empty")
    return _Reply(said)


# ── asking ───────────────────────────────────────────────────────────────────
def _row(contents, tier: str, key: str) -> list:
    """Who is asked, in this order. `tier` may also be the name of one model: that one first, and the thinking ones behind it."""
    from core import brains, model_watch
    written, tier = tier == LONG, SMART if tier == LONG else tier
    google = model_watch.ladder(tier, tuple(_LADDERS[tier])) if tier in _LADDERS else (tier, *(m for m in model_watch.ladder(SMART, tuple(_LADDERS[SMART])) if m != tier))
    google = tuple(m for m in google if not (written and m == LIVE)) if key else ()
    if tier not in (FAST, SMART):
        row = google                             # a search needs Google's own sources
    elif brains.words_only(contents):            # words go to the user's own services first
        row = (*(brains.rung(x) for x in brains.specs(tier)), *google)
    else:                                        # a picture only when Google does not answer, and only to one that said it can see
        row = (*google, *(brains.rung(x) for x in brains.seeing()))
    if _carries_recording(contents):
        row = tuple(m for m in row if m != LIVE and not m.startswith(PROVIDER_PREFIX))
    return [m for m in usable_rungs(row) if not (m.startswith(PROVIDER_PREFIX) and _cooling(m))]


def _is_empty_reply(answer) -> bool:
    """A blocked or broken-off answer: there are candidates and none of them holds anything."""
    candidates = getattr(answer, "candidates", None)
    return candidates is not None and not any(getattr(getattr(c, "content", None), "parts", None) for c in candidates)


def call(contents, tier: str = FAST, config=None, timeout_ms: int = DEFAULT_TIMEOUT_MS, key: str = ""):
    """The first good answer, as the object it came in (its sources and candidates are there); None when nobody answered, with every reason in the log."""
    from core import model_watch
    contents, secret = normalize_media(contents), key or api_key()
    line, refused, row = None, False, _row(contents, tier, secret)
    if not row:
        print("[Gemini] nobody to ask: " + ("no model here can take a recording" if secret else "no Gemini API key is configured"))
    for model in row:
        ours = model.startswith(PROVIDER_PREFIX)
        if refused and not ours:
            continue                             # the same key gets the same answer; the user's services have their own
        began = time.monotonic()
        try:
            if model == LIVE:
                answer = _live_call(contents, config, timeout_ms, secret)
            elif ours:
                answer = _provider_call(model, contents, config, timeout_ms)
            else:
                line = line or client(timeout_ms=timeout_ms, key=secret)
                answer = line.models.generate_content(model=model, contents=contents, **({} if config is None else {"config": config}))
            if answer is None or _is_empty_reply(answer):
                print(f"[Gemini] {model}: empty answer — trying the next model")
                continue
            model_watch.took(model, time.monotonic() - began)
            return answer
        except Exception as exc:                 # noqa: BLE001 - the next one is asked
            if is_key_error(str(exc)):
                refused = refused or not ours
                if ours:
                    _cool(model, _UNAVAILABLE_SECONDS)
                print(f"[Gemini] {model}: the key was refused")
            elif note_failure(model, str(exc), exc) == "other":
                closed = ours and (isinstance(exc, ConnectionError) or "connect" in type(exc).__name__.lower())
                if closed:                       # nothing listens there (FreeLLMAPI is not running)
                    _cool(model, _UNAVAILABLE_SECONDS)
                print(f"[Gemini] {model}: {type(exc).__name__}" + (f" — resting it for {_UNAVAILABLE_SECONDS // 60} minutes" if closed else ""))
    return None


def text(contents, tier: str = FAST, config=None, timeout_ms: int = DEFAULT_TIMEOUT_MS, key: str = "", default: str = "") -> str:
    """The same, its words only; `default` when there are none."""
    answer = call(contents, tier=tier, config=config, timeout_ms=timeout_ms, key=key)
    return (getattr(answer, "text", None) or "").strip() or default


# ── answers that begin before they are finished ──────────────────────────────
_line: tuple = ("", 0, None)              # (key, deadline, client) kept open: a new one costs a handshake before every answer


def _open_line(key: str, timeout_ms: int):
    global _line
    if _line[:2] != (key, timeout_ms) or _line[2] is None:
        _line = (key, timeout_ms, client(timeout_ms=timeout_ms, key=key))
    return _line[2]


def warm(timeout_ms: int = DEFAULT_TIMEOUT_MS) -> None:
    """Open the line to Google before the first question, so that the question itself does not wait for it. Asks no model."""
    secret = api_key()
    if secret:
        try:
            _open_line(secret, timeout_ms).models.get(model=next(m for m in _LADDERS[FAST] if m != LIVE and not _cooling(m)))
        except Exception as exc:
            print(f"[Gemini] line not opened early: {type(exc).__name__}")


SWIFT = object()                                           # as a config: think as little as this model can
_THINKS_ANYWAY: set[str] = set()                          # models that refused to be told so


def _swift(model: str):
    if model in _THINKS_ANYWAY or not re.match(r"gemini-(?:[3-9]|flash)", model):
        return None
    from google.genai import types
    if "thinking_level" not in getattr(types.ThinkingConfig, "model_fields", {}):
        return None
    return types.GenerateContentConfig(thinking_config=types.ThinkingConfig(thinking_level="minimal"))


def _pieces(cl, model, contents, config, first_s: float):
    """One model's words. TimeoutError when the first has not come within first_s: a healthy one starts within a second or two."""
    import queue
    box: queue.Queue = queue.Queue()
    gone = threading.Event()

    def ask(how=None):
        how = (_swift(model) if config is SWIFT else config) if how is None else how or None
        try:
            for piece in cl.models.generate_content_stream(model=model, contents=contents, **({"config": how} if how is not None else {})):
                if gone.is_set():
                    return
                if getattr(piece, "text", None):
                    box.put(piece.text)
            box.put(None)
        except Exception as exc:
            if config is SWIFT and how is not None and "thinking" in str(exc).lower():      # refused before any word: asked again as it is
                _THINKS_ANYWAY.add(model)
                ask(False)
                return
            box.put(exc)
    threading.Thread(target=ask, name="gemini-stream", daemon=True).start()
    wait = first_s
    try:
        while True:
            try:
                got = box.get(timeout=wait)
            except queue.Empty:
                raise SlowStart(model) from None
            if got is None:
                return
            if isinstance(got, Exception):
                raise got
            wait = 20.0
            yield got
    finally:
        gone.set()


def _raced(cl, models, contents, config, first_s: float, hedge_s: float):
    """models[0]'s words; when it has said nothing after hedge_s, models[1] is asked as well and the first of the two to speak is heard to the
    end. An error of models[0] is raised at once when the other one has not been asked; what goes wrong with models[1] is only waited out."""
    import queue
    box: queue.Queue = queue.Queue()
    gone = [threading.Event(), threading.Event()]

    def ask(i):
        try:
            for piece in _pieces(cl, models[i], contents, config, first_s + 5):
                if gone[i].is_set():
                    return
                box.put((i, piece))
            box.put((i, None))
        except Exception as exc:                          # noqa: BLE001 - handed over below
            box.put((i, exc))

    def begin(i):
        threading.Thread(target=ask, args=(i,), name="gemini-race", daemon=True).start()
    begin(0)
    asked, silent, wrong, end = 1, set(), None, time.monotonic() + first_s
    try:
        while True:
            left = end - time.monotonic()
            if left <= 0:
                raise SlowStart(models[0])
            try:
                i, got = box.get(timeout=min(left, hedge_s) if asked == 1 and len(models) > 1 else left)
            except queue.Empty:
                if asked == 1 and len(models) > 1:
                    begin(1)
                    asked = 2
                continue
            if got is None or isinstance(got, Exception):
                silent.add(i)
                wrong = got if i == 0 else wrong
                if len(silent) < asked:
                    continue
                if wrong is not None:
                    raise wrong
                return
            gone[1 - i].set()
            break
        while True:
            yield got
            who = None
            while who != i:
                who, got = box.get(timeout=25.0)
            if got is None:
                return
            if isinstance(got, Exception):
                raise got
    finally:
        gone[0].set()
        gone[1].set()


class SlowStart(Exception):
    """The model may be fine and only busy: the next one is asked, and this one is not put aside for half an hour."""


def stream(contents, tier: str = FAST, config=None, timeout_ms: int = DEFAULT_TIMEOUT_MS, key: str = "", first_s: float = 6.0, hedge_s: float = 0.0, swift: bool = False):
    """The reply piece by piece, for a caller that starts on its first words (core/skydive.py).

    Google's REST models are asked in ladder order; a model that fails before its first word hands over to the next one. Once
    words are out no other model is asked: two halves of two answers would be read as one. When none can stream, `text` answers
    in one piece. hedge_s: a model silent for this long gets the next one beside it.
    swift: without the long thinking some models do before their first word. Yields nothing when nobody answered; never raises for a model's failure."""
    contents = normalize_media(contents)
    secret = key or api_key()
    asked = SWIFT if swift and config is None else config
    from core import model_watch
    row = _LADDERS.get(tier)
    names = [m for m in (model_watch.ladder(tier, tuple(row)) if row else (tier,)) if m != LIVE and not _cooling(m)][:4] if secret else []
    cl = None
    for at, model in enumerate(names):
        said, reason = False, ""
        try:
            cl = cl or _open_line(secret, timeout_ms)
            for words in _raced(cl, names[at:at + 2], contents, asked, first_s, hedge_s) if hedge_s else _pieces(cl, model, contents, asked, first_s):
                said = True
                yield words
            if said:
                return
            reason = "empty"
        except Exception as exc:
            msg = str(exc)
            late = isinstance(exc, TimeoutError) or "timeout" in type(exc).__name__.lower()
            reason = "slow" if isinstance(exc, SlowStart) else "auth" if is_key_error(msg) else "quota" if is_quota_error(msg) else "gone" if is_gone_error(msg) else "service"
            print(f"[Gemini] {model}: stream stopped ({reason})")
            if reason == "auth":
                break
            if reason in ("quota", "gone"):
                _cool(model, model_watch.quota_rest(msg, _COOLDOWN_SECONDS) if reason == "quota" else _GONE_SECONDS)
            elif late or is_unavailable_error(msg):
                _cool(model, _UNAVAILABLE_SECONDS)
            if said:
                return
    whole = text(contents, tier=tier, config=config, timeout_ms=timeout_ms, key=key)
    if whole:
        yield whole


# ── answers that are data ────────────────────────────────────────────────────
_NOTHING = object()
_THOUGHTS = re.compile(r"(?is)<(think(?:ing)?)>.*?</\1>")
_FENCED = re.compile(r"(?is)```(?:json)?\s*(.*?)```")


def parse_json(raw: str, default=None):
    """The first whole JSON value in an answer, whatever the model wrote around it: its thoughts, a fence, a sentence before or after."""
    body = _THOUGHTS.sub("", raw or "")
    read = json.JSONDecoder().raw_decode
    for piece in (*_FENCED.findall(body), body):
        for n, start in enumerate(re.finditer(r"[\[{]", piece)):
            if n > 200:                          # an answer made of braces
                break
            with contextlib.suppress(ValueError):
                return read(piece, start.start())[0]
    return default                               # not one that is whole


def as_json(contents, tier: str = FAST, config=None, timeout_ms: int = DEFAULT_TIMEOUT_MS, key: str = "", default=None):
    """`text` read as JSON; `default` when nobody answered or the answer was none."""
    raw = text(contents, tier=tier, config=config, timeout_ms=timeout_ms, key=key)
    value = parse_json(raw, _NOTHING) if raw else default
    if value is _NOTHING:
        print(f"[Gemini] the answer is no JSON: {raw[:160]!r}")
        return default
    return value

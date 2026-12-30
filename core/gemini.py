"""
One place where the assistant's one-shot Gemini calls are made.

WHY THIS EXISTS
    The live conversation runs on the Live API and is not what this file is
    about. Everything else — reading a screenshot, parsing a flight page,
    turning a request into a shell command, working out which WhatsApp button
    answers a call — was a separate `genai.Client(...)` built at the point of
    use, with the model name written inline. Sixteen files did it, twenty-six
    times, and not one of them set a timeout.

    That is not tidiness, it is three real faults:

    NO TIMEOUT.  The SDK waits forever by default. `gemini-flash-latest` spent
    an afternoon returning 504 DEADLINE_EXCEEDED, and every one of those calls
    became an unbounded hang — measured at ten seconds of silence while a phone
    rang, and worse elsewhere, because nothing was there to give up.

    NO FALLBACK.  One hardcoded alias meant that when that alias was unwell,
    the feature was simply gone. A ladder costs nothing when the first rung
    works and saves the feature when it does not.

    NO SINGLE PLACE TO CHANGE.  A new model release meant editing sixteen files
    and hoping none were missed.

THE LIVE MODEL DOES THIS WORK, AND IT LEADS THE LADDER
    Not the user's conversation — a separate, throwaway session per call, so
    nothing a plugin asks is ever heard by the person at the microphone.

    It leads because of quota. This is a voice assistant; the Live API is the
    dependency it already has, and it draws on a different pool from the text
    models. On the free tier it is the TEXT pool that runs out, and when it does
    every side call fails and the feature behind it dies with it. Putting Live
    first means ordinary use stops spending the pool that runs dry.

    The reply arrives through output_transcription, because these models refuse
    response_modalities=["TEXT"] with a 1007 — they only speak. That sounds
    fatal for structured output and is not: the transcription is the model's own
    text of what it said, and it returned "Mum ❤ click here for contact info",
    indented Python inside markdown fences, and src/utils/helpers_v2.py
    character for character.

    It cannot carry grounding metadata, so grounded web search stays on REST.

THE LADDER, MEASURED
    Live, one throwaway session:
        connect                     0.24s
        short structured JSON       1.7 - 2.8s
        2300 characters of code     3.39s, not truncated
        three concurrent sessions   all fine, 4.77s wall clock
    REST text models, same prompt, same afternoon:
        gemini-2.5-flash-lite       0.76s   ...then 429, quota exhausted
        gemini-2.5-flash            0.80s   ...then 429
        gemini-flash-lite-latest    2.58s
        gemini-flash-latest         504, every time
    So REST is two to four times quicker while it lasts, and the whole point of
    the ladder is that it does not last. Pinned REST names sit behind Live;
    rolling `-latest` aliases sit behind those, because they were the ones
    having a bad day.

    Where the answer depends only on stable input, cache it and neither pool is
    touched twice: `plugins/_whatsapp_core.py` is the worked example — one
    request per WhatsApp language for the lifetime of the install.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import asyncio
import json
import re
import sys
import time
import threading
from pathlib import Path
from typing import Optional

if getattr(sys, "frozen", False):
    _BASE = Path(sys.executable).parent
else:
    _BASE = Path(__file__).resolve().parent.parent

_KEY_FILE = _BASE / "config" / "api_keys.json"

# Ladders, tried left to right. Change a model HERE and the whole app follows.
FAST = "fast"      # short classification, extraction, one-line decisions
SMART = "smart"    # reasoning, generation, long documents, images
SEARCH = "search"  # grounded search — REST only, see below

# A rung that means "ask the Live model instead", through a short throwaway
# session rather than the REST text API.
#
# WHY IT LEADS
#     This is a voice assistant: the Live API is the dependency it already has,
#     and it draws on a DIFFERENT quota pool from the text models. On the free
#     tier the text pool is the one that runs out — an afternoon of ordinary use
#     exhausts it, and when it does, every one of these side calls fails and the
#     feature behind it dies. The Live pool is untouched by that.
#
# WHAT IT COSTS, MEASURED
#     connect                      0.24s
#     short structured JSON        1.7 - 2.8s   (REST: 0.76s)
#     2300 characters of code      3.39s, not truncated
#     three concurrent sessions    all fine, 4.77s wall clock
#     So it is two to four times slower than REST when REST is available, and
#     infinitely faster than REST when REST is out of quota.
#
# THE THING WORTH KNOWING
#     These models only speak — response_modalities=["TEXT"] is refused with a
#     1007. The reply comes back through output_transcription, which sounds like
#     it would mangle anything structured. It does not: it is the model's own
#     text of what it said, and it survived "Mum ❤ click here for contact info",
#     indented Python inside markdown fences, and src/utils/helpers_v2.py
#     character for character. That is what makes this usable at all.
#
#     What it cannot carry is grounding metadata, so grounded web search stays
#     on REST — see SEARCH.
#
#     What it cannot ACCEPT is recorded audio. A Live session takes sound through
#     realtimeInput, frame by frame, as it is spoken; a finished audio file
#     handed to it as client content comes back as
#     "1008 Operation is not implemented, or supported, or enabled". That is a
#     capability boundary rather than an outage, so it is not something the
#     cooldown should learn — resting this rung for six hours because one caller
#     sent a sound file would take the quota-preserving lead rung away from every
#     text call in the app. `call()` simply does not offer it audio. See
#     `_carries_recording`.
LIVE = "live"

# A rung that means "ask one of the user's connected services" (core/brains.py): "prov:<service>:<model>". The cooldown
# machinery below treats it like any model name and rests it on quota, absence or silence.
PROVIDER_PREFIX = "prov:"

# Every model this key can reach, in the order to try them. A rung that runs
# out of quota is skipped for a while and the next one answers — which is the
# whole point: one model a day means one daily limit, a ladder means the sum of
# them. Names verified against the live model list rather than guessed.
# Order is measured, not assumed. Timed against this key, same prompt:
#     gemini-3.5-flash-lite      0.56s      gemini-2.5-flash        0.67s
#     gemini-3.1-flash-lite      0.60s      gemini-2.5-flash-lite   0.74s
#     gemini-flash-lite-latest   0.60s      gemini-3.5-flash        1.13s
#     gemini-3-flash-preview     504, after 14.7s of waiting
#     gemini-3.6-flash           504, after 12.0s
#     gemini-flash-latest        503 UNAVAILABLE
# The three that fail sit at the BOTTOM rather than being deleted: they are
# real quota when they are healthy, and a rung that is down is set aside by the
# cooldown after one attempt instead of being paid for on every call.
#
# Re-measured on 2026-09-15, same key:
#     gemini-2.5-flash / -lite   404 "no longer available to new users"
#     gemini-3.5-flash-lite      0.56s      gemini-flash-lite-latest  0.59s
#     gemini-3.6-flash           2.52s, then a 504 after 19s
#     gemini-3.8-flash           6.48s      gemini-flash-latest       5.45s
#     gemini-3.1-flash-lite      7.51s      gemini-3.7-flash          503
#     gemini-3.5-flash           504, then 429
# The 2.5 models moved from the top to the bottom: every launch paid a 404 for
# each before reaching one that answers. They stay on the ladder because keys
# created before their retirement can still use them.
_LADDERS = {
    FAST: (LIVE,
           "gemini-3.5-flash-lite", "gemini-flash-lite-latest",
           "gemini-3.1-flash-lite", "gemini-3.5-flash",
           "gemini-3.6-flash", "gemini-3.8-flash", "gemini-flash-latest",
           "gemini-3-flash-preview", "gemini-2.5-flash-lite", "gemini-2.5-flash"),
    SMART: (LIVE,
            "gemini-4-hydrogen", "gemini-3.5-flash", "gemini-3.8-flash", "gemini-3.6-flash",
            "gemini-flash-latest", "gemini-3.7-flash",
            "gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.1-flash-lite",
            "gemini-3-flash-preview", "gemini-2.5-flash", "gemini-2.5-flash-lite"),
    # Grounded search needs response.candidates[...].grounding_metadata, which a
    # Live turn does not produce. REST only, and it says so rather than silently
    # returning an answer with no sources behind it.
    SEARCH: ("gemini-3.5-flash", "gemini-flash-latest", "gemini-3.8-flash",
             "gemini-3.6-flash", "gemini-2.5-flash", "gemini-2.5-flash-lite"),
}

# The conversation's own model, and ONE careful fallback behind it.
#
# Deliberately not a long ladder. The Live quota is not the one that runs out —
# the text models are — and Live models are not interchangeable the way text
# models are: they differ in which config fields they accept and in what they
# can do, so falling through a list of them risks connecting to something that
# behaves like a different assistant. The key also offers transcribe-live,
# live-translate and a robotics streaming model, none of which are assistants
# at all.
#
# So there are two: the current one, and the native-audio model this assistant
# used before it, which is known to work here. A mismatch in config is already
# survivable — the connect loop drops the tuning and proactive-audio fields and
# reconnects when the server rejects them.
LIVE_MODELS = (
    "models/gemini-3.1-flash-live-preview",
    "models/gemini-2.5-flash-native-audio-preview-12-2025",
    "models/gemini-4-live",
    "models/gemini-3.8-live",
)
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

# The Live model to use for one-shot calls. main.py owns the real one; this is
# only the fallback for when this module is imported without it (tests).
_LIVE_FALLBACK = "models/gemini-3.1-flash-live-preview"

# How many one-shot Live sessions may exist at once.
#
# THE USER'S CONVERSATION OUTRANKS EVERY SIDE CALL.
# Nothing here can reach the microphone or the speaker — main.py has exactly one
# `.receive()` and it is bound to its own session, and audio only reaches the
# speaker through that one loop — so a side call cannot answer the user or talk
# over the reply. Verified alongside a live main session: four side calls fired
# while it was connected, each got its own answer, and the main session replied
# correctly both before and after with no errors.
#
# What a side call CAN do is take up a concurrent-session slot. That is the one
# way it could hurt the conversation, so it is capped, and a call that cannot
# get a slot quickly does not queue behind the others — it falls to the REST
# rung, which is what the ladder is for.
# Three, from the measurement: four side calls plus the conversation ran
# together without complaint, so three leaves the conversation a slot in hand
# while still covering any burst this app actually produces — tool calls run one
# after another, and the screen agent's loop is sequential.
_LIVE_SLOTS = threading.BoundedSemaphore(3)
_LIVE_SLOT_WAIT = 3.0

_ONE_SHOT_SYSTEM = (
    "You are a data-processing function, not an assistant and not in a "
    "conversation. There is no person listening to you. Produce exactly the "
    "output the request asks for and nothing else: no greeting, no "
    "acknowledgement, no 'Understood', no explanation, no closing remark, no "
    "restating of the question. If the request asks for JSON, emit only the "
    "JSON. If it asks for code, emit only the code. If it asks for one word, "
    "emit that one word. Preserve the exact spelling, punctuation, capitals "
    "and whitespace of anything you are asked to copy or return."
)

# Milliseconds. Not a preference: the API rejects anything under ten seconds
# with "Minimum allowed deadline is 10s", so this is the tightest bound it will
# accept. Callers with a long job (a whole document, a big image) pass more.
DEFAULT_TIMEOUT_MS = 10_000
MIN_TIMEOUT_MS = 10_000

_key_lock = threading.Lock()
_cached_key: str | None = None

# A rung that answered 429 is out of quota, and on the free tier it will stay
# that way for a while. Retrying it on every single call is a wasted round trip
# in front of every request the assistant makes — measured on this key, the
# lite rung was 429ing continuously, so every call was paying for it before
# reaching the model that could actually answer. Remembering that for a few
# minutes turns the ladder from a cost into a saving.
_COOLDOWN_SECONDS = 300
# A model that does not exist, or that this key may not use, is not coming back
# in five minutes. Retrying it on every call is a wasted round trip in front of
# everything the assistant does, so it is set aside for the session instead.
_GONE_SECONDS = 6 * 60 * 60
# Overloaded or timing out. Usually passes, so a shorter rest than "gone" —
# but long enough that the fourteen-second wait is paid once, not repeatedly.
_UNAVAILABLE_SECONDS = 30 * 60
_cooldown: dict[str, float] = {}
# The rungs resting because they are not there for this key at all (404, 403) —
# as opposed to busy. Kept apart so that "every rung is resting" does not put a
# retired model back in front of a call.
_gone: set[str] = set()
_cool_lock = threading.Lock()


def _cool(model: str, seconds: float = _COOLDOWN_SECONDS, *, gone: bool = False, keep: bool = True) -> None:
    with _cool_lock:
        _cooldown[model] = time.monotonic() + seconds
        if gone or seconds == _GONE_SECONDS:
            _gone.add(model)
        else:
            _gone.discard(model)
    if keep:
        from core import model_watch
        model_watch.rested(model, seconds)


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
        print(f"[Gemini] {model}: unavailable to this key — set aside")
        return "gone"
    if isinstance(exc, TimeoutError) or "timeout" in type(exc).__name__.lower() or is_unavailable_error(msg):
        _cool(model, _UNAVAILABLE_SECONDS)
        print(f"[Gemini] {model}: not answering — resting it for {_UNAVAILABLE_SECONDS // 60} minutes")
        return "silent"
    return "other"


def usable_rungs(ladder) -> list:
    """The rungs worth trying now, in ladder order.

    Normally that is every rung not resting. When EVERY rung is resting, this
    used to answer "try them all again" — so a 404 from a model retired for this
    key and a fourteen-second 504 were paid again in front of the one call that
    might have worked. Now the rungs resting for a passing reason (quota,
    overload) are tried, the soonest back first, and a model that is gone for
    this key is only retried when nothing else is left: the key may have changed.
    """
    ladder = list(ladder)
    ready = [m for m in ladder if not _cooling(m)]
    if ready:
        return ready
    with _cool_lock:
        passing = sorted((m for m in ladder if m not in _gone),
                         key=lambda m: _cooldown.get(m, 0.0))
    return passing or ladder


def is_key_error(err: str) -> bool:
    """The API key itself was refused.

    Every Gemini rung shares the key, so no rung is to blame and none may be
    rested. Before this, a refused key read as "permission" → gone, and every
    model was set aside for six hours — so a key corrected in the settings kept
    failing until the app was restarted.
    """
    low = err.lower()
    return ("api key not valid" in low or "api_key_invalid" in low
            or "api key expired" in low or "invalid api key" in low
            or bool(re.search(r"\b401\b", low)) or "unauthenticated" in low)


def is_quota_error(err: str) -> bool:
    return "429" in err or "RESOURCE_EXHAUSTED" in err


def is_unavailable_error(err: str) -> bool:
    """The model is up but not answering — overloaded, or a deadline expired.

    Worth its own case because of what it costs: a 504 from one of these took
    fourteen seconds to arrive. Retrying that on every call puts the wait in
    front of everything the assistant does, so a rung that times out is rested
    like an exhausted one — for less long, since it is usually passing.
    """
    low = err.lower()
    return ("503" in err or "504" in err
            or "unavailable" in low or "deadline_exceeded" in low)


def is_gone_error(err: str) -> bool:
    """The model is not there, or not ours to use — a different thing from busy."""
    low = err.lower()
    return ("404" in err or "not found" in low or "is not supported" in low
            or "permission" in low or "403" in err)


def live_model() -> str:
    """The Live model to open the conversation with: the first rung that is not
    resting. If every one is resting the ladder is used from the top anyway —
    refusing to connect at all is never the better answer."""
    order = LIVE_MODELS
    try:
        from memory.config_manager import get_plugin_setting
        mine = get_plugin_setting("hearing", "model", "")
        if mine in LIVE_MODELS:                           # the one that understood the user best (core/hearing.py)
            order = (mine, *(m for m in LIVE_MODELS if m != mine))
    except Exception as exc:
        _swallowed(exc)
    for m in order:
        if not _cooling(m):
            return m
    with _cool_lock:                                      # all of them rest: the one that is back first, not one that is gone for this key
        return min((m for m in order if m not in _gone), key=lambda m: _cooldown.get(m, 0.0), default=order[0])


_live_down: list = ["", 0, 0.0]                           # (model, times in a row, when): the server's own trouble, not the line's


def note_live_failure(model: str, err: str) -> bool:
    """Record why a Live model failed. True when it is worth trying the next.

    Only quota and availability move the ladder along. A bad API key or a
    dropped network is not the model's fault, and stepping down the ladder for
    those would work through every model and reach the same wall four times.
    """
    if is_quota_error(err):
        from core import model_watch
        rest = model_watch.quota_rest(err, _COOLDOWN_SECONDS)
        _cool(model, rest)
        print(f"[Gemini] Live model {model} is out of quota — "
              f"switching for {max(1, rest / 60):.0f} minutes.")
        return True
    if is_gone_error(err):
        _cool(model, _GONE_SECONDS)
        print(f"[Gemini] Live model {model} is unavailable to this key — "
              f"setting it aside.")
        return True
    if re.search(r"\b(?:1011|500|503)\b|(?i:internal error|overloaded|unavailable)", err) and not re.search(r"(?i)getaddrinfo|name resolution|unreachable|no route", err):
        # The model's own server is in trouble. Once is nothing; the third time within five minutes the next one speaks.
        now = time.monotonic()
        _live_down[:] = [model, _live_down[1] + 1 if _live_down[0] == model and now - _live_down[2] < 300 else 1, now]
        if _live_down[1] >= 3:
            _live_down[:] = ["", 0, 0.0]
            _cool(model, _COOLDOWN_SECONDS)
            print(f"[Gemini] Live model {model} keeps failing — the next one speaks for {_COOLDOWN_SECONDS // 60} minutes.")
            return True
    return False


def _cooling(model: str) -> bool:
    with _cool_lock:
        until = _cooldown.get(model, 0.0)
        if until and time.monotonic() < until:
            return True
        _cooldown.pop(model, None)
        _gone.discard(model)
        return False


def api_key(refresh: bool = False) -> str:
    """The Gemini key from config/api_keys.json. Cached; never raises."""
    global _cached_key
    with _key_lock:
        if _cached_key is not None and not refresh:
            return _cached_key
        try:
            from memory.config_manager import read_config
            data = read_config(_KEY_FILE)
            new_key = str(data.get("gemini_api_key") or "")
        except Exception:
            new_key = ""
        if _cached_key is not None and new_key != _cached_key:
            # What a model answered to the old key says nothing about the new one.
            with _cool_lock:
                _cooldown.clear()
                _gone.clear()
            from core import model_watch
            model_watch.new_key(new_key)
        _cached_key = new_key
        return _cached_key


def client(timeout_ms: int = DEFAULT_TIMEOUT_MS, key: str = ""):
    """A configured genai.Client with a deadline on it. Raises if there is no
    key, because a caller that cannot work without one should say so."""
    from google import genai
    from google.genai import types as gtypes

    key = key or api_key()
    if not key:
        raise RuntimeError("no Gemini API key is configured")
    return genai.Client(
        api_key=key,
        http_options=gtypes.HttpOptions(timeout=max(MIN_TIMEOUT_MS, int(timeout_ms))),
    )


class _Reply:
    """What a Live turn hands back, shaped like the REST response's `.text` so
    every existing call site keeps working unchanged."""

    __slots__ = ("text",)

    def __init__(self, text: str):
        self.text = text


def _live_model() -> str:
    """Whatever main.py is running, so upgrading the assistant upgrades this."""
    return getattr(sys.modules.get("main"), "LIVE_MODEL", None) or _LIVE_FALLBACK


def _to_live_parts(contents) -> list:
    """REST `contents` -> Live `parts`. Accepts a bare string, a list of
    strings, and the SDK's Part objects (which is how every image is passed
    here), because those are the three shapes the call sites actually use."""
    import base64

    items = contents if isinstance(contents, (list, tuple)) else [contents]
    parts = []
    for item in items:
        if isinstance(item, str):
            parts.append({"text": item})
            continue
        blob = getattr(item, "inline_data", None)
        if blob is not None:
            data = getattr(blob, "data", None)
            mime = getattr(blob, "mime_type", None) or "application/octet-stream"
            if isinstance(data, bytes):
                data = base64.b64encode(data).decode("ascii")
            parts.append({"inline_data": {"mime_type": mime, "data": data}})
            continue
        txt = getattr(item, "text", None)
        if txt:
            parts.append({"text": txt})
            continue
        if isinstance(item, dict):
            parts.append(item)
            continue
        if _is_pil(item):
            parts.append(_to_live_parts([image_part(item)])[0])
            continue
        print(f"[Gemini] ⚠ Live'a gönderilemeyen içerik atlandı: {type(item).__name__}")
    return parts


MAX_IMAGE_SIDE = 2048


def _is_pil(item) -> bool:
    mod = type(item).__module__ or ""
    return mod.startswith("PIL.") and hasattr(item, "mode") and hasattr(item, "size")


def to_rgb(img):
    """Any picture → an upright 8-bit RGB picture: phone photos turned by their EXIF tag, transparent PNGs
    on white (not on black), 16-bit and float images scaled to 0–255, CMYK / palette / grey converted."""
    from core.pictures import flat
    return flat(img)


def image_part(img):
    """A PIL image as the `Part` every rung of the ladder understands (REST, Live and the OpenAI-shaped
    providers). Before this, a PIL image reached the REST models only: on Live and on a provider it was
    dropped without a word and the model, given just the prompt, said the photo was black."""
    import io
    from google.genai import types
    pic = to_rgb(img)
    if max(pic.size) > MAX_IMAGE_SIDE:
        pic = pic.copy()
        pic.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    buf = io.BytesIO()
    pic.save(buf, "JPEG", quality=90)
    return types.Part.from_bytes(data=buf.getvalue(), mime_type="image/jpeg")


def normalize_media(contents):
    """Every picture in `contents` becomes an image Part (see image_part)."""
    if isinstance(contents, (list, tuple)):
        if not any(_is_pil(x) for x in contents):
            return contents
        return [image_part(x) if _is_pil(x) else x for x in contents]
    return [image_part(contents)] if _is_pil(contents) else contents


def has_image(contents) -> bool:
    items = contents if isinstance(contents, (list, tuple)) else [contents]
    for item in items:
        if _is_pil(item):
            return True
        blob = getattr(item, "inline_data", None)
        mime = getattr(blob, "mime_type", "") if blob is not None else ""
        if isinstance(item, dict):
            inline = item.get("inline_data") or item.get("inlineData") or {}
            mime = inline.get("mime_type") or inline.get("mimeType") or ""
        if str(mime).startswith("image/"):
            return True
    return False


def _carries_recording(contents) -> bool:
    """True when the request holds a sound or video file rather than text or a
    still image.

    Two rungs of the ladder cannot take one, for reasons that are permanent
    rather than temporary, so neither should be asked:

      LIVE     answers a recording with 1008 "not implemented, or supported, or
               enabled" — it wants audio streamed through realtimeInput, not a
               finished file in a turn. Measured: about 1.5s spent connecting a
               session that was always going to refuse, paid on EVERY such call,
               because the message matches none of the cooldown patterns and
               therefore nothing is ever learned from it.

      prov:    `core.brains.to_content` turns every inline_data
               payload into an `image_url` data URI, which is right for the
               images this app actually sends and wrong for a sound file. The
               endpoint would reject it, or — worse — accept it and describe
               nothing.

    Still images are deliberately NOT included: they are what the vision path
    sends, both rungs handle them, and excluding them would undo the feature
    this ladder was built around.

    Costs nothing on the calls that already exist. Every one of them passes a
    string or a list holding text and at most one image, so this returns on the
    first isinstance check or after one short loop.
    """
    if isinstance(contents, str):
        return False
    items = contents if isinstance(contents, (list, tuple)) else [contents]
    for item in items:
        if isinstance(item, str):
            continue
        if getattr(item, "file_data", None) is not None or (isinstance(item, dict) and (item.get("file_data") or item.get("fileData"))):
            return True                                                # a film by its address (core/youtube_watch.py): Google's own models only
        mime = None
        blob = getattr(item, "inline_data", None)
        if blob is not None:
            mime = getattr(blob, "mime_type", None)
        elif isinstance(item, dict):
            inline = item.get("inline_data") or item.get("inlineData")
            if isinstance(inline, dict):
                mime = inline.get("mime_type") or inline.get("mimeType")
        if isinstance(mime, str) and mime.startswith(("audio/", "video/")):
            return True
    return False


async def _live_turn(parts: list, system: str, key: str, timeout_s: float) -> str:
    from google import genai
    from google.genai import types as gtypes

    cl = genai.Client(api_key=key, http_options={"api_version": "v1beta"})
    # Silence the persona, or it answers instead of complying.
    #
    # These are conversational models and they behave like it: asked "Reply with
    # one word: ok" a Live turn came back with "Understood." — it treated the
    # instruction as something to acknowledge rather than something to do. The
    # REST models do not, because nobody ever taught them to be in a
    # conversation. Every call through this module wants a value, not a reply,
    # so the session is told what it is before it is told what to do.
    kwargs = {
        "response_modalities": ["AUDIO"],
        "output_audio_transcription": {},
        "system_instruction": _ONE_SHOT_SYSTEM + (f"\n\n{system}" if system else ""),
    }

    cm = cl.aio.live.connect(model=_live_model(),
                             config=gtypes.LiveConnectConfig(**kwargs))
    session = await asyncio.wait_for(cm.__aenter__(), 30)
    try:
        await session.send_client_content(
            turns={"role": "user", "parts": parts}, turn_complete=True)
        chunks: list[str] = []

        async def drain():
            async for resp in session.receive():
                sc = getattr(resp, "server_content", None)
                if sc and sc.output_transcription and sc.output_transcription.text:
                    chunks.append(sc.output_transcription.text)

        await asyncio.wait_for(drain(), timeout=timeout_s)
        # The transcription can trail the audio turn by a beat; a short second
        # drain stops a reply being cut mid-token. chat_takeover learned this
        # the same way and for the same reason.
        try:
            await asyncio.wait_for(drain(), timeout=1.5)
        except asyncio.TimeoutError as _swallowed_exc:
            _swallowed(_swallowed_exc)
        return "".join(chunks).strip()
    finally:
        try:
            await cm.__aexit__(None, None, None)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


def _live_call(contents, config, timeout_ms: int, key: str):
    """One throwaway Live session, run on its own loop in its own thread.

    A dedicated thread rather than asyncio.run() on the caller's: these are
    invoked from plugin executor threads, from UI worker threads and from
    main.py's own event loop, and asyncio.run() inside a thread that already has
    a running loop raises. Its own thread has no loop to collide with, wherever
    it was called from.

    Reconnecting costs 0.24s, so nothing is kept alive between calls — no
    session lifetime cap to manage, no GoAway to handle, no shared state.
    """
    system = ""
    if config is not None:
        system = getattr(config, "system_instruction", None) or \
            (config.get("system_instruction") if isinstance(config, dict) else "") or ""

    parts = _to_live_parts(contents)
    if not parts:
        return None

    if not _LIVE_SLOTS.acquire(timeout=_LIVE_SLOT_WAIT):
        # Every slot is busy. Do not wait it out: falling to REST costs less
        # than holding a session the user's conversation might want.
        raise RuntimeError("no free Live slot — leaving them for the conversation")

    box: dict = {}

    def runner():
        try:
            box["text"] = asyncio.run(
                _live_turn(parts, str(system), key, max(10.0, timeout_ms / 1000.0)))
        except BaseException as e:                     # noqa: BLE001
            box["error"] = e

    try:
        th = threading.Thread(target=runner, daemon=True, name="gemini-live-oneshot")
        th.start()
        th.join(timeout=max(15.0, timeout_ms / 1000.0 + 20.0))
    finally:
        _LIVE_SLOTS.release()
    if "error" in box:
        raise box["error"]
    text = box.get("text")
    return _Reply(text) if text else None


# ─────────────────────────────────────────────────────────────────────────────
#  The provider rung
# ─────────────────────────────────────────────────────────────────────────────
# Everything below is inert on an install that has not configured a provider:
# `_provider_rungs()` reads one key out of the config the app already loads and
# returns an empty tuple, and the `providers` package is never imported. That is
# the whole cost of this feature to somebody who does not use it.
# The settings, cached against the config file's modification time.
#
# The first version of this read the config on every call, which is a JSON parse
# on the hottest path in the module — measured at 143 microseconds per call, paid
# by every one-shot request in the app whether or not a provider exists. An mtime
# check is a stat, and it invalidates itself the moment the panel writes, so
# nothing has to remember to tell this module that a setting changed.
_prov_cache: tuple[float, str, bool] = (-1.0, "", False)
# ── the user's connected services on the ladder ──────────────────────────────

def _to_openai_messages(contents, config) -> tuple[list[dict], Optional[float]]:
    """REST `contents` -> OpenAI `messages`, with the system instruction split
    out of the config where one was given.

    Deliberately shares `core.brains.to_content` rather than
    re-deriving the image shape here: there is exactly one correct way to turn
    this app's `inline_data` payloads into a data URI, and two copies of it will
    not stay the same.
    """
    from core.brains import to_content

    system = ""
    temperature = None
    if config is not None:
        si = getattr(config, "system_instruction", None) or (
            config.get("system_instruction") if isinstance(config, dict) else None)
        if si:
            system = si if isinstance(si, str) else str(si)
        t = getattr(config, "temperature", None) if not isinstance(config, dict) \
            else config.get("temperature")
        if t is not None:
            temperature = float(t)

    items = contents if isinstance(contents, (list, tuple)) else [contents]
    messages: list[dict] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": to_content(list(items))})
    return messages, temperature


def _provider_call(model: str, contents, config, timeout_ms: int):
    """One generation through a connected service. Raises like every other
    rung, so the loop's error classification applies to it unchanged."""
    from core import brains
    spec = brains.spec_of(model)
    if spec is None:
        raise RuntimeError("404 service not connected")
    messages, temperature = _to_openai_messages(contents, config)
    text_out, _calls = brains.complete(spec, messages, timeout=max(MIN_TIMEOUT_MS, int(timeout_ms)) / 1000.0,
                                       temperature=temperature)
    if not (text_out or "").strip():
        raise RuntimeError("the provider returned an empty answer")
    return _Reply(text_out)


def call(contents, tier: str = FAST, config=None,
         timeout_ms: int = DEFAULT_TIMEOUT_MS, key: str = ""):
    """Run one generation, walking the ladder until one answers.

    Returns the SDK's own response object, so callers that need more than the
    text — grounding metadata, candidates, usage — still get it. Returns None
    when every model on the ladder failed; the reason for each is printed, since
    a silent None during a session nobody can debug is how the original problem
    stayed hidden.
    """
    # `tier` is normally FAST or SMART. Anything else is taken to be an explicit
    # model name — screen_agent lets the user pick one in its settings — and it
    # is tried first, with the reasoning ladder behind it. So a user's choice is
    # honoured, and a user's choice that is having an outage still degrades to
    # something that answers instead of to nothing.
    contents = normalize_media(contents)        # a picture reaches every rung, never only the first
    from core import model_watch
    ladder = _LADDERS.get(tier)
    if ladder is None:
        ladder = (tier,) + tuple(m for m in model_watch.ladder(SMART, _LADDERS[SMART]) if m != tier)
    else:
        ladder = model_watch.ladder(tier, tuple(ladder))

    # The user's connected services: words go to them first, a picture only when no Gemini model answers and only to
    # one that said it can see. Grounded search needs Google's own sources, so it never leaves Google.
    rungs: tuple = ()
    if tier in (FAST, SMART):
        from core import brains
        if brains.words_only(contents):
            rungs = tuple(brains.rung(x) for x in brains.specs("fast" if tier == FAST else "smart"))
            ladder = rungs + tuple(ladder)
        else:
            rungs = tuple(brains.rung(x) for x in brains.seeing())
            ladder = tuple(ladder) + rungs

    resolved_key = key or api_key()
    if not resolved_key:
        if not rungs:                                       # a connected service needs no Gemini key
            print("[Gemini] no Gemini API key is configured")
            return None
        ladder = rungs

    # A recording can only be read by the REST models. Dropping the two rungs
    # that cannot take one is not a fallback — it is declining to make a request
    # whose answer is already known, and it is why nothing has to be cooled down
    # afterwards. Text and images are untouched by this: `_carries_recording`
    # returns False for every call site that existed before it.
    if _carries_recording(contents):
        ladder = tuple(m for m in ladder
                       if m != LIVE and not m.startswith(PROVIDER_PREFIX))
        if not ladder:
            print("[Gemini] nothing on this ladder can read a recording")
            return None

    cl = None
    tried = usable_rungs(ladder)
    # Unlike the legacy last-resort ladder, never hammer a resting pool model.
    tried = [m for m in tried if not m.startswith(PROVIDER_PREFIX) or not _cooling(m)]
    key_refused = False
    for model in tried:
        if key_refused and not model.startswith(PROVIDER_PREFIX):
            continue                     # same key, same answer — a provider does not use it
        began = time.monotonic()
        try:
            if model == LIVE:
                reply = _live_call(contents, config, timeout_ms, resolved_key)
                if reply is not None:
                    model_watch.took(model, time.monotonic() - began)
                    return reply
                raise RuntimeError("the Live turn came back empty")
            if model.startswith(PROVIDER_PREFIX):
                reply = _provider_call(model, contents, config, timeout_ms)
                model_watch.took(model, time.monotonic() - began)
                return reply
            if cl is None:
                cl = client(timeout_ms=timeout_ms, key=resolved_key)
            kwargs = {"model": model, "contents": contents}
            if config is not None:
                kwargs["config"] = config
            resp = cl.models.generate_content(**kwargs)
            if _is_empty_reply(resp):
                # A blocked or cut-off turn comes back with no parts at all.
                # Returning it ended the ladder on nothing while the next model
                # could have answered; try that one instead.
                print(f"[Gemini] {model}: empty reply — trying the next model")
                continue
            model_watch.took(model, time.monotonic() - began)
            return resp
        except Exception as e:
            msg = str(e)
            if is_key_error(msg):
                if model.startswith(PROVIDER_PREFIX):
                    _cool(model, _UNAVAILABLE_SECONDS)
                else:
                    key_refused = True        # the GEMINI key; other services use their own
                print(f"[Gemini] {model}: authentication failed")
            elif note_failure(model, msg, e) == "other":
                connect = isinstance(e, ConnectionError) or "connect" in type(e).__name__.lower()
                if connect and model.startswith(PROVIDER_PREFIX):
                    _cool(model, _UNAVAILABLE_SECONDS)    # nothing listening there (FreeLLMAPI closed): rest it
                    print(f"[Gemini] {model}: {type(e).__name__} — resting it for "
                          f"{_UNAVAILABLE_SECONDS // 60} minutes")
                else:
                    print(f"[Gemini] {model}: {type(e).__name__}")
    return None


def _is_empty_reply(resp) -> bool:
    """True only for a reply with no content parts in any candidate — never for
    one carrying text, an image, a function call or anything else."""
    try:
        cands = getattr(resp, "candidates", None)
        if cands is None:
            return False            # an object we cannot judge: keep it
        for c in cands or ():
            content = getattr(c, "content", None)
            if content is not None and (getattr(content, "parts", None) or ()):
                return False
        return True
    except Exception:
        return False


def text(contents, tier: str = FAST, config=None,
         timeout_ms: int = DEFAULT_TIMEOUT_MS, key: str = "", default: str = "") -> str:
    """`call`, reduced to the reply text. `default` when nothing answered."""
    resp = call(contents, tier=tier, config=config,
                timeout_ms=timeout_ms, key=key)
    if resp is None:
        return default
    return (getattr(resp, "text", None) or "").strip() or default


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
            if reason == "quota":
                _cool(model, model_watch.quota_rest(msg, _COOLDOWN_SECONDS))
            elif reason == "gone":
                _cool(model, _GONE_SECONDS)
            elif late or is_unavailable_error(msg):
                _cool(model, _UNAVAILABLE_SECONDS)
            if said:
                return
    whole = text(contents, tier=tier, config=config, timeout_ms=timeout_ms, key=key)
    if whole:
        yield whole


def as_json(contents, tier: str = FAST, config=None,
            timeout_ms: int = DEFAULT_TIMEOUT_MS, key: str = "", default=None):
    """`text`, parsed as JSON, tolerating the fences, reasoning and prose a
    model wraps it in. `default` when nothing answered or the answer would not
    parse. See parse_json."""
    raw = text(contents, tier=tier, config=config, timeout_ms=timeout_ms, key=key)
    if not raw:
        return default
    value = parse_json(raw, default=_MISSING)
    if value is _MISSING:
        print(f"[Gemini] reply was not JSON: {raw[:160]!r}")
        return default
    return value


_MISSING = object()
_THINK_RE = re.compile(r"(?is)<think(?:ing)?>.*?</think(?:ing)?>")
_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*(.*?)```", re.S)


def parse_json(raw: str, default=None):
    """The JSON value in a model's reply, wherever it sits in the text.

    The first version cut from the first "{" to the last "}". For a LIST of
    objects — `[{...}, {...}]`, which is what a quiz, a set of steps or any
    batch of results is — that cut keeps `{...}, {...}`: not JSON, and every
    such reply failed with "Extra data". So did an object followed by a
    sentence that contained a brace.

    Now: reasoning blocks and code fences are removed, and the text is read
    with a real JSON decoder from each "[" or "{" in turn; the first complete
    value wins, and whatever follows it is ignored."""
    if not raw:
        return default
    body = _THINK_RE.sub("", raw)
    candidates = [m.group(1) for m in _FENCE_RE.finditer(body)] + [body]
    decoder = json.JSONDecoder()
    for cand in candidates:
        tried = 0
        for i, ch in enumerate(cand):
            if ch not in "[{":
                continue
            try:
                value, _end = decoder.raw_decode(cand, i)
            except ValueError:
                tried += 1
                if tried > 200:          # a reply that is mostly braces
                    break
                continue
            return value
    return default

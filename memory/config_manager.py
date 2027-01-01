"""The settings: one small file (config/api_keys.json) with the keys and everything the user has chosen.

It is never written in place. A new file is made ready beside it and takes its place in one step, so whoever reads it at that moment gets the old one or the new one
and never half of either; and whoever changes a setting holds the lock from the reading to the writing, or two changes at once would lose one of them. The last
good file stays beside it. On Windows the keys in it are bound to the user's account (memory/secret_storage.py).
"""
from __future__ import annotations

import functools
import json
import os
import sys
import tempfile
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path

from core.swallowed import note as _swallowed
from memory import secret_storage as _storage
from memory.process_lock import FileRLock


def get_base_dir() -> Path:
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent


BASE_DIR = get_base_dir()
CONFIG_FILE = BASE_DIR / "config" / "api_keys.json"          # every setting, not only the keys
CONFIG_DIR = CONFIG_FILE.parent
_lock = FileRLock(lambda: CONFIG_FILE.with_name(CONFIG_FILE.name + ".lock"))
TRIES = 3                                        # a file that is being replaced at this moment is readable a moment later


def ensure_config_dir() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)


def _lock_first(function):
    @functools.wraps(function)
    def held(*args, **more):
        with _lock:
            return function(*args, **more)
    return held


# ── the file ─────────────────────────────────────────────────────────────────
def _backup_file() -> Path:
    return CONFIG_FILE.with_name(CONFIG_FILE.name + ".bak")


def _document(path: Path) -> dict:
    data = _storage.read_document(path)
    if not isinstance(data, dict):
        raise ValueError("Settings file must contain a JSON object")
    return data


def _from_backup() -> dict | None:
    """The last good settings, keys and all; None when there are none."""
    try:
        return _document(_backup_file())
    except (OSError, ValueError):
        return None


@contextmanager
def _staged_config(path, data):
    temporary = None
    try:
        # Encryption finishes before any staging file is opened. Plaintext
        # credentials must never be written to a protected mode's temp file.
        stored = _storage.encode(data)
        # api_keys.json.* is already ignored by Git, including while staged.
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(stored, handle, indent=4)
            handle.flush()
            os.fsync(handle.fileno())
        yield temporary
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _replace_config(temporary, target):
    for left in reversed(range(20)):
        try:
            return os.replace(temporary, target)
        except PermissionError:                  # on Windows an antivirus or a reader may hold it for a moment
            if not left:
                raise
            time.sleep(0.05)


def _atomic_config(path, data):
    with _staged_config(path, data) as temporary:
        _replace_config(temporary, path)


def _write_config(data: dict) -> None:
    ensure_config_dir()
    previous = None
    if CONFIG_FILE.exists():
        try:
            previous = _storage.read_document(CONFIG_FILE)
        except (OSError, ValueError) as exc:
            _swallowed(exc)  # A damaged primary must not replace a valid backup.
    inherited_backup = _from_backup()
    if (_storage.protected(data) or (previous is not None and _storage.protected(previous))
            or (inherited_backup is not None and _storage.protected(inherited_backup))):
        data = dict(data, **{_storage.MARKER: dict(_storage.POLICY)})
        if previous is not None:
            previous = dict(previous, **{_storage.MARKER: dict(_storage.POLICY)})
    with _staged_config(CONFIG_FILE, data) as temporary:
        if isinstance(previous, dict):
            _atomic_config(_backup_file(), previous)
        _replace_config(temporary, CONFIG_FILE)


def read_config(path=None) -> dict:
    """Read-only settings/backup access for consumers, including protected fields."""
    return _storage.read_settings(CONFIG_FILE if path is None else path)


@_lock_first
def configure_credential_storage(enabled: bool) -> bool:
    """Explicit local opt-in/out. Preserve primary and backup values separately."""
    if enabled and not _storage.available():
        raise _storage.StorageError('Credential protection is available only on Windows')
    primary = _storage.read_document(CONFIG_FILE)
    backup_path = _backup_file()
    backup = _storage.read_document(backup_path) if backup_path.exists() else dict(primary)
    if (_storage.protected(primary) == enabled and _storage.protected(backup) == enabled
            and backup_path.exists()):
        return False
    def changed(data):
        result = dict(data)
        if enabled:
            result[_storage.MARKER] = dict(_storage.POLICY)
        else:
            result.pop(_storage.MARKER, None)
        return result
    # Stage both complete files first. No plaintext staging files when enabling.
    with ExitStack() as stack:
        staged_primary = stack.enter_context(_staged_config(CONFIG_FILE, changed(primary)))
        staged_backup = stack.enter_context(_staged_config(backup_path, changed(backup)))
        _replace_config(staged_backup, backup_path)
        _replace_config(staged_primary, CONFIG_FILE)
    return True


def _protection_opt_out() -> Path:
    return CONFIG_DIR / ".credential_protection_off"


def protect_by_default() -> str:
    """Windows: bind the stored API keys to this Windows profile (DPAPI) unless the user turned
    that off (tools/credential_storage.py --disable). Security audit M-6: keys used to sit in
    plain text by default, readable by any program the user runs. Reversible at any time with
    --disable. Returns what happened, in a short sentence ('' when nothing changed)."""
    try:
        if not _storage.available() or not CONFIG_FILE.exists() or _protection_opt_out().exists():
            return ""
        if credential_storage_status().get("primary") != "plaintext":
            return ""
        if configure_credential_storage(True):
            return "API anahtarları bu Windows hesabına bağlandı (DPAPI). Kapatmak: tools/credential_storage.py --disable"
    except Exception as exc:                      # never risk the settings file over this
        return f"Anahtar koruması açılamadı, dosya olduğu gibi bırakıldı: {type(exc).__name__}"
    return ""


def credential_storage_status() -> dict:
    def state(path):
        if not path.exists():
            return 'missing'
        return 'windows-dpapi' if _storage.protected(_storage.read_document(path)) else 'plaintext'
    return {'primary': state(CONFIG_FILE), 'backup': state(_backup_file()),
            'native_protection_available': _storage.available()}


def _patiently() -> tuple[dict | None, Exception | None]:
    """(the settings, None), or (None, why they cannot be read)."""
    problem = None
    for tried in range(TRIES):
        if tried:
            time.sleep(0.05)
        try:
            return _document(CONFIG_FILE), None
        except (OSError, ValueError) as exc:
            problem = exc
    return None, problem


def _read_for_write() -> dict:
    """The settings, for whoever is about to change one of them. A file that cannot be read is put aside and not written over: it may only lack a comma after
    somebody edited it, and the user's key is still in it."""
    if CONFIG_FILE.exists():
        data, problem = _patiently()
        if data is not None:
            return data
        aside = CONFIG_FILE.with_name(f"{CONFIG_FILE.name}.broken-{time.time_ns()}")
        try:
            os.replace(CONFIG_FILE, aside)
            print(f"[Ayarlar] api_keys.json okunamadı ({problem}); {aside.name} adıyla saklandı")
        except OSError as exc:
            _swallowed(exc)
    return _from_backup() or {}


def _in_form(data: dict | None) -> dict | None:
    """A setting of another kind than it can be (a hand edit, an old version) counts as not set: a number for the microphone's name kept FRIDAY from starting."""
    if not isinstance(data, dict):
        return data
    from core.statefile import Maybe, fit
    texts, flags = ("gemini_api_key", "user_name", "assistant_name", "input_device", "output_device"), ("wake_word_enabled", "push_to_talk_enabled", "morning_brief_enabled", "thinking_enabled")
    return fit(data, {**dict.fromkeys(texts, Maybe("")), **dict.fromkeys(flags, Maybe(False)), "plugins_enabled": Maybe({})})


def normalized_assistant_name(value):
    """Whatever an older settings file says, she is FRIDAY."""
    return "FRIDAY"


def load_api_keys() -> dict:
    """The settings as they are now. A vault that cannot be opened raises: it must never be taken for "nothing is set"."""
    data = None
    if CONFIG_FILE.exists():
        data, problem = _patiently()
        if isinstance(problem, _storage.StorageError):
            raise problem
        if problem:
            print(f"[Ayarlar] api_keys.json okunamadı: {problem}; son sağlam kopya kullanılıyor")
    data = _in_form(data if data is not None else _from_backup() or {})
    return {**data, "assistant_name": normalized_assistant_name(data["assistant_name"])} if "assistant_name" in data else data


# ── changing a setting ───────────────────────────────────────────────────────
@_lock_first
def _patch_config(**fields) -> None:
    """Set these and leave every other one as it is."""
    ensure_config_dir()
    _write_config({**_read_for_write(), **fields})


def update_config(**fields) -> None:
    """The same, for code outside this file."""
    _patch_config(**fields)


def _save_flag(name: str, value) -> None:
    _patch_config(**{name: value})


@_lock_first
def _put_in(block: str, name: str, value) -> None:
    """One entry of a setting that is itself a list of names (which plugins are on, what each has saved)."""
    whole = _read_for_write().get(block)
    _patch_config(**{block: {**(whole if isinstance(whole, dict) else {}), name: value}})


def _entry(block: str, name: str) -> dict:
    whole = load_api_keys().get(block)
    value = whole.get(name) if isinstance(whole, dict) else None
    return dict(value) if isinstance(value, dict) else {}


# ── who ──────────────────────────────────────────────────────────────────────
def get_gemini_key() -> str | None:
    return load_api_keys().get("gemini_api_key")


def is_configured() -> bool:
    return len(get_gemini_key() or "") > 15


def get_user_name() -> str:
    """How the user wants to be called; "" when he has not said."""
    return str(load_api_keys().get("user_name") or "")


def get_assistant_name() -> str:
    """Always FRIDAY."""
    return normalized_assistant_name(None)


# ── her voice ────────────────────────────────────────────────────────────────
FRIDAY_VOICE, JARVIS_VOICE, ULTRON_VOICE = "Aoede", "Charon", "Algenib"      # the other two are heard only in the debate room
AVAILABLE_VOICES = [FRIDAY_VOICE, JARVIS_VOICE]
DEFAULT_VOICE = FRIDAY_VOICE


def get_voice() -> str:
    """FRIDAY speaks in her own voice, whatever is written in the file."""
    return FRIDAY_VOICE


# ── yes or no ────────────────────────────────────────────────────────────────
def _on(name: str, unsaid: bool = False) -> bool:
    value = load_api_keys().get(name)
    return unsaid if value is None else bool(value)


def get_wake_word_enabled() -> bool:
    """She sleeps until "Hey FRIDAY" is heard."""
    return _on("wake_word_enabled")


def save_wake_word_enabled(enabled: bool) -> None:
    _save_flag("wake_word_enabled", bool(enabled))


def get_push_to_talk_enabled() -> bool:
    """The microphone is open only while the key is held."""
    return _on("push_to_talk_enabled")


def save_push_to_talk_enabled(enabled: bool) -> None:
    _save_flag("push_to_talk_enabled", bool(enabled))


def get_quick_reply_enabled() -> bool:
    """Tell the server the moment a sentence is over (core/pace.py) instead of leaving it to its own longer wait."""
    return _on("quick_reply", True)


def save_quick_reply_enabled(enabled: bool) -> None:
    _save_flag("quick_reply", bool(enabled))


def get_opening_enabled() -> bool:
    """Show FRIDAY gathering herself ("FRIDAY açılıyor") when the program starts."""
    return _on("opening_enabled", True)


def save_opening_enabled(enabled: bool) -> None:
    _save_flag("opening_enabled", bool(enabled))


def get_caption_enabled() -> bool:
    """Write what FRIDAY is saying beside the core while she says it."""
    return _on("caption_enabled", True)


def save_caption_enabled(enabled: bool) -> None:
    _save_flag("caption_enabled", bool(enabled))


def get_brief_enabled() -> bool:
    return _on("morning_brief_enabled", True)


def save_brief_enabled(enabled: bool) -> None:
    _save_flag("morning_brief_enabled", bool(enabled))


def get_thinking_enabled() -> bool:
    """Let the voice model think before it answers. Off: a voice is judged by how soon it speaks, and what needs thought goes to other models anyway."""
    return _on("thinking_enabled")


def get_proactive_audio_enabled() -> bool:
    """Let the voice model stay silent when it was not spoken to. The first thing to switch off should she ever answer one sentence late."""
    return _on("proactive_audio", True)


# ── how it looks ─────────────────────────────────────────────────────────────
HUD_STYLES = ("core", "face")
MEDIA_RESOLUTIONS = ("default", "low", "medium", "high")


def _one_of(value, choices: tuple, unsaid: str) -> str:
    word = str(value or "").strip().lower()
    return word if word in choices else unsaid


def get_hud_style() -> str:
    """What stands in the middle: the core, or her face."""
    return _one_of(load_api_keys().get("hud_style"), HUD_STYLES, "core")


def save_hud_style(style: str) -> None:
    _save_flag("hud_style", _one_of(style, HUD_STYLES, "core"))


def get_core_style() -> str:
    """Which of the three cores FRIDAY wears: kor, buz (Fırtına) or mor (Kristal). Its colours are the window's too (core/look.py)."""
    from core import look
    return look.known(load_api_keys().get("core_style"))


def save_core_style(kind: str) -> None:
    from core import look
    _save_flag("core_style", look.known(kind))


def get_ui_scale() -> float:
    """How much larger than drawn everything is, 0 for "as the screen needs it". Read once at the start, before there is a window."""
    try:
        scale = float(load_api_keys().get("ui_scale") or 0)
    except (TypeError, ValueError):
        return 0.0
    return min(scale, 3.0) if scale >= 0.5 else 0.0


def save_ui_scale(scale: float) -> None:
    _save_flag("ui_scale", float(scale))


# ── the voice connection ─────────────────────────────────────────────────────
def get_media_resolution() -> str:
    """How closely the model looks at what it is shown; on "medium" it still reads what stands on a screen."""
    return _one_of(load_api_keys().get("media_resolution"), MEDIA_RESOLUTIONS, "medium")


def get_turn_tuning() -> dict:
    """How soon the server takes a sentence for finished ("turn_tuning": {"enabled": true, "silence_ms": …}). Off when nothing is said: a sentence cut short gives the
    model too little to tell whether it was meant, so it keeps silent and answers with the next one."""
    said = load_api_keys().get("turn_tuning")
    said = said if isinstance(said, dict) else {}

    def number(name: str, unsaid: int, low: int, high: int) -> int:
        try:
            return min(max(int(said.get(name, unsaid)), low), high)
        except (TypeError, ValueError):
            return unsaid
    return {"enabled": bool(said.get("enabled")), "silence_ms": number("silence_ms", 550, 200, 3000), "prefix_ms": number("prefix_ms", 150, 0, 1000),
            "end_sensitivity": str(said.get("end_sensitivity") or "high").lower(), "start_sensitivity": str(said.get("start_sensitivity") or "default").lower()}


# ── microphone and speaker ───────────────────────────────────────────────────
# Kept by name: their numbers change whenever something is plugged in or out. "" is whatever the system uses, and also what a start after a crash uses.
def _device(name: str) -> str:
    from core import boot_watch
    return "" if boot_watch.SAFE else str(load_api_keys().get(name) or "").strip()


def get_input_device() -> str:
    return _device("input_device")


def save_input_device(name: str) -> None:
    _save_flag("input_device", (name or "").strip())


def get_output_device() -> str:
    return _device("output_device")


def save_output_device(name: str) -> None:
    _save_flag("output_device", (name or "").strip())


# ── what this computer can draw, and what may leave it ───────────────────────
def _way(name: str) -> int:
    """Which way of drawing held on this computer (gui/globe_view.py, WAYS). After a week the first one is tried again: a
    driver may have been renewed."""
    kept = load_api_keys().get(name)
    try:
        return max(0, int(kept["way"])) if 0 <= time.time() - float(kept["at"]) < 7 * 86400 else 0
    except (TypeError, KeyError, ValueError):
        return 0


def get_globe_way() -> int:
    return _way("globe_way")


def save_globe_way(way: int) -> None:
    _patch_config(globe_way={"way": int(way), "at": time.time()})


def get_holo_way() -> int:
    """The Holo Masa's own: what the globe went through says nothing of the table, and without the card it is many times slower. A new name
    since the table draws only what moves (01.01.2027): what fell before that is tried with the card once more."""
    return _way("holo_way_calm")


def save_holo_way(way: int) -> None:
    _patch_config(holo_way_calm={"way": int(way), "at": time.time()})


def get_hardware_model_sharing() -> bool:
    """Require current primary opt-in; an old backup must not restore consent."""
    try:
        data = _storage.read_document(CONFIG_FILE)
    except (OSError, ValueError, _storage.StorageError):
        return False
    return isinstance(data, dict) and data.get("hardware_model_sharing") is True


def save_hardware_model_sharing(enabled: bool) -> None:
    _patch_config(hardware_model_sharing=enabled is True)


def get_cognitive_review_sharing() -> bool:
    """A stale backup must never restore permission to disclose task results."""
    try:
        data = _storage.read_document(CONFIG_FILE)
    except (OSError, ValueError, _storage.StorageError):
        return False
    return isinstance(data, dict) and data.get("cognitive_review_sharing") is True


def save_cognitive_review_sharing(enabled: bool) -> None:
    _patch_config(cognitive_review_sharing=enabled is True)


# ── the plugins ──────────────────────────────────────────────────────────────
def get_plugin_enabled(plugin_name: str) -> bool:
    """On, unless the user switched it off."""
    return load_api_keys().get("plugins_enabled", {}).get(plugin_name, True)


def save_plugin_enabled(plugin_name: str, enabled: bool) -> None:
    _put_in("plugins_enabled", plugin_name, enabled)


def _without_gone(namespace: str, values: dict | None) -> dict:
    """Settings of a service that is no longer used are neither given out nor kept."""
    return {name: value for name, value in (values or {}).items() if namespace != "coding" or not str(name).casefold().startswith("deepseek")}


def get_plugin_config(namespace: str) -> dict:
    """All that is saved under a plugin's name (several plugins may share one)."""
    return _without_gone(namespace, _entry("plugin_config", namespace))


def get_plugin_setting(namespace: str, key: str, default=None):
    return get_plugin_config(namespace).get(key, default)


@_lock_first
def save_plugin_config(namespace: str, values: dict) -> None:
    """Set these and leave the others under that name as they are."""
    whole = _read_for_write().get("plugin_config")
    kept = whole.get(namespace) if isinstance(whole, dict) else None
    _put_in("plugin_config", namespace, _without_gone(namespace, {**(kept if isinstance(kept, dict) else {}), **(values or {})}))


# ── The services that think in the background (core/brains.py) ────────────────
def get_providers() -> dict:
    val = load_api_keys().get("providers")
    return dict(val) if isinstance(val, dict) else {}


def get_provider_config(provider_id: str) -> dict:
    """Stored settings of one service — key, account address, model, switched off."""
    found = get_providers()
    for key in ("creds", provider_id):
        found = found.get(key)
        if not isinstance(found, dict):
            return {}
    return {**found}


def get_provider_order() -> list:
    """Which service is asked first, as the user put them; [] when they never did."""
    val = get_providers().get("order")
    return [str(x) for x in val] if isinstance(val, list) else []


@_lock_first
def save_provider_config(provider_id: str, values: dict) -> None:
    """Merge settings of one service; the others are left alone."""
    block = get_providers()
    creds = dict(block["creds"]) if isinstance(block.get("creds"), dict) else {}
    cur = creds.get(provider_id)
    creds[provider_id] = {**(cur if isinstance(cur, dict) else {}), **(values or {})}
    _patch_config(providers={"creds": creds, "order": get_provider_order()})


@_lock_first
def save_provider_order(order: list) -> None:
    block = get_providers()
    _patch_config(providers={"creds": block.get("creds") or {}, "order": [str(x) for x in order]})

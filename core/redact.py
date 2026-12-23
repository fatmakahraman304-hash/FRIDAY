"""No key, token or password in a log, a report, a history or a child process (nihai 2.7).

clean(text) hides two things: the owner's OWN secrets, read from the settings file (whatever they look like),
and anything shaped like a well-known key. It is called where text is kept: the logbook, the activity log, the
journals, conversation history, the audit report. clean_env() is the environment for programs that run code a
model wrote. Stdlib only and never raises: a logger must not be the reason something fails.
"""
from __future__ import annotations

import os
import re
import threading
import time

HIDDEN = "‹gizli›"

_SHAPES = re.compile(
    r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"           # GitHub
    r"|AIza[0-9A-Za-z_\-]{30,}|AQ\.[0-9A-Za-z_\-]{30,}"                    # Google
    r"|sk-[A-Za-z0-9_\-]{20,}|sk_[A-Za-z0-9_\-]{20,}"                      # OpenAI, Anthropic, ElevenLabs …
    r"|hf_[A-Za-z0-9]{20,}|gsk_[A-Za-z0-9]{20,}|csk-[A-Za-z0-9]{20,}|xai-[A-Za-z0-9]{20,}|nvapi-[A-Za-z0-9_\-]{20,}"
    r"|AKIA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9\-]{10,}|\b\d{8,10}:[A-Za-z0-9_\-]{35}\b"     # AWS, Slack, Telegram
    r"|eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,}"   # signed web tokens
    r"|\b(?:[A-Z2-7]{4}-){13}[A-Z2-7]{4}\b"                                 # the shared memory's recovery code
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S)
_AFTER = re.compile(
    r"(?i)((?:#|[?&])(?:s|key|api_key|token|access_token|auth|sig|secret)=)[^\s&#\"'<>]{8,}"
    r"|((?:authorization\s*[:=]\s*)?\bbearer\s+)[^\s\"',}]{8,}"
    r"|(\"?\b(?:api[_-]?key|password|passwd|parola|şifre|secret|token|access[_-]?token|github_token|client[_-]?secret)\b"
    r"\"?\s*[:=]\s*\"?)(?!‹)[^\s\"',}&]{6,}")
_NAME = re.compile(r"(?:^|_)(?:key|keys|token|secret|password|passwd|passphrase|credentials?|cookies?|authorization)$"
                   r"|api_?key", re.I)

_lock = threading.Lock()
_known: dict = {"at": 0.0, "mark": None, "rx": None}


def _collect(value, name="", out=None):
    out = set() if out is None else out
    if isinstance(value, dict):
        for k, v in value.items():
            _collect(v, str(k) if not isinstance(v, (dict, list)) or _NAME.search(str(k)) else name, out)
    elif isinstance(value, (list, tuple)):
        for v in value:
            _collect(v, name, out)
    elif isinstance(value, str) and len(value) >= 12 and " " not in value and _NAME.search(name):
        out.add(value)
    return out


def _own_secrets():
    """A pattern of every secret in the settings, refreshed when the file changes (looked at every 5 s)."""
    now = time.monotonic()
    if now - _known["at"] < 5.0 and _known["at"]:
        return _known["rx"]
    with _lock:
        _known["at"] = now
        try:
            from memory import config_manager
            st = config_manager.CONFIG_FILE.stat()
            mark = (str(config_manager.CONFIG_FILE), st.st_mtime_ns, st.st_size)
            if mark != _known["mark"]:
                found = _collect(config_manager.read_config())
                _known["rx"] = re.compile("|".join(re.escape(x) for x in sorted(found, key=len, reverse=True))) if found else None
                _known["mark"] = mark
        except Exception:                      # noqa: BLE001, S110 — no settings yet; the shapes still apply
            return _known["rx"]
    return _known["rx"]


_busy = threading.local()


def clean(text):
    """`text` without secrets. Anything that is not a string comes back unchanged."""
    if not isinstance(text, str) or len(text) < 8 or getattr(_busy, "on", False):
        return text
    _busy.on = True                            # reading the settings may itself print something
    try:
        rx = _own_secrets()
        if rx is not None:
            text = rx.sub(HIDDEN, text)
        text = _SHAPES.sub(HIDDEN, text)
        return _AFTER.sub(lambda m: next(g for g in m.groups() if g) + HIDDEN, text)
    except Exception:                          # noqa: BLE001 — never lose the line, never fail the caller
        return text
    finally:
        _busy.on = False


def clean_values(value, name=""):
    """The same for a tool's arguments: strings cleaned, and whatever sits under a secret's name hidden."""
    if isinstance(value, dict):
        return {k: clean_values(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean_values(v, name) for v in value]
    if isinstance(value, str):
        return HIDDEN if value and _NAME.search(name) and len(value) >= 6 else clean(value)
    return value


_ENV = re.compile(r"(KEY|TOKEN|SECRET|PASS|CRED|AUTH|COOKIE|SESSION|PRIVATE|CERT)", re.I)
_ENV_PREFIX = ("GH_", "GITHUB", "OPENAI", "ANTHROPIC", "CLAUDE", "GEMINI", "GOOGLE", "AWS_", "AZURE",
               "COMPOSIO", "HF_", "HUGGING", "OPENROUTER", "GROQ", "CEREBRAS", "MISTRAL", "DEEPSEEK", "XAI",
               "ELEVEN", "TELEGRAM", "TWILIO", "SPOTIFY", "DISCORD", "SLACK", "NOTION", "CLOUDFLARE",
               "FREELLM", "MINIMAX", "OLLAMA_API")
_ENV_KEEP = {"PWD", "SESSIONNAME", "XDG_SESSION_TYPE", "SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS",
             "REQUESTS_CA_BUNDLE", "DBUS_SESSION_BUS_ADDRESS", "XAUTHORITY"}


def clean_env(base=None, **extra) -> dict:
    """The user's environment without anything that looks like a key, for programs that run model-written code."""
    env = {}
    for name, value in dict(os.environ if base is None else base).items():
        upper = name.upper()
        if upper.startswith(("GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")):
            continue                     # three that belong together: without the KEY (it reads as a secret) every git command fails
        if upper in _ENV_KEEP or not (_ENV.search(upper) or upper.startswith(_ENV_PREFIX)):
            env[name] = value
    env.update(extra)
    return env

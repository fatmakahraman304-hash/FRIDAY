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
    r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|\bgl(?:pat|dt|rt|ptt|cbt|soat|oas|ffct|ft|imt|agent)-[A-Za-z0-9_\-.]{20,}"      # GitHub, GitLab
    r"|AIza[0-9A-Za-z_\-]{30,}|AQ\.[0-9A-Za-z_\-]{30,}|\bya29\.[0-9A-Za-z_\-]{20,}|\b1//0[0-9A-Za-z_\-]{30,}|\bGOCSPX-[0-9A-Za-z_\-]{20,}"    # Google
    r"|\b[srp]k-[A-Za-z0-9_\-]{20,}|\b[srp]k_[A-Za-z0-9_\-]{16,}|\bwhsec_[A-Za-z0-9]{20,}"      # OpenAI, Anthropic, ElevenLabs, Stripe …
    r"|\bhf_[A-Za-z0-9]{20,}|\bapi_org_[A-Za-z]{30,}|\bgsk_[A-Za-z0-9]{20,}|\bcsk-[A-Za-z0-9]{20,}|\bxai-[A-Za-z0-9]{20,}|\bnvapi-[A-Za-z0-9_\-]{20,}"
    r"|\bpplx-[A-Za-z0-9]{30,}|\br8_[A-Za-z0-9]{30,}|\btgp_v1_[A-Za-z0-9_\-]{30,}|\btvly-[A-Za-z0-9_\-]{20,}|\bjina_[A-Za-z0-9_\-]{30,}|\bdapi[a-f0-9]{32}"
    r"|\b(?:A3T[A-Z0-9]|AKIA|ASIA|ABIA|ACCA)[0-9A-Z]{16}\b|\bABSK[A-Za-z0-9+/]{100,}={0,2}|\bbedrock-api-key-[A-Za-z0-9+/=]{20,}|\bLTAI[A-Za-z0-9]{20}\b"      # AWS, Alibaba
    r"|\bxox[a-z]-[A-Za-z0-9\-]{8,}|\bxapp-\d-[A-Za-z0-9\-]{20,}|\bxoxe(?:\.xox[bp])?-\d-[A-Za-z0-9]{40,}|hooks\.slack\.com/(?:services|workflows|triggers)/[A-Za-z0-9+/]{20,}"
    r"|\b\d{8,10}:[A-Za-z0-9_\-]{35}\b|\b[MNO][A-Za-z\d]{23,27}\.[\w\-]{6}\.[\w\-]{27,}|discord(?:app)?\.com/api/webhooks/\d+/[\w\-]{40,}"     # Telegram, Discord
    r"|webhook\.office\.com/webhookb2/[^\s\"'<>]{30,}"
    r"|\bnpm_[A-Za-z0-9]{30,}|\bpypi-[A-Za-z0-9_\-]{40,}|\brubygems_[a-f0-9]{40,}|\bdckr_pat_[A-Za-z0-9_\-]{20,}|\bCLOJARS_[a-z0-9]{50,}"
    r"|\bntn_[A-Za-z0-9]{40,}|\bsecret_[A-Za-z0-9]{40,}|\bfigd_[A-Za-z0-9_\-]{30,}|\blin_(?:api|oauth)_[A-Za-z0-9]{30,}|\bpat[A-Za-z0-9]{14}\.[a-f0-9]{60,}"   # Notion, Figma, Linear, Airtable
    r"|\bSG\.[\w\-=]{16,}\.[\w\-=]{30,}|\bxkeysib-[a-f0-9]{60,}|\bshp(?:at|ca|pa|ss)_[a-fA-F0-9]{32}|\bsq0[a-z]{3}-[\w\-]{20,}|\bATATT3[\w\-=]{80,}"
    r"|\bdo[por]_v1_[a-f0-9]{60,}|\bfm[12][ar]?_[A-Za-z0-9+/=_]{60,}|\bHRKU-[\w\-]{50,}|\bdp\.(?:pt|st|ct|sa|scim|audit)\.[A-Za-z0-9.]{40,}|\btskey-[a-z]+-[\w\-]{20,}"
    r"|\bgl(?:sa|c)_[A-Za-z0-9+/=_]{32,}|\bhv[sb]\.[\w\-]{80,}|\bpul-[a-f0-9]{40}|\bPMAK-[a-f0-9]{24}-[a-f0-9]{34}|\bsntry[su]_[\w+/=]{40,}|\bpscale_(?:tkn|oauth|pw)_[\w\-=.]{30,}"
    r"|\bSK[a-fA-F0-9]{32}\b|\bEAA[MC][A-Za-z0-9]{80,}|\b[A-Za-z0-9]{14}\.atlasv1\.[\w\-=]{50,}|\bsha256~[\w\-]{43}|\bFLW(?:SECK|PUBK)(?:_TEST)?-[A-Za-z0-9\-]{12,}"
    r"|\bAGE-SECRET-KEY-1[0-9A-Z]{58}|\bA3-[A-Z0-9]{6}-(?:[A-Z0-9]{11}|[A-Z0-9]{6}-[A-Z0-9]{5})(?:-[A-Z0-9]{5}){3}|\bops_eyJ[A-Za-z0-9+/=]{100,}|\bAKCp[A-Za-z0-9]{60,}"
    r"|(?<![A-Za-z0-9_\-])eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,}"   # signed web tokens
    r"|\b(?:[A-Z2-7]{4}-){13}[A-Z2-7]{4}\b"                                 # the shared memory's recovery code
    r"|-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----.*?(?:-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----|\Z)", re.S)
_WORD = (r"(?:api[_-]?key|api[_-]?token|password|passwd|parola|şifre|sifre|secret|token|access[_-]?token|github_token|client[_-]?secret|private[_-]?key|secret[_-]?key|access[_-]?key)")
_AFTER = re.compile(
    r"(?i)((?:#|[?&])(?:s|key|api_key|token|access_token|auth|sig|secret)=)[^\s&#\"'<>]{8,}"
    r"|((?:authorization\s*[:=]\s*)?\bbearer\s+)[^\s\"',}]{8,}"
    r"|(\bauthorization\s*[:=]\s*basic\s+)[A-Za-z0-9+/=]{8,}"
    r"|(\b[a-z][a-z0-9+.-]{1,20}://[^\s/:@\"']{1,80}:)[^\s/@\"']{3,200}(?=@)"                    # postgres://user:password@host
    # OPENAI_API_KEY=…, "clientSecret": "…", wifi şifrem: …
    r"|([\"']?(?<![A-Za-z0-9])[\w.-]{0,40}?" + _WORD + r"(?:m|n|si|sı|miz|nız|niz|im|in|i)?[\"']?\s*(?::=|=>|[:=])\s*[\"'`]?)(?!‹)[^\s\"'`,}&;]{6,}"
    r"|(\b(?:şifre|sifre|parola|password)(?:m|n|si|sı|miz|nız|niz|yı|yi)?\s+(?:is\s+)?)(?=[^\s,;.]*\d)(?!‹)[^\s,;]{6,}")            # "wifi şifresi galata1905"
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

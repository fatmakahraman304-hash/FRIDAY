"""Which free models OpenRouter and Mistral have now, best for code first.

Their free lists change from week to week, so names written into the program go stale. The list is read from the service itself, at its own
fixed address, and held in memory for a few hours; until it has come, and when it cannot be read, the names known to work when this was
written are used. Nobody waits for it. OpenRouter's list is open to everyone: no key is sent for it.
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.request

from core.swallowed import note as _swallowed

LISTS = {"openrouter": "https://openrouter.ai/api/v1/models", "mistral": "https://api.mistral.ai/v1/models"}
KNOWN = {"openrouter": ("z-ai/glm-5.3:free", "particle-ai/particle-1:free", "prime-intellect/intellect-4:free", "openrouter/free"),
         "mistral": ("mistral-small-latest",)}
FRESH, MOST = 6 * 3600, 4
_NAME = re.compile(r"~?[A-Za-z0-9_.:/+-]{3,120}")
# Families that write code well, best first. DeepSeek is left out because the owner asked for that.
_BEST = [re.compile(p, re.I) for p in (r"kimi-k[3-9]", r"glm-[5-9](?!.*(?:flash|air))", r"particle-", r"intellect-", r"qwen.*coder|qwen[4-9]", r"minimax-m[3-9]",
                                       r"glm-[5-9]", r"nemotron-3-ultra", r"flint|gpt-oss-120b|gemma-[4-9]-31b")]
_NOT = re.compile(r"deepseek|toolcall|guard|embed|moderation|ocr|tts|audio|image|rerank|nano|-\d(?:\.\d)?b\b", re.I)
_lock = threading.Lock()
_have: dict[str, tuple[float, tuple[str, ...]]] = {}
_asking: set[str] = set()


def openrouter(rows: list) -> tuple[str, ...]:
    """Free, able to call tools, with room for a project; best first. The service's own free router stands last."""
    good = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        name, price = str(r.get("id") or ""), r.get("pricing") or {}
        try:
            free = name.endswith(":free") and not any(float(price.get(k) or 0) for k in ("prompt", "completion", "request"))
            room = int(r.get("context_length") or 0)
        except (TypeError, ValueError, AttributeError):
            continue
        if free and not name.startswith("~") and _NAME.fullmatch(name) and room >= 100_000 and "tools" in (r.get("supported_parameters") or []) and not _NOT.search(name):
            rank = next((i for i, rx in enumerate(_BEST) if rx.search(name)), None)
            if rank is not None:
                good.append((rank, -room, name))
    return (*(n for _r, _c, n in sorted(good)[:MOST]), "openrouter/free")


def mistral(rows: list) -> tuple[str, ...]:
    """The strongest general models this key can see. What the free plan does not open answers 403 or 404 and rests by itself."""
    names = {str(r.get("id") or "") for r in rows if isinstance(r, dict) and (r.get("capabilities") or {}).get("function_calling") is not False}
    return tuple(n for n in ("mistral-large-latest", "mistral-medium-latest", "mistral-small-latest") if n in names) or KNOWN["mistral"]


def refresh(service: str, key: str = "") -> tuple[str, ...]:
    """Read the list now. Raises when it cannot be read."""
    head = {"Accept": "application/json", "User-Agent": "FRIDAY"}
    if service == "mistral":
        head["Authorization"] = f"Bearer {key}"
    with urllib.request.urlopen(urllib.request.Request(LISTS[service], headers=head), timeout=12) as r:
        rows = json.loads(r.read(12_000_000).decode("utf-8", "replace")).get("data") or []
    names = {"openrouter": openrouter, "mistral": mistral}[service](rows)
    with _lock:
        _have[service] = (time.monotonic(), names)
    return names


def coding(service: str, key: str = "") -> tuple[str, ...]:
    """What is known now. An old list is read anew beside the work."""
    with _lock:
        at, names = _have.get(service, (None, KNOWN[service]))
        if (at is not None and time.monotonic() - at < FRESH) or service in _asking or not key:
            return names
        _asking.add(service)

    def go():
        try:
            refresh(service, key)
        except (OSError, ValueError, AttributeError) as exc:
            _swallowed(exc)
            with _lock:                                      # not again at every step
                _have[service] = (time.monotonic() - FRESH + 600, names)
        finally:
            with _lock:
                _asking.discard(service)
    threading.Thread(target=go, daemon=True, name="ücretsiz-modeller").start()
    return names


__all__ = ["KNOWN", "coding", "mistral", "openrouter", "refresh"]

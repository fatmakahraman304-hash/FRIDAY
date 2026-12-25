"""
BackgroundMonitor — user-configured topic watching.
Checks DDG news once per day per topic; alerts FRIDAY when a new headline appears.
No crypto, no finance, no uninvited tracking.
"""
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

from core import outcome


# ── Blocked categories (never monitor regardless of what user says) ────────────

_BLOCKED = {
    # Brand / asset names — spelled the same in every language
    "bitcoin", "ethereum", "dogecoin", "solana", "binance",
    "nft", "blockchain", "defi", "altcoin", "memecoin", "coin", "token",
    # spellings of the "crypto" root across different languages
    "crypto", "kripto", "cripto", "krypto", "крипто", "仮想通貨", "暗号資産",
    "cryptocurrency",
}

def _is_blocked(topic: str) -> bool:
    t = topic.lower()
    return any(word in t for word in _BLOCKED)


# ── Slug / hash helpers ────────────────────────────────────────────────────────

def _slug(topic: str) -> str:
    """The topic's key. Turkish letters keep their sound; a name with no Latin letter at all gets its fingerprint
    (every Greek or Arabic topic used to get the same empty key, so the second one was "already monitored")."""
    import unicodedata
    plain = unicodedata.normalize("NFKD", topic.replace("İ", "i").lower().replace("ı", "i").strip())
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "_", plain)[:40].strip("_") or _title_hash(topic)

def _key(monitors: dict, topic: str) -> str:
    """The key this topic is kept under, "" when it is not kept (older ones were made with other rules)."""
    slug = _slug(topic)
    return next((k for k, v in monitors.items() if slug in (k, _slug(str(v.get("topic", ""))))), "")

def _title_hash(title: str) -> str:
    return hashlib.md5(title.encode("utf-8", errors="ignore")).hexdigest()[:12]


# ── Memory I/O ─────────────────────────────────────────────────────────────────

def _load() -> dict:
    from memory.memory_manager import load_memory
    data = load_memory().get("monitors", {})
    return data if isinstance(data, dict) else {}

def _change(fn):
    """Change the topics in one step: read, change and replace under the memory's own lock, through the memory's own
    writer. This used to write the whole memory file from here, unguarded — a fact saved in between was gone, and a
    computer that went off in the middle left half a memory."""
    from memory import memory_manager as mm
    with mm._lock:
        memory = mm.load_memory()
        monitors = memory.get("monitors")
        monitors = monitors if isinstance(monitors, dict) else {}
        answer = fn(monitors)
        memory["monitors"] = monitors
        mm.save_memory(memory)
    return answer


# ── Public API ─────────────────────────────────────────────────────────────────

def add_monitor(topic: str) -> str:
    topic = topic.strip()
    if not topic:
        return "Please specify a topic to monitor."
    if _is_blocked(topic):
        return "I don't monitor crypto or financial topics."
    monitors = _load()
    slug = _slug(topic)
    kept = _key(monitors, topic)
    if kept:
        return f"Already monitoring: {monitors[kept]['topic']}"
    _change(lambda now: now.setdefault(slug, {
        "topic":      topic,
        "added":      datetime.now().strftime("%Y-%m-%d"),
        "last_check": "",
        "last_hash":  "",
    }))
    print(f"[Monitor] ➕ Added: {topic}")
    return f"Now monitoring: {topic}"


def remove_monitor(topic: str) -> str:
    topic = topic.strip()
    monitors = _load()
    slug_said = _slug(topic) if topic else ""
    # exact match first
    slug = _key(monitors, topic)
    if slug:
        label = monitors[slug]["topic"]
        _change(lambda now: now.pop(slug, None))
        return f"Stopped monitoring: {label}"
    # partial match fallback
    for key, val in list(monitors.items()):
        if slug_said and slug_said in _slug(val.get("topic", "")):
            label = val["topic"]
            _change(lambda now: now.pop(key, None))
            return f"Stopped monitoring: {label}"
    return f"Not found in monitored topics: {topic}"


def list_monitors() -> list[str]:
    return [v.get("topic", k) for k, v in _load().items()]


def check_all() -> list[str]:
    """
    Run all pending topic checks (once per day per topic).
    Returns a list of [MONITOR_ALERT] strings — empty if nothing new.
    """
    from actions.web_search import _ddg_news

    monitors = _load()
    if not monitors:
        return []

    today   = datetime.now().strftime("%Y-%m-%d")
    alerts  = []
    changed = False

    for slug, data in monitors.items():
        if data.get("last_check") == today:
            continue                     # already checked today

        topic = data.get("topic", slug)
        try:
            results = _ddg_news(topic, max_results=5)
            if not results:
                monitors[slug]["last_check"] = today
                changed = True
                continue

            top   = results[0]
            title = top.get("title", "").strip()
            if not title:
                continue

            h = _title_hash(title)
            monitors[slug]["last_check"] = today
            changed = True

            if h == data.get("last_hash"):
                continue                 # same headline as last check — no alert

            monitors[slug]["last_hash"] = h

            snippet = top.get("snippet", "")[:150]
            source  = top.get("source", "")
            parts   = [f"Headline: {title}"]
            if snippet:
                parts.append(snippet)
            if source:
                parts.append(f"Source: {source}")
            alerts.append(f"[MONITOR_ALERT] {topic}\n" + outcome.untrusted("news", "\n".join(parts)))
            print(f"[Monitor] 🔔 New headline for '{topic}': {title[:60]}")

        except Exception as e:
            print(f"[Monitor] ⚠️ Check failed for '{topic}': {e}")

    if changed:                          # the news took a while: only what was learned is put in, on the topics as they are now
        def learned(now: dict) -> None:
            for slug, data in monitors.items():
                if slug in now:
                    now[slug].update(last_check=data.get("last_check", ""), last_hash=data.get("last_hash", ""))
        _change(learned)

    return alerts

"""Topics the user asked to be kept an eye on: once a day the news is looked up for each, and a headline that was not there last time is told once.
Money is left out on purpose: coins and tokens are never followed, whoever asks. The topics live in the memory file, under "monitors".
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import date

from core import outcome

_NOT_FOLLOWED = re.compile("cr[iy]pto|kr[iy]pto|крипто|仮想通貨|暗号資産|coin|token|nft|defi|blockchain|ethereum|solana|binance", re.IGNORECASE)


def _mark(words: str) -> str:
    """A short fingerprint: enough to know a headline again."""
    return hashlib.md5(words.encode("utf-8", "ignore"), usedforsecurity=False).hexdigest()[:12]


def _slug(topic: str) -> str:
    """The topic's key. Turkish letters keep their sound; a topic with no Latin letter at all (Greek, Arabic) gets its fingerprint."""
    letters = unicodedata.normalize("NFKD", topic.replace("İ", "i").lower().replace("ı", "i").strip())
    plain = "".join(c for c in letters if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "_", plain)[:40].strip("_") or _mark(topic)


def _load() -> dict:
    from memory.memory_manager import load_memory
    kept = load_memory().get("monitors")
    return kept if isinstance(kept, dict) else {}


def _change(fn):
    """Read, change and write back in one step, under the memory's own lock and by its own writer: a fact saved in between is not lost."""
    from memory import memory_manager as mm
    with mm._lock:
        memory = mm.load_memory()
        if not isinstance(memory.get("monitors"), dict):
            memory["monitors"] = {}
        answer = fn(memory["monitors"])
        mm.save_memory(memory)
    return answer


def _find(monitors: dict, topic: str, *, part: bool = False) -> str:
    """The key a topic is kept under, "" when it is not. The kept name counts too: older keys were made by other rules. With `part`, a piece of the name will do."""
    wanted = _slug(topic)
    names = {key: _slug(str(kept.get("topic", ""))) for key, kept in monitors.items()}
    whole = next((key for key, name in names.items() if wanted in (key, name)), "")
    return whole or (next((key for key, name in names.items() if wanted in name), "") if part else "")


def add_monitor(topic: str) -> str:
    """One more topic whose news is looked at from time to time."""
    if not (topic := " ".join(topic.split())):
        return "Which topic?"
    if _NOT_FOLLOWED.search(topic):
        return "Crypto and finance are not followed."
    monitors = _load()
    if there := _find(monitors, topic):
        return f"Already monitoring: {monitors[there]['topic']}"
    fresh = {"topic": topic, "added": date.today().isoformat(), "last_check": "", "last_hash": ""}
    _change(lambda now: now.setdefault(_slug(topic), fresh))
    print(f"[Takip] eklendi: {topic}")
    return f"Followed from now on: {topic}"


def remove_monitor(topic: str) -> str:
    topic = topic.strip()
    monitors = _load()
    there = _find(monitors, topic, part=True) if topic else ""
    if not there:
        return f"Not among the followed topics: {topic}"
    _change(lambda now: now.pop(there, None))
    return f"Stopped monitoring: {monitors[there].get('topic', there)}"


def list_monitors() -> list[str]:
    return [kept.get("topic", key) for key, kept in _load().items()]


def _alert(topic: str, story: dict) -> str:
    said = [f"Headline: {story['title'].strip()}", (story.get("snippet") or "")[:150], f"Source: {story['source']}" if story.get("source") else ""]
    return f"[MONITOR_ALERT] {topic}\n" + outcome.untrusted("news", "\n".join(filter(None, said)))


def check_all() -> list[str]:
    """Look up every topic not looked up today. What is new comes back as [MONITOR_ALERT] texts."""
    from actions.web_search import _ddg_news
    today, alerts, learned = date.today().isoformat(), [], {}
    for key, kept in _load().items():
        if kept.get("last_check") == today:
            continue
        topic = kept.get("topic", key)
        try:
            story = next(iter(_ddg_news(topic, max_results=5) or []), None)
        except Exception as exc:                               # noqa: BLE001 - tried again at the next round
            print(f"[Takip] '{topic}' için haberlere bakılamadı: {exc}")
            continue
        title = str((story or {}).get("title") or "").strip()
        if story and not title:
            continue
        learned[key] = {"last_check": today}
        if title and _mark(title) != kept.get("last_hash"):
            learned[key]["last_hash"] = _mark(title)
            alerts.append(_alert(topic, story))
            print(f"[Takip] '{topic}' için yeni haber: {title[:60]}")
    if learned:                                                # the news took a while: only what was learned goes in, on the topics as they are now
        _change(lambda now: [now[key].update(news) for key, news in learned.items() if key in now])
    return alerts

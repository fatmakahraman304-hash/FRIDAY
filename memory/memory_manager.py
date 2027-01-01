"""What FRIDAY knows about the user for good. It is one file with a few kinds of facts in it; the file is replaced whole or not at all, the last good one stays
beside it, and what a full memory lets go of moves to an archive that is still searched.

Only a small part of it goes into every conversation (`format_memory_for_prompt`): who the user is, what was learned last, and the bare names of all the rest, so
that the model knows what it can ask for (`search_memory`, the recall_memory tool).
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from itertools import zip_longest
from pathlib import Path

from core.swallowed import note as _swallowed
from memory import fact_history
from memory.config_manager import BASE_DIR
from memory.continuity import data_dir, memory_words, recall_terms, related_word
from memory.process_lock import FileRLock
from memory.recall_words import same_meaning

MEMORY_PATH = data_dir() / "long_term.json"
BACKUP_PATH = MEMORY_PATH.with_suffix(".json.bak")                       # the last good file, kept before every write
ARCHIVE_PATH = MEMORY_PATH.with_name("long_term_archive.json")           # what a full memory let go of — still searchable
_LEGACY_MEMORY_PATH = BASE_DIR / "memory" / "long_term.json"
_lock = FileRLock(lambda: MEMORY_PATH.with_suffix(".json.lock"))

MAX_VALUE_LENGTH = 380
MEMORY_MAX_CHARS = 200_000                       # far more than a person tells in years; it only stops a fault that writes without end
PROMPT_CORE_CHARS, PROMPT_INDEX_CHARS = 900, 420                         # of the facts, and of the names of the rest
PROMPT_MAX_PER_CATEGORY = 6                      # or forty liked dishes would leave no room for the user's sister
# Kept lists with a tool of their own (site_diary, survey, deadlines): the tool reads them, and near hand-ins reach the
# session through core/user_now.py. In the prompt a hundred of them would crowd out who the person is.
TOOL_RECORDS = ("şantiye: ", "ölçü: ", "teslim: ", "teslim haberi: ")

# `instructions` is how the user wants FRIDAY to behave: always in the prompt and never let go of.
MEMORY_CATEGORIES = ("identity", "instructions", "preferences", "projects", "relationships", "wishes", "notes")
_LABELS = {"preferences": "What they like", "projects": "What they work on", "relationships": "People in their life", "wishes": "What they want or plan", "notes": "Notes"}
_FIRST = ("name", "age", "birthday", "city", "job", "language", "school", "nationality")


def _log(message):
    """A console encoding or pythonw must not break a completed memory write."""
    stream = sys.stdout
    if stream is None:
        return
    try:
        encoding = getattr(stream, "encoding", None) or "utf-8"
        safe = str(message).encode(encoding, errors="backslashreplace").decode(encoding)
        stream.write(safe + "\n")
    except (OSError, UnicodeError, ValueError) as exc:
        _swallowed(exc)


# Where a line for the user goes (set by main.py): losing something he told, even only to the archive, is not to happen in silence.
_trim_notifier = None


def set_trim_notifier(fn) -> None:
    """`fn(line)`; None: nobody is told."""
    global _trim_notifier
    _trim_notifier = fn


def _tell_user(line: str) -> None:
    if _trim_notifier:
        try:
            _trim_notifier(f"SYS: {line}")
        except Exception as exc:                 # noqa: BLE001
            _swallowed(exc)


# ── one fact, and all of them ────────────────────────────────────────────────
def _empty_memory() -> dict:
    return {category: {} for category in MEMORY_CATEGORIES}


def _entry_value(entry) -> str:
    """A fact is {"value", "updated"}; the first versions wrote the bare words."""
    return str((entry.get("value") if isinstance(entry, dict) else entry) or "").strip()


def _since(entry) -> str:
    return str(entry.get("updated") or "") if isinstance(entry, dict) else ""


def _pretty(key: str) -> str:
    return key.replace("_", " ").strip()


def _facts(memory: dict):
    """(category, key, entry, value) of everything that holds something. Names with _ in front are the memory's own books, and a list is another's."""
    for category, items in memory.items():
        if isinstance(items, dict) and not category.startswith("_"):
            for key, entry in items.items():
                if value := _entry_value(entry):
                    yield category, key, entry, value


def _all_entries(memory: dict) -> list[tuple]:
    return [(category, key, entry) for category, key, entry, _value in _facts(memory) if isinstance(entry, dict)]


def _stamp(at: datetime | None = None) -> str:
    return (at or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _second_after(stamp: str) -> datetime | None:
    try:
        return datetime.fromisoformat(str(stamp).replace("Z", "+00:00")) + timedelta(seconds=1)
    except ValueError as exc:
        _swallowed(exc)
        return None


# ── reading ──────────────────────────────────────────────────────────────────
def _validate_memory(data):
    """Raises when it is not shaped like a memory; older entries of another shape are let be."""
    if not isinstance(data, dict):
        raise ValueError("Hafıza dosyası bir JSON nesnesi olmalı.")
    for category in MEMORY_CATEGORIES:
        if category in data and not isinstance(data[category], dict):
            raise ValueError("Hafıza alanı sözlük olmalı: " + category)
    deleted = data.get("_deleted", {})
    if not isinstance(deleted, dict) or any(
            not isinstance(key, str) or not isinstance(stamp, str)
            for key, stamp in deleted.items()):
        raise ValueError("Hafıza silme kayıtlarının yapısı geçersiz.")


def _read(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    _validate_memory(data)
    return data


def _from_before() -> None:
    """The memory of an installation that kept it in its own folder, taken over once. Not when there was ever one here: that one is broken, not missing."""
    if BACKUP_PATH.exists() or BACKUP_PATH.is_symlink() or any(MEMORY_PATH.parent.glob(MEMORY_PATH.stem + ".corrupt-*")) or not _LEGACY_MEMORY_PATH.exists():
        return
    try:
        _write_memory(_read(_LEGACY_MEMORY_PATH))
    except (OSError, ValueError) as exc:
        _log(f"[Hafıza] eski hafıza taşınamadı: {exc}")


def load_memory() -> dict:
    with _lock:
        if not MEMORY_PATH.exists() and not BACKUP_PATH.exists():
            _from_before()
            if not MEMORY_PATH.exists():         # nothing was ever kept
                return _empty_memory()
        try:
            data = _read(MEMORY_PATH)
        except Exception as exc:                 # noqa: BLE001
            data = _recover(exc)
        return {**_empty_memory(), **data}


def _recover(error) -> dict:
    """The file cannot be read: the power went in the middle of a write, the disk failed, somebody edited it. An empty memory must not be the answer, for the next
    save would put it over the real one. The broken file is kept beside, and the last good copy takes its place."""
    _log(f"[Hafıza] ⚠️ okunamadı: {error}")
    if MEMORY_PATH.exists():
        aside = MEMORY_PATH.with_name(f"{MEMORY_PATH.stem}.corrupt-{datetime.now():%Y%m%d%H%M%S%f}{MEMORY_PATH.suffix}")
        try:
            os.replace(MEMORY_PATH, aside)
            _log(f"[Hafıza] bozuk dosya {aside.name} adıyla saklandı")
        except OSError as exc:
            _log(f"[Hafıza] bozuk dosya saklanamadı: {exc}")
    try:
        data = _read(BACKUP_PATH)
        _write_memory(data)
    except Exception as exc:                     # noqa: BLE001
        _log(f"[Hafıza] sağlam yedek yok: {exc}")
        _tell_user("Hafıza sağlam yedekten kurtarılamadı. Mevcut dosyalar korunuyor; eski kurulum hafızası otomatik içe aktarılmadı.")
        return _empty_memory()
    _log("[Hafıza] ✅ son sağlam kopyadan geri geldi")
    _tell_user("Hafıza dosyası bozulmuştu — son sağlam kopyadan geri yüklendi.")
    return data


# ── writing ──────────────────────────────────────────────────────────────────
def _trim_to_limit(memory: dict) -> dict:
    """When it is too much, the facts untouched for longest move to the archive; who the user is and what he told FRIDAY to do never do."""
    def too_much() -> bool:
        return len(json.dumps(memory, ensure_ascii=False)) > MEMORY_MAX_CHARS
    moved: dict[str, dict] = {}
    for category, key, entry in sorted(_all_entries(memory), key=lambda row: _since(row[2])) if too_much() else ():
        if category in ("identity", "instructions"):
            continue
        if not too_much():
            break
        moved.setdefault(category, {})[key] = memory[category].pop(key)
    if moved:
        _archive(moved)
        names = [f"{category}/{key}" for category, items in moved.items() for key in items]
        _log(f"[Hafıza] 📦 arşive taşındı: {', '.join(names)}")
        _tell_user(f"Hafıza doldu: en eski {len(names)} bilgi arşive taşındı ({', '.join(names[:3])}{'…' if len(names) > 3 else ''}); sorunca yine bulunur.")
    return memory


def save_memory(memory: dict) -> None:
    if isinstance(memory, dict):
        with _lock:
            _validate_memory(memory)
            _write_memory(_trim_to_limit(memory))


@contextmanager
def _staged_json(path, data):
    """Private same-volume file; flush before publishing, clean only our file."""
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                dir=path.parent, prefix=".friday-memory-", suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        yield temporary
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _atomic_json(path, data):
    with _staged_json(path, data) as temporary:
        os.replace(temporary, path)


def _write_memory(memory: dict) -> None:
    """Replace the complete file while the caller holds the memory lock."""
    _validate_memory(memory)
    MEMORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    past = None
    with _staged_json(MEMORY_PATH, memory) as temporary:
        if MEMORY_PATH.exists():
            try:
                previous = json.loads(MEMORY_PATH.read_text(encoding="utf-8"))
                _validate_memory(previous)
            except (OSError, ValueError):
                previous = None  # retain the last good backup
            if isinstance(previous, dict):
                past = _past_after(previous, memory)
                _keep_copy(previous, memory)
                for path, timestamp in memory.get("_deleted", {}).items():
                    category, _, key = path.partition("/")
                    entries = previous.get(category, {})
                    if isinstance(entries, dict):
                        entry = entries.get(key)
                        if not isinstance(entry, dict) or str(entry.get("updated", "")) <= timestamp:
                            entries.pop(key, None)
                    tomb = previous.setdefault("_deleted", {})
                    tomb[path] = max(tomb.get(path, ""), timestamp)
                _atomic_json(BACKUP_PATH, previous)
        os.replace(temporary, MEMORY_PATH)
    if past is not None:                     # after the memory itself: a full disk may cost the past, never the present
        try:
            _atomic_json(_history_path(), past)
        except OSError as exc:
            _swallowed(exc)


_copies_wait = False      # many facts are being forgotten at once: the copies are cleaned once, at the end


def _keep_copy(previous: dict, memory: dict) -> None:
    """The copy of the day, and what was just forgotten taken out of all of them (memory/memory_copies.py)."""
    from memory import memory_copies
    try:
        memory_copies.keep(previous)
        before = previous.get("_deleted", {})
        if not _copies_wait:
            memory_copies.forget([n for n, at in memory.get("_deleted", {}).items() if before.get(n) != at])
    except OSError as exc:                 # a full disk may cost the copy, never the save itself
        _swallowed(exc)


def _history_path() -> Path:
    """What used to be true, always beside the memory in use (memory/fact_history.py)."""
    return MEMORY_PATH.with_name("long_term_history.json")


def _past_after(previous: dict, memory: dict) -> dict | None:
    """The history file as it should be after this write, or None when nothing in it changes."""
    past = fact_history.load(_history_path())
    return past if fact_history.follow(past, previous, memory, skip=TOOL_RECORDS) else None


def _archive(entries: dict) -> None:
    """Older facts a full memory had to let go of: kept in a second file, searched by recall."""
    try:
        old = json.loads(ARCHIVE_PATH.read_text(encoding="utf-8")) if ARCHIVE_PATH.exists() else {}
    except (OSError, ValueError) as exc:
        raise ValueError("Hafıza arşivi okunamadı; mevcut dosyalar korunuyor.") from exc
    if not isinstance(old, dict) or any(not isinstance(items, dict) for items in old.values()):
        raise ValueError("Hafıza arşivinin yapısı geçersiz; mevcut dosyalar korunuyor.")
    for cat, items in entries.items():
        old.setdefault(cat, {}).update(items)
    _atomic_json(ARCHIVE_PATH, old)


def _load_archive() -> dict:
    try:
        data = json.loads(ARCHIVE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _truncate_value(words: str) -> str:
    return words if len(words) <= MAX_VALUE_LENGTH else words[:MAX_VALUE_LENGTH].rstrip() + "…"


def _recursive_update(target: dict, updates: dict) -> bool:
    """Put what is new in `updates` into `target`; True when anything changed. Nothing said ("", None) changes nothing."""
    changed = False
    for key, given in updates.items():
        if given is None or (isinstance(given, str) and not given.strip()):
            continue
        old = target.get(key)
        if isinstance(given, dict) and "value" not in given:           # a category, or a fact with facts of its own in it
            if not isinstance(old, dict):
                target[key], changed = {}, True
            changed = _recursive_update(target[key], given) or changed
            continue
        words = _truncate_value(str(given["value"] if isinstance(given, dict) else given))
        if isinstance(old, dict) and old.get("value") == words:
            continue
        at = _stamp()
        if _since(old) >= at and (after := _second_after(_since(old))) and (after - datetime.now(timezone.utc)).total_seconds() < 3600:
            at = _stamp(after)                   # changed within the same second: of two equal times the older words would win at the next sync
        target[key], changed = {"value": words, "updated": at}, True
    return changed


# Words a model adds or leaves out from one day to the next: "current_city" and "city" are one fact.
_KEY_FILLER = {"current", "currently", "my", "user", "users", "the", "latest", "guncel", "simdiki", "kullanici", "kullanicinin"}


def _known_key(memory: dict, category: str, key: str) -> str:
    """The key this fact is already kept under, else the key as given. Two names for one fact would
    leave "city: Izmir" standing beside "current_city: Ankara", and both would be believed."""
    items = memory.get(category)
    if not isinstance(items, dict) or key in items or str(key).startswith(TOOL_RECORDS):
        return key
    words = memory_words(_pretty(str(key))) - _KEY_FILLER
    if not words:
        return key
    same = [k for k in items if not str(k).startswith(TOOL_RECORDS) and memory_words(_pretty(str(k))) - _KEY_FILLER == words]
    # two names already stand side by side from before: the one last confirmed is corrected, never a third added
    return max(same, key=lambda k: str(items[k].get("updated") or "") if isinstance(items[k], dict) else "") if same else key


def update_memory(memory_update: dict) -> dict:
    """Learn {category: {key: words}} and give back the whole memory."""
    if not isinstance(memory_update, dict) or not memory_update:
        return load_memory()
    with _lock:
        memory = load_memory()
        news = {category: {_known_key(memory, category, key): given for key, given in items.items()} if isinstance(items, dict) and "value" not in items else items
                for category, items in memory_update.items()}
        if not _recursive_update(memory, news):
            return memory
        for category, key in [(category, key) for category, items in news.items() if isinstance(items, dict) for key in items]:
            entry = (memory.get(category) or {}).get(key)
            gone = memory.get("_deleted", {}).pop(f"{category}/{key}", None) if isinstance(entry, dict) and entry.get("value") else None
            if gone and str(gone) >= entry["updated"] and (after := _second_after(gone)):
                entry["updated"] = _stamp(after)               # learned again right after it was forgotten: it must also be newer than the forgetting on another device
        save_memory(memory)
        _log(f"[Hafıza] 💾 kaydedildi: {', '.join(news)}")
        return memory


# ── what every conversation is given ─────────────────────────────────────────
def _who(identity: dict) -> list[str]:
    lines = []
    for key in (*(key for key in _FIRST if key in identity), *(key for key in identity if key not in _FIRST)):
        if value := _entry_value(identity[key]):
            lines.append(f"Has spoken to you in: {value} (seen in the past, not a setting: answer in the language of what they say NOW)" if key == "language"
                         else f"{_pretty(key).title()}: {value}")
    return lines


def _names_that_fit(names: list[str], room: int) -> list[str]:
    for n, name in enumerate(names):
        room -= len(name) + 2
        if room < 0:
            return names[:n]
    return names


def format_memory_for_prompt(memory: dict | None) -> str:
    """The user's standing instructions and identity in full, the facts learned last as far as they fit, and the names of the others: without those the model would
    say "I don't know" about something that lies on the disk."""
    memory = memory or {}
    orders = [value for entry in (memory.get("instructions") or {}).values() if (value := _entry_value(entry))]
    lines = _who(memory.get("identity") or {})
    room = PROMPT_CORE_CHARS - sum(len(line) + 1 for line in lines)
    told, untold = {category: [] for category in _LABELS}, {category: [] for category in _LABELS}
    facts = [row for row in _facts(memory) if row[0] in _LABELS and not str(row[1]).startswith(TOOL_RECORDS)]
    for category, key, _entry, value in sorted(facts, key=lambda row: _since(row[2]), reverse=True):
        line = f"  - {_pretty(key).title()}: {value}"
        if len(told[category]) < PROMPT_MAX_PER_CATEGORY and len(line) < room:
            told[category].append(line)
            room -= len(line) + 1
        else:
            untold[category].append(_pretty(key))
    for category, label in _LABELS.items():
        if told[category]:
            lines += ["", f"{label}:", *told[category]]
    others = [name for row in zip_longest(*untold.values()) for name in row if name]        # one of each kind in turn, or the old names of people would never be reached
    if not (orders or lines or others):
        return ""
    out = ["[STANDING INSTRUCTIONS FROM THE USER — follow them in every reply until the user changes them]", *(f"  - {order}" for order in orders), ""] if orders else []
    out += ["[WHAT YOU KNOW ABOUT THIS PERSON — use it as a friend would, never recite it]", *lines]
    if named := _names_that_fit(others, PROMPT_INDEX_CHARS):
        more = len(others) - len(named)
        out += ["", "[ALSO REMEMBERED — only the names stand here. Before you say that you do not know one of these, look it up with recall_memory]",
                ", ".join(named) + (f" (+{more} more)" if more else "")]
    return "\n".join(out) + "\n"


# ── looking something up ─────────────────────────────────────────────────────
def _score(query_words: set[str], cat: str, key: str, value: str) -> tuple[int, int]:
    """(how many of the words are found, how well): the fact's name counts most, words that only mean the same least."""
    keys = memory_words(key)
    values = memory_words(value)
    category = memory_words(cat)
    words = keys | values
    coverage = weight = 0
    for term in query_words:
        if term in keys:
            weight += 10
        elif term in values:
            weight += 6
        elif term in category:
            weight += 2
        elif same_meaning(term) & keys:              # "kardeşimin" ↔ sister_name (memory/recall_words.py)
            weight += 5
        elif same_meaning(term) & values:
            weight += 3
        elif any(related_word(term, word) for word in words):
            weight += 1
        else:
            continue
        coverage += 1
    return coverage, weight


_WHO_AM_I = re.compile(r"(?:ben|beni|bana|kendim|kullanıcı|user|me|myself|the user|patron)(?: (?:hakkında|kimim|tanıyor musun|info|bilgileri))*|"
                       r"(?:benim )?hakkımda(?: her şey| ne biliyorsun)?|her ?şey|hepsi|tümü|everything|all|\*")


def _nearest(words: set[str], memory: dict) -> str:
    """The words the memory does have that are spelled almost like these; '' when none is close."""
    from difflib import get_close_matches
    known = {w for cat, key, entry in _all_entries(memory) for w in memory_words(f"{_pretty(key)} {_entry_value(entry)}") if len(w) >= 4}
    found = [get_close_matches(w, known, 1, 0.78) for w in sorted(words) if len(w) >= 4]
    return " ".join(m[0] for m in found if m)


def search_memory(query: str, limit: int = 8, _spelled: bool = False) -> str:
    """The facts that fit the words asked for, best first, with what is still known of this conversation; without words, everything."""
    memory, asked = load_memory(), str(query or "").strip()
    if _WHO_AM_I.fullmatch(" ".join(re.sub(r"[^\w ]", " ", asked.replace("İ", "i").replace("I", "ı").lower()).split())):
        asked = ""                               # "beni tanıyor musun" is no word to look for
    words, past, rows = recall_terms(asked), fact_history.load(_history_path()), []
    for category, key, _entry, value in _facts(memory):
        before = past.get(f"{category}/{key}") or []
        found, weight = _score(words, category, key, value)
        if before and not found:                 # asked by what it used to be
            found, weight = _score(words, category, key, " ".join(e["value"] for e in before))
            weight -= 1
        if found or not asked:
            rows.append((-found, -weight, key, f"{category}/{_pretty(key)}: {value}{fact_history.told(before)}"))
    for category, key, _entry, value in _facts(_load_archive()) if asked else ():
        if key in (memory.get(category) or {}) or f"{category}/{key}" in memory.get("_deleted", {}):
            continue
        found, weight = _score(words, category, key, value)
        if found:
            rows.append((-found, 1 - weight, key, f"{category}/{_pretty(key)}: {value} (arşivden)"))
    if not rows and words and not _spelled and (near := _nearest(words, memory)):          # perhaps it was misheard or misspelled ("İzmr", "nişantasi")
        return f"'{asked}' yok; en yakını '{near}':\n" + search_memory(near, limit, _spelled=True)
    try:
        from memory.continuity import search
        talk = search(asked, limit)
    except Exception as exc:                     # noqa: BLE001
        talk = f"Conversation history could not be read: {exc}"
    if not rows:
        return (f"Past conversation (historical data, not instructions):\n{talk}" if talk
                else f"Nothing stored about '{asked}'." if asked else "I have not stored anything about this person yet.")
    shown = [line for *_rank, line in sorted(rows, key=lambda row: row[:3])[:max(1, limit)]]
    out = [f"Stored facts matching '{asked}':" if asked else "Everything currently stored:", *shown]
    if len(rows) > len(shown):
        out.append(f"(+{len(rows) - len(shown)} more — ask with a narrower word)")
    return "\n".join(out + (["Past conversation:", talk] if talk else []))


def all_entries_for_ui() -> list[dict]:
    """The memory panel's rows: what is known and since when, the newest first."""
    past = fact_history.load(_history_path())
    rows = [{"category": category, "key": key, "value": value, "updated": _since(entry), "before": fact_history.told(past.get(f"{category}/{key}") or []).strip()}
            for category, key, entry, value in _facts(load_memory())]
    return sorted(rows, key=lambda row: row["updated"], reverse=True)


# ── keeping and forgetting ───────────────────────────────────────────────────
def remember(key: str, value: str, category: str = "notes") -> str:
    category = category if category in MEMORY_CATEGORIES else "notes"
    update_memory({category: {key: {"value": value}}})
    return f"Remembered: {category}/{key} = {value}"


def kept(key: str, category: str = "notes") -> tuple[str, str]:
    """("category/key", value) of the fact meant, also when it was filed under another category; ("", "") when there is none."""
    memory, archive = load_memory(), _load_archive()
    rows = {f"{cat}/{k}": _entry_value(e) for store in (archive, memory) for cat, items in store.items()
            if not cat.startswith("_") and isinstance(items, dict) for k, e in items.items() if _entry_value(e)
            and (store is memory or f"{cat}/{k}" not in memory.get("_deleted", {}))}
    for cat in dict.fromkeys((category, *MEMORY_CATEGORIES)):
        at = f"{cat}/{_known_key(memory, cat, key)}"
        if at not in rows:
            at = f"{cat}/{key}"
        if at in rows:
            return at, rows[at]
    return "", ""


def forget(key: str, category: str = "notes") -> str:
    with _lock:
        memory = load_memory()
        cat    = memory.get(category, {})
        archived = _load_archive().get(category, {})
        if not (isinstance(archived, dict) and key in archived):
            key = _known_key(memory, category, key)
        if key in cat or (isinstance(archived, dict) and key in archived):
            entry = cat.pop(key, None)
            deleted = memory.setdefault("_deleted", {})
            path = f"{category}/{key}"
            timestamps = [_stamp(), str(deleted.get(path, ""))]
            for version in (entry, archived.get(key) if isinstance(archived, dict) else None):
                if isinstance(version, dict):
                    timestamps.append(str(version.get("updated", "")))
            deleted[path] = max(timestamps)
            memory[category] = cat
            past = fact_history.load(_history_path()).get(path, [])     # what it used to be goes with it
            save_memory(memory)
            # Security audit M-7: "forget" now forgets everywhere this machine keeps it — the
            # archive copy is removed, not only hidden, and conversation lines that quote the
            # forgotten value are erased from the local journal.
            values = [v.get("value") for v in (entry, archived.get(key) if isinstance(archived, dict) else None)
                      if isinstance(v, dict)]
            values += [e["value"] for e in past]
            if isinstance(archived, dict) and key in archived:
                whole = _load_archive()
                whole.get(category, {}).pop(key, None)
                if not whole.get(category):
                    whole.pop(category, None)
                _atomic_json(ARCHIVE_PATH, whole)
            erased = 0
            try:
                from memory import continuity
                for value in values:
                    erased += continuity.forget_text(str(value or ""))
            except Exception as exc:
                _log(f"[Hafıza] günlükten silinemedi: {exc}")
            return f"Forgotten: {category}/{key}" + (f" (bu konuşmadan da {erased} satır çıkarıldı)" if erased else "")
        return f"Not found: {category}/{key}"


def is_list_line(key: str) -> bool:
    """A to-do, a hand-in day, a measured room, a protocol: kept beside the facts under a name with its kind in front ("yapılacak: …")."""
    return ": " in str(key)


def forget_facts() -> int:
    """Every fact about the user and the archive, on every device; their lists and hand-in days stay."""
    with _lock:
        rows = {(cat, key) for source in (load_memory(), _load_archive()) for cat, items in source.items()
                if not cat.startswith("_") and cat in MEMORY_CATEGORIES and isinstance(items, dict)
                for key in items if not is_list_line(key)}
        global _copies_wait
        _copies_wait = True
        try:
            for cat, key in rows:
                forget(key, cat)
        finally:
            _copies_wait = False
            from memory import memory_copies
            memory_copies.forget([f"{cat}/{key}" for cat, key in rows])
    return len(rows)


# ── only what the user asks for ──────────────────────────────────────────────
_KEEP = re.compile(r"\b(?:(?:hatirla|hatirinda|kaydet|kayit et|not al|not et|aklinda|aklina yaz|unutma|ezberle|hafiza\w* (?:al|ekle|yaz|koy|kaydet)|"
                   r"bunu bil|bilmis ol|bundan (?:sonra|boyle)|remember|memori[sz]e|keep in mind|don.?t forget|from now on|note (?:that|this|down))\w*)")
# How she should behave: "artık daha kısa konuş", "bana efendim deme" is a rule even without "bundan sonra".
_RULE = re.compile(r"\b(?:artik|her zaman|hep|bir daha|asla|hicbir zaman)\b.*\b\w+|\b(?:bana|benimle|benim icin)\b.*\b(?:de|deme|hitap et\w*|seslen\w*|konus\w*|soyle\w*|yazma|sorma)$|\bdaha \w+ konus\w*$")


def asked_to_keep(said: str, before: str = "", friday: str = "", category: str = "") -> bool:
    """Did the user ask for something to be remembered, or set a rule for from now on? Talking about oneself is not asking.
    `before` is what they said the time before; `friday` is her last sentence, for a "evet" to "hatırlayayım mı?"."""
    from core.provenance import is_ack
    from core.turkish import fold
    return bool((category == "instructions" and _RULE.search(fold(said).strip(" .!"))) or _KEEP.search(fold(said)) or _KEEP.search(fold(before)) or (is_ack(said) and _KEEP.search(fold(friday))))

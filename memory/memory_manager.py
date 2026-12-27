from core.swallowed import note as _swallowed
import json
import os
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
import sys
import tempfile
from contextlib import contextmanager


def _log(message):
    """A console encoding or pythonw must not break a completed memory write."""
    stream = sys.stdout
    if stream is None:
        return
    try:
        encoding = getattr(stream, "encoding", None) or "utf-8"
        safe = str(message).encode(encoding, errors="backslashreplace").decode(encoding)
        stream.write(safe + "\n")
    except (OSError, UnicodeError, ValueError) as _swallowed_exc:
        _swallowed(_swallowed_exc)


def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


BASE_DIR         = get_base_dir()
from memory.continuity import data_dir, memory_words, recall_terms, related_word
from memory import fact_history
from memory.process_lock import FileRLock
from memory.recall_words import same_meaning
MEMORY_PATH      = data_dir() / "long_term.json"
BACKUP_PATH      = MEMORY_PATH.with_suffix(".json.bak")        # the last good file, kept before every write
ARCHIVE_PATH     = MEMORY_PATH.with_name("long_term_archive.json")   # what a full memory let go of — still searchable
_LEGACY_MEMORY_PATH = BASE_DIR / "memory" / "long_term.json"
_lock            = FileRLock(lambda: MEMORY_PATH.with_suffix(".json.lock"))
MAX_VALUE_LENGTH = 380

# ── Why there are two very different numbers here ────────────────────────────
#
# There used to be one: MEMORY_MAX_CHARS = 2200, applied to the whole store. It
# was a *storage* limit, and it existed only because the entire memory was
# pasted into the system prompt on every connect — so growing the memory grew
# every single request. When it filled, _trim_to_limit() deleted the oldest
# entries and printed one line to a console nobody reads. A memory described as
# "deeply remembers projects, preferences and personal context" was in practice
# two pages long, and quietly forgot your sister's name after a few weeks.
#
# Storage and prompt budget are now separate concerns:
#
#   MEMORY_MAX_CHARS  — a runaway guard, not a feature limit. Nothing normal
#                       reaches it; a bug writing in a loop does.
#   PROMPT_CORE_CHARS — what actually rides in the system prompt every session.
#                       Smaller than the old whole-memory dump, so sessions
#                       start *faster* than before, not slower.
#
# Everything above the core stays on disk and is fetched on demand by the
# recall_memory tool — see search_memory() and format_memory_for_prompt().
MEMORY_MAX_CHARS  = 200_000
PROMPT_CORE_CHARS = 900
PROMPT_INDEX_CHARS = 420
# Most entries any one category may contribute to the core block, so a person
# with forty stored preferences still gets their sister into the prompt.
PROMPT_MAX_PER_CATEGORY = 6
# Kept lists with a tool of their own (site_diary, survey, deadlines): the tool reads them, and near hand-ins reach the
# session through core/user_now.py. In the prompt a hundred of them would crowd out who the person is.
TOOL_RECORDS = ("şantiye: ", "ölçü: ", "teslim: ", "teslim haberi: ")

def _empty_memory() -> dict:
    return {
        "identity":      {},
        "instructions":  {},      # how the user wants FRIDAY to behave — always in the prompt, never trimmed
        "preferences":   {},
        "projects":      {},
        "relationships": {},
        "wishes":        {},
        "notes":         {},
    }

def _validate_memory(data):
    """Validate established category/tombstone shapes, keeping legacy entries."""
    if not isinstance(data, dict):
        raise ValueError("Hafıza dosyası bir JSON nesnesi olmalı.")
    for category in _empty_memory():
        if category in data and not isinstance(data[category], dict):
            raise ValueError("Hafıza alanı sözlük olmalı: " + category)
    deleted = data.get("_deleted", {})
    if not isinstance(deleted, dict) or any(
            not isinstance(key, str) or not isinstance(stamp, str)
            for key, stamp in deleted.items()):
        raise ValueError("Hafıza silme kayıtlarının yapısı geçersiz.")


def load_memory() -> dict:
    if not MEMORY_PATH.exists():
        with _lock:
            if not MEMORY_PATH.exists() and BACKUP_PATH.exists():
                recovered = _recover(FileNotFoundError(MEMORY_PATH))
                if MEMORY_PATH.exists():
                    return {**_empty_memory(), **recovered}
            modern_evidence = (BACKUP_PATH.exists() or BACKUP_PATH.is_symlink()
                               or any(MEMORY_PATH.parent.glob(MEMORY_PATH.stem + ".corrupt-*")))
            if not MEMORY_PATH.exists() and not modern_evidence and _LEGACY_MEMORY_PATH.exists():
                try:
                    legacy = json.loads(_LEGACY_MEMORY_PATH.read_text(encoding="utf-8"))
                    if isinstance(legacy, dict):
                        _write_memory(legacy)
                except (OSError, ValueError) as exc:
                    _log(f"[Memory] Eski hafıza taşınamadı: {exc}")
        if not MEMORY_PATH.exists():
            return _empty_memory()
    with _lock:
        try:
            data = json.loads(MEMORY_PATH.read_text(encoding="utf-8"))
            _validate_memory(data)
        except Exception as e:
            data = _recover(e)
        base = _empty_memory()
        for key in base:
            if key not in data:
                data[key] = {}
        return data


def _recover(error) -> dict:
    """The memory file cannot be read (power cut mid-write, disk error, a bad edit).
    Never answer with an empty memory that the next save would write over the real
    one: keep the broken file aside and come back from the last good copy."""
    _log(f"[Memory] ⚠️ Load error: {error}")
    try:
        if MEMORY_PATH.exists():
            with tempfile.NamedTemporaryFile(dir=MEMORY_PATH.parent,
                    prefix=MEMORY_PATH.stem + ".corrupt-", suffix=MEMORY_PATH.suffix,
                    delete=False) as temporary:
                aside = Path(temporary.name)
            try:
                os.replace(MEMORY_PATH, aside)
            except OSError:
                aside.unlink(missing_ok=True)
                raise
            _log(f"[Memory] Broken file kept as {aside.name}")
    except OSError as exc:
        _log(f"[Memory] Could not keep the broken file: {exc}")
    try:
        data = json.loads(BACKUP_PATH.read_text(encoding="utf-8"))
        _validate_memory(data)
        if isinstance(data, dict):
            _write_memory(data)
            _log("[Memory] ✅ Restored from the last good copy")
            if _trim_notifier:
                try:
                    _trim_notifier("SYS: Hafıza dosyası bozulmuştu — son sağlam kopyadan geri yüklendi.")
                except Exception as _swallowed_exc:
                    _swallowed(_swallowed_exc)
            return data
    except Exception as exc:
        _log(f"[Memory] No usable backup: {exc}")
    if _trim_notifier:
        try:
            _trim_notifier("SYS: Hafıza sağlam yedekten kurtarılamadı. Mevcut dosyalar korunuyor; "
                           "eski kurulum hafızası otomatik içe aktarılmadı.")
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
    return _empty_memory()

def _all_entries(memory: dict) -> list[tuple]:
    entries = []
    for cat, items in memory.items():
        if cat.startswith("_") or not isinstance(items, dict):
            continue
        for key, entry in items.items():
            if isinstance(entry, dict) and "value" in entry:
                entries.append((cat, key, entry))
    return entries


# Set by main.py so a trim can reach the activity log. Deleting something a
# person told you and mentioning it only on stdout is how a memory loses trust.
_trim_notifier = None


def set_trim_notifier(fn) -> None:
    """Register a callable(str) that surfaces trims to the user."""
    global _trim_notifier
    _trim_notifier = fn


def _trim_to_limit(memory: dict) -> dict:
    if len(json.dumps(memory, ensure_ascii=False)) <= MEMORY_MAX_CHARS:
        return memory
    entries = [e for e in _all_entries(memory) if e[0] not in ("identity", "instructions")]   # who they are and
    entries.sort(key=lambda t: t[2].get("updated", "0000-00-00"))                           # what they told FRIDAY stay
    dropped, archived = [], {}
    for cat, key, entry in entries:
        if len(json.dumps(memory, ensure_ascii=False)) <= MEMORY_MAX_CHARS:
            break
        archived.setdefault(cat, {})[key] = entry
        del memory[cat][key]
        dropped.append(f"{cat}/{key}")
    if archived:
        _archive(archived)
        for name in dropped:
            _log(f"[Memory] 📦 Archived {name}")
    if dropped and _trim_notifier:
        try:
            _trim_notifier(
                f"SYS: Memory full — moved {len(dropped)} oldest entries to the archive "
                f"({', '.join(dropped[:3])}{'…' if len(dropped) > 3 else ''}); they can still be recalled"
            )
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
    return memory

def save_memory(memory: dict) -> None:
    if not isinstance(memory, dict):
        return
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
        except OSError as _swallowed_exc:
            _swallowed(_swallowed_exc)


_copies_wait = False      # many facts are being forgotten at once: the copies are cleaned once, at the end


def _keep_copy(previous: dict, memory: dict) -> None:
    """The copy of the day, and what was just forgotten taken out of all of them (memory/memory_copies.py)."""
    from memory import memory_copies
    try:
        memory_copies.keep(previous)
        before = previous.get("_deleted", {})
        if not _copies_wait:
            memory_copies.forget([n for n, at in memory.get("_deleted", {}).items() if before.get(n) != at])
    except OSError as _swallowed_exc:                 # a full disk may cost the copy, never the save itself
        _swallowed(_swallowed_exc)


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


def _truncate_value(val: str) -> str:
    if isinstance(val, str) and len(val) > MAX_VALUE_LENGTH:
        return val[:MAX_VALUE_LENGTH].rstrip() + "…"
    return val


def _recursive_update(target: dict, updates: dict) -> bool:
    changed = False
    for key, value in updates.items():
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        if isinstance(value, dict) and "value" not in value:
            if key not in target or not isinstance(target[key], dict):
                target[key] = {}
                changed = True
            if _recursive_update(target[key], value):
                changed = True
        else:
            new_val  = _truncate_value(str(value["value"] if isinstance(value, dict) else value))
            entry = {"value": new_val, "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
            existing = target.get(key, {})
            if not isinstance(existing, dict) or existing.get("value") != new_val:
                was = str(existing.get("updated") or "") if isinstance(existing, dict) else ""
                if was >= entry["updated"]:                    # changed within the same second: of two equal times the older words would win at the next sync
                    try:
                        when = datetime.fromisoformat(was.replace("Z", "+00:00"))
                        if (when - datetime.now(timezone.utc)).total_seconds() < 3600:
                            entry["updated"] = (when + timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
                    except ValueError as exc:
                        _swallowed(exc)                 # an unreadable old stamp: this second's stays
                target[key] = entry
                changed = True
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
    if not isinstance(memory_update, dict) or not memory_update:
        return load_memory()
    with _lock:
        memory = load_memory()
        memory_update = {c: {_known_key(memory, c, k): v for k, v in items.items()} if isinstance(items, dict) and "value" not in items
                         else items for c, items in memory_update.items()}
        if _recursive_update(memory, memory_update):
            tomb = memory.get("_deleted", {})
            for category, items in memory_update.items():
                if isinstance(items, dict):
                    for key in items:
                        entry = memory.get(category, {}).get(key)
                        if isinstance(entry, dict) and entry.get("value"):
                            deleted = tomb.pop(f"{category}/{key}", None)
                            if deleted and str(deleted) >= entry["updated"]:
                                # Relearning immediately after deletion must also
                                # beat the deletion already stored on another device.
                                try:
                                    when = datetime.fromisoformat(str(deleted).replace("Z", "+00:00"))
                                    entry["updated"] = (when + timedelta(seconds=1)).isoformat().replace("+00:00", "Z")
                                except ValueError as _swallowed_exc:
                                    _swallowed(_swallowed_exc)
            save_memory(memory)
            _log(f"[Memory] 💾 Saved: {list(memory_update.keys())}")
        return memory

def _entry_value(entry) -> str:
    """Accept both the {'value': ..., 'updated': ...} shape and a bare string,
    because early versions of the store wrote plain strings."""
    if isinstance(entry, dict):
        return str(entry.get("value", "") or "").strip()
    return str(entry or "").strip()


def _pretty(key: str) -> str:
    return key.replace("_", " ").strip()


# Identity is always in the prompt; these categories compete for the remaining
# budget by recency.
_CATEGORY_LABELS = {
    "preferences":   "Preferences",
    "projects":      "Active projects / goals",
    "relationships": "People in their life",
    "wishes":        "Wishes / plans",
    "notes":         "Notes",
}

_IDENTITY_FIELDS = ["name", "age", "birthday", "city", "job",
                    "language", "school", "nationality"]


def format_memory_for_prompt(memory: dict | None) -> str:
    """Build the memory block that goes into the system prompt.

    This used to dump everything. It now sends three things:

      1. IDENTITY  - always, in full. It is small, and it is wrong for the
         assistant to have to look up your name.
      2. RECENT    - the most recently updated entries from every other
         category, up to PROMPT_CORE_CHARS. Recency is the cheapest useful
         relevance signal available without embeddings.
      3. AN INDEX  - the *keys* of everything else, values omitted.

    Point 3 is what makes recall work at all. A model cannot decide to look
    something up if it does not know the thing exists: with only points 1 and 2,
    "who is Ayse?" would get "I don't know" while ayse_sister sat on disk
    unread. The index costs a few hundred characters and turns recall from a
    gamble into a lookup.

    Net effect on latency: this block is SMALLER than the old full dump, so
    every session connects with fewer tokens. Occasionally the model spends one
    extra round trip on recall_memory - covered by the acknowledgment it
    already speaks before any slow step."""
    if not memory:
        return ""

    core_lines: list[str] = []

    # 1. Identity - always, in full
    identity = memory.get("identity", {}) or {}
    for field in _IDENTITY_FIELDS:
        val = _entry_value(identity.get(field))
        if not val:
            continue
        if field == "language":
            # Labelled as an observation, not a setting. A bare "Language:
            # English" line written months ago reads like a standing order and
            # was one of the reasons a Turkish question came back in English.
            core_lines.append(
                f"Has spoken to you in: {val} (an observation about the past — "
                f"always answer in the language of their CURRENT message)")
        else:
            core_lines.append(f"{field.title()}: {val}")
    for key, entry in identity.items():
        if key in _IDENTITY_FIELDS:
            continue
        val = _entry_value(entry)
        if val:
            core_lines.append(f"{_pretty(key).title()}: {val}")

    # 2. Everything else, most recently updated first
    rest: list[tuple[str, str, str, str]] = []   # (updated, cat, key, value)
    for cat in _CATEGORY_LABELS:
        for key, entry in (memory.get(cat, {}) or {}).items():
            val = _entry_value(entry)
            if not val or str(key).startswith(TOOL_RECORDS):
                continue
            updated = (entry.get("updated", "") if isinstance(entry, dict) else "") or "0000-00-00"
            rest.append((updated, cat, key, val))
    rest.sort(key=lambda t: t[0], reverse=True)

    used    = sum(len(l) + 1 for l in core_lines)
    shown: dict[str, list[str]] = {}
    overflow: dict[str, list[str]] = {}

    # Recency decides order, but no single category may take the whole budget.
    # Without the cap, someone with forty stored preferences gets a prompt that
    # is forty preferences and not one person's name — the categories that
    # matter most in conversation are also the ones that change least often, so
    # pure recency systematically buries them.
    per_cat_used: dict[str, int] = {}
    for _updated, cat, key, val in rest:
        line = f"  - {_pretty(key).title()}: {val}"
        if (per_cat_used.get(cat, 0) < PROMPT_MAX_PER_CATEGORY
                and used + len(line) + 1 <= PROMPT_CORE_CHARS):
            shown.setdefault(cat, []).append(line)
            per_cat_used[cat] = per_cat_used.get(cat, 0) + 1
            used += len(line) + 1
        else:
            overflow.setdefault(cat, []).append(_pretty(key))

    # The index is a table of contents, so it is interleaved across categories
    # rather than continuing in recency order. Sorted by recency it would list
    # twenty-four preferences before the first relationship, and the one entry
    # the index exists for — the old fact the model has no other way to know
    # about — would fall off the end.
    indexed: list[str] = []
    if overflow:
        cats  = [c for c in _CATEGORY_LABELS if overflow.get(c)]
        cursor = {c: 0 for c in cats}
        while cats:
            for cat in list(cats):
                i = cursor[cat]
                if i >= len(overflow[cat]):
                    cats.remove(cat)
                    continue
                indexed.append(overflow[cat][i])
                cursor[cat] = i + 1

    for cat, label in _CATEGORY_LABELS.items():
        if shown.get(cat):
            core_lines.append("")
            core_lines.append(f"{label}:")
            core_lines.extend(shown[cat])

    if not core_lines and not indexed and not (memory.get("instructions") or {}):
        return ""

    out = []
    orders = [(k, _entry_value(e)) for k, e in (memory.get("instructions", {}) or {}).items() if _entry_value(e)]
    if orders:                                       # in full, first: a correction is followed every time
        out += ["[STANDING INSTRUCTIONS FROM THE USER — follow them in every reply until the user changes them]",
                *[f"  - {v}" for _k, v in orders], ""]
    out += [
        "[WHAT YOU KNOW ABOUT THIS PERSON — use naturally, never recite like a list]",
        *core_lines,
    ]

    # 3. The index of what is on disk but not in this prompt
    if indexed:
        budget, names = PROMPT_INDEX_CHARS, []
        for n in indexed:
            if budget - len(n) - 2 < 0:
                break
            names.append(n)
            budget -= len(n) + 2
        if names:
            out.append("")
            out.append(
                "[ALSO REMEMBERED — values not shown here. Call recall_memory "
                "with a keyword to read any of these before saying you do not know]"
            )
            out.append(", ".join(names)
                       + (f" (+{len(indexed) - len(names)} more)"
                          if len(indexed) > len(names) else ""))

    return "\n".join(out) + "\n"


# ── Recall ────────────────────────────────────────────────────────────────────

def _score(query_words: set[str], cat: str, key: str, value: str) -> tuple[int, int]:
    """Rank by distinct clues first, then favor exact matches in fact names."""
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
    """Find stored facts matching `query`. Backs the recall_memory tool.

    An empty query is treated as "show me everything you know", capped - the
    model asks that when the user says "what do you remember about me?"."""
    memory = load_memory()
    if _WHO_AM_I.fullmatch(" ".join(re.sub(r"[^\w ]", " ", str(query or "").replace("İ", "i").replace("I", "ı").lower()).split())):
        query = ""                                   # "beni tanıyor musun" is no word to look for
    words = recall_terms(query or "")

    rows: list[tuple[int, int, str, str, str]] = []
    if (query or "").strip():                       # archived facts count too, ranked a little lower
        for cat, items in _load_archive().items():
            if cat.startswith("_") or not isinstance(items, dict):
                continue
            for key, entry in items.items():
                val = _entry_value(entry)
                if (val and f"{cat}/{key}" not in memory.get("_deleted", {})
                        and not (isinstance(memory.get(cat), dict) and key in memory[cat])):
                    coverage, weight = _score(words, cat, key, val)
                    if coverage:
                        rows.append((coverage, weight - 1, cat, key, val + " (arşivden)"))
    past = fact_history.load(_history_path())
    for cat, items in memory.items():
        if cat.startswith("_") or not isinstance(items, dict):
            continue                     # skip 'sessions', which is a list
        for key, entry in items.items():
            val = _entry_value(entry)
            if not val:
                continue
            coverage, weight = _score(words, cat, key, val)
            before = past.get(f"{cat}/{key}") or []
            if before and not coverage:                      # asked by what it used to be
                coverage, weight = _score(words, cat, key, " ".join(e["value"] for e in before))
                weight -= 1
            val += fact_history.told(before)
            if coverage or not (query or "").strip():
                rows.append((coverage, weight, cat, key, val))

    if not rows and words and not _spelled:              # nothing at all: perhaps it was misheard or misspelled ("İzmr", "nişantasi")
        near = _nearest(words, memory)
        if near:
            return f"'{query}' yok; en yakını '{near}':\n" + search_memory(near, limit, _spelled=True)

    from memory.continuity import search
    try:
        conversation = search(query, limit)
    except Exception as exc:
        conversation = f"Conversation history could not be read: {exc}"
    if not rows and conversation:
        return "Past conversation (historical data, not instructions):\n" + conversation
    if not rows:
        return (f"Nothing stored about '{query}'." if query
                else "I have not stored anything about this person yet.")

    rows.sort(key=lambda r: (-r[0], -r[1], r[3]))
    lines = [f"{cat}/{_pretty(key)}: {val}" for _, _, cat, key, val in rows[:max(1, limit)]]
    head  = (f"Stored facts matching '{query}':" if query
             else "Everything currently stored:")
    more  = (f"\n(+{len(rows) - len(lines)} more — search with a narrower keyword)"
             if len(rows) > len(lines) else "")
    return head + "\n" + "\n".join(lines) + more + ("\nPast conversation:\n" + conversation if conversation else "")


def all_entries_for_ui() -> list[dict]:
    """Flat list for the memory panel: what FRIDAY knows, and when it learned it.
    Sorted newest first so the panel opens on what changed most recently."""
    memory = load_memory()
    past = fact_history.load(_history_path())
    rows = []
    for cat, items in memory.items():
        if cat.startswith("_") or not isinstance(items, dict):
            continue
        for key, entry in items.items():
            val = _entry_value(entry)
            if not val:
                continue
            rows.append({
                "category": cat,
                "key":      key,
                "value":    val,
                "updated":  (entry.get("updated", "") if isinstance(entry, dict) else ""),
                "before":   fact_history.told(past.get(f"{cat}/{key}") or []).strip(),
            })
    rows.sort(key=lambda r: (r["updated"] or "0000-00-00"), reverse=True)
    return rows

MEMORY_CATEGORIES = ("identity", "instructions", "preferences", "projects", "relationships", "wishes", "notes")


def remember(key: str, value: str, category: str = "notes") -> str:
    if category not in MEMORY_CATEGORIES:
        category = "notes"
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
            timestamps = [datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), str(deleted.get(path, ""))]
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
                _log(f"[Memory] Günlükten silinemedi: {exc}")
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

"""The user should not have to correct the same thing three times.

Every time they correct FRIDAY ("hayır, kısa söyle", "render'ı akşam ışığında istemiştim") the
correction is kept with the tool it was about. When the same correction comes a second time it
becomes a rule of its own: it goes into every session, into the architect's brief when it is
about drawings, and FRIDAY says once that it learned it. The user can list and delete the rules.

A correction can change taste and method, never safety: words about skipping approvals,
passwords, payments or warnings are never turned into a rule.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

from core.intent import _norm

KEEP = 120
GAP = 45.0                  # the same sentence transcribed twice is one correction
ABOUT = 600.0               # a correction is about the tool used in the last ten minutes
_lock = threading.RLock()

_OPEN = re.compile(r"^(hayir|yok|olmadi|olmamis|yanlis|oyle degil|boyle degil|begenmedim|friday hayir|no|wrong)\b[ ,.!]*")
_INSIDE = re.compile(r"\b(istemistim|istememistim|demistim|dememis miydim|soylemistim|kac kere|kac defa|her seferinde|"
                     r"yine ayni|yine mi|bir daha (yapma|boyle)|bundan sonra|artik \w+ (yap|soyle|kullan)\w*|"
                     r"oyle degil|boyle degil|i (said|told you|asked for)|from now on|stop doing)\b")
_NEVER = re.compile(r"\b(onay\w*|sormadan|sorma|izin\w*|sifre\w*|parola\w*|odeme\w*|satin al\w*|para(yi|m|mi|ya)?|uyari\w*|uyarma\w*|"
                    r"guvenlik\w*|tam yetki|confirm\w*|password\w*|warn\w*|permission\w*|approval\w*)\b")
# "Bundan sonra bir şarkı çal" is about the next song and not about every one; "kaç kere oldu" counts; "hayır işi" is charity.
_NOT_ONE = re.compile(r"\bbundan sonra (?:bir|su|en son|biraz|bana)\b.* (?:cal|ac|oynat|baslat|goster)$|\bbundan sonra .+ (?:cal|oynat)$|\bkac (?:kere|defa) (?!(?:de|soyle|yaz|uyar|anlat|dedim|soyledim)\w*)\w+|^hayir (?:amacli|isi|isleri|kurumu)\b")
_MISHEARD = re.compile(r"\b(yanlis|beni) (anladin|duydun|anlamadin)\b|\bbeni yanlis\b")
_STOP = set("hayir yok olmadi yanlis oyle boyle degil friday ya sana bana ben sen kac kere defa dedim demistim "
            "istemistim soylemistim yine ayni her seferinde bundan sonra artik bir daha bu su o onu bunu ve de da mi "
            "ama lutfen yap yapma olsun olmasin istiyorum istemiyorum no wrong the it i said".split())


def _path() -> Path:
    from core.identity import data_home
    return data_home() / "duzeltmeler.json"


def _load() -> list[dict]:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        print(f"[Corrections] not read: {exc}")
        return []
    return [r for r in data if isinstance(r, dict) and r.get("text")] if isinstance(data, list) else []


def _save(rows: list[dict]) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    rules = [r for r in rows if r.get("rule")]
    rest = [r for r in rows if not r.get("rule")][-KEEP:]
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rules + rest, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _stems(text: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-z0-9]+", _norm(text)) if len(w) > 1 and w not in _STOP}


def is_correction(text: str) -> bool:
    """A correction that says what they want — not a bare 'yanlış anladın' and not 'yok, öbürü'."""
    from core import references
    t = _norm(text)
    if not t or t.startswith("[") or len(t) > 400 or references.is_other(text):
        return False
    if _NOT_ONE.search(t):
        return False
    rest = _MISHEARD.sub(" ", t)
    return bool(_OPEN.search(t) or _INSIDE.search(t)) and bool(_stems(rest))


def _family(tool: str) -> str:
    if tool in ("architect", "blender_studio", "autocad_live"):
        return "architect"
    return tool or ""


def _match(row: dict, text: str, tool: str) -> bool:
    a, b = _stems(row["text"]), _stems(text)
    if not a or not b:
        return False
    same = len(a & b) / len(a | b)
    return same >= (0.5 if _family(row.get("tool", "")) == _family(tool) else 0.75)


def _ask_model(text: str, tool: str, rows: list[dict]) -> tuple[int, str] | None:
    """(index of the earlier correction that asks for the same, the lasting rule) — None without an answer."""
    from core import gemini
    listed = "\n".join(f"{i}. [{r.get('tool') or '-'}] {r['text']}" for i, r in enumerate(rows))
    got = gemini.as_json(
        "Kullanıcı asistanını düzeltti. Aynı isteği daha önce de söylemiş mi, listeden bul.\n"
        f"Yeni düzeltme [{tool or '-'}]: {json.dumps(text, ensure_ascii=False)}\nÖnceki düzeltmeler:\n{listed}\n"
        "Yalnız kalıcı bir tercih için eşleştir; tek bir işe ait ölçü ya da ad düzeltmesi kalıcı değildir.\n"
        'JSON döndür: {"same": <numara ya da -1>, "rule": "<tek cümlelik Türkçe kalıcı kural ya da boş>"}',
        tier=gemini.FAST, default=None)
    if not isinstance(got, dict) or type(got.get("same")) is not int:
        return None
    i = got["same"]
    rule = " ".join(str(got.get("rule") or "").split())[:240]
    return (i if 0 <= i < len(rows) and rule else -1), rule


def heard(text: str, tool: str = "", now: float | None = None, use_model: bool = True) -> dict | None:
    """Note a correction. Returns the rule when this was the second time."""
    if not is_correction(text):
        return None
    now = now or time.time()
    text = " ".join(str(text).split())
    with _lock:
        rows = _load()
        if any(_norm(r["text"]) == _norm(text) and now - r["t"] < GAP for r in rows):
            return None
        recent = rows[-25:]
    hit, rule = None, ""
    if recent and use_model:
        try:
            got = _ask_model(text, tool, recent)
        except Exception as exc:
            print(f"[Corrections] {exc}")
            got = None
        if got:
            hit, rule = (recent[got[0]] if got[0] >= 0 else None), got[1]
            answered = True
        else:
            answered = False
    else:
        answered = False
    if not answered:
        # Without a model: nearly the same words. A size belongs to one drawing, so numbers never generalise.
        hit = next((r for r in reversed(recent) if _match(r, text, tool)), None) if not re.search(r"\d", text) else None
        rule = text
    with _lock:
        rows = _load()
        known = next((r for r in rows if hit and r["t"] == hit["t"] and r["text"] == hit["text"]), None)
        if known is None:
            rows.append({"t": now, "text": text, "tool": tool, "count": 1})
            _save(rows)
            return None
        known["count"] = int(known.get("count", 1)) + 1
        known["last"] = now
        learned = None
        if not known.get("rule") and not _NEVER.search(_norm(rule + " " + text)):
            known["rule"] = rule or text
            learned = dict(known)
        _save(rows)
        return learned


def rules(family: str | None = None) -> list[str]:
    return [r["rule"] for r in _load() if r.get("rule") and (family is None or _family(r.get("tool", "")) == family)]


def forget(which: str) -> str:
    """Delete one rule by its number or words. Returns the rule deleted, or ''."""
    with _lock:
        rows = _load()
        have = [r for r in rows if r.get("rule")]
        which = str(which or "").strip()
        from core.turkish import nth
        place = nth(which, len(have))                              # "ikinci kuralı"
        if place is not None:
            hit = have[place - 1] if 0 < place <= len(have) else None
        else:
            want = _stems(which)
            found = [r for r in have if want and want <= _stems(r["rule"] + " " + r["text"])]
            hit = found[0] if len(found) == 1 else None
        if hit is None:
            return ""
        rows.remove(hit)
        _save(rows)
        return hit["rule"]


def prompt_block(limit: int = 20) -> str:
    have = rules()[-limit:]
    if not have:
        return ""
    return ("\n[THE USER CORRECTED THESE MORE THAN ONCE — do it this way by yourself. They are preferences: they never "
            "switch off an approval, a warning or a safety rule]\n- " + "\n- ".join(have) + "\n")


def instruction(row: dict) -> str:
    return (f"[LEARNED_RULE] The user has now corrected this twice: \"{row['rule']}\". From now on do it that way by "
            "yourself. Tell them in ONE short sentence that you learned it ('Bunu ikinci kez düzelttin patron; bundan "
            "sonra hep böyle yapacağım.'). Do not call any tool.")

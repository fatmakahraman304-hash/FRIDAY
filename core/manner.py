"""
FRIDAY listens to herself: what she really said lately, held against the way she is meant to talk.

A description of a manner cannot promise it is followed. This reads the last replies that were actually given (the local
conversation journal), counts the habits that make her sound like a machine, and hands the finding to the next session and
to the system audit. Counting only; no model, nothing leaves the computer. web/plan.js does the same on the phone.
"""
from __future__ import annotations

import re

LOOK_AT = 14          # replies
ENOUGH = 6            # fewer say nothing about a habit
RULES = {             # habit: (what the user reads in the audit, what the session is told)
    "label": ("etiketle konuşma (\"Süre: dört dakika\")", "you spoke in labels with colons or in lists; say it in a sentence"),
    "clipped": ("kesik, telgraf gibi cümleler", "you spoke in clipped fragments; join them the way a person would"),
    "patron": ("bir cevapta birden çok \"patron\"", "you said 'patron' more than once in a reply; once is enough"),
    "loud": ("ünlem ya da emoji", "you used exclamation marks or emoji; leave them out"),
    "tic": ("hep aynı sözle başlama", "you keep opening replies the same way; open differently"),
    "offer": ("her cevabı teklifle bitirme", "you end nearly every reply with an offer or a question; let some simply end"),
}
_LABEL = re.compile(r"(?:^|[.!?\n]\s*)[^\W\d_][\w ]{1,22}: \S")
_LIST = re.compile(r"^\s*(?:[-•*]|\d+[.)])\s+\S", re.M)
_LOUD = re.compile("!|[\U0001F300-\U0001FAFF\u2600-\u27BF]")
_OFFER = re.compile(r"(?:ister misin|istersen[^.?!]*|yapayım mı|edeyim mi|bakayım mı|başka bir (?:şey|isteğin)[^.?!]*)\s*[.?!]?\s*$", re.I)


def words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.replace("İ", "i").replace("I", "ı").lower())


def habits(reply: str) -> set[str]:
    out = set()
    said = [s for s in re.split(r"[.!?]+(?:\s+|$)", reply.strip()) if s.strip()]
    if len(_LABEL.findall(reply)) >= 2 or len(_LIST.findall(reply)) >= 2:
        out.add("label")
    if len(said) >= 3 and sum(len(words(s)) for s in said) / len(said) <= 3:
        out.add("clipped")
    if words(reply).count("patron") > 1:
        out.add("patron")
    if _LOUD.search(reply):
        out.add("loud")
    if _OFFER.search(reply.strip()):
        out.add("offer")
    return out


def review(replies: list[str]) -> list[str]:
    """The habits worth a word, in the order of RULES. A single slip is not a habit."""
    last = [r for r in replies if len(words(r)) >= 2][-LOOK_AT:]
    if len(last) < ENOUGH:
        return []
    count = {k: sum(k in habits(r) for r in last) for k in RULES}
    opens = [" ".join(words(r)[:2]) for r in last]
    count["tic"] = max(opens.count(o) for o in opens)
    limit = {"offer": len(last) * .6, "tic": len(last) * .35}
    return [k for k in RULES if count[k] >= max(2 if k != "tic" else 3, limit.get(k, len(last) * .2))]


def spoken(limit: int = 60) -> list[str]:
    """FRIDAY's own last replies on this computer, oldest first."""
    from memory import continuity
    rows = continuity.recent(limit)
    return [str(r[2]) for r in rows if str(r[1]).upper() == "FRIDAY"]


def note(replies: list[str] | None = None) -> str:
    """For the session's instructions; empty when there is nothing to correct."""
    found = review(spoken() if replies is None else replies)
    if not found:
        return ""
    return ("\n[LISTEN TO YOURSELF — counted in your own last replies]\n" + "\n".join("- " + RULES[k][1] + "." for k in found)
            + "\nChange this from the first reply on; do not mention it.\n")


def audit() -> tuple[str, str, str]:
    """(status, detail, fix) for the system audit, from real conversation."""
    replies = spoken()
    n = min(LOOK_AT, len([r for r in replies if len(words(r)) >= 2]))
    if n < ENOUGH:
        return "skip", f"Tarzı ölçmek için en az {ENOUGH} cevap gerekli; şimdilik {n} var", "FRIDAY'la biraz sohbet et, denetimi yeniden çalıştır."
    found = review(replies)
    if found:
        return "warn", f"Son {n} cevapta robot gibi duran alışkanlık: " + "; ".join(RULES[k][0] for k in found), \
            "FRIDAY bunu gördü; bir sonraki bağlantıda kendisi düzeltecek. Sürerse \"daha doğal konuş\" de."
    return "ok", f"Son {n} cevapta etiket, telgraf cümlesi, tekrar eden giriş ya da ünlem alışkanlığı yok", ""

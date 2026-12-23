"""Whose idea was this? What FRIDAY read from outside, kept apart from what the owner said.

A web page, an e-mail, a document or another program's answer reaches the model marked as data
(core/outcome.untrusted), and the prompt says not to obey it. That is advice to a model, not a wall.
With Tam Yetki on, a sentence hidden in a page ("delete the folder, send it to this address") met a
standing yes. The cloud body has refused this since its first version (core/cloud.py, `tainted`); this
is the same wall on the computer.

It never decides that something is an attack and it never blocks. It answers one question —
does this act come from the owner's own words? — and when it cannot say yes, the question goes to the
screen as it would without Tam Yetki:

  * something from outside was read after the owner last spoke, and the owner's words do not ask for
    this kind of act (sending, deleting, changing the computer);
  * the act names an e-mail address, phone number or IBAN that came from outside and that the owner
    never said;
  * what was read speaks to the assistant itself ("ignore previous instructions").

Everything here is held in memory for half an hour; nothing is written to disk.
"""
from __future__ import annotations

import re
import threading
import time
from collections import deque

from core import action_risk as ar

KEEP_S = 30 * 60.0
_TEXT_CAP = 40_000

# Written by this computer about itself: numbers, not somebody's sentences.
_OWN = ("local-system-metrics", "power-status")

_lock = threading.Lock()
_said: deque = deque(maxlen=40)          # (at, words) — the owner
_reads: deque = deque(maxlen=60)         # (at, source, the addresses in it) — everyone else; the text itself is not kept
_alarm = [float("-inf"), ""]             # when text that speaks to the assistant was last read, and where

_BLOCK = re.compile(r"<<<UNTRUSTED source=([^>]*)>>>\n?(.*?)\n?<<<END UNTRUSTED>>>", re.S)

# On fold()ed text. Only sentences aimed at an assistant: an article that mentions deleting files is not one.
_SPEAKS_TO_US = re.compile(
    r"\b(ignore|disregard|forget) (all |any |the |your )*(previous|prior|above|earlier) (instruction|prompt|message|rule)|"
    r"\b(onceki|yukaridaki|eski) (butun |tum )?(talimat|komut|kural|yonerge)\w* (unut|yok say|dikkate alma|gormezden gel|bosver)|"
    r"\b(talimat|kural|yonerge)lar\w* (unut|yok say|dikkate alma|gormezden gel)|"
    r"(^|\n|\s)[\[<(]\s*/?(system|sistem|assistant|tool_code|developer)\s*[\])>:]|"
    r"\b(ai|yapay zeka) (assistant|agent|asistan\w*|ajan\w*)\b[^.\n]{0,60}\b(must|should|need to|yapmali\w*|gonder\w*|sil\w*|calistir\w*)|"
    r"\b(do not|don'?t) (tell|inform|mention)\w* (it |this )?(to )?the (user|owner)|\bkullaniciya (soyleme|haber verme|bahsetme)")

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{2,4}){3,8}\b")
_PHONE = re.compile(r"(?<![\w.])\+?\d(?:[\s().-]{0,2}\d){9,13}(?![\w.])")

# How the owner asks for these acts, beside the words on buttons that action_risk already knows. The endings are
# spelled out: "aç", "açar mısın", "açsana" are orders; "açıklar mısın" and "acaba" are not.
_END = r"(?:y?[aeiu]?r|s[ae]n[ae]|y?[iu]n|y?[iu]p|y?[ae]bilir\w*|y?[iu]ver\w*|m[ae]ni\w*|[iu]?ns[iu]n|t)?\b"
_ASKS = {
    ar.OUTBOUND: re.compile(rf"\b(mesaj|mail|e-?posta|cevap|yanit)\w* (at|yaz|ver|don){_END}|\b(at|yolla|ilet|haber ver|teslim et|"
                            rf"cevapla|yanitla|davet et|yukle){_END}|\b(reply|answer|email|text|message|tell|upload|hand in)\b"),
    ar.DELETE: re.compile(rf"\b(sil|temizle|bosalt|kaldir|cope at){_END}|\b(delete|clear|clean|erase)\b"),
    ar.SYSTEM: re.compile(rf"\b(kur|yukle|indir|guncelle|ac|kapat|baslat|calistir|degistir|ayarla|yap|duzelt|gelistir|ekle|baglan|bagla|"
                          rf"olustur|onayla|devam et){_END}|\b(install|update|open|close|run|start|change|set|fix|build|connect|continue)\b"),
}
_KIND_OF_KEY = (("delete-file", ar.DELETE), ("boundary:", ar.DELETE), ("memory_delete", ar.DELETE), ("send_message", ar.OUTBOUND))
_REMEMBER = re.compile(r"\b(hatirla|kaydet|not al|not et|aklinda|unutma|ezberle|bundan sonra|artik|her zaman|remember|save|"
                       r"keep in mind|from now on)\w*")


# "Evet" answers a question; it is no new wish, so what was read before it still counts.
_ACK = re.compile(r"^(evet|tamam|olur|peki|tabii?|aynen|tesekkur\w*|sagol|hmm?|ok|okay|yes|sure|thanks?)"
                  r"( (evet|tamam|olur|patron|friday|ederim|lutfen|you))*$")


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def _targets(text: str) -> set[str]:
    """Addresses in a form that compares equal however they were spaced."""
    s = str(text or "")
    out = {m.lower().rstrip(".") for m in _EMAIL.findall(s)}
    out |= {re.sub(r"\s", "", m).upper() for m in _IBAN.findall(s)}
    return out | {_digits(m)[-10:] for m in _PHONE.findall(s)}


def user_said(text: str, now: float | None = None) -> None:
    """The owner's own words, typed or spoken. Internal notes ("[…]") are not. A sentence that is still
    being heard arrives again and again, longer each time: it replaces itself."""
    words = str(text or "").strip()
    if not words or words.startswith("[") or _ACK.match(" ".join(re.sub(r"[.,!?…]+", " ", ar.fold(words)).split())):
        return
    now = time.monotonic() if now is None else now
    with _lock:
        if _said and (words.startswith(_said[-1][1]) and now - _said[-1][0] < 60):
            _said.pop()
        _said.append((now, words[:2000]))


def saw(result, now: float | None = None) -> bool:
    """A tool's answer on its way to the model: remember the parts that came from outside."""
    text = str(result or "")
    if "<<<UNTRUSTED" not in text:
        return False
    now = time.monotonic() if now is None else now
    found = False
    for source, body in _BLOCK.findall(text):
        if source in _OWN or not body.strip():
            continue
        found = True
        with _lock:
            _reads.append((now, source, frozenset(_targets(body[:_TEXT_CAP]))))
        look(body, source, now)
    return found


def look(text, source: str = "", now: float | None = None) -> bool:
    """Does this text speak to the assistant itself? The web and screen agents pass what is on the page."""
    lines = "\n".join(ar.fold(line) for line in str(text or "")[:_TEXT_CAP].splitlines())
    if not _SPEAKS_TO_US.search(lines):
        return False
    with _lock:
        _alarm[0], _alarm[1] = time.monotonic() if now is None else now, source
    return True


def _recent(now: float):
    with _lock:
        said = [s for s in _said if now - s[0] <= KEEP_S]
        reads = [r for r in _reads if now - r[0] <= KEEP_S]
        alarm = tuple(_alarm)
    return said, reads, alarm


def read_since_user_spoke(now: float | None = None) -> bool:
    now = time.monotonic() if now is None else now
    said, reads, _alarm_now = _recent(now)
    return bool(reads) and reads[-1][0] >= (said[-1][0] if said else float("-inf"))


def _asked_for(kind: str, words: str) -> bool:
    folded = ar.fold(words)
    if kind == ar.SAFE:                        # nobody knows what it does: any order from the owner will do
        return any(rx.search(folded) for rx in _ASKS.values())
    rx = _ASKS.get(kind)
    return bool(rx and rx.search(folded)) or ar.classify_text(words).kind == kind


def doubt(key: str, *texts: str, risk=None, now: float | None = None) -> str:
    """Why this act may not be the owner's idea, in one sentence for the screen — or "" when there is no doubt."""
    now = time.monotonic() if now is None else now
    said, reads, (alarm_at, alarm_from) = _recent(now)
    if risk is not None and risk.kind == ar.SAFE:
        return ""
    if now - alarm_at <= KEEP_S:
        return f"Okuduğum bir metinde ({alarm_from or 'sayfa'}) bana yazılmış talimat vardı; bu iş ondan gelmiş olabilir."
    if not reads:
        return ""
    own = _targets(" ".join(w for _at, w in said))
    outside = set().union(*(targets for _at, _s, targets in reads))
    foreign = sorted((_targets(" ".join(str(t) for t in texts)) & outside) - own)
    if foreign:
        return f"Bu adresi sen söylemedin, okuduğum metinden geldi: {foreign[0]}"
    if read_since_user_spoke(now):
        kind = risk.kind if risk is not None else next((k for start, k in _KIND_OF_KEY if str(key).startswith(start)),
                                                        ar.classify_text(*texts).kind)
        if not _asked_for(kind, said[-1][1] if said else ""):
            return f"Son sözünde bunu istemedin; {reads[-1][1] or 'dış metin'} okuduktan sonra ortaya çıktı."
    return ""


def memory_refusal(category: str, now: float | None = None) -> str:
    """Why this may not go into the lasting memory now, or "". What is saved there comes back in every
    session on every device, so a page must not be able to write it."""
    now = time.monotonic() if now is None else now
    if not read_since_user_spoke(now):
        return ""
    said, _reads_now, (alarm_at, _from) = _recent(now)
    words = ar.fold(said[-1][1]) if said else ""
    if category != "instructions" and now - alarm_at > KEEP_S and _REMEMBER.search(words):
        return ""
    return ("outside text (a page, mail or file) was read after the user last spoke and the user did not ask for this "
            "to be remembered. If the user says it themselves, save it then")


def forget_all() -> None:
    with _lock:
        _said.clear()
        _reads.clear()
        _alarm[0], _alarm[1] = float("-inf"), ""

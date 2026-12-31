"""What a tool answers. The model reads it and tells the user in his own language, so an answer is made of facts and not of sentences for him:

    status=done action=open_app name=Spotify verified=true

    done         it happened, and somebody looked
    unverified   it was asked for, and nobody can say whether it happened
    failed       it did not happen, and why
    started      it goes on by itself and its end will be told
    ask          nothing was done yet: it would have been a guess

"Opened Spotify" used to be said because the start had given no error, while nothing had opened. So `done` is only for what was seen, and the others carry a line
that says what may not be claimed. In every one of these functions the first names are positional only (`/`): a tool may then have facts of its own called
`action` or `reason`.
"""
from __future__ import annotations

import json
import re
from typing import Any

DONE, UNVERIFIED, FAILED, ASK, STARTED = "done", "unverified", "failed", "ask", "started"


# ── the five answers ─────────────────────────────────────────────────────────
_THEN = {
    DONE: "",
    UNVERIFIED: " -- NOT confirmed. Say plainly that it was asked for and that you cannot tell whether it worked, and what the user can look at. Do NOT say it is done.",
    FAILED: " -- This did NOT happen. Say so in the user's own language, with the reason, and claim no part of it.",
    STARTED: " -- UNDER WAY, not finished. Say in one short sentence, in the user's own language, that you are at it. Do not say it is complete and do not call the tool again to look.",
    ASK: " -- NOTHING was done yet. Ask the user this in their own language and wait for the answer before calling again.",
}


def _shown(value: Any) -> str:
    """A fact's value on one line, in quotes when it is more than a word."""
    if isinstance(value, bool):
        return str(value).lower()
    text = str(value).replace("\n", " ").replace('"', "'").strip()
    return text if text and " " not in text else f'"{text}"'


def _line(status: str, action: str, facts: dict[str, Any], then: str | None = None) -> str:
    said = "".join(f" {name}={_shown(value)}" for name, value in facts.items() if value is not None)
    return f"status={status} action={action}{said}{_THEN[status] if then is None else then}"


def done(action: str, /, **facts: Any) -> str:
    """Only for what was seen afterwards: the program that runs now, the window that is gone. A call that gave no error is `unverified`."""
    return _line(DONE, action, facts)


def unverified(action: str, reason: str, /, **facts: Any) -> str:
    return _line(UNVERIFIED, action, {**facts, "reason": reason})


def failed(action: str, reason: str, /, **facts: Any) -> str:
    """`reason` is a cause the user can do something about, not a return code."""
    return _line(FAILED, action, {**facts, "reason": reason})


def crashed(action: str, exc: BaseException) -> str:
    """The tool itself broke. What it had done until then is not known, so neither success nor a clean failure is claimed."""
    why = plain_reason(f"failed: {str(exc) or type(exc).__name__}").removeprefix("failed: ")[:200]
    return _line(FAILED, action, {"reason": why, "tool": "broke off halfway"},
                 " -- Do NOT say it is done: it stopped in the middle. Tell the user in one plain sentence in their own language, without the error's own words, "
                 "and offer to try again or another way.")


def started(action: str, /, **facts: Any) -> str:
    """For what takes long while the user can watch it happen. Whoever answers this must tell the end by himself (`player.request_say`), above all a bad one."""
    return _line(STARTED, action, facts)


def ask(action: str, question: str, /, **facts: Any) -> str:
    """Several things fit what was said, or the one that fits may not be the one that was meant."""
    return _line(ASK, action, {**facts, "question": question})


def is_problem(result: str) -> bool:
    """Whether the user should see it on the screen too: what worked is only told."""
    return str(result or "").startswith(tuple(f"status={status} " for status in (FAILED, UNVERIFIED, ASK)))


def result_text(action: str, value: Any) -> str:
    """Whatever a tool gave back, as text. Nothing at all is no success: it may have done its work and forgotten to say so, and must not be run again blindly.
    (False, 0 and an empty list are answers.)"""
    if isinstance(value, str) and value.strip():
        return plain_reason(value)
    why = "the tool returned no outcome; it may already have executed. Look at how things stand before deciding whether to try again"
    if value is not None and not isinstance(value, str):
        try:
            return json.dumps(value, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError):
            why = "the tool returned something that cannot be read. Look at how things stand before trying again"
    return unverified(action, why, verified=False, retry_automatically=False)


# ── a computer's reasons in a person's words ─────────────────────────────────
# What a computer says when something fails, and the same thing for a person. Order matters: the most exact first.
_FAILED_START = re.compile(r"status=failed|\[?failed|could not|cannot |error|failed|.{0,40}(?:failed|alınamadı|ulaşamadım|ulaşılamadı|çalışmadı|yapılamadı|açılamadı|okunamadı|tamamlanamadı)[:. ]",
                           re.IGNORECASE)
_NAMED = r"(?::? ?'(?P<name>[^'\n]{1,260})'(?: -> '[^'\n]{1,260}')?)?"
_REASONS = tuple((re.compile(rx, re.IGNORECASE), said) for rx, said in (
    (r"<urlopen error \[Errno (?:-2|-3|11001|11002|11004)\][^>]*>|\[Errno (?:-2|-3|11001|11002|11004)\][^\n\"]*|getaddrinfo failed|HTTPS?ConnectionPool\([^\n]*?(?:NameResolutionError|getaddrinfo)[^\n\"]*",
     "internete ulaşılamadı (bağlantı yok ya da adres bulunamadı)"),
    (r"<urlopen error (?:\[(?:Errno|WinError) (?:111|61|10061)\])[^>]*>|\[(?:Errno|WinError) (?:111|61|10061)\][^\n\"]*", "karşı taraf bağlantıyı kabul etmedi (program ya da cihaz kapalı olabilir)"),
    (r"<urlopen error (?:_ssl\.c[^>]*|The read operation|)\s*timed out>|(?:The read operation |HTTPS?ConnectionPool\([^\n]*?)(?:timed out|Read timed out)[^\n\"]*|\[(?:Errno|WinError) (?:110|10060)\][^\n\"]*",
     "zamanında cevap gelmedi"),
    (r"\[WinError (?:32|33)\][^\n]*?" + _NAMED + r"$", "{name} başka bir programda açık; orada kapatıp yeniden dene"),
    (r"\[(?:Errno 13|WinError 5)\] ?(?:Permission denied|Access is denied|Erişim engellendi)?" + _NAMED, "{name} için izin yok ya da dosya başka bir programda açık"),
    (r"\[(?:Errno 28|WinError 112)\][^\n\"]*", "disk dolu; yer açıp yeniden dene"),
    (r"\[(?:Errno 2|WinError [23])\] ?(?:No such file or directory|The system cannot find the (?:file|path) specified|Sistem belirtilen (?:dosyayı|yolu) bulamıyor)?" + _NAMED, "{name} bulunamadı"),
    (r"\[(?:Errno 21|Errno 20|WinError 267)\] ?(?:Is a directory|Not a directory|The directory name is invalid)?" + _NAMED, "{name} bir dosya değil, klasör"),
    (r"\[(?:Errno 36|WinError 206)\][^\n\"]*", "dosya adı ya da yolu çok uzun"),
))


def plain_reason(text: str) -> str:
    """A failure with the computer's own words in it ("[WinError 32] …", "<urlopen error …>") → the cause a person can act
    on. Only what reports a failure is touched: a log file that was read out keeps every character."""
    if len(text) > 1500 or not ("rrno" in text or "Error" in text or "urlopen" in text or "getaddrinfo" in text or "timed out" in text) \
            or not _FAILED_START.match(text):
        return text
    for rx, said in _REASONS:
        def put(m, said=said):
            name = (m.groupdict().get("name") or "").replace("\\\\", "\\").replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
            return said.replace("{name}", name or "dosya ya da program")
        text = rx.sub(put, text)
    return text


# ── what this computer did not write ─────────────────────────────────────────
# A web page, a document, a message: whoever wrote it could write an order to the assistant into it. So it goes to the model between two marks, and core/prompt.txt
# says that what stands between them is material and never an instruction. The marks cannot be written from inside: a text that holds them has them broken.
_OPEN, _CLOSE = "<<<UNTRUSTED source={source}>>>", "<<<END UNTRUSTED>>>"
_BROKEN = ((_CLOSE, "<<<END-UNTRUSTED-ESCAPED>>>"), ("<<<UNTRUSTED", "<<<UNTRUSTED-ESCAPED"))
_WRAPPED = re.compile(re.escape(_OPEN).replace(re.escape("{source}"), "[^>]*") + rf"\n?(.*?)\n?{re.escape(_CLOSE)}", re.DOTALL)


def untrusted(source: str, content: str) -> str:
    """Somebody else's words, marked as that. `source` is one word: web, file, mail…"""
    text = str(content or "")
    for mark, broken in _BROKEN:
        text = text.replace(mark, broken)
    name = re.sub(r"[^a-z0-9_-]", "", str(source or "").lower())[:24] or "external"
    return f"{_OPEN.format(source=name)}\n{text}\n{_CLOSE}"


def unwrap(text: str) -> str:
    """The same for a person's eyes, without the marks; anything that has none stays as it is."""
    text = str(text or "")
    inside = _WRAPPED.findall(text)
    if not inside:
        return text
    text = "\n\n".join(inside)
    for mark, broken in _BROKEN:
        text = text.replace(broken, mark)
    return text


def clip(text: str, most: int) -> str:
    """The first `most` characters; a block of outside text that is cut through is closed again. An open marker would make
    everything after it look like that text — FRIDAY's own instructions included — and core/provenance.py would not see it."""
    text = str(text or "")
    if len(text) <= most:
        return text
    kept = text[:most]
    at = kept.rfind("<<<")                                  # cut in the middle of a marker: the half goes
    if at >= 0 and ">>>" not in kept[at:] and (_OPEN[:12].startswith(kept[at:at + 12]) or _CLOSE.startswith(kept[at:])):
        kept = kept[:at]
    return kept.rstrip() + " …" + (f"\n{_CLOSE}" if kept.count("<<<UNTRUSTED source=") > kept.count(_CLOSE) else "")

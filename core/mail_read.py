"""An e-mail kept as a file (.eml, or .msg from Outlook), read without Outlook and without any account.

    read(path)              -> Mail(sender, address, to, cc, when, subject, text, files, doubts)
    report(mail)            -> what a person looks at first, then the letter
    save(path, folder)      -> (files written, names not written)      a program that came by mail is not written

.msg after Microsoft's published descriptions MS-OXMSG, MS-OXPROPS and MS-OXRTFCP. Only reads. MailError carries a sentence for the user.
"""
from __future__ import annotations

import email
import re
import struct
from datetime import datetime, timedelta, timezone
from email.header import decode_header
from email.utils import getaddresses, parsedate_to_datetime
from pathlib import Path
from typing import NamedTuple

from core.swallowed import note as _swallowed

MOST_BYTES = 200_000_000
_ALIAS = {"iso-8859-9": "cp1254", "latin5": "cp1254", "l5": "cp1254", "windows-1254": "cp1254", "iso-8859-1": "cp1252", "us-ascii": "cp1252", "ascii": "cp1252", "ansi_x3.4-1968": "cp1252", "utf8": "utf-8", "unicode-1-1-utf-7": "utf-7"}
# what runs when it is opened; it came from outside, so it is named and left in the letter
RUNS = {".exe", ".com", ".scr", ".pif", ".bat", ".cmd", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".ps1", ".msi", ".msp", ".hta", ".lnk", ".jar", ".reg", ".cpl", ".dll", ".iso", ".img", ".vhd", ".chm", ".url", ".appx", ".msix", ".scf", ".application"}


class MailError(ValueError):
    pass


class Mail(NamedTuple):
    sender: str
    address: str
    to: list[str]
    cc: list[str]
    when: datetime | None
    subject: str
    text: str
    files: list[tuple[str, bytes]]
    doubts: list[str]


def _letters(raw: bytes, charset: str = "") -> str:
    said = _ALIAS.get(str(charset or "").strip().lower().strip("\"'"), str(charset or "").strip().lower().strip("\"'"))
    for name in ((said,) if said else ()) + ("utf-8", "cp1254"):
        try:
            return raw.decode(name)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode(said if said and said != "utf-8" and _known(said) else "cp1254", "replace")


def _known(charset: str) -> bool:
    try:
        "".encode(charset)
        return True
    except LookupError:
        return False


def _words(value) -> str:
    """A header as it was meant: encoded words joined, and bytes sent without any encoding (against the rules, but common) in Turkish letters."""
    text = str(value or "")
    if any("\udc80" <= c <= "\udcff" for c in text):
        text = _letters(text.encode("utf-8", "surrogateescape"))
    try:
        parts = decode_header(re.sub(r"\r?\n[ \t]+", " ", text))
    except Exception as exc:                                           # noqa: BLE001 — a header that is no header stays as it was
        _swallowed(exc)
        return " ".join(text.split())
    # one letter cut in two between two words of the same alphabet: they are put together before they are read
    joined: list[list] = []
    for raw, charset in parts:
        raw = raw if isinstance(raw, bytes) else raw.encode("utf-8", "replace") if charset is None and not raw.isascii() else raw.encode("ascii", "replace")
        if joined and joined[-1][1] == charset and charset:
            joined[-1][0] += raw
        else:
            joined.append([raw, charset])
    return " ".join("".join(_letters(raw, charset or "") for raw, charset in joined).split())


def _raw(msg, name: str) -> list[str]:
    """The header as it came: asked for the usual way, letters sent without encoding are already lost."""
    return [str(v) for k, v in msg.raw_items() if k.lower() == name.lower()]


def _people(values) -> list[tuple[str, str]]:
    raw = [str(v) for v in values if v]
    return [(_words(name).strip("'\" "), _words(where)) for name, where in getaddresses(raw) if name or where]


def _said(name: str, where: str) -> str:
    return f"{name} <{where}>" if name and where and name.lower() != where.lower() else where or name


def _from_html(raw: bytes, charset: str = "") -> str:
    from core import page_text
    try:
        return page_text.whole(raw, charset).strip()
    except Exception as exc:                                           # noqa: BLE001
        _swallowed(exc)
        return re.sub(r"\n{3,}", "\n\n", re.sub(r"<[^>]*>", " ", _letters(raw, charset))).strip()


def _flowed(text: str) -> str:
    """Lines that were only broken for the way (format=flowed) are one line again."""
    out: list[str] = []
    for line in text.split("\n"):
        line = line[1:] if line.startswith(" ") else line
        if out and out[-1].endswith(" ") and out[-1] != "-- " and line.startswith(">") == out[-1].startswith(">"):
            out[-1] += line.lstrip("> ") if line.startswith(">") else line
        else:
            out.append(line)
    return "\n".join(out)


# ── .eml ──────────────────────────────────────────────────────────────────────
def _eml(data: bytes) -> Mail:
    if data[:5] == b"From " and b"\n" in data:                          # one letter out of an mbox
        data = data.split(b"\n", 1)[1]
    msg = email.message_from_bytes(data.lstrip(b"\r\n\xef\xbb\xbf"))
    if not any(msg.get(k) for k in ("From", "To", "Subject", "Date", "Received", "Message-ID", "MIME-Version")):
        raise MailError("bir e-posta değil")
    plain, html, files = [], [], []

    def walk(part, deep: int = 0) -> None:
        kind = part.get_content_type()
        name = _file_name(part)
        if kind == "message/rfc822" or kind == "message/global":
            inner = part.get_payload()
            inner = inner[0] if isinstance(inner, list) and inner else None
            if inner is not None:
                title = _words((_raw(inner, "Subject") or [""])[0]) or "e-posta"
                files.append((_safe(name or f"{title}.eml", len(files)), inner.as_bytes()))
            return
        if part.is_multipart():
            if deep < 30:
                for p in part.get_payload():
                    walk(p, deep + 1)
            return
        try:
            raw = part.get_payload(decode=True) or b""
        except Exception as exc:                                       # noqa: BLE001 — a part cut off on the way
            _swallowed(exc)
            raw = b""
        kept = str(part.get("Content-Disposition") or "").strip().lower().startswith("attachment")
        if kind in ("text/plain", "text/html", "text/enriched") and not kept and not (name and kind != "text/plain" and part.get("Content-ID")):
            if name and (plain or html):
                files.append((_safe(name, len(files)), raw))
            elif kind == "text/html":
                html.append(_from_html(raw, part.get_content_charset() or ""))
            else:
                text = _letters(raw, part.get_content_charset() or "").replace("\r\n", "\n")
                plain.append(_flowed(text) if str(part.get_param("format") or "").lower() == "flowed" else text)
        elif raw or name:
            files.append((_safe(name or f"ek{len(files) + 1}{_ending(kind)}", len(files)), raw))
    walk(msg)
    text = "\n\n".join(t.strip() for t in plain if t.strip())
    if not text or html and re.search(r"(?i)html", text) and len(text) < 200 < sum(map(len, html)):         # "your program cannot show HTML"
        text = "\n\n".join(t for t in html if t) or text
    who = (_people(_raw(msg, "From")) or _people(_raw(msg, "Sender")) or [("", "")])[0]
    try:
        when = parsedate_to_datetime(re.sub(r"\s*\(.*\)\s*$", "", str(msg.get("Date")))) if msg.get("Date") else None
    except (TypeError, ValueError, IndexError, OverflowError):
        when = None
    reply = _people(_raw(msg, "Reply-To"))
    source = b"".join(p.get_payload(decode=True) or b"" for p in msg.walk() if p.get_content_type() == "text/html" and not p.is_multipart())
    return Mail(who[0], who[1], [_said(*p) for p in _people(_raw(msg, "To"))], [_said(*p) for p in _people(_raw(msg, "Cc"))], when, _words((_raw(msg, "Subject") or [""])[0]), _tidy(text), files,
                _doubts(who[1], reply[0][1] if reply else "", " ".join(_raw(msg, "Authentication-Results")), source, files))


def _file_name(part) -> str:
    try:
        name = part.get_filename()
    except Exception as exc:                                           # noqa: BLE001 — a name in an alphabet nobody knows
        _swallowed(exc)
        name = None
    return _words(name) if name else ""


def _ending(kind: str) -> str:
    import mimetypes
    return {"text/calendar": ".ics", "text/plain": ".txt", "text/html": ".html", "image/jpeg": ".jpg", "application/ms-tnef": ".dat"}.get(kind) or mimetypes.guess_extension(kind) or ".dat"


def _safe(name: str, n: int) -> str:
    """A name and nothing else: no folder, no sign Windows does not take, no name it keeps for itself."""
    name = re.split(r"[\\/]", name)[-1]
    name = " ".join("".join(c if c.isprintable() and c not in '<>:"|?*' else " " for c in name).split()).strip(". ")
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name):
        name = f"_{name}"
    stem, dot, end = name.rpartition(".")
    return (f"{stem[:120]}{dot}{end[:12]}" if stem else name[:120]) or f"ek{n + 1}.dat"


def _tidy(text: str) -> str:
    text = "".join(c for c in text.replace("\r", "\n") if c.isprintable() or c in "\n\t").replace("\u00a0", " ")
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+\n", "\n", text)).strip()


# ── .msg ──────────────────────────────────────────────────────────────────────
def _unpacked_rtf(data: bytes) -> bytes:
    """Outlook keeps formatted letters in its own packing (LZFu)."""
    if len(data) < 16:
        return b""
    size, kind = struct.unpack_from("<I", data, 4)[0], data[8:12]
    if kind == b"MELA":
        return data[16:16 + size]
    if kind != b"LZFu":
        return b""
    start = (b"{\\rtf1\\ansi\\mac\\deff0\\deftab720{\\fonttbl;}{\\f0\\fnil \\froman \\fswiss \\fmodern \\fscript \\fdecor MS Sans SerifSymbolArialTimes New RomanCourier{\\colortbl\\red0\\green0\\blue0\r\n\\par "
             b"\\pard\\plain\\f0\\fs20\\b\\i\\u\\tab\\tx")
    ring, at, i, out = bytearray(4096), len(start), 16, bytearray()
    ring[:at] = start
    while i < len(data) and len(out) < min(size, 50_000_000):
        flags, i = data[i], i + 1
        for bit in range(8):
            if i >= len(data):
                break
            if flags >> bit & 1:
                if i + 1 >= len(data):
                    return bytes(out)
                ref, i = data[i] << 8 | data[i + 1], i + 2
                where, length = ref >> 4, (ref & 15) + 2
                if where == at:
                    return bytes(out)
                for k in range(length):
                    c = ring[(where + k) % 4096]
                    out.append(c)
                    ring[at] = c
                    at = (at + 1) % 4096
            else:
                out.append(data[i])
                ring[at] = data[i]
                at, i = (at + 1) % 4096, i + 1
    return bytes(out)


def _msg(tree: dict[str, bytes], way: str = "", deep: int = 0) -> Mail:
    here = {k[len(way):]: v for k, v in tree.items() if k.startswith(way)}
    facts = _properties(here.get("__properties_version1.0", b""), 32 if not way else 24)
    page = facts.get(0x3FFD) or facts.get(0x3FDE) or 1254
    charset = "utf-8" if page == 65001 else f"cp{page}" if isinstance(page, int) and _known(f"cp{page}") else "cp1254"

    def text(tag: str, folder: str = "") -> str:
        if (v := here.get(f"{folder}__substg1.0_{tag}001f")) is not None:
            return v[:len(v) // 2 * 2].decode("utf-16-le", "replace").rstrip("\0")
        return _letters(here[f"{folder}__substg1.0_{tag}001e"].rstrip(b"\0"), charset) if f"{folder}__substg1.0_{tag}001e" in here else ""
    if not way and "__properties_version1.0" not in here:
        raise MailError("bir Outlook iletisi değil")
    body = text("1000")
    net = facts.get(0x3FDE)
    html = here.get("__substg1.0_10130102") or here.get("__substg1.0_1013001e") or (here["__substg1.0_1013001f"].decode("utf-16-le", "replace").encode() if "__substg1.0_1013001f" in here else b"")
    if not body.strip() and html:
        body = _from_html(html, "utf-8" if "__substg1.0_1013001f" in here or net == 65001 else f"cp{net}" if net and _known(f"cp{net}") else "")
    if not body.strip() and (packed := here.get("__substg1.0_10090102")):
        rtf = _unpacked_rtf(packed)
        if b"\\fromhtml" in rtf[:600]:
            html = _html_in(rtf)
            body = _from_html(html, "utf-8")
        elif rtf:
            from core import office_read
            try:
                body = office_read.rtf(rtf)
            except Exception as exc:                                   # noqa: BLE001
                _swallowed(exc)
    files = []
    for folder in sorted({k.split("/")[0] + "/" for k in here if k.startswith("__attach_version1.0_") and "/" in k}):
        name = text("3707", folder) or text("3704", folder) or text("3001", folder)
        inner = f"{folder}__substg1.0_3701000d/"
        if any(k.startswith(inner) for k in here) and f"{inner}__properties_version1.0" in here:
            if deep < 5:
                try:
                    letter = _msg(here, inner, deep + 1)
                    files.append((_safe(f"{name or letter.subject or 'e-posta'}.txt", len(files)), report(letter).encode("utf-8")))
                    continue
                except (MailError, struct.error) as exc:
                    _swallowed(exc)
        elif f"{folder}__substg1.0_37010102" in here:
            files.append((_safe(name or f"ek{len(files) + 1}.dat", len(files)), here[f"{folder}__substg1.0_37010102"]))
        elif name:
            files.append((_safe(name, len(files)), b""))
    head = email.message_from_string(text("007d")) if text("007d") else None
    address = text("5d01") or text("0c1f")
    sender = text("0c1a") or text("0042")
    if "@" not in address:                                             # inside a company Outlook writes an address of its own kind
        address = next((a for _n, a in _people(_raw(head, "From")) if "@" in a), "") if head else ""
    sender = "" if sender.upper().startswith("/O=") else sender
    when = facts.get(0x0039) or facts.get(0x0E06)
    if when is None and head and head.get("Date"):
        try:
            when = parsedate_to_datetime(head["Date"])
        except (TypeError, ValueError, IndexError):
            when = None
    people: dict[int, list[str]] = {1: [], 2: []}
    for folder in sorted({k.split("/")[0] + "/" for k in here if k.startswith("__recip_version1.0_") and "/" in k}):
        kind = _properties(here.get(f"{folder}__properties_version1.0", b""), 8).get(0x0C15, 1)
        where = text("39fe", folder) or text("3003", folder)
        people.setdefault(kind & 3 or 1, []).append(_said(text("3001", folder), where if "@" in where else ""))
    named = lambda tag: [p.strip() for p in text(tag).split(";") if p.strip()]                             # noqa: E731
    reply = _people(_raw(head, "Reply-To")) if head else []
    return Mail(sender, address, [p for p in people[1] if p] or named("0e04"), [p for p in people[2] if p] or named("0e03"), when, text("0037").strip(), _tidy(body), files,
                _doubts(address, reply[0][1] if reply else "", " ".join(_raw(head, "Authentication-Results")) if head else "", html, files))


def _html_in(rtf: bytes) -> bytes:
    """The web page Outlook hid in its RTF: what stands between \\htmlrtf … \\htmlrtf0 is only for the RTF."""
    page = re.search(rb"\\ansicpg(\d+)", rtf)
    charset = f"cp{page[1].decode()}" if page and _known(f"cp{page[1].decode()}") else "cp1254"
    t = re.sub(rb"\\htmlrtf\b ?.*?\\htmlrtf0 ?", b"", re.split(rb"\\fromhtml\d* ?", rtf, maxsplit=1)[1], flags=re.S)
    out, pos = [], 0
    for m in re.finditer(rb"\{\\\*\\htmltag\d* ?|\\'([0-9a-fA-F]{2})|\\u(-?\d+) ?\??|\\(par|line|tab|lquote|rquote|ldblquote|rdblquote|bullet|endash|emdash|cell|row)\b ?|\\([{}\\~_-])|\\\*?[a-zA-Z]+-?\d* ?|[{}\r\n]", t):
        out.append(t[pos:m.start()].decode(charset, "replace"))
        pos = m.end()
        if m[1]:
            out.append(("\x01", m[1]))
        elif m[2]:
            out.append(chr(int(m[2]) % 65536))
        elif m[3]:
            out.append({b"par": "\n", b"line": "\n", b"tab": "\t", b"lquote": "‘", b"rquote": "’", b"ldblquote": "“", b"rdblquote": "”", b"bullet": "•", b"endash": "–", b"emdash": "—"}.get(m[3], ""))
        elif m[4]:
            out.append({b"~": " ", b"_": "-", b"-": ""}.get(m[4], m[4].decode()))
    out.append(t[pos:].decode(charset, "replace"))
    text, run = "", b""
    for x in [*out, ""]:                                               # letters of two bytes come as two codes
        if isinstance(x, tuple):
            run += bytes([int(x[1], 16)])
            continue
        if run and (x or x is out[-1]):
            text, run = text + run.decode(charset, "replace"), b""
        text += x
    return (text + run.decode(charset, "replace")).encode("utf-16", "surrogatepass").decode("utf-16", "replace").encode("utf-8")


def _properties(data: bytes, start: int) -> dict:
    out = {}
    for at in range(start, len(data) - 15, 16):
        kind, tag = struct.unpack_from("<HH", data, at)
        if kind == 3:
            out[tag] = struct.unpack_from("<i", data, at + 8)[0]
        elif kind == 0x40:
            ticks = struct.unpack_from("<Q", data, at + 8)[0]
            try:
                out[tag] = datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=ticks // 10)
            except OverflowError:
                continue
    return out


# ── both ──────────────────────────────────────────────────────────────────────
def _site(where: str) -> str:
    host = re.sub(r"^(?:https?://)?(?:[^/@\s]*@)?", "", where.strip().lower()).split("/")[0].split(":")[0].split("?")[0]
    parts = host.split(".")
    return ".".join(parts[-3:] if len(parts) > 2 and len(parts[-1]) == 2 and parts[-2] in ("com", "org", "net", "gov", "edu", "gen", "bel", "k12", "co", "web", "av", "dr") else parts[-2:])


def _doubts(address: str, reply: str, checked: str, html: bytes, files: list) -> list[str]:
    """What a careful reader would look at twice, each a fact and not a verdict."""
    out = []
    if reply and address and _site(reply.split("@")[-1]) != _site(address.split("@")[-1]):
        out.append(f"cevap başka bir yere gidiyor: {reply}")
    if failed := sorted(set(re.findall(r"(?i)\b(spf|dkim|dmarc)=(?:fail|softfail)", checked))):
        out.append("gönderenin adresi doğrulanamamış (" + ", ".join(x.upper() for x in failed) + ")")
    other = []
    for m in re.finditer(rb"(?is)<a\b[^>]*?href\s*=\s*[\"']?(https?://[^\"'\s>]+)[^>]*>(.{0,300}?)</a>", html[:2_000_000]):
        shown = re.sub(rb"<[^>]*>|\s", b"", m[2]).decode("utf-8", "replace")
        if re.fullmatch(r"(?i)(?:https?://)?(?:www\.)?[\w-]+(?:\.[\w-]+)+(?:/\S*)?", shown) and re.search(r"(?i)\.(?:com|net|org|tr|gov|edu|bank|io|co|info|eu|de|uk)(?:/|$)", shown) and _site(shown) != _site(m[1].decode("utf-8", "replace")):
            other.append(f"“{shown[:60]}” yazan bağlantı {_site(m[1].decode('utf-8', 'replace'))} adresine gidiyor")
    out += list(dict.fromkeys(other))[:3]
    if bad := [n for n, _d in files if Path(n).suffix.lower() in RUNS]:
        out.append("ekte çalıştırılabilir dosya var: " + ", ".join(bad[:4]))
    return out


def read(path) -> Mail:
    path = Path(path)
    if path.stat().st_size > MOST_BYTES:
        raise MailError(f"{path.name} okunamayacak kadar büyük")
    data = path.read_bytes()
    from core import ole_read
    try:
        if data[:8] == ole_read.MAGIC:
            return _msg(ole_read.streams(data, whole=True))
        return _eml(data)
    except MailError as exc:
        raise MailError(f"{path.name} {exc}") from None
    except (ole_read.Old, struct.error, IndexError, RecursionError) as exc:
        _swallowed(exc)
        raise MailError(f"{path.name} okunamadı; bozuk ya da yarım inmiş olabilir") from None


def _size(n: int) -> str:
    return f"{n / 1048576:.1f} MB".replace(".", ",") if n >= 1048576 else f"{max(1, round(n / 1024))} KB" if n else "boş"


def report(m: Mail) -> str:
    from core.deadlines import say_day
    lines = [f"Kimden: {_said(m.sender, m.address) or '(yazmıyor)'}"]
    if m.to:
        lines.append("Kime: " + ", ".join(m.to[:8]) + (f" ve {len(m.to) - 8} kişi daha" if len(m.to) > 8 else ""))
    if m.cc:
        lines.append("Bilgi: " + ", ".join(m.cc[:8]) + (f" ve {len(m.cc) - 8} kişi daha" if len(m.cc) > 8 else ""))
    if m.when:
        try:
            t = m.when.astimezone() if m.when.tzinfo else m.when
        except (OSError, OverflowError, ValueError):
            t = m.when
        d, month, name = say_day(t.date()).split()
        lines.append(f"Tarih: {d} {month} {t.year} {name}, {t:%H:%M}")
    lines.append(f"Konu: {m.subject or '(konusuz)'}")
    if m.files:
        lines.append(f"Ekler ({len(m.files)}): " + ", ".join(f"{n} ({_size(len(d))})" for n, d in m.files[:20]) + (" …" if len(m.files) > 20 else ""))
    if m.doubts:
        lines.append("Dikkat: " + "; ".join(m.doubts) + ".")
    return "\n".join(lines) + "\n\n" + (m.text or "(yazı yok)")


def save(path, folder) -> tuple[list[Path], list[str]]:
    """The attachments into a folder of their own; one that runs when opened is named, not written."""
    folder, m = Path(folder), read(path)
    out, left = [], []
    for name, data in m.files:
        if Path(name).suffix.lower() in RUNS or not data:
            left.append(name)
            continue
        folder.mkdir(parents=True, exist_ok=True)
        target, n = folder / name, 2
        while target.exists():
            target, n = folder / f"{Path(name).stem}-{n}{Path(name).suffix}", n + 1
        target.write_bytes(data)
        out.append(target)
    return out, left

"""Is this file, or this link, what it says it is? Nothing is opened, run, visited or changed.

A file: its first bytes against its name, a second ending ("proje.pdf.exe"), signs that turn the name around, macros, whether it came
from the internet, who signed it, and a look by the virus guard of Windows itself (that one file, without removing anything).
A link: the address alone, read the way a careful person reads it.
"""
from __future__ import annotations

import ipaddress
import os
import re
import subprocess
import unicodedata
import zipfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

from core.swallowed import note as _swallowed

RUNS = {".exe", ".scr", ".com", ".pif", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".hta", ".msi", ".msix", ".lnk", ".jar", ".reg", ".cpl", ".dll", ".iso", ".img", ".appref-ms", ".url"}
PAPERS = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".jpg", ".jpeg", ".png", ".gif", ".mp4", ".mp3", ".txt", ".dwg", ".dxf", ".zip", ".rar", ".rvt", ".skp"}
_TURNED = re.compile("[\u202a-\u202e\u2066-\u2069\u200b-\u200f]")
SHORT = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "cutt.ly", "ow.ly", "rb.gy", "shorturl.at", "tiny.cc", "s.id"}
# Names that are imitated, with the addresses that really are theirs.
REAL = {
    "google": ("google.com", "google.com.tr", "goo.gl", "googleapis.com", "googleusercontent.com", "withgoogle.com"), "youtube": ("youtube.com", "youtu.be"),
    "facebook": ("facebook.com", "fb.com"), "instagram": ("instagram.com",), "whatsapp": ("whatsapp.com", "wa.me", "whatsapp.net"), "telegram": ("telegram.org", "t.me", "telegram.me"),
    "microsoft": ("microsoft.com", "microsoftonline.com", "live.com", "office.com"), "outlook": ("outlook.com", "live.com", "office.com", "office365.com"), "apple": ("apple.com",), "icloud": ("icloud.com",),
    "paypal": ("paypal.com",), "netflix": ("netflix.com",), "amazon": ("amazon.com", "amazon.com.tr", "amazonaws.com"), "autodesk": ("autodesk.com", "autodesk.com.tr"),
    "trendyol": ("trendyol.com",), "hepsiburada": ("hepsiburada.com",), "sahibinden": ("sahibinden.com",), "yurtici": ("yurticikargo.com",), "ptt": ("ptt.gov.tr", "pttavm.com"),
    "turkiye": ("turkiye.gov.tr",), "edevlet": ("turkiye.gov.tr",), "ziraat": ("ziraatbank.com.tr",), "isbank": ("isbank.com.tr",), "garanti": ("garantibbva.com.tr",), "garantibbva": ("garantibbva.com.tr",),
    "akbank": ("akbank.com",), "yapikredi": ("yapikredi.com.tr",), "vakifbank": ("vakifbank.com.tr",), "halkbank": ("halkbank.com.tr",), "qnb": ("qnb.com.tr",), "denizbank": ("denizbank.com",),
}
_LURE = re.compile(r"giris|login|signin|dogrula|verify|guvenlik|secure|hesap|account|odeme|payment|iade|refund|hediye|gift|kampanya|kargo|sifre|password|destek|support|kart")


def _two(host: str) -> str:
    """The part somebody had to register: ornek.com, ornek.com.tr."""
    parts = host.split(".")
    n = 3 if len(parts) > 2 and len(parts[-1]) == 2 and parts[-2] in ("com", "gov", "org", "net", "edu", "bel", "k12", "gen", "web", "co", "av", "dr", "pol", "tsk", "info", "biz") else 2
    return ".".join(parts[-n:])


def _near(a: str, b: str) -> bool:
    """One sign added, lost or changed, or two neighbours swapped."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        off = [i for i in range(len(a)) if a[i] != b[i]]
        return len(off) == 1 or (len(off) == 2 and off[1] == off[0] + 1 and a[off[0]] == b[off[1]] and a[off[1]] == b[off[0]])
    short, long = sorted((a, b), key=len)
    return any(long[:i] + long[i + 1:] == short for i in range(len(long)))


def _number(host: str) -> bool:
    try:
        return bool(ipaddress.ip_address(host))
    except ValueError:
        return False


def link(text: str) -> tuple[list[str], list[str], str]:
    """(what is wrong for sure, what asks for care, the address it really goes to)."""
    raw = str(text or "").strip().strip("<>\"'")
    if not re.match(r"[a-z][a-z0-9+.-]*:", raw, re.I) or re.match(r"[\w.-]+:\d", raw):
        raw = "https://" + raw
    parts = urlsplit(raw)
    if parts.scheme.lower() not in ("http", "https"):
        return [f"'{parts.scheme}:' bir web adresi değil; bir programı ya da komutu çalıştırabilir"], [], raw[:80]
    host = (parts.hostname or "").rstrip(".").lower()
    if not host or ("." not in host and ":" not in host):
        raise ValueError("adres")
    bad, care = [], []
    if "@" in parts.netloc:
        bad.append(f"Adreste '@' var: '{unquote(parts.netloc.rpartition('@')[0])[:40]}' yalnız süs, asıl gidilen yer {host}")
    if _number(host):
        care.append("Alan adı yerine sayı (IP) var; bankalar ve mağazalar böyle bağlantı göndermez")
        return bad, care, host
    shown = host
    if "xn--" in host or not host.isascii():
        try:
            shown = host.encode("ascii").decode("idna") if host.isascii() else host
        except UnicodeError:
            shown = host
        kinds = {unicodedata.name(c, "?").split()[0] for c in shown if c.isalpha()}
        if len(kinds - {"LATIN"}) and "LATIN" in kinds or kinds & {"CYRILLIC", "GREEK"}:
            bad.append(f"Adreste başka alfabeden, bizimkine benzeyen harfler var ('{shown}'); taklit adreslerin en bilinen yolu")
        else:
            care.append(f"Adreste özel harfler var: {shown}")
    from core.turkish import fold
    plain = fold(shown)
    own = _two(plain)
    name = own.split(".")[0]
    words = [w for w in re.split(r"[.-]", plain) if w]
    digits = str.maketrans("013457", "oieast")
    known = own.endswith(".gov.tr") or any(own in sites for sites in REAL.values())
    like = ""
    for brand, sites in sorted(REAL.items(), key=lambda x: -len(x[0])) if not known else ():
        if name == brand and len(brand) >= 5:
            like = f"'{brand}' adını taşıyor ama bildiğim adresi {sites[0]}; bu {own}"
        elif brand in words:
            bad.append(f"'{brand}' yazıyor ama adres onun değil: asıl alan adı {own} (gerçeği {sites[0]})")
        elif len(brand) >= 5 and any(w != brand and w.translate(digits) == brand for w in name.split("-")):
            bad.append(f"'{name}' adı rakamla '{brand}' gibi yazılmış ama o değil (gerçeği {sites[0]})")
        elif len(brand) >= 5 and any(_near(w, brand) or w.startswith(brand) for w in words):       # "apply" is near "apple" too: care, no verdict
            like = like or f"'{shown}' adı '{brand}' adına benziyor; onun gerçek adresi {sites[0]}"
            continue
        else:
            continue
        break
    if like and not bad:
        care.append(like)
    if own in SHORT:
        care.append("Kısaltılmış bağlantı; nereye gittiği görünmüyor")
    if parts.scheme.lower() == "http":
        care.append("Şifresiz (http); oraya parola ya da kart bilgisi yazma")
    if parts.port and parts.port not in (80, 443):
        care.append(f"Alışılmadık kapı numarası ({parts.port})")
    end = Path(unquote(parts.path)).suffix.lower()
    if end in RUNS:
        care.append(f"Doğrudan bir program indiriyor ({end})")
    if not bad and not known and len(_LURE.findall(plain)) >= 2:
        care.append("Adın içinde 'giriş, güvenlik, hesap' gibi güven veren sözler sıralanmış")
    return bad, care, own if own == shown else shown


# ── files ─────────────────────────────────────────────────────────────────────
_KINDS = (  # first bytes → (what it is, the endings that go with it)
    (b"MZ", "Windows programı", {".exe", ".scr", ".com", ".dll", ".cpl", ".sys", ".ocx", ".pyd", ".efi", ".ax", ".drv", ".node", ".8bf", ".arx", ".dbx", ".crx", ".addin", ".tsp", ".mui"}),
    (b"\x4c\x00\x00\x00\x01\x14\x02\x00", "Windows kısayolu", {".lnk"}),
    (b"%PDF", "PDF", None), (b"Rar!", "RAR arşivi", None), (b"\x7fELF", "Linux programı", None),
)


def _macros(path: Path, head: bytes) -> bool:
    if head.startswith(b"PK"):
        try:
            with zipfile.ZipFile(path) as z:
                return any(n.lower().endswith("vbaproject.bin") for n in z.namelist()[:5000])
        except (zipfile.BadZipFile, OSError):
            return False
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        with path.open("rb") as f:
            return "_VBA_PROJECT".encode("utf-16-le") in f.read(30_000_000)
    return False


def _inside(path: Path) -> list[str]:
    """Programs in an archive, by name only."""
    try:
        with zipfile.ZipFile(path) as z:
            return [n for n in z.namelist()[:20000] if Path(n).suffix.lower() in RUNS - {".dll", ".js", ".url", ".reg", ".jar", ".com"}]
    except (zipfile.BadZipFile, OSError):
        return []


def look(path: Path) -> tuple[list[str], list[str], list[str]]:
    """(wrong for sure, asks for care, reassuring) from the file alone."""
    bad, care, good = [], [], []
    with path.open("rb") as f:
        head = f.read(16)
    ends = [s.lower().strip() for s in path.suffixes]
    end = ends[-1] if ends else ""
    if _TURNED.search(path.name):
        bad.append("Adında görünmeyen işaretler var; dosyanın türünü olduğundan başka gösterirler")
    if end in RUNS and len(ends) > 1 and ends[-2] in PAPERS:
        bad.append(f"Belge gibi görünüyor ({ends[-2]}) ama aslında çalışan bir dosya ({end})")
    kind = next((k for k in _KINDS if head.startswith(k[0])), None)
    if kind and kind[2] is not None and end not in kind[2]:
        (bad if end in PAPERS else care).append(f"Adı '{end or 'uzantısız'}' ama içi {kind[1]}")
    elif end in (".pdf", ".jpg", ".jpeg", ".png", ".dwg") and not head.startswith({".pdf": b"%PDF", ".png": b"\x89PNG", ".dwg": b"AC10"}.get(end, b"\xff\xd8")):
        care.append(f"İçi {end[1:].upper()} dosyasına benzemiyor; bozuk ya da başka bir tür")
    elif kind or end in PAPERS:
        good.append(f"İçi adıyla uyuşuyor ({end})") if end in PAPERS and not bad else None
    if end in RUNS:
        care.append(f"Bu çalışan bir dosya ({end}); yalnız nereden geldiğini biliyorsan aç")
    if _macros(path, head):
        care.append("İçinde makro var; açınca 'İçeriği etkinleştir' deme, göndereni tanımıyorsan")
    if head.startswith(b"PK") and end in (".zip", ""):
        runs = _inside(path)
        if runs:
            care.append(f"Arşivin içinde çalışan dosya var: {', '.join(Path(r).name for r in runs[:4])}")
    try:
        zone = Path(str(path) + ":Zone.Identifier").read_text("utf-8", "replace") if os.name == "nt" else ""
    except OSError:
        zone = ""
    if re.search(r"ZoneId=[34]", zone):
        came = re.search(r"HostUrl=(\S+)", zone)
        host = urlsplit(came[1]).hostname if came else ""
        care.append("İnternetten indirilmiş" + (f" ({host})" if host else ""))
    return bad, care, good


def signature(path: Path, timeout: float = 25) -> tuple[str, str]:
    """(Valid | NotSigned | HashMismatch | …, who) as Windows says it; ("", "") when it could not be asked."""
    if os.name != "nt":
        return "", ""
    from core.redact import clean_env
    exe = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    ask = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; $s = Get-AuthenticodeSignature -LiteralPath $env:FRIDAY_LOOK; "
           "\"$($s.Status)|$($s.SignerCertificate.Subject)\"")
    out = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", ask], stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                         env={**clean_env(), "FRIDAY_LOOK": str(path)}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    state, _, who = out.stdout.decode("utf-8", "replace").strip().lstrip("\ufeff").partition("|")
    name = re.search(r'CN="?([^",]+)', who)
    return state.strip(), name[1].strip() if name else ""


def scanner() -> Path | None:
    base = Path(os.environ.get("ProgramData") or r"C:\ProgramData") / "Microsoft" / "Windows Defender" / "Platform"
    try:
        found = sorted(base.glob("*/MpCmdRun.exe"), key=lambda p: [int(n) for n in re.findall(r"\d+", p.parent.name)])
    except OSError:
        found = []
    old = Path(os.environ.get("ProgramFiles") or r"C:\Program Files") / "Windows Defender" / "MpCmdRun.exe"
    return found[-1] if found else old if old.is_file() else None


def scan(path: Path, timeout: float = 90) -> bool | None:
    """The virus guard of Windows on this one file. True: something found; False: nothing; None: could not be asked."""
    exe = scanner() if os.name == "nt" else None
    if exe is None:
        return None
    try:
        out = subprocess.run([str(exe), "-Scan", "-ScanType", "3", "-File", str(path), "-DisableRemediation"], stdin=subprocess.DEVNULL,
                             capture_output=True, timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as exc:
        _swallowed(exc)
        return None
    text = out.stdout.decode("utf-8", "replace")
    if out.returncode == 0:
        return False
    return True if out.returncode == 2 and re.search(r"threat|tehdit", text, re.I) and not re.search(r"0x8", text) else None

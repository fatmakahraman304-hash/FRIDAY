"""The commands behind "/" in the message box, by the names Claude Code gives them. What a command does with the window is in view.py (`_do_<name>`);
the ones that are work for the agent are skills (extras.BUILT_IN) and only listed here with them. Also what /status and /doctor find out. No Qt."""
from __future__ import annotations

import importlib.util
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

COMMANDS = [                                                 # name, what follows it, what it does
    ("help", "", "Bütün komutları ve tuşları gösterir"), ("clear", "", "Yeni, boş bir sohbet açar; eskisi listede kalır"), ("compact", "[neyi koru]", "Sohbeti özetler, yer açar"),
    ("context", "", "Belleğin neyle ne kadar dolu olduğunu gösterir"), ("rewind", "", "Eski bir mesaja döner: sohbeti, kodu ya da ikisini"), ("branch", "[ad]", "Sohbetin kopyasında başka bir yol dener"), ("fork", "istek", "Sohbetin kopyasına bu işi arka planda yaptırır; burada sürersin"),
    ("race", "istek", "Aynı işi birkaç modele ayrı ayrı yaptırır; en iyisini sen seçersin"), ("worktree", "[al | sil]", "Projenin ayrı bir kopyasında çalışır; beğenirsen asıl projeye alırsın"), ("improve", "[istek]", "Kısa isteğini açık bir işe çevirir; göndermeden önce düzeltirsin"),
    ("btw", "soru", "İşi bölmeden yan soru sorar"), ("goal", "[hedef | clear]", "Hedefe ulaşana kadar kendi kendine sürdürür"), ("loop", "10m istek | stop", "Bir isteği aralıklarla yineler"),
    ("plan", "[iş]", "Önce plan yazar, onaylarsan yapar"), ("model", "[ad]", "Modeli değiştirir"), ("effort", "[low | medium | high | max]", "Ne kadar uğraşacağını seçer"), ("tasks", "", "Arka plan işleri; durdurma"), ("watch", "", "Koda yazdığın AI! notlarını görünce kendiliğinden yapar"), ("autofix-pr", "", "GitHub denetimleri yeşil olana kadar düzeltir"), ("schedule", "[saat iş | liste]", "Bir işi belli saatlerde kendiliğinden başlatır"),
    ("diff", "", "Klasördeki bütün kaydedilmemiş değişiklikler (git)"), ("git", "", "Git ekranı: dal, kaydet, getir, gönder"), ("resume", "[ad]", "Eski bir sohbeti açar"), ("rename", "[ad]", "Sohbetin adını değiştirir"), ("recap", "", "Bu sohbette ne yapıldığını kısaca söyler"),
    ("copy", "[n]", "Son yanıtı kopyalar"), ("export", "", "Sohbeti dosyaya yazar"), ("permissions", "", "Neyin sorulacağı, neyin yasak olduğu"), ("hooks", "", "Adımlardan önce ve sonra çalışan kancalar"),
    ("agents", "", "Uzman ajanlar; kendi ajanını ekleme"), ("skills", "[add sahip/depo]", "Eklentiler; GitHub'dan ekleme"), ("mcp", "", "Bağlantılar ve MCP sunucuları"), ("memory", "", "CLAUDE.md, proje hafızası ve notlar"), ("add", "", "Resim ya da dosya ekler"),
    ("cd", "", "Başka bir klasörde çalışır"), ("add-dir", "[klasör]", "Başka bir klasörü okumaya açar; oraya yazmaz"), ("changelog", "[kelime]", "Kod Ajanı'nda neler yeni"), ("config", "", "Ayarlar"), ("keybindings", "", "Kısayolları değiştirir"), ("usage", "", "Kullanım ve limitler"), ("insights", "", "Son 30 günde neler yapıldı, nerede takıldı"), ("status", "", "Sürüm, model, klasör, dal, kurallar"), ("doctor", "", "Eksik program ve ayarları bulur"),
    ("output-style", "[ad]", "Yanıtların biçimi"), ("theme", "", "Koyu ya da açık görünüm"), ("statusline", "", "Alt bilgi satırını açar, kapatır"), ("terminal", "", "Gerçek terminali açar"), ("editor", "", "Editörü açar"),
    ("stop", "", "Çalışan işi durdurur"),
]
ALIASES = {"new": "clear", "reset": "clear", "checkpoint": "rewind", "undo": "rewind", "continue": "resume", "settings": "config", "cost": "usage", "stats": "usage", "allowed-tools": "permissions", "bashes": "tasks", "attempts": "race", "best-of-n": "race",
           "attach": "add", "release-notes": "changelog", "routines": "schedule"}
WORK = {"review": "incele", "code-review": "incele", "debug": "hata-bul", "test": "test-yaz", "explain": "acikla", "design": "tasarla", "run": "verify", "dataviz": "veri", "review-pr": "pr-incele"}      # names of Claude Code for skills that are here under a Turkish one
NAMES = {c[0] for c in COMMANDS}
KEYS = [("Enter", "gönder"), ("Shift+Enter", "yeni satır"), ("/", "komutlar"), ("@", "projeden dosya göster"), ("!", "komutu kendin çalıştır; ajan çıktısını görür"), ("# not", "projenin hafızasına yaz"), ("Shift+Tab", "izin kipini değiştir"),
        ("↑ ↓", "eski mesajların"), ("Ctrl+R", "eski mesajlarda ara"), ("Esc", "durdur"), ("Esc Esc", "eski bir mesaja dön"), ("Ctrl+O", "adımların ayrıntısını aç, kapat"), ("Ctrl+T", "yapılacaklar"), ("Shift+↑ ↓", "kutu boşken: ne kadar uğraşsın"), ("1 2 3", "sorulan izne cevap"),
        ("Ctrl+E", "editör"), ("Ctrl+`", "terminal"), ("Ctrl+P", "dosya bul"), ("Ctrl+Shift+P", "bütün komutlar")]

# What can be given other keys in Ayarlar → Kısayollar: (id, what it does, the usual keys).
OWN_KEYS = (("new", "Yeni sohbet", "Ctrl+N"), ("settings", "Ayarlar", "Ctrl+,"), ("find_here", "Sohbetlerde ara", "Ctrl+F"), ("files", "Dosya bul", "Ctrl+P"), ("commands", "Komut paleti", "Ctrl+Shift+P"), ("find", "Projede ara", "Ctrl+Shift+F"),
            ("terminal", "Terminal", "Ctrl+`"), ("bench", "Editörü aç ya da kapat", "Ctrl+E"), ("past", "Eski mesajlarda ara", "Ctrl+R"), ("details", "Adımların ayrıntısı", "Ctrl+O"), ("todo", "Yapılacaklar", "Ctrl+T"),
            ("git", "Git ekranı", ""), ("mode", "İzin kipini değiştir", ""), ("effort_up", "Daha çok uğraş", ""), ("effort_down", "Daha az uğraş", ""))
KEPT = {"Esc", "Return", "Enter", "Shift+Return", "Shift+Tab", "Tab", "Ctrl+C", "Ctrl+V", "Ctrl+X", "Ctrl+Z", "Ctrl+Y", "Ctrl+A", "Ctrl+S", "Space", "Backspace", "Del"}


def keys(own: dict) -> dict[str, str]:
    """{id: keys}, the owner's over the usual ones. Of two with the same keys the first has them."""
    out, used = {}, set()
    for name, _what, usual in OWN_KEYS:
        k = str(own.get(name, usual) or "")
        out[name] = "" if k in used else k
        used |= {k} if k else set()
    return out


def key_problem(name: str, wanted: str, own: dict) -> str:
    """Why these keys cannot be given to this, or ''."""
    if wanted in KEPT or len(wanted) == 1 or not re.search(r"Ctrl|Alt|Meta|^F\d", wanted):
        return "Bu tuş yazı yazmak için gerekli; Ctrl ya da Alt ile birlikte bir tuş seç."
    taken = next((what for n, what, _u in OWN_KEYS if n != name and keys(own)[n] == wanted), "")
    return f"Bu tuş “{taken}” için kullanılıyor." if taken else ""


def news(want: str = "") -> str:
    """YENILIKLER.md, or only its lines with these words."""
    text = Path(__file__).with_name("YENILIKLER.md").read_text(encoding="utf-8")
    if not want:
        return text
    out = []
    for part in re.split(r"(?m)^(?=## )", text):
        hits = [r for r in part.split("\n")[1:] if want.casefold() in r.casefold()]
        if hits:
            out += [part.split("\n", 1)[0], *hits, ""]
    return "\n".join(out)


def insights(store: Path, usage, days: int = 30) -> str:
    """What was done in these days, counted from the conversations on this computer. Nothing of it leaves."""
    import json
    import time
    from collections import Counter
    since, talks, projects, tools, bad, files = time.time() - days * 86400, 0, Counter(), Counter(), Counter(), set()
    ends = untried = stopped = refused = 0
    for f in Path(store).glob("*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            if float(d.get("updated") or 0) < since or not d.get("items"):
                continue
        except (OSError, ValueError, TypeError, AttributeError):
            continue
        talks += 1
        for i in d["items"]:
            if float(i.get("at") or 0) < since:
                continue
            if i["kind"] == "user":
                projects[Path(d["folder"]).name] += 1
            elif i["kind"] == "tool":
                tools[i["tool"]] += 1
                bad[i["tool"]] += i.get("status") == "fail"
                refused += i.get("status") == "no"
            elif i["kind"] == "end" and i.get("files"):
                ends += 1
                untried += bool(i.get("untried") or i.get("unproven"))
                stopped += bool(i.get("stopped"))
                files |= {(d["folder"], x["path"]) for x in i["files"]}
    if not talks:
        return ""
    out = [f"Son {days} günde **{talks} sohbette {sum(projects.values())} istek** yazdın; {ends} işte {len(files)} dosya değişti.", "", "**Projeler:** " + ", ".join(f"{n} ({c})" for n, c in projects.most_common(5))]
    if ends:
        out.append(f"**Sonuç:** {ends - untried} iş denenerek bitti" + (f", {untried} iş tam denenemedi" if untried else "") + (f", {stopped} işi durdurdun" if stopped else "") + ".")
    worst = [(t, bad[t], n) for t, n in tools.items() if n >= 5 and bad[t] / n > 0.3]
    if worst:
        out.append("**En çok takıldığı adımlar:** " + ", ".join(f"{t} ({n} denemenin {b} tanesi olmadı)" for t, b, n in sorted(worst, key=lambda r: -r[1])[:4]))
    did = sorted(((n, r) for n, r in usage.did().items() if r["ok"] + r["bad"] >= 5), key=lambda r: -r[1]["ok"])
    if did:
        out.append("**Modeller:** " + ", ".join(f"{n} %{round(100 * r['ok'] / (r['ok'] + r['bad']))} yanıt verdi, ortalama {r['secs']:.0f} sn" for n, r in did[:4]))
    if refused:
        out.append(f"**İzinler:** {refused} adıma hayır dedin. Hep aynı şeye hayır diyorsan Ayarlar → İzinler'de yasakla.")
    return "\n".join(out)


def known(name: str) -> str:
    """The command's own name, or ''."""
    name = ALIASES.get(name, name)
    return name if name in NAMES else ""


def listed(words: str, skills: list[dict]) -> list[tuple[str, str]]:
    """[("/name", what it does)] for the menu: names that begin with the words, then those that only contain them."""
    want = words.lower()
    rows = [(n, about + (f"  {hint}" if hint else "")) for n, hint, about in COMMANDS] + [(s["name"], s["about"]) for s in skills if s["on"] and s["name"] not in NAMES]
    have = {s["name"] for s in skills if s["on"]}
    rows += [(n, next(s["about"] for s in skills if s["name"] == to)) for n, to in WORK.items() if want and to in have and n not in have]
    rows += [(n, next(c[2] for c in COMMANDS if c[0] == to)) for n, to in ALIASES.items() if want and n.startswith(want)]
    hits = [r for r in rows if want in r[0]]
    return [("/" + n, about) for n, about in sorted(hits, key=lambda r: (not r[0].startswith(want), r[0] != want))]


def rewritten(text: str, have: set) -> str:
    """"/review x" becomes "/incele x" where the skill is here under that name."""
    head, _, rest = text.partition(" ")
    to = WORK.get(head[1:])
    return f"/{to} {rest}".rstrip() if head.startswith("/") and to in have and head[1:] not in have else text


def branch_of(folder: Path) -> str:
    """The checked out branch, read from git's own file."""
    for d in (folder, *folder.parents):
        git = d / ".git"
        try:
            if git.is_file():
                git = (d / git.read_text(encoding="utf-8").partition(":")[2].strip()).resolve()
            if git.is_dir():
                head = (git / "HEAD").read_text(encoding="utf-8").strip()
                return head.removeprefix("ref: refs/heads/") if head.startswith("ref:") else head[:8]
        except OSError:
            return ""
    return ""


def working_diff(folder: Path) -> tuple[str, list[str]]:
    """(everything not committed in this folder's repository, the new files). Raises RuntimeError with the reason."""
    if not shutil.which("git"):
        raise RuntimeError("git kurulu değil.")
    more = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}

    def git(*args):
        return subprocess.run(["git", "--no-pager", *args], cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, **more)
    r = git("diff", "--no-ext-diff", "--no-textconv", "HEAD", "--", ".")
    if r.returncode:                                         # no commit yet
        r = git("diff", "--no-ext-diff", "--no-textconv", "--", ".")
    if r.returncode:
        raise RuntimeError("Bu klasör bir git deposu değil. Ajanın kendi değişiklikleri sağ üstteki ‘değişiklik’ düğmesinde.")
    from core.code_checks import Protection
    guard, new = Protection(folder), [n for n in git("ls-files", "--others", "--exclude-standard").stdout.split("\n") if n]
    out = [p for p in re.split(r"(?m)^(?=diff --git )", r.stdout) if p and not guard.reason(p.split("\n", 1)[0].rpartition(" b/")[2])]
    return "".join(out)[:200_000], new


def checkup(models: int, folder: Path | None) -> list[tuple[str, bool, str]]:
    """[(what, is it fine, what to do)]"""
    have = lambda m: importlib.util.find_spec(m) is not None                                                  # noqa: E731
    pip = f'"{sys.executable}" -m pip install '
    rows = [("Kod modeli", models > 0, "Ayarlar → Modeller'e ücretsiz bir anahtar ekle"), ("git", bool(shutil.which("git")), "winget install Git.Git"), ("GitHub (gh)", bool(shutil.which("gh")), "winget install GitHub.cli"),
            ("Node.js", bool(shutil.which("node")), "winget install OpenJS.NodeJS.LTS"), ("Editör ve önizleme", have("PyQt6.QtWebEngineWidgets") if have("PyQt6") else False, pip + "PyQt6-WebEngine"),
            ("Sayfaya bakma (Chrome)", have("playwright") and bool(shutil.which("chrome") or shutil.which("google-chrome") or any(Path(p).is_file() for p in _chromes()) or _own_browser()), pip + "playwright; ayrıca Chrome kurulu olmalı"),
            ("Python kural denetimi (ruff)", bool(shutil.which("ruff")) or have("ruff"), pip + "ruff"), ("Word, Excel, sunum", all(have(m) for m in ("docx", "openpyxl", "pptx")), pip + "python-docx openpyxl python-pptx")]
    if folder:
        rows.append(("Proje yönergesi (CLAUDE.md)", any((folder / n).is_file() for n in ("CLAUDE.md", "AGENTS.md", ".claude/CLAUDE.md")), "/init yaz, ajan hazırlasın"))
    return rows


def _chromes():
    return [os.path.join(os.environ[k], "Google", "Chrome", "Application", "chrome.exe") for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA") if os.environ.get(k)]


def _own_browser() -> bool:
    root = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or (Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "ms-playwright" if os.name == "nt" else Path.home() / ".cache" / "ms-playwright"))
    return any(root.glob("chromium*")) if root.is_dir() else False


def system() -> str:
    return f"{platform.system()} {platform.release()} · Python {platform.python_version()}"

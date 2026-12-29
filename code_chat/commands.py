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
    ("context", "", "Belleğin neyle ne kadar dolu olduğunu gösterir"), ("rewind", "", "Eski bir mesaja döner: sohbeti, kodu ya da ikisini"), ("branch", "[ad]", "Sohbetin kopyasında başka bir yol dener"),
    ("btw", "soru", "İşi bölmeden yan soru sorar"), ("goal", "[hedef | clear]", "Hedefe ulaşana kadar kendi kendine sürdürür"), ("loop", "10m istek | stop", "Bir isteği aralıklarla yineler"),
    ("plan", "[iş]", "Önce plan yazar, onaylarsan yapar"), ("model", "[ad]", "Modeli değiştirir"), ("effort", "[low | medium | high | max]", "Ne kadar uğraşacağını seçer"), ("tasks", "", "Arka plan işleri; durdurma"),
    ("diff", "", "Klasördeki bütün kaydedilmemiş değişiklikler (git)"), ("git", "", "Git ekranı: dal, kaydet, getir, gönder"), ("resume", "[ad]", "Eski bir sohbeti açar"), ("rename", "[ad]", "Sohbetin adını değiştirir"), ("recap", "", "Bu sohbette ne yapıldığını kısaca söyler"),
    ("copy", "[n]", "Son yanıtı kopyalar"), ("export", "", "Sohbeti dosyaya yazar"), ("permissions", "", "Neyin sorulacağı, neyin yasak olduğu"), ("hooks", "", "Adımlardan önce ve sonra çalışan kancalar"),
    ("agents", "", "Uzman ajanlar; kendi ajanını ekleme"), ("skills", "[add sahip/depo]", "Eklentiler; GitHub'dan ekleme"), ("mcp", "", "Bağlantılar ve MCP sunucuları"), ("memory", "", "CLAUDE.md, proje hafızası ve notlar"), ("add", "", "Resim ya da dosya ekler"),
    ("cd", "", "Başka bir klasörde çalışır"), ("config", "", "Ayarlar"), ("usage", "", "Kullanım ve limitler"), ("status", "", "Sürüm, model, klasör, dal, kurallar"), ("doctor", "", "Eksik program ve ayarları bulur"),
    ("output-style", "[ad]", "Yanıtların biçimi"), ("theme", "", "Koyu ya da açık görünüm"), ("statusline", "", "Alt bilgi satırını açar, kapatır"), ("terminal", "", "Gerçek terminali açar"), ("editor", "", "Editörü açar"),
    ("stop", "", "Çalışan işi durdurur"),
]
ALIASES = {"new": "clear", "reset": "clear", "checkpoint": "rewind", "undo": "rewind", "continue": "resume", "settings": "config", "cost": "usage", "stats": "usage", "allowed-tools": "permissions", "bashes": "tasks", "fork": "branch",
           "keybindings": "help", "attach": "add"}
WORK = {"review": "incele", "code-review": "incele", "debug": "hata-bul", "test": "test-yaz", "explain": "acikla", "design": "tasarla", "run": "verify"}      # names of Claude Code for skills that are here under a Turkish one
NAMES = {c[0] for c in COMMANDS}
KEYS = [("Enter", "gönder"), ("Shift+Enter", "yeni satır"), ("/", "komutlar"), ("@", "projeden dosya göster"), ("!", "komutu kendin çalıştır; ajan çıktısını görür"), ("# not", "projenin hafızasına yaz"), ("Shift+Tab", "izin kipini değiştir"),
        ("↑ ↓", "eski mesajların"), ("Ctrl+R", "eski mesajlarda ara"), ("Esc", "durdur"), ("Esc Esc", "eski bir mesaja dön"), ("Ctrl+O", "adımların ayrıntısını aç, kapat"), ("Ctrl+T", "yapılacaklar"), ("1 2 3", "sorulan izne cevap"),
        ("Ctrl+E", "editör"), ("Ctrl+`", "terminal"), ("Ctrl+P", "dosya bul"), ("Ctrl+Shift+P", "bütün komutlar")]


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

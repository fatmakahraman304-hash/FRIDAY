"""A finished page on the internet, with an address to send to anyone: the owner's own GitHub Pages, free.

The files go into a repository made for this page, which carries a mark; a repository without the mark is never written to. Only what belongs to a
page is taken, never keys or hidden files. Everyone can see such a page, so it is asked every time, in every mode, and that is written there. No Qt.
"""
from __future__ import annotations

import json
import re
import shutil
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from code_chat import github, studio
from code_chat.studio import _tool

MARK = "FRIDAY Kod Ajanı ile yayınlandı"
KINDS = {".html", ".htm", ".css", ".js", ".mjs", ".json", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".avif", ".woff", ".woff2", ".ttf", ".otf", ".mp3", ".ogg", ".wav", ".mp4", ".webm", ".pdf", ".txt",
         ".xml", ".webmanifest", ".glb", ".gltf", ".wasm", ".csv", ".map"}
TOLD = {".txt", ".csv", ".json", ".pdf", ".xml", ".map"}      # may be the owner's own papers: they go only when the page names them
WORDS = {".html", ".htm", ".js", ".mjs", ".css", ".json", ".txt", ".xml", ".csv", ".map", ".webmanifest", ".svg"}
KEYS = re.compile(r"\bsk-[A-Za-z0-9_-]{20,}|\bnvapi-[A-Za-z0-9_-]{20,}|\bgsk_[A-Za-z0-9]{20,}|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_\w{30,}|\bAKIA[0-9A-Z]{16}\b|\bxox[abprs]-[\w-]{10,}|\bAIza[\w-]{35}\b|-----BEGIN [A-Z ]*PRIVATE KEY-----")
MOST_FILES, MOST_BYTES = 2000, 200_000_000
NAME = "publish_site"
TOOL = _tool(NAME, "Bitmiş siteyi ya da oyunu kullanıcının GitHub Pages hesabında yayınla ve herkese açık adresini ver. Yalnız kullanıcı yayınlamanı, link vermeni ya da internete koymanı istediyse. Sunucu gerektiren uygulama için uygun değil.",
             ["path", "name"], path="Yayınlanacak klasör (içinde index.html) ya da tek .html dosyası", name="Adreste görünecek kısa ad: kucuk-harf-ve-tire")


def slug(name: str) -> str:
    low = name.replace("İ", "i").replace("I", "i").lower().translate(str.maketrans("çğıöşü", "cgiosu"))
    return re.sub(r"-{2,}", "-", re.sub(r"[^a-z0-9-]+", "-", low)).strip("-")[:60]


def gathered(folder: Path, path: str) -> list[tuple[Path, str]]:
    """[(file, its name on the site)]. Raises ValueError with what is missing."""
    p = (Path(folder) / (path or ".")).resolve()
    if not p.is_relative_to(Path(folder).resolve()):
        raise ValueError("Yayınlanacak yer projenin içinde olmalı.")
    if p.is_file():
        if p.suffix.lower() not in (".html", ".htm"):
            raise ValueError("Tek dosya olarak yalnız .html yayınlanır.")
        text = p.read_text(encoding="utf-8", errors="replace")
        near = [f for f, _rel in studio.carried(p.parent) if f != p and f.suffix.lower() in KINDS and f.name in text]
        rows = [(p, "index.html"), *((f, f.relative_to(p.parent).as_posix()) for f in near if f.relative_to(p.parent).as_posix() != "index.html")]
        _no_keys(rows)
        return rows
    rows = [(f, rel) for f, rel in studio.carried(p) if f.suffix.lower() in KINDS] if p.is_dir() else []
    if not any(rel == "index.html" for _f, rel in rows):
        raise ValueError("Bu klasörde index.html yok; derlenen bir projeyse önce derle ve çıkan klasörü (dist, build) ver.")
    named = "\n".join(f.read_text(encoding="utf-8", errors="replace")[:2_000_000] for f, _r in rows if f.suffix.lower() in (".html", ".htm", ".js", ".mjs", ".css", ".webmanifest"))
    rows = [(f, rel) for f, rel in rows if f.suffix.lower() not in TOLD or f.name in named or rel in ("robots.txt", "sitemap.xml")]
    _no_keys(rows)
    if len(rows) > MOST_FILES or sum(f.stat().st_size for f, _r in rows) > MOST_BYTES:
        raise ValueError("Site çok büyük (en çok 2000 dosya, 200 MB).")
    return rows


def _no_keys(rows: list[tuple[Path, str]]) -> None:
    """A key inside a page is in everybody's hands the moment it is published."""
    for f, rel in rows:
        if f.suffix.lower() in WORDS and f.stat().st_size < 5_000_000 and KEYS.search(f.read_text(encoding="utf-8", errors="replace")):
            raise ValueError(f"{rel} içinde bir API anahtarı ya da şifre görünüyor. Yayınlanırsa herkes onu kullanabilir; önce koddan çıkar (gerekirse sunucu tarafına al), sonra yeniden dene.")


def publish(rows: list[tuple[Path, str]], name: str, tell=lambda _t: None, check=lambda: None) -> tuple[str, bool]:
    """(address, does it answer already). Raises github.GitHubError with the reason."""
    git = shutil.which("git")
    who = github.state()
    if not who["user"] or not git:
        raise github.GitHubError("GitHub hesabı bağlı değil ya da git kurulu değil. Ayarlar → GitHub'dan bağlan, sonra yeniden iste.")
    repo = f"{who['user']}/{name}"
    try:
        there = json.loads(github._gh("repo", "view", repo, "--json", "description,isPrivate"))
    except github.GitHubError as exc:
        if not re.search(r"could not resolve|not found|404", str(exc), re.I):
            raise
        there = None
    if there is not None and MARK not in (there.get("description") or ""):
        raise github.GitHubError(f"{repo} adında başka bir depon var; ona dokunulmaz. Başka bir ad seç.")
    check()
    if there is None:
        tell("GitHub'da yer açılıyor")
        github._gh("repo", "create", repo, "--public", "--description", MARK)
    address = f"https://github.com/{repo}.git"
    with tempfile.TemporaryDirectory(prefix="kod-yayin-", ignore_cleanup_errors=True) as d:
        site = Path(d) / "site"
        try:
            github._run([git, "clone", "--quiet", "--depth", "1", "--branch", "gh-pages", address, str(site)], timeout=300)
        except github.GitHubError:                           # the first time there is no such branch
            shutil.rmtree(site, ignore_errors=True)
            site.mkdir()
            github._run([git, "init", "--quiet"], cwd=site)
            github._run([git, "checkout", "--quiet", "-b", "gh-pages"], cwd=site)
            github._run([git, "remote", "add", "origin", address], cwd=site)
        for old in site.iterdir():
            if old.name != ".git":
                shutil.rmtree(old) if old.is_dir() else old.unlink()
        for f, rel in rows:
            check()
            (site / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, site / rel)
        (site / ".nojekyll").write_text("", encoding="utf-8")
        tell("Dosyalar gönderiliyor")
        github._run([git, "add", "-A"], cwd=site)
        if github._run([git, "status", "--porcelain"], cwd=site):
            github._run([git, "-c", f"user.name={who['user']}", "-c", f"user.email={who['user']}@users.noreply.github.com", "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "Yayın " + time.strftime("%Y-%m-%d %H:%M")], cwd=site)
        check()
        github._run([git, "push", "--quiet", "origin", "gh-pages"], cwd=site, timeout=900)
    try:
        github._gh("api", "-X", "POST", f"repos/{repo}/pages", "-f", "source[branch]=gh-pages", "-f", "source[path]=/")
    except github.GitHubError as exc:
        if not re.search(r"409|already", str(exc), re.I):
            raise
    url = json.loads(github._gh("api", f"repos/{repo}/pages")).get("html_url") or f"https://{who['user'].lower()}.github.io/{name}/"
    return url, answers(url, 150, tell, check)


def answers(url: str, seconds: float, tell=lambda _t: None, check=lambda: None) -> bool:
    """Wait until the page is really there."""
    tell("Sayfanın açılması bekleniyor")
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "FRIDAY", "Cache-Control": "no-cache"}), timeout=10) as r:
                if r.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            pass                                             # not built yet: that is what is waited for
        for _ in range(25):
            check()
            time.sleep(0.2)
    return False


class Publish:
    """Mixed into engine.Session."""

    def _publish(self, args: dict) -> tuple[str, bool]:
        name = slug(str(args.get("name") or ""))
        item = self._item("tool", tool=NAME, target=f"{args.get('path') or '.'} → {name or '?'}", status="run", output="", diff="", add=0)
        try:
            if not name:
                raise ValueError("name boş; kısa bir ad ver.")
            rows = gathered(self.folder, str(args.get("path") or ""))
            self._update(item, why=f"bu site internette herkese açık olur: {len(rows)} dosya, GitHub hesabındaki “{name}” deposunda")
            if not self._allowed(item, "send"):
                return "Kullanıcı yayınlamayı istemedi.", False
            self._update(item, status="run")
            url, there = self._beside(lambda: publish(rows, name, self._state, self._check))
        except (ValueError, OSError, github.GitHubError) as exc:
            self._update(item, status="fail", output=str(exc))
            return f"Hata: {exc}", True
        said = f"Yayında: {url}" + ("" if there else "\nAdres henüz açılmadı; GitHub'ın hazırlaması birkaç dakika sürebilir. Açıldığını görmeden 'çalışıyor' deme.")
        self._update(item, status="ok", output=said, link=url)
        return said + f"\nKaldırmak için: GitHub'da {name} deposunun Settings sayfasından sil.", True


__all__ = ["MARK", "Publish", "TOOL", "gathered", "publish", "slug"]

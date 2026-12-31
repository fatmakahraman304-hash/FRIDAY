"""The Git screen beside the talk: which branch, what changed, what goes into the next commit, the last commits, get and send.

`Repo` is git itself (no Qt). Everything here is done by the user's own click; sending asks once more. Secret files are never put in by "hepsi".
"""
from __future__ import annotations

import re
import shutil
import threading
import time
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QInputDialog, QLineEdit, QMessageBox, QVBoxLayout, QWidget

from code_chat import studio
from code_chat.github import GitHubError, _run
from code_chat.look import P, CodeBox, button, clear, diff_html, font, glyph_button, label, menu, plain_scroll, shorten

WORDS = {"M": "değişti", "A": "yeni", "D": "silindi", "R": "adı değişti", "C": "kopya", "U": "çakışma", "?": "yeni", "T": "türü değişti"}
_NAME = re.compile(r"(?!-)(?!.*\.\.)[\w./-]{1,100}(?<![./])")


class Repo:
    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def git(self, *args: str, timeout: float = 40) -> str:
        if not shutil.which("git"):
            raise GitHubError("git kurulu değil. Kurmak için: winget install Git.Git")
        return _run(["git", "--no-pager", "-c", "core.fsmonitor=false", "-c", "core.quotepath=false", "-c", "protocol.ext.allow=never", *args], timeout=timeout, cwd=self.folder)

    def there(self) -> bool:
        try:
            return self.git("rev-parse", "--is-inside-work-tree") == "true"
        except GitHubError as exc:
            if "kurulu değil" in str(exc):
                raise
            return False

    def state(self) -> dict:
        """{branch, ahead, behind, remote, files: [{path, what, staged, secret}]}"""
        out = {"branch": "", "ahead": 0, "behind": 0, "remote": False, "files": []}
        parts = iter(self.git("status", "--porcelain=v1", "-b", "-z", "--untracked-files=all", "--", ".").split("\0"))
        head = next(parts, "").removeprefix("## ")
        m = re.match(r"(?:No commits yet on )?(.+?)(?:\.\.\.(\S+))?(?: \[(.*)\])?$", head)
        if m:
            out.update(branch=m[1], remote=bool(m[2]))
            for key in ("ahead", "behind"):
                n = re.search(key + r" (\d+)", m[3] or "")
                out[key] = int(n[1]) if n else 0
        top = self.git("rev-parse", "--show-prefix")                                  # a folder inside a larger repository names its files from the top
        for row in parts:
            if len(row) < 4:
                continue
            x, y, path = row[0], row[1], row[3:]
            if x in "RC":
                next(parts, "")
            path = path.removeprefix(top)
            out["files"].append({"path": path, "what": WORDS.get(x if x not in " ?" else y, "değişti"), "staged": x not in " ?", "partly": x not in " ?" and y not in " ?", "secret": bool(studio._secret(path)), "new": x == "?"})
        return out

    def diff(self, row: dict) -> str:
        if row["secret"]:
            return ""
        if row["new"]:
            p = self.folder / row["path"]
            if not p.is_file() or p.stat().st_size > 400_000:
                return ""
            data = p.read_bytes()
            lines = data.decode("utf-8", "replace").splitlines()[:600]
            return "" if b"\0" in data[:4000] else f"@@ -0,0 +1,{len(lines)} @@\n" + "\n".join("+" + x for x in lines)
        return self.git("diff", "--no-ext-diff", "--no-textconv", *(["--cached"] if row["staged"] and not row["partly"] else []), "--", row["path"])

    def put(self, paths: list[str], on: bool) -> None:
        if not paths:
            return
        if on:
            self.git("add", "-A", "--", *paths)
        else:
            try:
                self.git("restore", "--staged", "--", *paths)
            except GitHubError:                              # no commit yet: there is nothing to restore from
                self.git("rm", "-r", "--cached", "-q", "--", *paths)

    def commit(self, words: str) -> str:
        self.git("commit", "-m", words, timeout=300)         # the project's own checks may run first
        return self.git("log", "-1", "--format=%h")

    def log(self, n: int = 20) -> list[tuple[str, str, str]]:
        try:
            rows = self.git("log", f"-{n}", "--format=%h%x1f%s%x1f%ct", "--", ".").splitlines()
        except GitHubError:
            return []
        return [(h, s, time.strftime("%d.%m %H:%M", time.localtime(int(t)))) for h, s, t in (r.split("\x1f") for r in rows)]

    def branches(self) -> list[str]:
        return [b for b in self.git("branch", "--format=%(refname:short)", "--sort=-committerdate").splitlines() if b and not b.startswith("(")]

    def switch(self, name: str, new: bool = False) -> None:
        if not _NAME.fullmatch(name):
            raise GitHubError("Dal adında yalnız harf, rakam, - _ / ve . olabilir.")
        self.git("switch", *(["-c"] if new else []), name)

    def get(self) -> str:
        return self.git("pull", "--ff-only", timeout=300)

    def send(self, branch: str, first: bool) -> None:
        self.git("push", *(["-u", "origin", branch] if first else []), timeout=600)


class GitSide(QWidget):
    def __init__(self, view, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {P.DIM}; border-radius: 4px; background: transparent; }} "
                           f"QCheckBox::indicator:checked {{ background: {P.ACCENT}; border-color: {P.ACCENT}; }} QCheckBox::indicator:disabled {{ border-color: {P.LINE}; }}")
        self.view, self.repo, self.now, self._round, self._open = view, None, {}, 0, set()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(8)
        top = QHBoxLayout()
        self.branch_btn = button("", "plain", 14, 30)
        self.branch_btn.setToolTip("Dal değiştir ya da yeni dal aç")
        self.branch_btn.clicked.connect(self._branches)
        top.addWidget(self.branch_btn)
        self.about = label("", 13, P.DIM)
        top.addWidget(self.about, 1)
        self.get_btn = button("Getir", "quiet", 13, 28)
        self.get_btn.setToolTip("GitHub'daki yenilikleri alır (git pull)")
        self.get_btn.clicked.connect(lambda: self._do(lambda: self.repo.get(), "Getirildi."))
        self.send_btn = button("Gönder", "quiet", 13, 28)
        self.send_btn.setToolTip("Kayıtlarını GitHub'a gönderir (git push)")
        self.send_btn.clicked.connect(self._send)
        fresh = glyph_button("again", "Yenile", 28, P.DIM)
        fresh.clicked.connect(self.look)
        for b in (self.get_btn, self.send_btn, fresh):
            top.addWidget(b)
        lay.addLayout(top)
        holder = QWidget()
        self.rows = QVBoxLayout(holder)
        self.rows.setContentsMargins(0, 0, 8, 0)
        self.rows.setSpacing(4)
        lay.addWidget(plain_scroll(holder), 1)
        self.foot = QWidget()
        foot = QHBoxLayout(self.foot)
        foot.setContentsMargins(0, 0, 0, 0)
        self.words = QLineEdit()
        self.words.setPlaceholderText("Ne değişti? Kısaca yaz")
        self.words.setFont(font(14))
        self.words.setFixedHeight(34)
        self.words.setStyleSheet(f"QLineEdit {{ background: {P.CODE}; color: {P.TEXT}; border: 1px solid {P.LINE}; border-radius: 9px; padding: 0 10px; }}")
        self.words.returnPressed.connect(self._commit)
        foot.addWidget(self.words, 1)
        self.commit_btn = button("Kaydet", "main", 14, 34)
        self.commit_btn.setToolTip("Seçili dosyaları git'e kaydeder (commit)")
        self.commit_btn.clicked.connect(self._commit)
        foot.addWidget(self.commit_btn)
        ask = button("Ajan kaydetsin", "plain", 14, 34)
        ask.setToolTip("Ajan değişikliklere bakar, mesajı yazar ve kaydeder")
        ask.clicked.connect(lambda: self.view.say_new("/commit"))
        foot.addWidget(ask)
        lay.addWidget(self.foot)

    def set_folder(self, folder) -> None:
        self.repo, self._open = Repo(folder) if folder else None, set()
        if self.isVisible():
            self.look()

    def showEvent(self, e):
        super().showEvent(e)
        self.look()

    def _beside(self, work, then) -> None:
        """Git on its own thread; what comes back is drawn on this one, unless another project is open by then."""
        self._round += 1
        mine, repo = self._round, self.repo

        def go():
            try:
                got, why = work(), ""
            except (GitHubError, OSError) as exc:
                got, why = None, str(exc)
            try:
                self.view.later_sig.emit(lambda: then(got, why) if mine == self._round and repo is self.repo else None)
            except RuntimeError:
                print("[KodAjani] pencere kapandı")
        threading.Thread(target=go, daemon=True, name="kod-git").start()

    def look(self) -> None:
        repo = self.repo
        if repo is None:
            return self._draw(None, "Önce bir proje aç.")

        def work():
            if not repo.there():
                return {}
            now = repo.state()
            return {**now, "log": repo.log(), "diffs": {r["path"]: repo.diff(r) for r in now["files"] if r["path"] in self._open}}
        self._beside(work, self._draw)

    def _do(self, fn, said: str) -> None:
        def then(_got, why):
            self.view.tell(why or said)
            self.look()
        self.view.tell("Git çalışıyor…")
        self._beside(fn, then)

    def _draw(self, now, why: str = "") -> None:
        clear(self.rows)
        self.now = now or {}
        there = bool(now)
        for w in (self.branch_btn, self.get_btn, self.send_btn, self.foot):
            w.setVisible(there)
        if not there:
            self.about.setText("")
            self.rows.addWidget(label(why or "Bu proje git ile izlenmiyor. Git, her kaydın bir kopyasını tutar; istediğin güne dönebilirsin.", 14, P.SOFT, wrap=True))
            if not why:
                b = button("Git'i başlat", "main", 14, 34)
                b.clicked.connect(lambda: self._do(lambda: self.repo.git("init", "-b", "main"), "Git başladı."))
                self.rows.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
            self.rows.addStretch(1)
            return
        name = shorten(now["branch"], font(14), 200)
        self.branch_btn.setText(name)
        self.branch_btn.setFixedWidth(QFontMetrics(font(14)).horizontalAdvance(name) + 34)
        self.about.setText(" · ".join(x for x in (f"{now['ahead']} kayıt gönderilmedi" if now["ahead"] else "", f"GitHub'da {now['behind']} yeni kayıt" if now["behind"] else "") if x))
        files = now["files"]
        if files:
            every = QCheckBox("Hepsi")
            safe = [r["path"] for r in files if not r["secret"]]
            every.setChecked(all(r["staged"] for r in files if not r["secret"]))
            every.setFont(font(13))
            every.setStyleSheet(f"QCheckBox {{ color: {P.DIM}; }}")
            every.clicked.connect(lambda on: self._do(lambda: self.repo.put(safe, on), ""))
            self.rows.addWidget(every)
        else:
            self.rows.addWidget(label("Kaydedilmemiş değişiklik yok.", 14, P.SOFT))
        for r in files:
            line = QHBoxLayout()
            box = QCheckBox()
            box.setChecked(r["staged"])
            box.setAccessibleName(r["path"])
            box.setEnabled(not r["secret"] or r["staged"])
            box.clicked.connect(lambda on, p=r["path"]: self._do(lambda: self.repo.put([p], on), ""))
            line.addWidget(box)
            name = button(shorten(r["path"], font(13), 300, Qt.TextElideMode.ElideMiddle), "quiet", 13, 26)
            name.setToolTip(r["path"] + "\nDeğişikliği göster")
            name.clicked.connect(lambda _c, p=r["path"]: self._flip(p))
            line.addWidget(name)
            line.addWidget(label("gizli dosya, kaydedilmez" if r["secret"] else r["what"], 13, P.RED if r["secret"] else P.DIM))
            line.addStretch(1)
            self.rows.addLayout(line)
            if r["path"] in self._open:
                d = (now.get("diffs") or {}).get(r["path"], "")
                self.rows.addWidget(CodeBox(None, diff_html(d), d, 300) if d.strip() else label("Gösterilecek yazı yok.", 13, P.DIM))
        if now.get("log"):
            self.rows.addSpacing(10)
            self.rows.addWidget(label("Son kayıtlar", 13, P.DIM))
            for h, said, at in now["log"]:
                line = QHBoxLayout()
                line.addWidget(label(shorten(said, font(13), 330), 13, P.TEXT), 1)
                line.addWidget(label(f"{at}  {h}", 12, P.DIM))
                self.rows.addLayout(line)
        self.rows.addStretch(1)

    def _flip(self, path: str) -> None:
        self._open ^= {path}
        self.look()

    def _commit(self) -> None:
        words = " ".join(self.words.text().split())
        if not words or not any(r["staged"] for r in self.now.get("files", [])):
            self.view.tell("Önce dosyaları seç ve ne değiştiğini yaz.")
            return
        self.words.clear()
        self._do(lambda: self.repo.commit(words), "Kaydedildi.")

    def _send(self) -> None:
        if not self.now:                                     # pressed before git has answered
            self.view.tell("Depo daha okunuyor; bir an sonra yeniden bas.")
            return
        n = self.now.get("ahead", 0)
        what = f"{self.now['branch']} dalı" + (f" ({n} kayıt)" if n else "")
        if QMessageBox.question(self, "GitHub'a gönder", f"{what} GitHub'a gönderilsin mi?") == QMessageBox.StandardButton.Yes:
            branch, first = self.now["branch"], not self.now["remote"]
            self._do(lambda: self.repo.send(branch, first), "Gönderildi.")

    def _branches(self) -> None:
        def show(names, why):
            if why:
                return self.view.tell(why)
            m = menu(self)
            for n in names[:30]:
                a = m.addAction(n + ("  ✓" if n == self.now.get("branch") else ""))
                a.triggered.connect(lambda _c, n=n: self._do(lambda: self.repo.switch(n), f"{n} dalındasın."))
            m.addSeparator()
            m.addAction("Yeni dal…").triggered.connect(self._new_branch)
            m.exec(self.branch_btn.mapToGlobal(self.branch_btn.rect().bottomLeft()))
        self._beside(lambda: self.repo.branches(), show)

    def _new_branch(self) -> None:
        name, ok = QInputDialog.getText(self, "Yeni dal", "Adı (örn. yeni-galeri)")
        name = re.sub(r"\s+", "-", name.strip())
        if ok and name:
            self._do(lambda: self.repo.switch(name, True), f"{name} dalı açıldı.")

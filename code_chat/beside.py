"""The code under the design: the files the page is made of, alive in the same editor as Ctrl+E. What the user types is saved by itself and the
page above follows; what the agent writes appears here. Also the script with which the user points at a place in the page.
"""
from __future__ import annotations

import re
from pathlib import Path

from PyQt6.QtCore import QEventLoop, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication, QVBoxLayout, QWidget

from code_chat import studio, workbench
from core.swallowed import note as _swallowed

MOST = 12
_USES = re.compile(r"""(?:src|href)\s*=\s*["']([^"'#?]+)|@import\s+(?:url\()?["']?([^"')]+)|\bfrom\s+["'](\.[^"']+)|\bimport\s+["'](\.[^"']+)""", re.I)


def parts(folder: Path, page: str) -> list[str]:
    """The page and the project's own style and script files it is made of, the page first."""
    folder, out, todo = Path(folder).resolve(), [], [page]
    while todo and len(out) < MOST:
        rel = todo.pop(0)
        p = (folder / rel).resolve()
        if rel in out or folder not in p.parents or not p.is_file() or p.suffix.lower() not in (".html", ".htm", ".css", ".js", ".mjs", ".svg") or rel != page and p.suffix.lower() in studio.PAGES:
            continue
        out.append(rel)
        try:
            text = p.read_text(encoding="utf-8", errors="replace")[:400_000]
        except OSError as exc:
            _swallowed(exc)
            continue
        for m in _USES.finditer(text):
            use = next(g for g in m.groups() if g)
            if "://" not in use and not use.startswith(("//", "data:", "mailto:", "tel:")):
                try:
                    todo.append(((folder / use.lstrip("/")) if use.startswith("/") else p.parent / use).resolve().relative_to(folder).as_posix())
                except (ValueError, OSError):
                    continue
    return out


class CodeSide(QWidget):
    saved, told = pyqtSignal(), pyqtSignal(str)
    ai = pyqtSignal(dict)                                     # the same words the big editor sends: a selection and what to do with it

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings, self.desk, self.open, self.dirty = settings, None, [], set()
        self.page = workbench.Page("editor", self)
        self.page.heard.connect(self._said)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.page)
        self.wear()

    def wear(self) -> None:
        s = self.settings
        self.page.run("ide.wear", workbench._look() | {"size": f"{max(11, s['editor_size'] - 1)}px"}, {"light": workbench._light(), "autosave": True, "minimap": False, "wrap": s["wrap"]})

    def show_files(self, folder: Path, rels: list[str], now: str = "") -> None:
        if self.desk is None or self.desk.folder != Path(folder).resolve():
            self.leave()
            self.desk = workbench.Desk(folder)
        for rel in rels:
            if rel not in self.open:
                try:
                    text, sure = self.desk.read(rel)
                except OSError as exc:
                    _swallowed(exc)
                    continue
                self.open.append(rel)
                self.page.run("ide.open", {"path": rel, "text": text, "readonly": not sure})
        now = now if now in self.open else rels[0] if rels and rels[0] in self.open else ""
        if now:
            self.page.run("ide.open", {"path": now, "text": ""})

    def go(self, rel: str, line: int = 0) -> None:
        if rel in self.open:
            self.page.run("ide.open", {"path": rel, "text": "", "line": line})

    def follow(self) -> None:
        """The files on the disk changed: the tabs too, unless the user is in the middle of writing in one."""
        for rel in self.open if self.desk else []:
            if self.desk.moved(rel):
                old = self.desk.known.get(rel)
                try:
                    text, _sure = self.desk.read(rel)
                except OSError as exc:
                    _swallowed(exc)
                    continue
                if rel in self.dirty:
                    self.desk.known[rel] = old
                self.page.run("ide.refresh", rel, text)

    def leave(self) -> None:
        if self.dirty and self.desk is not None:             # the last letters are written into their own folder before another one is opened
            self.page.run("ide.saveAll")
            wait, end = QEventLoop(), QTimer()
            end.setSingleShot(True)
            end.timeout.connect(wait.quit)
            look = QTimer()
            look.timeout.connect(lambda: self.dirty or wait.quit())
            end.start(1500)
            look.start(20)
            wait.exec()
            if self.dirty:
                self.told.emit("Şunlar kaydedilemedi: " + ", ".join(sorted(self.dirty)))
        self.desk, self.open, self.dirty = None, [], set()
        self.page.run("ide.reset")

    def _said(self, what: str, d) -> None:
        if what == "copy":
            QApplication.clipboard().setText(d["text"])
        elif what == "paste":
            self.page.run("ide.paste", QApplication.clipboard().text().replace("\r\n", "\n"))
        elif self.desk is None or what == "ready":
            return
        elif what == "save":
            why = self.desk.write(d["path"], d["text"], d.get("force", False))
            self.page.run("ide.saved", d["path"], why)
            if not why:
                self.dirty.discard(d["path"])
                self.saved.emit()
            elif why != "stale":
                self.told.emit(f"{d['path']} kaydedilemedi: {why}")
        elif what == "reload":
            try:
                self.page.run("ide.take", d["path"], self.desk.read(d["path"])[0])
            except OSError as exc:
                self.told.emit(str(exc))
        elif what == "dirty":
            (self.dirty.add if d["dirty"] else self.dirty.discard)(d["path"])
        elif what == "tabs":
            self.open = [t["path"] for t in d["open"]]
        elif what == "close":                                 # everything here is saved by itself; an unsaved rest is saved first
            self.page.run("ide.save")
            QTimer.singleShot(300, lambda: self.page.run("ide.close", d["path"], True))
        elif what == "ai":
            self.page.run("ide.save")
            self.ai.emit(d)


# Runs in a world of its own inside the page: the page's scripts neither see it nor can speak in its place.
POINT = r"""(() => {
  if (window.__kod) return;
  const k = window.__kod = {got: null}, box = document.createElement('div');
  box.style.cssText = 'position:fixed;z-index:2147483647;pointer-events:none;border:2px solid #6cb6d9;background:rgba(108,182,217,.18);border-radius:4px;display:none';
  document.documentElement.appendChild(box);
  const name = e => {
    const out = [];
    for (let n = e; n && n.nodeType === 1 && out.length < 5; n = n.parentElement) {
      if (n.id) { out.unshift('#' + CSS.escape(n.id)); break; }
      const same = n.parentElement ? [...n.parentElement.children].filter(c => c.tagName === n.tagName) : [];
      out.unshift(n.tagName.toLowerCase() + (typeof n.className === 'string' && n.className.trim() ? '.' + CSS.escape(n.className.trim().split(/\s+/)[0]) : '') + (same.length > 1 ? `:nth-of-type(${same.indexOf(n) + 1})` : ''));
      if (n.tagName === 'BODY') break;
    }
    return out.join(' > ');
  };
  const place = e => { const r = e.getBoundingClientRect(); Object.assign(box.style, {display: 'block', left: r.left + 'px', top: r.top + 'px', width: r.width + 'px', height: r.height + 'px'}); return r; };
  k.move = ev => { const e = document.elementFromPoint(ev.clientX, ev.clientY); if (e) place(e); };
  k.stop = ev => { ev.preventDefault(); ev.stopImmediatePropagation(); };
  k.click = ev => {
    k.stop(ev);
    const e = document.elementFromPoint(ev.clientX, ev.clientY); if (!e) return;
    const r = place(e), copy = e.cloneNode(true);
    k.got = {name: name(e), tag: e.tagName.toLowerCase(), text: (e.innerText || e.alt || e.value || '').trim().slice(0, 120), html: copy.outerHTML.replace(/\s+/g, ' ').slice(0, 700),
             x: Math.round(100 * (ev.clientX - r.left) / (r.width || 1)), y: Math.round(100 * (ev.clientY - r.top) / (r.height || 1)), w: Math.round(r.width), h: Math.round(r.height)};
    k.quiet();
  };
  const kinds = ['pointerdown', 'pointerup', 'mousedown', 'mouseup', 'touchstart', 'touchend'];
  k.quiet = () => { removeEventListener('mousemove', k.move, true); removeEventListener('click', k.click, true); kinds.forEach(n => removeEventListener(n, k.stop, true)); };
  k.off = () => { k.quiet(); box.remove(); delete window.__kod; };
  addEventListener('mousemove', k.move, true); addEventListener('click', k.click, true); kinds.forEach(n => addEventListener(n, k.stop, {capture: true, passive: false}));
})()"""


def words(page: str, got: dict, wish: str) -> str:
    """The message that goes to the agent when the user has pointed at something."""
    where = f"`{str(got.get('name', ''))[:300]}`" + (f" (yazısı: “{got['text']}”)" if got.get("text") else "")
    if got.get("tag") == "canvas":
        where += f", çizim alanının soldan %{got.get('x')}, üstten %{got.get('y')} noktası"
    html = str(got.get("html", "")).replace("```", "ʼʼʼ")
    return f"{wish.strip()}\n\n{('@' + page + ' içinde ') if page else 'Uygulamada '}gösterdiğim yer: {where}\n```html\n{html}\n```"


__all__ = ["CodeSide", "POINT", "parts", "words"]

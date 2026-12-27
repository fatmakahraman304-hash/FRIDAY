"""Çizimler: the projects FRIDAY has drawn (FRIDAY/Mimari), newest first, with their sheets to look through and open."""
from __future__ import annotations

import json
import re
from pathlib import Path

from PyQt6.QtCore import QSize, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from core import turkish
from gui.style import btn_css, px_font, scroll_css
from gui.theme import C

KINDS = (("PDF paftası", "07_Sunum", (".pdf",)), ("AutoCAD", "03_AutoCAD", (".dwg", ".dxf")), ("Revit", "04_Revit", (".ifc",)),
         ("SketchUp", "05_SketchUp", (".skp", ".rb")))


def newest(folder: Path, part: str, endings) -> Path | None:
    """The latest file of this kind in the project; the first ending wins when both are there."""
    for ending in endings:
        found = [p for p in (folder / part).glob("*") if p.suffix.lower() == ending]
        if found:
            return max(found, key=lambda p: p.stat().st_mtime)
    return None


def sheets(folder: Path) -> list[Path]:
    """The pictures of the latest version only, in sheet order."""
    pictures = sorted((folder / "07_Sunum").glob("*.png"))
    last = max((m.group(1) for p in pictures if (m := re.search(r"_v(\d+)_", p.name))), default="")
    return [p for p in pictures if f"_v{last}_" in p.name] if last else pictures


def title(folder: Path) -> tuple[str, str]:
    """(name, date) of a project."""
    try:
        name = str(json.loads((folder / "plan.json").read_text(encoding="utf-8")).get("name") or "").strip()
    except (OSError, ValueError, AttributeError):
        name = ""
    stamp = re.match(r"(\d{4})(\d{2})(\d{2})-\d{4,6}-(.*)", folder.name)
    if not name:
        name = (stamp.group(4) if stamp else folder.name).replace("-", " ")
    return name[:1].replace("i", "İ").upper() + name[1:], f"{stamp[3]}.{stamp[2]}.{stamp[1]}" if stamp else ""


def sheet_name(path: Path) -> str:
    words = re.sub(r"^.*_v\d+_\d+-", "", path.stem).replace("-", " ")
    return turkish.upper(words[:1]) + words[1:]


class Sheet(QWidget):
    """One drawing, as large as the room allows, on white paper. A click opens it over the whole window."""

    clicked = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.picture = QPixmap()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(200, 160)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Büyütmek için tıkla")

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()) and not self.picture.isNull():
            self.clicked.emit()

    def show_file(self, path: Path | None) -> None:
        self.picture = QPixmap(str(path)) if path else QPixmap()
        self.update()

    def paintEvent(self, _):
        if self.picture.isNull():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        dpr = self.devicePixelRatioF()
        fit = self.picture.scaled(self.size() * dpr, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        fit.setDevicePixelRatio(dpr)
        p.drawPixmap(round((self.width() - fit.width() / dpr) / 2), round((self.height() - fit.height() / dpr) / 2), fit)


class DrawingsPage(QWidget):
    back_requested = pyqtSignal()
    wanted = pyqtSignal(str)                 # the beginning of a request, to be finished in the conversation

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 8, 14, 10)
        root.setSpacing(14)
        head = QHBoxLayout()
        self.heading = QLabel("Çizimler")
        self.heading.setFont(px_font(26, QFont.Weight.Light))
        self.heading.setStyleSheet(f"color: {C.TEXT};")
        head.addWidget(self.heading, 1)
        new = self._button("Yeni çizim iste", lambda: self.wanted.emit("Bana şunu çiz: "), "primary")
        close = self._button("Kapat", self.back_requested.emit)
        head.addWidget(new)
        head.addWidget(close)
        root.addLayout(head)

        body = QHBoxLayout()
        body.setSpacing(16)
        self.projects = QListWidget()
        self.projects.setFixedWidth(230)
        self.projects.setWordWrap(True)
        self.projects.setAccessibleName("Projeler")
        body.addWidget(self.projects)
        right = QVBoxLayout()
        right.setSpacing(10)
        self.sheet = Sheet()
        self.sheet.clicked.connect(self.enlarge)
        right.addWidget(self.sheet, 1)
        self.empty = QLabel("Henüz çizilmiş bir proje yok. “Yeni çizim iste”ye bas ve ne istediğini yaz ya da söyle; "
                            "bitince paftaları burada görürsün.")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setFont(px_font(15))
        self.empty.setStyleSheet(f"color: {C.TEXT_MED};")
        right.addWidget(self.empty, 1)
        self.strip = QListWidget()
        self.strip.setFlow(QListWidget.Flow.LeftToRight)
        self.strip.setIconSize(QSize(104, 74))
        self.strip.setFixedHeight(104)
        self.strip.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.strip.setAccessibleName("Paftalar")
        right.addWidget(self.strip)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.openers = {}
        for name, part, endings in KINDS:
            b = self._button(name, lambda _=False, a=part, e=endings: self._open(newest(self.folder, a, e)))
            self.openers[name] = b
            row.addWidget(b)
        self.folder_btn = self._button("Klasörü aç", lambda: self._open(self.folder))
        row.addWidget(self.folder_btn)
        row.addStretch(1)
        self.change_btn = self._button("Değişiklik iste", lambda: self.wanted.emit(f"{title(self.folder)[0]} projesinde şunu değiştir: "))
        row.addWidget(self.change_btn)
        right.addLayout(row)
        body.addLayout(right, 1)
        root.addLayout(body, 1)
        look = f"""QListWidget {{ background: transparent; border: none; color: {C.TEXT}; outline: none; }}
            QListWidget::item {{ padding: 10px; border-left: 2px solid transparent; }}
            QListWidget::item:hover {{ background: {C.PANEL2}; }}
            QListWidget::item:selected {{ background: {C.PRI_GHO}; color: {C.WHITE}; border-left: 2px solid {C.PRI}; }}"""
        self.projects.setStyleSheet(look + scroll_css())
        self.strip.setStyleSheet(look.replace("padding: 10px; border-left", "padding: 3px; border-bottom").replace("border-left: 2px solid", "border-bottom: 2px solid") + scroll_css())
        self.folder: Path | None = None
        self.projects.currentItemChanged.connect(self._pick)
        self.strip.itemDoubleClicked.connect(lambda _item: self.enlarge())
        self.strip.currentItemChanged.connect(lambda item, _old: self.sheet.show_file(item.data(Qt.ItemDataRole.UserRole) if item else None))

    def _button(self, text: str, slot, kind: str = "dim") -> QPushButton:
        b = QPushButton(text)
        b.setFont(px_font(13, QFont.Weight.DemiBold))
        b.setStyleSheet(btn_css(kind, align="center"))
        b.setMinimumHeight(34)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(slot)
        return b

    def refresh(self) -> None:
        """Read the folder again: a project may have been drawn since."""
        from plugins import architect
        kept = self.folder
        self.projects.blockSignals(True)
        self.projects.clear()
        for folder in reversed(architect.projects()):
            name, date = title(folder)
            item = QListWidgetItem(f"{name}\n{date}" if date else name)
            item.setData(Qt.ItemDataRole.UserRole, folder)
            self.projects.addItem(item)
            if folder == kept:
                self.projects.setCurrentItem(item)
        if self.projects.currentItem() is None and self.projects.count():
            self.projects.setCurrentRow(0)
        self.projects.blockSignals(False)
        self._pick(self.projects.currentItem())

    def _pick(self, item, _old=None) -> None:
        self.folder = item.data(Qt.ItemDataRole.UserRole) if item else None
        some = self.folder is not None
        self.heading.setText(title(self.folder)[0] if some else "Çizimler")
        self.strip.clear()
        pictures = sheets(self.folder) if some else []
        for path in pictures:
            small = QPixmap(str(path)).scaled(208, 148, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            sheet = QListWidgetItem(QIcon(small), "")
            sheet.setData(Qt.ItemDataRole.UserRole, path)
            sheet.setToolTip(sheet_name(path))
            self.strip.addItem(sheet)
        self.empty.setVisible(not some)
        for w in (self.projects, self.sheet, self.strip, self.folder_btn, self.change_btn):
            w.setVisible(some)
        for name, part, endings in KINDS:
            self.openers[name].setVisible(some and newest(self.folder, part, endings) is not None)
        if pictures:
            self.strip.setCurrentRow(0)
        else:
            self.sheet.show_file(None)

    def enlarge(self) -> None:
        """The sheet over the whole window, with the others one key away."""
        from gui.picture_overlay import enlarge
        paths = [self.strip.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.strip.count())]
        if paths:
            enlarge(self, [(p, f"{title(self.folder)[0]}: {sheet_name(p)}") for p in paths], max(0, self.strip.currentRow()))

    def _open(self, path: Path | None) -> None:
        if path is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

"""Eklentiler ve bağlantılar: the window where skills and connections are added, switched and removed."""
from __future__ import annotations

import re
import threading

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                             QScrollArea, QVBoxLayout, QWidget)

from code_chat import extras
from gui.style import px_font, scroll_css
from gui.theme import C


class ExtrasWindow(QDialog):
    linked = pyqtSignal(str, str)                            # name, problem ("" = connected)

    def __init__(self, parent, skills: extras.Skills, project, button, label):
        super().__init__(parent)
        self.skills, self.project, self._button, self._label = skills, project, button, label
        self.setWindowTitle("Eklentiler ve bağlantılar")
        self.setStyleSheet(f"QDialog {{ background: {C.BG}; }} QCheckBox {{ color: {C.TEXT}; spacing: 10px; }}")
        self.resize(720, 640)
        self.linked.connect(self._linked)
        area = QScrollArea()
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidgetResizable(True)
        area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }" + scroll_css())
        body = QWidget()
        self.lay = QVBoxLayout(body)
        self.lay.setContentsMargins(22, 18, 22, 18)
        self.lay.setSpacing(8)
        area.setWidget(body)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(area)
        self.fill()

    def _line(self, *widgets, stretch=0) -> None:
        row = QHBoxLayout()
        row.setSpacing(8)
        for i, w in enumerate(widgets):
            row.addWidget(w, 1 if i == stretch else 0)
        holder = QWidget()
        row.setContentsMargins(0, 0, 0, 0)
        holder.setLayout(row)
        self.lay.addWidget(holder)

    def _wrapped(self, text, px=13, colour=None) -> QLabel:
        w = self._label(text, px, colour or C.TEXT_DIM)
        w.setWordWrap(True)
        return w

    def fill(self) -> None:
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        add, folder = self._button("Dosyadan ekle", "choice", 13, 32), self._button("Klasörden ekle", "choice", 13, 32)
        add.clicked.connect(self._add_file)
        folder.clicked.connect(self._add_folder)
        self._line(self._label("Eklentiler", 17, C.TEXT, True), folder, add)
        self.lay.addWidget(self._wrapped("Ajana bir işi nasıl yapacağını öğreten yönergeler. Claude'un SKILL.md eklentileri de olur. Yazı kutusunda / ile seçilir; "
                                         "ajan uygun gördüğünü kendisi de okur."))
        for s in self.skills.all(self.project):
            box = QCheckBox("/" + s["name"])
            box.setFont(px_font(14))
            box.setChecked(s["on"])
            box.toggled.connect(lambda on, n=s["name"]: self.skills.switch(n, on))
            widgets = [box, self._label(s["where"], 12, C.TEXT_DIM)]
            if s["where"] == "senin":
                gone = self._button("Sil", "dim", 12, 30)
                gone.clicked.connect(lambda _c, n=s["name"]: self._remove_skill(n))
                widgets.append(gone)
            self._line(*widgets)
            about = self._wrapped(s["about"])
            about.setContentsMargins(28, 0, 0, 6)
            self.lay.addWidget(about)
        self.lay.addSpacing(16)
        self.lay.addWidget(self._label("Bağlantılar", 17, C.TEXT, True))
        self.lay.addWidget(self._wrapped("Ajanın kullanabileceği uygulamalar ve MCP sunucuları; FRIDAY'inkiyle aynı liste. Bir şey gönderen ya da değiştiren her araçtan önce sana sorulur."))
        rows = extras.connections()
        for c in rows:
            widgets = [self._label(c["name"], 14, C.TEXT)]
            if c["kind"] == "mcp":
                gone = self._button("Kaldır", "dim", 12, 30)
                gone.clicked.connect(lambda _c, n=c["name"]: self._remove_link(n))
                widgets += [self._label(f"{c['tools']} araç", 12, C.TEXT_DIM), gone]
            else:
                widgets.append(self._label("bağlı", 12, C.GREEN))
            self._line(*widgets)
        if not any(c["kind"] == "app" for c in rows):
            self.lay.addWidget(self._wrapped("Gmail, Notion, GitHub gibi uygulamalar için FRIDAY → Ayarlar'a Composio anahtarını ekle."))
        self.lay.addWidget(self._label("MCP sunucusu ekle", 14, C.TEXT, True))
        self.name, self.where = QLineEdit(), QLineEdit()
        for w, hint in ((self.name, "Kısa ad (ör. dosyalar)"), (self.where, "Komut ya da https adresi (ör. npx -y paket@1.2.3)")):
            w.setPlaceholderText(hint)
            w.setFont(px_font(14))
            w.setFixedHeight(36)
            w.setStyleSheet(f"QLineEdit {{ background: {C.PANEL}; color: {C.TEXT}; border: 1px solid {C.BORDER_A}; border-radius: 10px; padding: 0 12px; }}")
        self.name.setMaximumWidth(190)
        self.go = self._button("Bağla", "primary", 13, 36)
        self.go.setAutoDefault(False)
        self.go.clicked.connect(self._link)
        self._line(self.name, self.where, self.go, stretch=1)
        self.note = self._wrapped("")
        self.lay.addWidget(self.note)
        self.lay.addStretch(1)

    # ── skills ────────────────────────────────────────────────────────────
    def _add(self, source) -> None:
        if not source:
            return
        try:
            self.skills.add(source)
        except (extras.CannotRead, OSError) as exc:
            QMessageBox.information(self, "Eklenti", str(exc))
        self.fill()

    def _add_file(self):
        self._add(QFileDialog.getOpenFileName(self, "Eklenti seç", "", "Eklenti (*.md *.zip *.skill)")[0])

    def _add_folder(self):
        self._add(QFileDialog.getExistingDirectory(self, "İçinde SKILL.md olan klasör"))

    def _remove_skill(self, name):
        if QMessageBox.question(self, "Eklenti", f"/{name} silinsin mi?") == QMessageBox.StandardButton.Yes:
            self.skills.remove(name)
            self.fill()

    # ── connections ───────────────────────────────────────────────────────
    def _remove_link(self, name):
        if QMessageBox.question(self, "Bağlantı", f"{name} kaldırılsın mı? FRIDAY de kullanamaz.") == QMessageBox.StandardButton.Yes:
            from core import mcp_client
            mcp_client.remove(name)
            self.fill()

    def _link(self):
        from core import mcp_client
        name, where = re.sub(r"[^\w-]+", "-", self.name.text().strip().lower()).strip("-")[:40], self.where.text().strip()
        if not name or not where:
            self.note.setText("Bir ad ve komut ya da adres yaz.")
            return
        try:
            words = where.split()
            s = mcp_client.spec(url=where) if where.startswith(("http://", "https://")) else mcp_client.spec(words[0], words[1:])
        except mcp_client.McpError as exc:
            self.note.setText(f"Eklenemedi: {exc}.")
            return
        ask = QMessageBox(QMessageBox.Icon.Warning, "Bağlantı onayı", f"'{name}' eklensin mi?\n\n{mcp_client.shown(s)}\n\n"
                          "Bu, başka birinin yazdığı bir program ya da sitedir; senin yetkilerinle çalışır. Kaynağına güveniyorsan ekle.",
                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self)
        ask.setTextFormat(Qt.TextFormat.PlainText)
        ask.setDefaultButton(QMessageBox.StandardButton.No)
        if ask.exec() != QMessageBox.StandardButton.Yes:
            return
        self.go.setEnabled(False)
        self.note.setText("Bağlanıyor… İlk seferde indirme sürebilir.")

        def work():
            try:
                mcp_client.approve(name, s)
                problem = ""
            except Exception as exc:                         # noqa: BLE001 - said in the window
                problem = str(exc)[:300] or type(exc).__name__
            try:
                self.linked.emit(name, problem)
            except RuntimeError:                             # the window was closed meanwhile
                print(f"[KodAjani] {name}: {problem or 'bağlandı'}")
        threading.Thread(target=work, daemon=True, name="kod-baglanti").start()

    def _linked(self, name, problem):
        self.go.setEnabled(True)
        if problem:
            self.note.setText(f"{name} bağlanamadı: {problem}")
        else:
            self.fill()
            self.note.setText(f"{name} bağlandı.")



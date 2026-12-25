"""Modeller, eklentiler, bağlantılar: the window where the coding models' key, skills and connections are set."""
from __future__ import annotations

import re
import threading

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                             QVBoxLayout, QWidget)

from code_chat import extras
from code_chat.look import P, button, font, label, plain_scroll


class ExtrasWindow(QDialog):
    linked = pyqtSignal(str, str)                            # name, problem ("" = connected)
    models = pyqtSignal(list, str)                           # what the ladder is now, problem
    changed = pyqtSignal()                                   # the key changed: the list under the box is asked again

    def __init__(self, parent, skills: extras.Skills, project, names=()):
        super().__init__(parent)
        self.skills, self.project, self.names = skills, project, list(names)
        self.setWindowTitle("Modeller, eklentiler, bağlantılar")
        self.setStyleSheet(f"QDialog {{ background: {P.PAGE}; }} QCheckBox {{ color: {P.TEXT}; spacing: 10px; }} QCheckBox::indicator {{ width: 14px; height: 14px; border-radius: 4px; border: 1px solid {P.DIM}; }} "
                           f"QCheckBox::indicator:checked {{ background: {P.ACCENT}; border-color: {P.ACCENT}; }}")
        self.resize(720, 640)
        self.linked.connect(self._linked)
        self.models.connect(self._models)
        body = QWidget()
        self.lay = QVBoxLayout(body)
        self.lay.setContentsMargins(22, 18, 22, 18)
        self.lay.setSpacing(8)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(plain_scroll(body))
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
        w = label(text, px, colour or P.DIM)
        w.setWordWrap(True)
        return w

    def fill(self) -> None:
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        self.lay.addWidget(label("Modeller", 17, P.TEXT, 500))
        self.ladder = self._wrapped(self._ladder())
        self.lay.addWidget(self.ladder)
        self.key = self._field("NVIDIA Build anahtarı (nvapi-…), build.nvidia.com'da ücretsiz")
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.save = button("Kaydet", "main", 14, 36)
        self.save.setAutoDefault(False)
        self.save.clicked.connect(self._save_key)
        self._line(self.key, self.save)
        self.lay.addWidget(self._wrapped("Gemini, FreeLLMAPI ve diğer ücretsiz anahtarlar FRIDAY → Ayarlar'da kayıtlıysa kendiliğinden kullanılır."))
        self.lay.addSpacing(16)
        add, folder = button("Dosyadan ekle", "plain", 14, 32), button("Klasörden ekle", "plain", 14, 32)
        add.clicked.connect(self._add_file)
        folder.clicked.connect(self._add_folder)
        self._line(label("Eklentiler", 17, P.TEXT, 500), folder, add)
        self.lay.addWidget(self._wrapped("Ajana bir işi nasıl yapacağını öğreten yönergeler. Claude'un SKILL.md eklentileri de olur. Yazı kutusunda / ile seçilir; "
                                         "ajan uygun gördüğünü kendisi de okur."))
        for s in self.skills.all(self.project):
            box = QCheckBox("/" + s["name"])
            box.setFont(font(14))
            box.setChecked(s["on"])
            box.toggled.connect(lambda on, n=s["name"]: self.skills.switch(n, on))
            widgets = [box, label(s["where"], 12, P.DIM)]
            if s["where"] == "senin":
                gone = button("Sil", "quiet", 14, 30)
                gone.clicked.connect(lambda _c, n=s["name"]: self._remove_skill(n))
                widgets.append(gone)
            self._line(*widgets)
            about = self._wrapped(s["about"])
            about.setContentsMargins(28, 0, 0, 6)
            self.lay.addWidget(about)
        self.lay.addSpacing(16)
        self.lay.addWidget(label("Bağlantılar", 17, P.TEXT, 500))
        self.lay.addWidget(self._wrapped("Ajanın kullanabileceği uygulamalar ve MCP sunucuları; FRIDAY'inkiyle aynı liste. Bir şey gönderen ya da değiştiren her araçtan önce sana sorulur."))
        rows = extras.connections()
        for c in rows:
            widgets = [label(c["name"], 14, P.TEXT)]
            if c["kind"] == "mcp":
                gone = button("Kaldır", "quiet", 14, 30)
                gone.clicked.connect(lambda _c, n=c["name"]: self._remove_link(n))
                widgets += [label(f"{c['tools']} araç", 12, P.DIM), gone]
            else:
                widgets.append(label("bağlı", 12, P.GREEN))
            self._line(*widgets)
        if not any(c["kind"] == "app" for c in rows):
            self.lay.addWidget(self._wrapped("Gmail, Notion, GitHub gibi uygulamalar için FRIDAY → Ayarlar'a Composio anahtarını ekle."))
        self.lay.addWidget(label("MCP sunucusu ekle", 14, P.TEXT, 500))
        self.name, self.where = self._field("Kısa ad (ör. dosyalar)"), self._field("Komut ya da https adresi (ör. npx -y paket@1.2.3)")
        self.name.setMaximumWidth(190)
        self.go = button("Bağla", "main", 14, 36)
        self.go.setAutoDefault(False)
        self.go.clicked.connect(self._link)
        self._line(self.name, self.where, self.go, stretch=1)
        self.note = self._wrapped("")
        self.lay.addWidget(self.note)
        self.lay.addStretch(1)

    @staticmethod
    def _field(hint) -> QLineEdit:
        w = QLineEdit()
        w.setPlaceholderText(hint)
        w.setFont(font(14))
        w.setFixedHeight(36)
        w.setStyleSheet(f"QLineEdit {{ background: {P.RAISED}; color: {P.TEXT}; border: 1px solid {P.LINE}; border-radius: 10px; padding: 0 12px; }}")
        return w

    # ── models ────────────────────────────────────────────────────────────
    def _ladder(self) -> str:
        return ("Otomatikte sıra: " + " → ".join(self.names[:6]) + (f" ve {len(self.names) - 6} yedek" if len(self.names) > 6 else "") + ". Biri yanıt vermezse "
                "sıradaki sürdürür; yazı kutusunun altından birini kendin de seçebilirsin.") if self.names else "Henüz kullanılabilir model yok; ücretsiz bir anahtar ekle."

    def _save_key(self):
        key = self.key.text().strip()
        if not key.startswith("nvapi-") or len(key) < 20:
            self.ladder.setText("Bu bir NVIDIA anahtarına benzemiyor; nvapi- ile başlar.")
            return
        from memory.config_manager import save_plugin_config
        try:
            save_plugin_config("coding", {"nvidia_key": key})
        except Exception as exc:                             # noqa: BLE001 - a locked settings file, said in the window
            self.ladder.setText(f"Kaydedilemedi: {str(exc)[:200]}")
            return
        self.key.clear()
        self.save.setEnabled(False)
        self.ladder.setText("Kaydedildi, modeller deneniyor…")

        def work():
            try:
                from core import nvidia_account
                found, problem = nvidia_account.available_models(key, refresh=True), ""
            except Exception as exc:                         # noqa: BLE001
                found, problem = [], str(exc)[:200]
            try:
                self.models.emit([f"NVIDIA ({m})" for m in found], problem)
            except RuntimeError:                             # the window was closed meanwhile
                print("[KodAjani] NVIDIA modelleri okundu")
        threading.Thread(target=work, daemon=True, name="kod-anahtari").start()

    def _models(self, names, problem):
        self.save.setEnabled(True)
        self.names = names + [n for n in self.names if not n.startswith("NVIDIA")]
        self.ladder.setText(f"Anahtar kaydedildi ama modeller okunamadı: {problem}" if problem or not names else self._ladder())
        self.changed.emit()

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



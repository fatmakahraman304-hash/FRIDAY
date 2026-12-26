"""Ayarlar: every switch FRIDAY has and every panel that can be opened, by category."""
from core.swallowed import note as _swallowed
from PyQt6.QtCore import Qt, QTimer, QRectF, pyqtSignal
from PyQt6.QtGui import QFont, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (QAbstractButton, QComboBox, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QScrollArea, QWidget, QStackedWidget, QFrame)
from core import look
from gui.theme import C, core_kind, qcol
from gui.style import chamfer, px_font, with_alpha


class Toggle(QAbstractButton):
    """A switch in the window's own shape: a cut plate with a cut thumb. Click it or drag it."""

    def __init__(self, title):
        super().__init__()
        self.setCheckable(True)
        self.setFixedSize(52, 28)
        self.setAccessibleName(title)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._start = None

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        p.setPen(QPen(qcol(C.WHITE if self.hasFocus() else C.PRI if on else C.BORDER_B), 1.2))
        p.setBrush(with_alpha(C.PRI, .22) if on else qcol(C.DARK))
        p.drawPolygon(chamfer(QRectF(1, 2, 50, 24), 7))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcol(C.PRI if on else C.TEXT_DIM))
        p.drawPolygon(chamfer(QRectF(28 if on else 6, 7, 18, 14), 4))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._start = event.position().x()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self._start is not None and abs(event.position().x() - self._start) > 5:
            self.setDown(False)
            self.setChecked(event.position().x() > self._start)
            self.clicked.emit(self.isChecked())
        else:
            super().mouseReleaseEvent(event)
        self._start = None


class CoreTile(QAbstractButton):
    """One of the three cores to choose from, drawn by the core's own painter in its own colours."""

    def __init__(self, kind):
        super().__init__()
        self.kind, self._picture = kind, None
        self.setCheckable(True)
        self.setAccessibleName(f'Çekirdek: {look.NAMES[kind]}')
        self.setToolTip(look.ABOUT[kind])
        self.setMinimumSize(120, 176)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        from gui.reactor import FRAME, ArcReactor
        W, H = self.width(), self.height()
        own = look.WINDOW[self.kind]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        lit = self.isChecked()
        p.setPen(QPen(qcol(own['PRI'] if lit or self.hasFocus() or self.underMouse() else C.BORDER), 2 if lit else 1.2))
        p.setBrush(qcol(own['BG']))
        p.drawPolygon(chamfer(QRectF(1, 1, W - 2, H - 2), 16))
        side = min(W - 20, H - 44)
        if self._picture is None or self._picture.width() != round(side * self.devicePixelRatioF()):
            dpr = self.devicePixelRatioF()
            self._picture = QPixmap(round(side * dpr), round(side * dpr))
            self._picture.setDevicePixelRatio(dpr)
            self._picture.fill(Qt.GlobalColor.transparent)
            core = ArcReactor(self.kind)
            core.born, core.cpu, core.ram = 1.0, .4, .6
            core.step(.05, False, False, False, state='IDLE')
            q = QPainter(self._picture)
            core.paint(q, side / 2, side / 2, side / 2 / FRAME)
            q.end()
        p.drawPixmap(round((W - side) / 2), 8, self._picture)
        p.setFont(px_font(14, QFont.Weight.DemiBold))
        p.setPen(qcol(own['PRI'] if lit else C.TEXT))
        p.drawText(QRectF(0, H - 34, W, 24), Qt.AlignmentFlag.AlignCenter, look.NAMES[self.kind])


class SettingsPage(QWidget):
    """Ayarlar: the categories in a column at the left, the chosen one at the right. A page of the window like
    every other one, so it stands on the same plate and the core stays in sight while its colours change."""

    back_requested = pyqtSignal()

    def __init__(self, owner):
        super().__init__(owner)
        from memory import config_manager as cfg
        self.setFont(px_font(14))
        self.setObjectName('settings')
        self.setStyleSheet(f'''
            QLineEdit, QPlainTextEdit {{ background: {C.DARK}; color: {C.TEXT}; border: 1px solid {C.BORDER}; padding: 8px; }}
            QLineEdit:focus, QPlainTextEdit:focus {{ border-color: {C.PRI}; }}
            QCheckBox {{ color: {C.TEXT}; }}
            QLabel {{ color: {C.TEXT}; background: transparent; }}
            QWidget#body, QScrollArea, QStackedWidget {{ background: transparent; border: none; }}
            QFrame#card {{ background: transparent; border: none; border-top: 1px solid {C.BORDER}; }}
            QPushButton {{ color: {C.TEXT}; background: {C.PANEL2}; border: 1px solid {C.BORDER}; border-radius: 3px; padding: 8px 14px; }}
            QPushButton:hover, QPushButton:focus {{ border-color: {C.PRI}; color: {C.WHITE}; }}
            QPushButton#category {{ text-align: left; border: none; border-left: 2px solid transparent; border-radius: 0; background: transparent; padding: 11px 14px; color: {C.TEXT_MED}; }}
            QPushButton#category:hover {{ color: {C.WHITE}; background: {C.PANEL2}; }}
            QPushButton#category:checked {{ background: {C.PRI_GHO}; color: {C.WHITE}; border-left: 2px solid {C.PRI}; }}
            QComboBox {{ color: {C.TEXT}; background: {C.PANEL2}; border: 1px solid {C.BORDER}; border-radius: 3px; padding: 7px 12px; }}
            QComboBox QAbstractItemView {{ color: {C.TEXT}; background: {C.PANEL2}; selection-background-color: {C.PRI_GHO}; }}
            QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px; }}
            QScrollBar::handle:vertical {{ background: {C.BORDER_B}; border-radius: 3px; min-height: 25px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        ''')
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 8, 14, 8)
        root.setSpacing(14)
        top = QHBoxLayout()
        title = QLabel('Ayarlar')
        title.setFont(px_font(26, QFont.Weight.Light))
        top.addWidget(title)
        top.addStretch()
        close = QPushButton('Kapat')
        close.clicked.connect(self.back_requested)
        top.addWidget(close)
        root.addLayout(top)
        content = QHBoxLayout()
        content.setSpacing(22)
        nav = QWidget()
        nav.setFixedWidth(180)
        navigation = QVBoxLayout(nav)
        navigation.setContentsMargins(0, 0, 0, 0)
        navigation.setSpacing(2)
        content.addWidget(nav)
        self.stack = QStackedWidget()
        content.addWidget(self.stack, 1)
        root.addLayout(content, 1)
        self.syncs, self.categories = [], []

        def page(name, subtitle):
            index = self.stack.count()
            button = QPushButton(name)
            button.setObjectName('category')
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.categories.append(button)
            navigation.addWidget(button)
            def select():
                self.stack.setCurrentIndex(index)
                for b in self.categories:
                    b.setChecked(b is button)
            button.clicked.connect(select)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            body = QWidget()
            body.setObjectName('body')
            rows = QVBoxLayout(body)
            rows.setContentsMargins(0, 0, 12, 12)
            rows.setSpacing(0)
            sub = QLabel(subtitle)
            sub.setWordWrap(True)
            sub.setFont(px_font(14))
            sub.setStyleSheet(f'color: {C.TEXT_MED}; padding: 8px 0 16px 0;')
            rows.addWidget(sub)
            rows.addStretch()
            scroll.setWidget(body)
            scroll.viewport().setAutoFillBackground(False)
            self.stack.addWidget(scroll)
            return rows

        def card(rows, title, detail, stacked=False):
            frame = QFrame()
            frame.setObjectName('card')
            row = QVBoxLayout(frame) if stacked else QHBoxLayout(frame)
            row.setContentsMargins(0, 14, 0, 14)
            row.setSpacing(14)
            text = QVBoxLayout()
            text.setSpacing(4)
            title_lbl = QLabel(title)
            title_lbl.setFont(px_font(15, QFont.Weight.Medium))
            text.addWidget(title_lbl)
            description = QLabel(detail)
            description.setWordWrap(True)
            description.setFont(px_font(13))
            description.setStyleSheet(f'color: {C.TEXT_DIM};')
            text.addWidget(description)
            row.addLayout(text, 1)
            rows.insertWidget(rows.count()-1, frame)
            return row

        def switch(rows, title, detail, getter, action, feedback=None):
            row = card(rows, title, detail)
            control = Toggle(title)
            state = QLabel()
            state.setFont(px_font(12))
            row.addWidget(state)
            row.addWidget(control)
            def sync():
                if control.isDown():
                    return
                value = bool(getter())
                control.setChecked(value)
                busy, message = feedback() if feedback else (False, "")
                # A missing or not-yet-initialised feedback field must not make
                # settings crash while the wake-word controls are being built.
                busy = busy if isinstance(busy, bool) else False
                message = message if isinstance(message, str) else ""
                control.setEnabled(not busy)
                state.setWordWrap(bool(message))
                state.setText(message or ('Açık' if value else 'Kapalı'))
                state.setStyleSheet(f'color: {C.PRI if value else C.TEXT_DIM};')
            def change(value):
                if bool(value) != bool(getter()):
                    action()
                sync()
            control.clicked.connect(change)
            self.syncs.append(sync)
            sync()

        def action(rows, title, detail, callback, label='Aç'):
            button = QPushButton(label)
            button.setAccessibleName(title)
            button.setMinimumWidth(84)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda: callback())
            card(rows, title, detail).addWidget(button)

        general = page('Genel', 'Başlangıç ve günlük kullanım tercihlerin.')
        update_row = card(general, 'FRIDAY güncellemesi', 'GitHub’daki yeni sürümü kontrol et ve yükle.')
        update_row.addWidget(owner._build_update_button())
        name_row = card(general, 'Sana nasıl hitap edeyim?', 'Boş bırakırsan “patron” derim.')
        name_edit = QLineEdit(cfg.get_user_name())
        name_edit.setPlaceholderText('patron')
        name_edit.setAccessibleName('Hitap')
        name_edit.setMaximumWidth(180)
        name_edit.editingFinished.connect(
            lambda: name_edit.text().strip() != cfg.get_user_name() and owner._save_user_name(name_edit.text()))
        name_row.addWidget(name_edit)
        switch(general, 'Windows ile başlat', 'Bilgisayar açıldığında FRIDAY hazır olsun.', owner._check_autostart, owner._toggle_autostart)
        switch(general, 'Günlük özet', 'Günlük bilgilendirme rutinini etkinleştir.', cfg.get_brief_enabled, owner._toggle_brief)
        action(general, 'Masaüstü kısayolu', 'FRIDAY’a masaüstünden hızlı eriş.', owner._create_desktop_shortcut, 'Oluştur')
        action(general, 'İlk kurulum', 'Gemini anahtarını ve bilgisayar türünü yeniden gir; diğer ayarlar yerinde kalır.', owner._show_setup)
        voice = page('Ses ve mikrofon', 'Dinleme şeklini ve ses cihazlarını yönet.')
        switch(voice, 'Uyandırma kelimesi', '“Hey FRIDAY” diyerek uyandır. İlk kullanımda çevrimdışı ses modeli indirilir.', lambda: owner._wake_state().get('enabled', False), owner._toggle_wake_word,
               feedback=lambda: (owner._wake_busy, owner._wake_feedback))
        switch(voice, 'Basılı tutarak konuş', 'Yalnızca konuşma tuşunu basılı tutarken dinle.', cfg.get_push_to_talk_enabled, owner._toggle_ptt)
        action(voice, 'Ses cihazları', 'Mikrofon ve hoparlör seçimini değiştir.', owner._open_audio_devices)
        action(voice, 'Uyut / uyandır', 'Geçerli dinleme durumunu değiştir.', owner._tap_wake_manual, 'Değiştir')
        action(voice, 'Mikrofon', 'Mikrofonu aç ya da kapat. Kısayolu: F4.', owner._toggle_mute, 'Değiştir')
        looks = page('Görünüm', 'Hangi çekirdeği seçersen düğmeler, paneller ve hologram onun rengine geçer.')
        tiles = QWidget()
        tile_row = QHBoxLayout(tiles)
        tile_row.setContentsMargins(0, 0, 0, 18)
        tile_row.setSpacing(12)
        self.core_tiles = [CoreTile(kind) for kind in look.NAMES]
        def pick(kind):
            if kind != core_kind():
                owner._set_core(kind)
            mark()
        def mark():
            for tile in self.core_tiles:
                tile.setChecked(tile.kind == core_kind())
        for tile in self.core_tiles:
            tile.clicked.connect(lambda _=False, kind=tile.kind: pick(kind))
            tile_row.addWidget(tile, 1)
        looks.insertWidget(looks.count()-1, tiles)
        self.syncs.append(mark)
        mark()
        switch(looks, 'Hologramla başla', 'Ortada çekirdek yerine FRIDAY’in yüzü durur. Sağ üstteki düğme de ikisini değiştirir.',
               lambda: cfg.get_hud_style() == 'face', owner._toggle_hud_style)
        def flip(getter, saver, then=lambda on: None):
            def run():
                saver(not getter())
                then(getter())
            return run
        switch(looks, 'Söylediğini yaz', 'FRIDAY konuşurken sözleri çekirdeğin yanında yazar.', cfg.get_caption_enabled,
               flip(cfg.get_caption_enabled, cfg.save_caption_enabled, lambda on: setattr(owner.hud, 'show_caption', on)))
        switch(looks, 'Açılış', 'Program açılırken “FRIDAY açılıyor” girişi oynar.', cfg.get_opening_enabled,
               flip(cfg.get_opening_enabled, cfg.save_opening_enabled))
        action(looks, 'Açılışı yeniden izle', 'Bir tıklama ya da tuş geçer.', owner._play_opening, 'İzle')
        switch(looks, 'Tam ekran', 'Kısayolu: F11.', owner.isFullScreen, owner._toggle_fullscreen)
        size_row = card(looks, 'Arayüz boyutu', 'Yazılar ve düğmeler birlikte büyür. FRIDAY yeniden açılınca geçerli olur.')
        size_box = QComboBox()
        size_box.setAccessibleName('Arayüz boyutu')
        sizes = (0.0, 1.0, 1.15, 1.3, 1.5, 1.75, 2.0)
        for value in sizes:
            size_box.addItem('Ekrana göre' if not value else f'%{value * 100:.0f}', value)
        now = cfg.get_ui_scale()
        size_box.setCurrentIndex(min(range(len(sizes)), key=lambda i: abs(sizes[i] - now)))
        size_box.activated.connect(lambda i: cfg.save_ui_scale(sizes[i]))
        size_row.addWidget(size_box)
        memory_rows = page('Hafıza', 'FRIDAY’in senin hakkında kaydettiği her şey: bilgiler, '
                                     'üzerinde çalıştığı işler ve son konuşmalar. İstemediğini sil, '
                                     'istediğini kendin ekle.')
        from gui.memory_view import MemoryView
        self.memory_view = MemoryView()
        memory_rows.insertWidget(memory_rows.count()-1, self.memory_view)
        brain = page('Zekâ', 'Hangi modellerle düşündüğü ve konuştuğu.')
        action(brain, 'Motor ve sağlayıcılar', 'Konuşma ve arka plan modellerini seç.', owner._open_providers)
        # Frontier intelligence: GPT-6 Astra and Claude Opus for the coding agent
        # and for hard questions. Keys are stored by config_manager (encrypted).
        from core import friday_agent as _agent, frontier as _frontier
        smart_row = card(brain, 'İsteğe bağlı ücretli zekâ (GPT-6 Astra · Claude Opus)',
                         'FRIDAY varsayılan olarak tamamen ücretsizdir: kod ajanı ücretsiz NVIDIA ve Gemini '
                         'modelleriyle plan yapar, geniş düşünür, test eder ve kendi değişikliğini gözden '
                         'geçirir. Bu iki kutu BOŞ kaldıkça hiçbir ücret oluşmaz. Yalnızca kendi ücretli '
                         'OpenAI/Anthropic hesabını bilerek kullanmak istersen anahtarını yapıştır.',
                         stacked=True)
        _keys = _agent.frontier_keys()
        smart_fields = QHBoxLayout()
        openai_edit = QLineEdit(_keys['openai'])
        openai_edit.setEchoMode(QLineEdit.EchoMode.Password)
        openai_edit.setPlaceholderText('OpenAI API anahtarı (GPT-6 Astra)')
        openai_edit.setAccessibleName('OpenAI API anahtarı')
        anthropic_edit = QLineEdit(_keys['anthropic'])
        anthropic_edit.setEchoMode(QLineEdit.EchoMode.Password)
        anthropic_edit.setPlaceholderText('Anthropic API anahtarı (Claude Opus)')
        anthropic_edit.setAccessibleName('Anthropic API anahtarı')
        smart_fields.addWidget(openai_edit, 1)
        smart_fields.addWidget(anthropic_edit, 1)
        smart_row.addLayout(smart_fields)
        smart_buttons = QHBoxLayout()
        smart_state = QLabel('Ücretli model açık: ' + ', '.join(b.model for b in _agent.frontier_brains())
                             if _agent.frontier_brains() else 'Kapalı — FRIDAY ücretsiz modellerle çalışıyor')
        smart_state.setFont(px_font(10))
        smart_state.setWordWrap(True)
        smart_state.setStyleSheet(f'color: {C.PRI};')
        smart_result = {}
        def smart_show():
            if 'msg' not in smart_result:
                QTimer.singleShot(300, smart_show)
                return
            ok, msg = smart_result.pop('ok'), smart_result.pop('msg')
            smart_state.setText(('✓ ' if ok else '✕ ') + msg)
            smart_state.setStyleSheet(f'color: {C.GREEN if ok else C.RED};')
        def smart_test():
            smart_state.setText('Deneniyor…')
            smart_state.setStyleSheet(f'color: {C.TEXT_DIM};')
            import threading
            def work():
                ok, msg = _frontier.check()
                smart_result['ok'], smart_result['msg'] = ok, msg
            threading.Thread(target=work, daemon=True, name='frontier-check').start()
            QTimer.singleShot(300, smart_show)
        def smart_save():
            try:
                _frontier.save_keys(openai_edit.text(), anthropic_edit.text())
            except Exception as exc:
                smart_state.setText(f'Kaydedilemedi: {exc}'[:80])
                return
            if _agent.frontier_brains():
                smart_test()
            else:
                smart_state.setText('Kapalı — FRIDAY ücretsiz modellerle çalışıyor.')
        smart_save_btn = QPushButton('Kaydet')
        smart_save_btn.setAccessibleName('Üst düzey zekâ anahtarlarını kaydet')
        smart_save_btn.clicked.connect(smart_save)
        smart_test_btn = QPushButton('Test et')
        smart_test_btn.setAccessibleName('Üst düzey zekâyı dene')
        smart_test_btn.clicked.connect(smart_test)
        for widget in (smart_save_btn, smart_test_btn):
            smart_buttons.addWidget(widget)
        smart_buttons.addWidget(smart_state, 1)
        smart_row.addLayout(smart_buttons)
        switch(brain, 'Zor soruları da üst düzey zekâya sor',
               'Açıkken araştırma, planlama ve uzun düşünme isteyen sorular önce GPT-6 Astra / Claude '
               'Opus\'a gider (anahtar varsa). Kapalıyken yalnızca kod ajanı kullanır.',
               lambda: _agent._settings().get('frontier_for_thinking', True) is not False,
               lambda: cfg.save_plugin_config('coding', {'frontier_for_thinking':
                   _agent._settings().get('frontier_for_thinking', True) is False}))
        # The 'Uygulamalar' tab (learn an app by name) was removed at the user's
        # request; FRIDAY still learns an app when asked by voice (application_learning).
        def show_history():
            from memory.continuity import resume_text
            player = getattr(owner, '_application_player', None)
            if player:
                player.show_content('Nerede kaldık', resume_text())
        action(brain, 'Nerede kaldık', 'Son konuşmalar ve işlem sonuçları; yeniden başlatınca korunur.', show_history)
        extras = page('Bağlantılar', 'Uygulamaların, evin, telefonun ve eklentilerin.')
        # Composio: 1000+ apps (Gmail, Google Takvim/Drive/Docs/Sheets, Notion…)
        apps_row = card(extras, 'Uygulamalar (Composio)',
                        'Gmail, Google Takvim, Drive, Docs, Sheets, Notion ve 1000+ uygulama. '
                        'composio.dev’de ücretsiz hesap aç, Settings → Sessions & API Key’deki '
                        'ck_ anahtarını (ya da geliştirici panelindeki ak_ anahtarını) buraya yapıştır; '
                        'sonra Kontrol Merkezi’nde gri bir uygulamaya tıklayarak bağla.', stacked=True)
        from core import composio as _composio
        key_edit = QLineEdit()
        key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        key_edit.setPlaceholderText('Composio API anahtarı')
        key_edit.setMinimumWidth(220)
        key_edit.setText(_composio.api_key())
        key_edit.setAccessibleName('Composio API anahtarı')
        apps_row.addWidget(key_edit)
        key_state = QLabel('Kayıtlı' if _composio.is_configured() else '')
        key_state.setFont(px_font(10))
        key_state.setStyleSheet(f'color: {C.PRI};')
        key_state.setWordWrap(True)
        test_result = {}
        def show_result():
            if 'msg' not in test_result:
                QTimer.singleShot(300, show_result)
                return
            ok, msg = test_result.pop('ok'), test_result.pop('msg')
            key_state.setText(('✓ ' if ok else '✕ ') + msg)
            key_state.setToolTip(msg)
            key_state.setStyleSheet(f'color: {C.GREEN if ok else C.RED};')
        def test_key():
            # The network check runs on a worker thread; a timer on the Qt
            # thread picks the answer up, so no widget is touched off-thread.
            key_state.setText('Deneniyor…')
            key_state.setStyleSheet(f'color: {C.TEXT_DIM};')
            import threading
            def work():
                ok, msg = _composio.check()
                test_result['ok'] = ok
                test_result['msg'] = msg
            threading.Thread(target=work, daemon=True, name='composio-check').start()
            QTimer.singleShot(300, show_result)
        def save_key():
            try:
                _composio.save_api_key(key_edit.text())
                key_edit.setText(_composio.api_key())
                if _composio.is_configured():
                    test_key()
                else:
                    key_state.setText('Silindi')
            except Exception as exc:
                key_state.setText(f'Kaydedilemedi: {exc}'[:60])
        save_btn = QPushButton('Kaydet')
        save_btn.setAccessibleName('Composio anahtarını kaydet')
        save_btn.clicked.connect(save_key)
        key_buttons = QHBoxLayout()
        key_buttons.addWidget(save_btn)
        test_btn = QPushButton('Test et')
        test_btn.setAccessibleName('Composio anahtarını dene')
        test_btn.clicked.connect(test_key)
        key_buttons.addWidget(test_btn)
        get_btn = QPushButton('Anahtar al')
        get_btn.setAccessibleName('Composio sitesini aç')
        def open_composio():
            import webbrowser
            webbrowser.open('https://dashboard.composio.dev')
        get_btn.clicked.connect(open_composio)
        key_buttons.addWidget(get_btn)
        key_buttons.addWidget(key_state, 1)
        apps_row.addLayout(key_buttons)
        # Home Assistant: lights, AC, blinds, locks, sensors (plugins/smart_home.py)
        ha_row = card(extras, 'Akıllı ev (Home Assistant)',
                      'Işıklar, klima, perde, kilit ve sensörler. Home Assistant’ta Profil → Güvenlik → '
                      'Uzun ömürlü erişim jetonu oluştur ve buraya yapıştır. Adresi boş bırakırsan '
                      'homeassistant.local aranır.', stacked=True)
        from plugins import smart_home as _sh
        _ha = _sh._cfg()
        ha_url = QLineEdit(str(_ha.get('url') or ''))
        ha_url.setPlaceholderText('http://homeassistant.local:8123')
        ha_url.setAccessibleName('Home Assistant adresi')
        ha_url.setMinimumWidth(170)
        ha_row.addWidget(ha_url)
        ha_token = QLineEdit(str(_ha.get('token') or ''))
        ha_token.setEchoMode(QLineEdit.EchoMode.Password)
        ha_token.setPlaceholderText('Erişim jetonu')
        ha_token.setAccessibleName('Home Assistant erişim jetonu')
        ha_token.setMinimumWidth(150)
        ha_row.addWidget(ha_token)
        ha_state = QLabel('Bağlı' if _ha.get('token') else '')
        ha_state.setFont(px_font(10))
        ha_state.setWordWrap(True)
        ha_state.setStyleSheet(f'color: {C.PRI};')
        ha_result = {}
        def ha_show():
            if 'msg' not in ha_result:
                QTimer.singleShot(300, ha_show)
                return
            ok, msg = ha_result.pop('ok'), ha_result.pop('msg')
            ha_state.setText(('✓ ' if ok else '✕ ') + msg[:120])
            ha_state.setToolTip(msg)
            ha_state.setStyleSheet(f'color: {C.GREEN if ok else C.RED};')
            if ok:
                ha_url.setText(str(_sh._cfg().get('url') or ha_url.text()))
        def ha_connect():
            # network on a worker thread; a Qt timer reads the answer (no widget touched off-thread)
            ha_state.setText('Bağlanılıyor…')
            ha_state.setStyleSheet(f'color: {C.TEXT_DIM};')
            url, token = ha_url.text().strip(), ha_token.text().strip()
            import threading
            def work():
                ok, msg = _sh.connect(url, token)
                ha_result['ok'], ha_result['msg'] = ok, msg
            threading.Thread(target=work, daemon=True, name='ha-connect').start()
            QTimer.singleShot(300, ha_show)
        ha_btn = QPushButton('Bağlan')
        ha_btn.setAccessibleName('Home Assistant’a bağlan')
        ha_btn.clicked.connect(ha_connect)
        ha_buttons = QHBoxLayout()
        ha_buttons.addWidget(ha_btn)
        ha_buttons.addWidget(ha_state, 1)
        ha_row.addLayout(ha_buttons)
        action(extras, 'Eklentiler', 'Kullanılabilir yetenekleri yönet.', owner._open_plugin_manager)
        action(extras, 'Eklenti ayarları', 'Eklentilere özel seçenekleri düzenle.', owner._open_plugin_settings)
        action(extras, 'Uzaktan kontrol', 'Uzaktan erişim seçeneklerini aç.', owner._open_remote)
        trust = page('Yetki ve gizlilik', 'Neyi sormadan yapabileceği ve neyin modele gidebileceği.')
        from core import full_authority as _fa
        switch(trust, 'Tam Yetki', 'Açıkken FRIDAY hiçbir şey için onay sormaz; her şeyi onaylamışsın gibi yapar. '
               'Para ödeme/satın alma, şifre yazma ve sürüm onayı yine sana kalır. Sesle kapatılabilir, yalnız buradan açılır.',
               _fa.enabled, owner._toggle_full_authority)
        switch(trust, 'Yerel teşhis ölçümlerini modelle paylaş',
               'Varsayılan kapalıdır. Açılırsa CPU, RAM, disk ve pilin sınırlı ölçümleri '
               'yapılandırılan model sağlayıcısına gönderilebilir; donanım kimlikleri ve ağ adları gönderilmez. '
               'Teşhis, sistem durumu ve uyarılar yerel panelde kalır. Açıkken modele genel bir '
               'uyarı da gönderilebilir. Bu ayar diğer veri ve cihaz eşitleme yollarını kapsamaz.',
               cfg.get_hardware_model_sharing,
               lambda: cfg.save_hardware_model_sharing(not cfg.get_hardware_model_sharing()))
        switch(trust, 'Görev sonucunu modelle incele',
               'Varsayılan kapalıdır. Açıldığında istenen ayrı inceleme, seçili görevin metnini ve '
               'sonucunu yapılandırılan veya yedek model sağlayıcısına gönderebilir; özel bilgiler '
               'içerebilir. Özel hafıza ve donanım araçlarını kullanan görevler bu incelemede engellenir.',
               cfg.get_cognitive_review_sharing,
               lambda: cfg.save_cognitive_review_sharing(not cfg.get_cognitive_review_sharing()))
        panels = page('Paneller', 'FRIDAY’da açılabilen her şey bir arada.')
        for title_, detail, opener in (
                ('Konuşmalar', 'Yaz, dosya bırak, geçmişi oku.', lambda: owner._set_card_open(owner._right_panel, True)),
                ('Çizimler', 'Çizdiği projeler ve paftaları.', lambda: owner._set_drawings(True)),
                ('Sistem kartı', 'İşlemci, bellek, ağ, konum, görevler ve rutinler.', lambda: owner._set_card_open(owner._left_panel, True)),
                ('Kontrol Merkezi', 'Bağlı uygulamalar, cihazlar ve canlı etkinlik.', lambda: owner._set_control_center(True)),
                ('Kod Ajanı', 'Bütün kodlama burada.', lambda: owner._code_chat_command('open', {})),
                ('Kod Ajanı ayarları', 'Modelleri, izinleri, görünümü ve eklentileri.', lambda: owner._open_code_settings()),
                ('Dünya', '3D küre ve uydu görüntüsü.', lambda: owner._show_world_map(True)),
                ('Dünya Haritası', 'Yer ara, sokak haritasını gez, rota gör.', lambda: owner._explore_city_map(world=True)),
                ('Holo masa', 'El hareketleriyle 3D nesneler.', lambda: owner._holo_desk_command({'params': {'mode': 'open'}})),
                ('AR ekranı', 'Haber, hava, yapılacaklar ve kitaplık kartları.', lambda: owner._ar_topic('system')),
                ('Skydive', 'Sen konuş, FRIDAY bilgisayarı kullansın.', lambda: owner._open_skydive()),
                ('Satranç', 'FRIDAY ile oyna.', lambda: owner._set_chess(True)),
                ('Tartışma odası', 'FRIDAY ile JARVIS bir konuyu senin için tartışır.', lambda: owner._debate_command('open', {})),
                ('Kamera', 'Canlı kamera görüntüsü.', lambda: owner.start_camera_stream()),
                ('Kamera ile tara', 'Kitabı, ürünü ya da belgeyi göster; ne olduğunu bulsun.', lambda: owner._start_camera_scan()),
                ('Yetenekler ve arşiv', 'Düşünme modları, yapabildikleri ve eski işler.', lambda: owner._open_thinking_studio()),
                ('Sistem denetimi', 'FRIDAY her özelliğini kendisi dener.', lambda: owner._open_audit_page(run=False))):
            action(panels, title_, detail, opener)
        navigation.addStretch(1)
        self.categories[0].setChecked(True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(700)

    def showEvent(self, event):
        # The page is built once and kept; what FRIDAY remembers changes all
        # the time, so the Hafıza list is read from disk again on every open.
        super().showEvent(event)
        view = getattr(self, 'memory_view', None)
        if view is not None:
            try:
                view.refresh()
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)

    def show_category(self, name):
        """Switch to a category by its title (e.g. 'Bağlantılar')."""
        for button in self.categories:
            if button.text() == name:
                button.click()
                return True
        return False

    def refresh(self):
        if self.isVisible():
            for sync in self.syncs:
                sync()

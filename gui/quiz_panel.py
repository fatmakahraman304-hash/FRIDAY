"""The quiz the user answers on the screen, one question after the other. The tool that asked for it has long answered by then, so the result goes to FRIDAY the way
something the user wrote does (`finished`), and she tells him how he did."""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from core.swallowed import note as _swallowed
from core.turkish import upper
from gui.style import btn_css, hud_font, px_font
from gui.theme import C
from gui.widgets import HoloPanel, IconButton

_TELL = ("Judge every question marked NEEDS MARKING yourself; an answer that means the same is right. Then tell them in their own language, in a couple of sentences, how it went: how "
         "many were right, what was wrong and why. Offer another round only when it fits. Keep nothing of it in memory but what will still matter in a week (what they are learning, "
         "what they get wrong again and again): not a single score.")


def _label(size: int, colour: str) -> QLabel:
    label = QLabel()
    label.setWordWrap(True)
    label.setFont(px_font(size))
    label.setStyleSheet(f"color: {colour}; background: transparent;")
    return label


class QuizPanel(HoloPanel):
    finished = pyqtSignal(str, str)              # what FRIDAY is told, a line for the conversation

    def __init__(self, parent=None):
        super().__init__("SINAV", "", parent)
        self._questions, self._answers, self._topic, self._grade = [], [], "", None
        away = IconButton("close", 22)
        away.setToolTip("Kapat")
        away.clicked.connect(self.put_away)
        self.add_header_widget(away)
        self._question, self._said = _label(15, C.WHITE), _label(12, C.TEXT_MED)
        self._choices = QWidget()                # holds this question's answers and is made anew for each
        self._next = self._button("", self._go_on, main=True, wide=120)
        foot = QHBoxLayout()
        foot.addStretch()
        foot.addWidget(self._next)
        self._slot = QVBoxLayout()
        for part in (self._question, self._slot, self._said, foot):
            self.body.addLayout(part) if isinstance(part, (QVBoxLayout, QHBoxLayout)) else self.body.addWidget(part)
        self.hide()

    @staticmethod
    def _button(text: str, then, main: bool = False, wide: int = 0) -> QPushButton:
        button = QPushButton(text)
        button.setMinimumHeight(30)
        button.setFont(px_font(12, QFont.Weight.DemiBold if main else QFont.Weight.Normal, spacing=1.0 if main else 0.0))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setStyleSheet(btn_css("primary" if main else "dim"))
        if wide:
            button.setFixedWidth(wide)
        button.clicked.connect(lambda _checked=False: then())
        return button

    def begin(self, topic: str, questions, grade=None) -> None:
        """`grade(question, given)` says right (True), wrong (False), or that FRIDAY is to judge it (None)."""
        self._questions, self._answers, self._topic, self._grade = list(questions), [], topic or "", grade
        self.set_title(upper(topic or "SINAV")[:48])
        self._ask()

    def put_away(self) -> None:
        self._questions = []
        self.hide()

    def _ask(self) -> None:
        question = self._questions[len(self._answers)]
        self.set_code(f"{len(self._answers) + 1} / {len(self._questions)}")
        self._question.setText(question.get("question", ""))
        self._said.hide()
        self._next.hide()
        self._choices.hide()
        self._choices.deleteLater()
        self._choices = QWidget()
        self._choices.setStyleSheet("background: transparent;")
        rows = QVBoxLayout(self._choices)
        rows.setContentsMargins(0, 2, 0, 0)
        rows.setSpacing(5)
        for option in question.get("options") or ():
            rows.addWidget(self._button("   " + option, lambda option=option: self._take(option)))
        if not question.get("options"):
            field = QLineEdit()
            field.setFont(hud_font(9))
            field.setPlaceholderText("Yanıtın")
            field.setStyleSheet(f"QLineEdit {{ background: {C.PANEL2}; color: {C.WHITE}; border: 1px solid {C.BORDER}; border-radius: 2px; padding: 4px 7px; }} QLineEdit:focus {{ border-color: {C.PRI_DIM}; }}")
            field.returnPressed.connect(lambda: self._take(field.text()))
            row = QHBoxLayout()
            row.addWidget(field, 1)
            row.addWidget(self._button("YANITLA", lambda: self._take(field.text()), main=True, wide=110))
            rows.addLayout(row)
            field.setFocus()
        self._slot.addWidget(self._choices)

    def _take(self, given: str) -> None:
        if not self._questions or not self._next.isHidden():          # put away, or answered already
            return
        question, right = self._questions[len(self._answers)], None
        try:
            right = self._grade(question, given) if callable(self._grade) else None
        except Exception as exc:                 # noqa: BLE001 - then FRIDAY judges it
            _swallowed(exc)
        self._answers.append((question, str(given or "").strip(), right))
        self._choices.setEnabled(False)
        words, colour = {True: ("✓  doğru", C.GREEN), False: (f"✕  {question.get('answer', '')}", C.RED)}.get(right, ("…  not edildi — bu yanıtı değerlendireceğim", C.ACC2))
        self._said.setText("\n".join(filter(None, (words, question.get("note")))))
        self._said.setStyleSheet(f"color: {colour}; background: transparent;")
        self._said.show()
        self._next.setText("BİTİR  →" if len(self._answers) == len(self._questions) else "İLERİ  →")
        self._next.show()
        self._next.setFocus()

    def _go_on(self) -> None:
        if self._answers and len(self._answers) == len(self._questions):
            told, line = self._result()
            self.put_away()
            self.finished.emit(told, line)
        elif self._questions:
            self._ask()

    def _result(self) -> tuple[str, str]:
        marks = {True: "correct", False: "wrong", None: "NEEDS MARKING"}
        right, open_ = (sum(mark is wanted for _q, _g, mark in self._answers) for wanted in (True, None))
        score = f"{right}/{len(self._answers)}"
        rows = [f"{n}. [{q.get('type', '')}] {q.get('question', '')} | they answered: {given or '(blank)'} | expected: {q.get('answer', '')} | {marks[mark]}"
                for n, (q, given, mark) in enumerate(self._answers, 1)]
        head = f"[QUIZ_DONE] topic={self._topic or 'general'} | {score} marked correct" + (f", {open_} for you to judge" if open_ else "")
        return "\n".join([head, *rows, _TELL]), f"QUIZ: {self._topic or 'Sınav'} — {score} doğru"

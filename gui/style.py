"""How the window looks: its letters, its colours mixed, its cut corners, its buttons.

The letters are the system's own; every list below is tried from the front. A stylesheet may hold only the core's own colours as they are written in `C`, because
that is how a new core reaches it (gui/theme.py, retheme_all_widgets); whatever is mixed or see-through is painted.
"""
from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QColor, QFont, QPainter, QPolygonF

from gui.theme import C

DISPLAY_FAMILIES = ["Bahnschrift", "Segoe UI Variable Display", "Segoe UI", "Inter", "SF Pro Display", "Helvetica Neue", "Noto Sans", "DejaVu Sans"]
MONO_FAMILIES = ["Cascadia Mono", "Consolas", "SF Mono", "Menlo", "DejaVu Sans Mono", "Courier New"]        # for figures: they do not dance while they change
MONO_CSS = ", ".join(f"'{name}'" for name in MONO_FAMILIES[:-1]) + ", monospace"


# ── letters ──────────────────────────────────────────────────────────────────
def _font(families: list[str], weight) -> QFont:
    font = QFont()
    font.setFamilies(families)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    font.setHintingPreference(QFont.HintingPreference.PreferVerticalHinting)
    if weight is not None and int(getattr(weight, "value", weight)) >= 0:        # Qt's own "not said" is -1
        font.setWeight(weight)
    return font


def hud_font(size: float, weight=None, italic: bool = False) -> QFont:
    """In points, for what Qt lays out: labels, buttons."""
    font = _font(DISPLAY_FAMILIES, weight)
    font.setPointSizeF(size + 1.0)
    font.setItalic(bool(italic))
    return font


def px_font(px: float, weight=QFont.Weight.Normal, mono: bool = False, spacing: float = 0.0) -> QFont:
    """In pixels, for what is painted by hand."""
    font = _font(MONO_FAMILIES if mono else DISPLAY_FAMILIES, weight)
    font.setPixelSize(max(10, round(px)))
    if spacing:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, float(spacing))
    return font


def smooth(widget) -> QPainter | None:
    """What a widget paints itself with, without steps in its slanting lines; None when there is nothing to paint on."""
    painter = QPainter(widget)
    if not painter.isActive():
        return None
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    return painter


def at_least(button, width: int, height: int) -> None:
    """A button of this size, or wider when its words need it: with another computer's letters and scale they are longer.
    Called after its font and its style are set."""
    button.ensurePolished()
    button.setFixedSize(max(width, button.sizeHint().width(), button.fontMetrics().horizontalAdvance(button.text()) + 16), height)


# ── colours ──────────────────────────────────────────────────────────────────
def _share(a: float) -> float:
    return max(0.0, min(1.0, float(a)))


def blend(col, a: float, base=None) -> QColor:
    """So much of this colour on the background (or on `base`). Nothing shows through it, which is what the painter does fastest."""
    top, under, a = QColor(col), QColor(C.BG if base is None else base), _share(a)
    return QColor(*(int(under_c + (top_c - under_c) * a) for top_c, under_c in zip(top.getRgb()[:3], under.getRgb()[:3])))


def with_alpha(col, a: float) -> QColor:
    out = QColor(col)
    out.setAlphaF(_share(a))
    return out


# ── the plate with cut corners ───────────────────────────────────────────────
def chamfer(r: QRectF, cut: float, corners=("tl", "br")) -> QPolygonF:
    left, top, right, bottom = r.left(), r.top(), r.right(), r.bottom()
    out = []
    for name, x, y, before, after in (("tl", left, top, (0, 1), (1, 0)), ("tr", right, top, (-1, 0), (0, 1)), ("br", right, bottom, (0, -1), (-1, 0)), ("bl", left, bottom, (1, 0), (0, -1))):
        out += [QPointF(x + dx * cut, y + dy * cut) for dx, dy in (before, after)] if name in corners else [QPointF(x, y)]
    return QPolygonF(out)


# ── stylesheets ──────────────────────────────────────────────────────────────
def btn_css(kind: str = "dim", align: str = "left") -> str:
    """A button's style. kind: "primary" (what one is meant to press), "dim" (an ordinary one), "on" and "off" (a switch), "choice" (one of two equal ones)."""
    #          background  letters     edge         over it: letters, edge, background                                        pressed
    looks = {
        "primary": (C.PRI, C.DARK, C.PRI, f"border-color: {C.PRI_DIM}; background: {C.PRI_DIM};", C.BORDER_B),
        "on": (C.PANEL2, C.GREEN, C.GREEN_D, f"border-color: {C.GREEN}; color: {C.WHITE};", ""),
        "choice": (C.PANEL2, C.PRI_DIM, C.BORDER_A, f"border-color: {C.ACC}; color: {C.WHITE};", ""),
        "dim": (C.PANEL, C.TEXT_MED, C.BORDER, f"border-color: {C.PRI}; color: {C.WHITE}; background: {C.PANEL2};", C.PRI_GHO),
    }
    back, letters, edge, over, pressed = looks.get(kind, looks["dim"])
    letters = C.TEXT_DIM if kind == "off" else letters
    css = (f"QPushButton {{ background: {back}; color: {letters}; border: 1px solid {edge}; border-radius: 3px; font-weight: 600; text-align: {align}; "
           f"padding: 0 {16 if align == 'left' else 10}px; }} QPushButton:hover {{ {over} }}")
    if pressed:
        css += f" QPushButton:pressed {{ background: {pressed}; }}"
    return css + f" QPushButton:disabled {{ color: {C.TEXT_DIM}; background: {C.PANEL2 if kind == 'primary' else back}; border-color: {C.BORDER}; }}"


def scroll_css() -> str:
    """A thin bar at the side; none at the bottom."""
    return (f"QScrollBar:vertical {{ width: 6px; margin: 4px 0; border: none; background: transparent; }} "
            f"QScrollBar::handle:vertical {{ min-height: 24px; border-radius: 3px; background: {C.BORDER_A}; }} QScrollBar::handle:vertical:hover {{ background: {C.PRI_DIM}; }} "
            "QScrollBar::add-line, QScrollBar::sub-line { height: 0; border: none; } QScrollBar::add-page, QScrollBar::sub-page { background: transparent; } "
            "QScrollBar:horizontal { height: 0; }")

"""Word and Excel refuse a whole file for one character nobody sees (a form feed out of a PDF, half an emoji). It is taken out here."""
from __future__ import annotations

import re

_UNSEEN = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff\ufffe\uffff]")


def printable(value):
    """The same value — a text, or lists and dicts of them — with only characters an Office file can hold."""
    if isinstance(value, str):
        return _UNSEEN.sub("", value)
    if isinstance(value, dict):
        return {k: printable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(printable(v) for v in value)
    return value


def paragraphs(text: str) -> list[str]:
    """The paragraphs of a page whose every line ends where the page did (text out of a PDF): lines that go on are joined again and a
    word cut at the end of a line is made whole. A heading, a list's line and the end of a paragraph stay where they are."""
    out: list[str] = []
    lines = [ln.strip() for ln in str(text or "").replace("\r", "").split("\n")]
    long = sorted(len(ln) for ln in lines if ln)
    usual = long[int(len(long) * 0.8)] if long else 0
    item = re.compile(r"(?:[-•*–▪◦●■\uf0b7\uf0a7\uf0d8]|\d{1,3}[.)]|[a-zçğıöşü][.)])\s+\S")
    before = ""
    for line in lines:
        if not line:
            before = ""
            continue
        ended = before.endswith((".", ":", "!", "?", ";", "…")) and len(before) < usual * 0.85
        heading = len(before) < usual * 0.6 and (line[:1].isupper() or line[:1].isdigit()) and not before.endswith(",")
        if not before or item.match(line) or ended or heading:
            out.append(re.sub(r"^[•*▪◦●■\uf0b7\uf0a7\uf0d8]\s+", "• ", line))
        elif re.search(r"[^\W\d_]-$", before) and line[:1].islower():
            out[-1] = out[-1][:-1] + line
        else:
            out[-1] += " " + line
        before = line
    return out


def word(english: bool = False):
    """A new Word document as one begins it here: an A4 page (the library starts with American Letter), and words marked as Turkish — in a
    document marked as English every Turkish word is underlined in red."""
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm
    doc = Document()
    page = doc.sections[0]
    page.page_width, page.page_height = Cm(21), Cm(29.7)
    page.left_margin = page.right_margin = page.top_margin = page.bottom_margin = Cm(2.3)
    base = doc.styles.element.find(f".//{qn('w:rPrDefault')}/{qn('w:rPr')}")
    if base is not None:
        lang = base.find(qn("w:lang"))
        if lang is None:
            lang = OxmlElement("w:lang")
            base.append(lang)
        lang.set(qn("w:val"), "en-US" if english else "tr-TR")
    return doc


def columns(table, widths) -> None:
    """Column widths in centimetres, and the heading row said again on every page the table runs over."""
    from docx.oxml import OxmlElement
    from docx.shared import Cm
    table.autofit = False
    for row in table.rows:
        for cell, w in zip(row.cells, widths):
            cell.width = Cm(w)
    for col, w in zip(table.columns, widths):
        col.width = Cm(w)
    head = table.rows[0]._tr.get_or_add_trPr()
    head.append(OxmlElement("w:tblHeader"))


def sheet(ws, widths=None) -> None:
    """A list as it should look and print: bold heading that stays in sight, columns wide enough, A4 with every column on the page."""
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    if widths is None:
        widths = [min(60, max([len(f"{c.value:.2f}" if isinstance(c.value, float) else str(c.value)) for c in col[:400] if c.value is not None] or [6]) + 3) for col in ws.iter_cols()]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for cell in ws[1]:
        cell.font, cell.fill = Font(bold=True), PatternFill("solid", fgColor="D6F3FF")
        numbers = ws.max_row > 1 and isinstance(ws.cell(2, cell.column).value, (int, float)) or str(ws.cell(2, cell.column).value or "").startswith("=")
        cell.alignment = Alignment(horizontal="right" if numbers else "left", vertical="center", wrap_text=True)
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            if isinstance(cell.value, str) and cell.data_type == "s":                       # words do not lean on the number beside them
                cell.alignment = Alignment(horizontal="left", vertical="top", indent=1 if cell.column > 1 else 0, wrap_text=len(cell.value) > widths[cell.column - 1])
    ws.freeze_panes = ws.freeze_panes or "A2"
    ws.print_title_rows = "1:1"
    ws.page_setup.paperSize = 9                                                             # A4
    ws.page_setup.orientation = "landscape" if sum(widths) > 95 else "portrait"
    ws.sheet_properties.pageSetUpPr = ws.sheet_properties.pageSetUpPr or __import__("openpyxl").worksheet.properties.PageSetupProperties()
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.oddFooter.center.text = "&P / &N"

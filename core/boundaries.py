"""The line FRIDAY does not cross without a yes: deleting, sending, handing in.

Most tools already ask through core/confirm.py (files to the bin, messages, web and screen
agents). This is the rest: tool actions that delete something for good and used to run at once.
They are asked in one place, before the tool runs, in one sentence that names what will happen.
"""
from __future__ import annotations

import re


def _text(args: dict, *keys: str) -> str:
    return next((str(args[k]).strip()[:80] for k in keys if str(args.get(k) or "").strip()), "")


# (tool, action) → (title as a question, which arguments name the thing)
ASK = {
    ("todo_list", "clear"): ("Yapılacaklar listesinin tamamı silinsin mi?", ()),
    ("protocol", "delete"): ("Protokol silinsin mi?", ("name",)),
    ("routines", "remove"): ("Rutin silinsin mi?", ("name", "id")),
    ("disk_cleanup", "clean"): ("Gereksiz dosyalar silinsin mi?", ()),
}

# Buttons that hand work in: Moodle, Teams, Google Classroom, plain upload forms.
HAND_IN = re.compile(
    r"\bteslim (et|edildi olarak)\b|ödevi? (gönder|teslim|yükle)|gönderimi? (ekle|kaydet|tamamla|yap)|dosya\w* yükle|"
    r"\bupload\b|\bturn in\b|\bhand in\b|submit (assignment|work|for grading)|\bsubmit\b", re.I)
HAND_IN_PAGE = re.compile(r"/mod/(assign|quiz|workshop)/|moodle|ödev|teslim|assignments\.onenote|classroom\.google\.com", re.I)
SAVE = re.compile(r"değişiklikleri kaydet|save changes", re.I)


def question(name: str, args: dict | None) -> tuple[str, str] | None:
    """(title, detail) when this call needs the user's yes first."""
    args = args or {}
    action = str(args.get("action") or args.get("mode") or "").strip().lower()
    row = ASK.get((name, action))
    if row is None or (name == "disk_cleanup" and not args.get("confirm")):   # it scans until it is told to delete
        return None
    title, keys = row
    if name == "todo_list" and str(args.get("list_name") or "").strip():
        title, keys = "Bu listenin tamamı silinsin mi?", ("list_name",)
    return title, _text(args, *keys)


def hands_in(label: str, url: str = "") -> bool:
    """Does pressing this button hand a file or homework in?"""
    return bool(HAND_IN.search(str(label or "")) or (SAVE.search(str(label or "")) and HAND_IN_PAGE.search(str(url or ""))))

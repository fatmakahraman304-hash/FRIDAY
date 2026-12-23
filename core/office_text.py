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

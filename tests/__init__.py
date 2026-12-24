"""FRIDAY test suite."""
import os

if os.name == "nt":                 # Qt's unseen window finds no letters on Windows by itself; without them no text can be measured
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))

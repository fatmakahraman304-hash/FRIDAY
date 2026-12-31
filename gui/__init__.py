"""FRIDAY's window and everything in it. main.py and the tools reach it through `FridayUI` (ui.py)."""
import os

# Qt writes the whole address of every film it opens to the console, with this computer's own address in it. Said before Qt is loaded, unless the user said otherwise.
os.environ.setdefault("QT_LOGGING_RULES", "qt.multimedia.*=false")

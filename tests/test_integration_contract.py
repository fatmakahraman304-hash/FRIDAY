"""The parts of FRIDAY fit together: one contract checked on every change.

- every module that runs inside FRIDAY imports (except those that need hardware or Blender);
- the model sees one tool per name, each with a valid schema and a description;
- every shipped tool file is listed, every listed file exists;
- every third-party package FRIDAY imports is declared in requirements.txt (or is a known,
  guarded optional one), and requirements.lock pins it.
"""
from __future__ import annotations

import ast
import collections
import importlib
import os
import pkgutil
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ("core", "code_chat", "plugins", "actions", "gui", "providers", "memory", "dashboard")
# Run outside FRIDAY's process (Blender, the sandbox worker, user projects) or need audio hardware.
NOT_IMPORTED_HERE = ("plugins._blender_", "core.sandbox.worker", "core._smoke_harness",
                     "plugins._arch_layout", "core.arch_interior", "core.tts")
# Optional engines and platform APIs: imported inside try/except with a sentence when missing.
OPTIONAL = {"AppKit", "ApplicationServices", "Quartz", "Xlib", "pyatspi", "paddleocr", "rapidocr_onnxruntime",
            "torch", "kokoro", "edge_tts", "faster_whisper", "miniaudio", "duckduckgo_search", "yaml",
            "win32clipboard", "win32process", "bpy", "bmesh", "mathutils", "vosk", "pycaw", "win10toast",
            "pywinauto", "comtypes", "pyautogui", "pyperclip", "pygetwindow", "mss", "send2trash", "pptx",
            "soundfile", "cv2", "PIL", "psutil", "docx", "fitz", "openpyxl", "mediapipe", "onnxruntime",
            "pynput", "keyboard", "win32api", "win32con", "win32gui", "pythoncom", "pywintypes", "win32com",
            "openwakeword", "pvporcupine", "sklearn", "scipy", "matplotlib", "pandas", "uiautomation",
            "PyPDF2", "pypdf", "qrcode", "pytesseract", "pyttsx3", "wmi", "screeninfo", "pystray", "av",
            "speech_recognition", "telegram", "selenium", "undetected_chromedriver", "ollama", "anthropic",
            "openai", "pyaudio", "simpleaudio", "pydub", "pyscreeze", "Foundation", "objc", "gi", "dbus",
            "evdev", "notify2", "plyer", "rumps", "winreg", "msvcrt", "_winapi", "piper"}
ALIAS = {"PyQt6": "pyqt6", "google": "google-genai", "bs4": "beautifulsoup4", "yt_dlp": "yt-dlp",
         "youtube_transcript_api": "youtube-transcript-api", "ddgs": "ddgs", "dateutil": "python-dateutil",
         "multipart": "python-multipart", "cryptography": "cryptography"}


def _decls():
    from core.action_loader import discover_actions
    from core.plugin_loader import discover_plugins
    src = (ROOT / "main.py").read_text(encoding="utf-8")
    node = next(n for n in ast.parse(src).body if isinstance(n, ast.Assign)
                and any(getattr(t, "id", "") == "TOOL_DECLARATIONS" for t in n.targets))
    inline = set(re.findall(r'"name":\s*"(\w+)"', ast.get_source_segment(src, node.value)))
    logs = []
    acts = discover_actions(ROOT / "actions", inline, logger=logs.append)
    plugs = discover_plugins(ROOT / "plugins", inline | acts.names(), logger=logs.append,
                             user_plugins_dir=ROOT / "tests" / "_no_user_plugins")
    return inline, acts.get_tool_declarations() + plugs.get_tool_declarations(), logs


class IntegrationContract(unittest.TestCase):
    def test_every_module_imports(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        failed = []
        for pkg in PACKAGES:
            for m in pkgutil.walk_packages([str(ROOT / pkg)], prefix=pkg + "."):
                if m.name.startswith(NOT_IMPORTED_HERE):
                    continue
                try:
                    importlib.import_module(m.name)
                except SystemExit:
                    pass
                except ImportError as exc:
                    if (exc.name or "").split(".")[0] in OPTIONAL:
                        continue
                    failed.append(f"{m.name}: {exc}")
                except Exception as exc:
                    failed.append(f"{m.name}: {type(exc).__name__}: {exc}")
        self.assertEqual(failed, [])

    def test_tools_have_unique_names_and_valid_schemas(self):
        inline, decls, logs = _decls()
        problems = [l for l in logs if any(w in l.lower() for w in ("error", "collision", "invalid", "fail"))]
        names = [d["name"] for d in decls] + sorted(inline)
        problems += [f"duplicate tool {n}" for n, c in collections.Counter(names).items() if c > 1]
        types = {"STRING", "NUMBER", "INTEGER", "BOOLEAN", "OBJECT", "ARRAY"}

        def walk(s, path):
            t = str(s.get("type", "")).upper() if isinstance(s, dict) else ""
            if t not in types:
                problems.append(f"{path}: type {s!r:.60}")
                return
            if t == "OBJECT":
                props = s.get("properties") or {}
                problems.extend(f"{path}: required '{r}' is not a property"
                                for r in s.get("required") or [] if r not in props)
                for k, v in props.items():
                    walk(v, f"{path}.{k}")
            if t == "ARRAY":
                if "items" in s:
                    walk(s["items"], path + "[]")
                else:
                    problems.append(f"{path}: array without items")
        for d in decls:
            if not str(d.get("description") or "").strip():
                problems.append(f"{d['name']}: no description")
            if d.get("parameters"):
                walk(d["parameters"], d["name"])
        self.assertGreater(len(decls), 60)
        self.assertEqual(problems, [])

    def test_shipped_lists_match_the_folders(self):
        for folder in ("plugins", "actions"):
            listed = {l.strip() for l in (ROOT / folder / "_shipped.txt").read_text("utf-8").splitlines() if l.strip()}
            present = {p.name for p in (ROOT / folder).glob("*.py") if not p.name.startswith("_")}
            self.assertEqual(listed - present, set(), f"{folder}: listed but missing")
            self.assertEqual(present - listed, set(), f"{folder}: shipped but not listed")

    def test_third_party_imports_are_declared_and_locked(self):
        std = set(sys.stdlib_module_names)
        local = {"core", "code_chat", "plugins", "actions", "gui", "providers", "memory", "dashboard", "tools", "ui", "main",
                 "tests", "config", "setup", "web", "agents"}
        req = (ROOT / "requirements.txt").read_text("utf-8").lower()
        lock = (ROOT / "requirements.lock").read_text("utf-8").lower()
        files = [p for pkg in PACKAGES for p in (ROOT / pkg).rglob("*.py")] + [ROOT / "main.py", ROOT / "ui.py"]
        missing = {}
        for p in files:
            try:
                tree = ast.parse(p.read_text(encoding="utf-8"))
            except SyntaxError:
                continue
            for n in ast.walk(tree):
                mods = ([a.name for a in n.names] if isinstance(n, ast.Import)
                        else [n.module] if isinstance(n, ast.ImportFrom) and n.level == 0 and n.module else [])
                for m in mods:
                    top = m.split(".")[0]
                    if top in std or top in local or top in OPTIONAL or top.startswith("_"):
                        continue
                    dist = ALIAS.get(top, top).lower()
                    if dist not in req or dist.replace("_", "-") + "==" not in lock.replace("_", "-"):
                        missing.setdefault(top, p.relative_to(ROOT).as_posix())
        self.assertEqual(missing, {}, "requirements.txt'e ekleyin ve requirements.lock'u yeniden üretin")


if __name__ == "__main__":
    unittest.main()

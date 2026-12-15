"""Delete the user's own recorded voice from FRIDAY.

FRIDAY once had a "seslendir with your own voice" feature (XTTS voice cloning in
the workspace). It kept, under the workspace's `outputs/` folder:
  <job>-clone.json   the job settings, naming the reference recording
  <job>-cloned.wav   speech generated in the user's voice
and the reference recording itself (the user's voice). The workspace's
"Mikrofonla konuş" also kept every microphone recording (mikrofon-<time>.webm);
those are the user's voice too and go as well. The feature is gone;
this removes what it left on this computer. Only files a clone job named are
touched — other audio in outputs/ (transcripts, Piper speech) stays.

Idempotent and quick: it runs on every start and does nothing once clean.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORDING = re.compile(r"(?:[0-9a-f]{8}-)?mikrofon-\d+\.(?:webm|m4a)")


def workspace_roots() -> list[Path]:
    roots = [ROOT / "memory" / "workspace"]
    try:
        import os
        extra = os.environ.get("FRIDAY_DATA_DIR")
        if extra:
            roots.append(Path(extra))
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    return [r for r in dict.fromkeys(roots) if r.is_dir()]


def _inside(path: Path, folder: Path) -> bool:
    try:
        return path.resolve().is_relative_to(folder.resolve()) and path.resolve() != folder.resolve()
    except (OSError, ValueError):
        return False


def purge_user_voice(roots=None) -> list[str]:
    """Delete clone jobs, their outputs and the recordings they used. Returns names deleted."""
    deleted = []
    for root in (roots if roots is not None else workspace_roots()):
        root = Path(root)
        outputs = root / "outputs"
        doomed: set[Path] = set()
        for cfg in list(root.glob("*-clone.json")):
            try:
                data = json.loads(cfg.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
            for key in ("reference", "output"):
                value = data.get(key) if isinstance(data, dict) else None
                if isinstance(value, str) and value:
                    path = Path(value)
                    if not path.is_absolute():
                        path = outputs / path
                    if _inside(path, outputs):          # never outside FRIDAY's own folder
                        doomed.add(path)
            doomed.add(cfg)
        if outputs.is_dir():
            doomed.update(outputs.glob("*-cloned.wav"))
            # "Mikrofonla konuş" recordings: the user's own voice, kept by older versions.
            doomed.update(p for p in outputs.iterdir() if RECORDING.fullmatch(p.name))
        for path in sorted(doomed):
            try:
                if path.is_file():
                    path.unlink()
                    deleted.append(path.name)
            except OSError as _swallowed_exc:
                _swallowed(_swallowed_exc)
    return deleted


CLONE_ENGINE_FILES = ("providers/tts_xtts.py",)
AUDIO_SUFFIXES = (".wav", ".mp3", ".flac", ".ogg", ".m4a", ".webm")


def purge_clone_engine(root: Path = ROOT, forget=None) -> list[str]:
    """Remove a locally added voice-clone engine (XTTS): its module file, its
    settings (the path to the user's recording) and the recording itself.

    The recording may sit outside FRIDAY's folder (for example in the user's
    home folder); it is deleted only because FRIDAY's own clone setting names
    it, and only if it is an audio file. Returns what was deleted."""
    gone = []
    for rel in CLONE_ENGINE_FILES:
        path = Path(root) / rel
        try:
            if path.is_file():
                path.unlink()
                gone.append(rel)
        except OSError as _swallowed_exc:
            _swallowed(_swallowed_exc)
    try:
        if forget is None:
            from memory.config_manager import forget_voice_clone as forget
        recordings = forget() or []
    except Exception:
        recordings = []
    for raw in recordings:
        path = Path(raw).expanduser()
        try:
            if path.suffix.lower() in AUDIO_SUFFIXES and path.is_file():
                path.unlink()
                gone.append(path.name)
        except OSError as _swallowed_exc:
            _swallowed(_swallowed_exc)
    return gone


def run_in_background(log=None) -> None:
    import threading

    def work():
        gone = []
        try:
            gone += purge_clone_engine()
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        try:
            gone += purge_user_voice()
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        if gone and callable(log):
            log(f"SYS: Kayıtlı sesin silindi ({len(gone)} dosya). FRIDAY artık yalnızca kendi sesini "
                f"ve JARVIS'in sesini kullanıyor.")
    threading.Thread(target=work, daemon=True, name="friday-voice-cleanup").start()

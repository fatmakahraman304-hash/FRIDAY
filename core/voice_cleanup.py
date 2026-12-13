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

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORDING = re.compile(r"(?:[0-9a-f]{8}-)?mikrofon-\d+\.(?:webm|m4a)")


def workspace_roots() -> list[Path]:
    roots = [ROOT / "memory" / "workspace", ROOT / "integrations" / "workspace" / "data"]
    try:
        import os
        extra = os.environ.get("FRIDAY_DATA_DIR")
        if extra:
            roots.append(Path(extra))
    except Exception:
        pass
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
            except OSError:
                pass
    return deleted


def run_in_background(log=None) -> None:
    import threading

    def work():
        try:
            gone = purge_user_voice()
        except Exception:
            return
        if gone and callable(log):
            log(f"SYS: Kayıtlı sesin silindi ({len(gone)} dosya). FRIDAY artık yalnızca kendi sesini "
                f"ve JARVIS'in sesini kullanıyor.")
    threading.Thread(target=work, daemon=True, name="friday-voice-cleanup").start()

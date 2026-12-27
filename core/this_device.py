"""Which computer this is: a stable id made once, and the name the user gave it (or its host name)."""
from __future__ import annotations

import platform
import uuid
from pathlib import Path

from core.swallowed import note as _swallowed

BASE_DIR = Path(__file__).resolve().parent.parent


def _id_file() -> Path:
    return BASE_DIR / "config" / "device_id"


def device_id() -> str:
    """A stable id for this install, created once."""
    p = _id_file()
    try:
        v = p.read_text(encoding="utf-8").strip()
        if v:
            return v
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    v = uuid.uuid4().hex[:12]
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(v, encoding="utf-8")
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    return v


def device_name() -> str:
    """The user's own name for this computer if set, else its host name."""
    try:
        from memory.config_manager import read_config
        cfg = read_config(BASE_DIR / "config" / "api_keys.json")
        name = str(cfg.get("device_name") or "").strip()
        if name:
            return name[:40]
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    return (platform.node() or "Bilgisayar")[:40]

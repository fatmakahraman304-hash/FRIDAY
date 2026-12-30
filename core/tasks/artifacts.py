"""What a background task really wrote, read back from the disk."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from core.swallowed import note as _swallowed


def written(engine, child):
    """Verify final bytes of successful write_file calls, not model claims."""
    root = (engine.store.workdir(child["id"]) / "files").resolve()
    expected = {}
    turns = engine.store.load_turns(child["id"])
    for before, after in zip(turns, turns[1:]):
        if not isinstance(before, dict) or not isinstance(after, dict):
            continue
        if before.get("role") != "model" or after.get("role") != "tool":
            continue
        for call, result in zip(before.get("calls") or [], after.get("results") or []):
            if not isinstance(call, dict) or not isinstance(result, dict):
                continue
            if (call.get("name") != "write_file" or call.get("id") != result.get("id")
                    or result.get("name") != "write_file"
                    or not str(result.get("result") or "").startswith("status=done action=write_file")):
                continue
            args = call.get("args") or {}
            if not isinstance(args, dict) or not isinstance(args.get("content"), str):
                continue
            target = Path(str(args.get("path") or "").strip() or "output.txt")
            target = (target if target.is_absolute() else root / target).resolve()
            if target == root or root not in target.parents:
                continue
            # TaskTools.write_text uses platform newline conversion.
            expected.pop(str(target), None)
            expected[str(target)] = args["content"].replace("\n", os.linesep).encode("utf-8")
            if len(expected) > 16:
                del expected[next(iter(expected))]
    checked = []
    for path, content in expected.items():
        target = Path(path)
        row = {"path": str(target.relative_to(root)), "status": "unavailable",
               "location": str(target), "checked_at": engine._clock()}
        try:
            # TaskTools itself limits writes to 2 MB; do not read an
            # unexpectedly large or non-regular file during verification.
            if target.is_file() and target.stat().st_size <= 2_000_000:
                actual = target.read_bytes()
                row["status"] = "verified" if actual == content else "changed"
                row["sha256"] = hashlib.sha256(actual).hexdigest()
        except OSError as _swallowed_exc:
            _swallowed(_swallowed_exc)
        checked.append(row)
    return checked

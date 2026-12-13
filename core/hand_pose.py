"""Hand poses from MediaPipe's 21 landmarks, and point-and-hold selection.

Landmarks (normalised image coordinates): 0 wrist; thumb 1-4; index 5-8;
middle 9-12; ring 13-16; pinky 17-20 (MCP, PIP, DIP, TIP).

    pose(points)    -> "point" | "pinch" | "open" | "fist" | ""
    PointSelect     hold the fingertip on the same target for HOLD_S -> chosen
"""
from __future__ import annotations

import math

FINGERS = {"index": (6, 8), "middle": (10, 12), "ring": (14, 16), "pinky": (18, 20)}
HOLD_S = 0.9          # how long to keep pointing at a book before it opens
GRACE_S = 0.25        # a jittery frame off the target does not restart the count


def _d(a, b) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _extended(points, finger: str) -> bool:
    pip, tip = FINGERS[finger]
    return _d(points[tip], points[0]) > _d(points[pip], points[0]) * 1.12


def _curled(points, finger: str) -> bool:
    pip, tip = FINGERS[finger]
    return _d(points[tip], points[0]) < _d(points[pip], points[0]) * 1.02


def pose(points) -> str:
    try:
        pts = [(float(p[0]), float(p[1])) for p in points]
        if len(pts) != 21:
            return ""
    except (TypeError, ValueError, IndexError):
        return ""
    palm = _d(pts[5], pts[17]) or 1e-6
    if _d(pts[4], pts[8]) / palm < 0.32:
        return "pinch"
    ext = {f: _extended(pts, f) for f in FINGERS}
    if ext["index"] and all(_curled(pts, f) for f in ("middle", "ring", "pinky")):
        return "point"
    if all(ext.values()):
        return "open"
    if not any(ext.values()):
        return "fist"
    return ""


def fingertip(points) -> tuple[float, float]:
    return float(points[8][0]), float(points[8][1])


class PointSelect:
    """Feed the target under the fingertip each frame; returns (target, progress, chosen)."""

    def __init__(self, hold_s: float = HOLD_S):
        self.hold_s = hold_s
        self.target, self.since, self.last_seen = -1, 0.0, 0.0
        self.fired = False

    def reset(self) -> None:
        self.target, self.fired = -1, False

    def feed(self, target: int, now: float):
        if target < 0:
            if self.target >= 0 and now - self.last_seen <= GRACE_S:
                return self.target, self.progress(now), -1
            self.reset()
            return -1, 0.0, -1
        if target != self.target:
            self.target, self.since, self.fired = target, now, False
        self.last_seen = now
        progress = self.progress(now)
        if progress >= 1.0 and not self.fired:
            self.fired = True
            return target, 1.0, target
        return target, progress, -1

    def progress(self, now: float) -> float:
        return 0.0 if self.target < 0 else min(1.0, (now - self.since) / self.hold_s)

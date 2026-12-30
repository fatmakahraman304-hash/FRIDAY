"""Real hand inference (MediaPipe) on Google's own sample picture, and what the Holo Masa makes of it. No webcam is opened.

    python tools/verify_holo_desk.py
"""
import sys
from pathlib import Path
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    import cv2
    import numpy as np
    from core.holo_desk import Hands, HandTracker, install_tracking
    model = install_tracking()
    # Source fixture used by Google's own Hand Landmarker notebook.
    with urlopen("https://storage.googleapis.com/mediapipe-tasks/hand_landmarker/woman_hands.jpg", timeout=30) as response:
        sample = response.read(4000000)
    bgr = cv2.imdecode(np.frombuffer(sample, np.uint8), cv2.IMREAD_COLOR)
    assert bgr is not None, "Public hand fixture unavailable"
    tracker = HandTracker(model)
    try:
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        found = tracker.detect(rgb, 0)
    finally:
        tracker.close()
    assert len(found) == 2 and all(len(h["points"]) == 21 for h in found), "Real inference failed to find 2 hands"
    hands = Hands().update(found, aspect=rgb.shape[1] / rgb.shape[0])
    assert len(hands) == 2 and {h["id"] for h in hands} == {"Left", "Right"}, hands
    print("PASS: real MediaPipe inference, 2 hands, 21 landmarks each; no webcam access")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

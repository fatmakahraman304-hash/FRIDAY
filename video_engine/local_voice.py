"""Runs in the voice engine's own Python (core/youtube_voices.py: Local): a JSON line in, a WAV file out. Nothing else leaves it.

in   {"n": 1, "text": "...", "voice": "F1", "lang": "tr"}
out  {"hazir": true} once the model is there; {"n": 1, "file": "..."} or {"n": 1, "hata": "..."} for each line
"""
import json
import re
import sys
import wave
from pathlib import Path


def put(**row):
    print(json.dumps(row, ensure_ascii=False), flush=True)


def main() -> int:
    model_dir, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    try:
        import numpy as np
        from supertonic import TTS
        tts = TTS(model="supertonic-3", model_dir=model_dir, auto_download=True)
        styles = {}
        put(hazir=True)
    except Exception as exc:
        put(hata=f"{type(exc).__name__}: {exc}"[:300])
        return 1
    for row in sys.stdin:
        n = None
        try:
            ask = json.loads(row)
            n = ask["n"]
            name = ask["voice"] if re.fullmatch(r"[MF][1-5]", ask["voice"]) else "F1"
            if name not in styles:
                styles[name] = tts.get_voice_style(name)
            text = re.sub(r"<(?!laugh>|sigh>|breath>)[^>]*>", ", ", ask["text"])
            ok, unknown = tts.model.text_processor.validate_text(text)
            if not ok:
                text = "".join(c for c in text if c not in set(unknown))
            wav, _dur = tts.synthesize(text, voice_style=styles[name], lang=ask["lang"], total_steps=10, speed=1.0)
            x = (np.clip(np.asarray(wav).reshape(-1), -1, 1) * 32767).astype("<i2")
            file = out / f"{n}.wav"
            with wave.open(str(file), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(int(tts.sample_rate))
                w.writeframes(x.tobytes())
            put(n=n, file=str(file))
        except Exception as exc:
            put(n=n, hata=f"{type(exc).__name__}: {exc}"[:300])
    return 0


if __name__ == "__main__":
    sys.exit(main())

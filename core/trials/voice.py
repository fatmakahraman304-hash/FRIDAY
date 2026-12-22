"""Trials: hearing and speaking. Microphone, speaker and downloaded voices are stand-ins; the code between is real."""
from __future__ import annotations

import asyncio
import io
import json
import sys
import time
import types
import wave

from core.trials import need, trial
from core.trials._kit import patch, use


def _tone(hz=(220.0, 900.0), seconds=0.064, rate=16000, start=0.0, noise=0.0):
    import numpy as np
    t = start + np.arange(int(seconds * rate)) / rate
    x = sum(np.sin(2 * np.pi * h * t) for h in hz) / len(hz)
    if noise:
        x = x + noise * np.random.default_rng(1).standard_normal(len(t))
    return (x * 9000).astype("int16")


@trial("wake", "sahte konuşma tanıyıcı")
def _wake(tmp):
    """The model folder is found, "Hey FRIDAY" wakes once, other words do not."""
    import numpy as np
    from core import wake_word as w
    need(w._model_path() is None, "model yokken hazır görünüyor")
    root = tmp / "vosk" / w.MODEL_NAME
    for part in ("am/final.mdl", "conf/model.conf", "graph/Gr.fst"):
        (root / part).parent.mkdir(parents=True, exist_ok=True)
        (root / part).write_text("x")
    phrase = list(w.KEYPHRASES)[0]

    class Rec:
        def __init__(self, *_a):
            self.said = ""

        def SetWords(self, _v):
            pass

        def Reset(self):
            pass

        def AcceptWaveform(self, pcm):
            self.said = phrase if np.frombuffer(pcm, "int16").max() > 5000 else "merhaba dünya"
            return True

        def Result(self):
            return json.dumps({"result": [{"word": x, "conf": 0.99} for x in self.said.split()]})
    fake = types.ModuleType("vosk")
    fake.Model, fake.KaldiRecognizer = (lambda _p: None), (lambda *_a: Rec())
    import importlib.machinery
    fake.__spec__ = importlib.machinery.ModuleSpec("vosk", None)
    hits = []
    with patch.dict(sys.modules, {"vosk": fake}), patch.dict("os.environ", {"VOSK_MODEL_PATH": str(tmp / "vosk")}):
        need(w.is_ready(), "indirilen model bulunamadı")
        d = w.WakeWordDetector(lambda: hits.append(1), logger=lambda *_: None)
        need(d.start(), "dinleme başlamadı")
        d.feed(np.zeros(800, "int16") + 10)
        time.sleep(0.15)
        need(not hits, "başka sözle uyandı")
        d.feed(np.zeros(800, "int16") + 9000)
        for _ in range(40):
            if hits:
                break
            time.sleep(0.05)
        d.stop()
    need(len(hits) == 1, f"'{phrase}' ile {len(hits)} kez uyandı")
    return True, "'Hey FRIDAY' bir kez uyandırdı, başka söz uyandırmadı"


@trial("push_to_talk", "sahte tuş")
def _ptt(_tmp):
    from core import hotkey
    seen = []
    p = hotkey.PushToTalk(seen.append)
    need(p.label == "Ctrl+Space" and hotkey.chord_label(("alt", "f9")) == "Alt+F9", "kısayol adı yanlış")
    for held in (True, True, False):
        p.set_held(held)
    need(seen == [True, False], f"basılı tut / bırak karıştı: {seen}")
    p.set_held(True)
    p.stop()
    need(seen[-1] is False, "durdurulunca mikrofon açık kaldı")
    return True, "basınca dinledi, bırakınca sustu, kapanınca açık kalmadı"


@trial("voice_level")
def _level(_tmp):
    from core import voice_level
    use("voice_volume", {"action": "set", "level": 100})
    use("voice_volume", {"action": "softer"})
    need(voice_level.settings()["level"] == 80, "ses kısılmadı")
    use("voice_volume", {"action": "night_off"})
    need(voice_level.settings()["night"] is False, "gece modu kapanmadı")
    use("voice_volume", {"action": "night_on"})
    need(voice_level.settings()["night"] is True, "gece modu açılmadı")
    use("voice_volume", {"action": "set", "level": 100})
    return True, "%100 → %80, gece modu açıldı ve kapandı"


@trial("echo", "üretilmiş ses")
def _echo(_tmp):
    """FRIDAY's own sentence coming back from the speaker is ignored; another voice on top of it is heard."""
    from core.echo import EchoGuard, band_energies
    need(band_energies(_tone((3000.0,)), 16000).argmax() != band_energies(_tone((300.0,)), 16000).argmax(), "ses bantları ayrılmıyor")
    g, own, other, t = EchoGuard(), 0, 0, 100.0
    for i in range(60):
        out = _tone((300.0, 1300.0), start=i * 0.064, rate=24000)
        g.note_output(out, 24000, 0.5, when=t)
        mic = _tone((300.0, 1300.0), start=i * 0.064)
        own += g.is_user_speech(mic, 16000, 0.3, when=t + 0.02)
        t += 0.064
    for i in range(12):
        g.note_output(_tone((300.0, 1300.0), rate=24000), 24000, 0.5, when=t)
        other += g.is_user_speech(_tone((500.0, 2200.0, 4300.0)), 16000, 0.4, when=t + 0.02)
        t += 0.064
    need(own == 0, f"kendi sesini {own} kez kullanıcı sandı")
    need(other >= 10, f"araya giren sesi duymadı ({other}/12)")
    return True, "kendi sesi 60/60 yok sayıldı, araya giren ses duyuldu"


@trial("whisper", "sahte ses modeli")
def _whisper(_tmp):
    import numpy as np
    seen = {}

    class Model:
        def __init__(self, name, **k):
            seen["model"] = name

        def transcribe(self, audio, **k):
            seen.update(n=len(audio), **k)
            return [types.SimpleNamespace(text="Merhaba"), types.SimpleNamespace(text="FRIDAY")], None
    fake = types.ModuleType("faster_whisper")
    fake.WhisperModel = Model
    with patch.dict(sys.modules, {"faster_whisper": fake}):
        from core.stt import WhisperSTT
        text = WhisperSTT("base", "tr").transcribe(np.zeros(16000, "float32"))
    need(text == "Merhaba FRIDAY" and seen["language"] == "tr" and seen["n"] == 16000, f"yazıya dökülmedi: {text!r} {seen}")
    return True, "ses yazıya döküldü, dil Türkçe olarak iletildi"


async def _all(gen):
    return b"".join([p async for p in gen])


@trial("tts_engines", "sahte ses motorları")
def _tts(tmp):
    """Piper, ElevenLabs and the system voice each turn a sentence into sound for the speaker."""
    from providers import tts_elevenlabs as el
    from providers import tts_piper as pp
    from providers import tts_system as ts
    done = []
    pcm = _tone(seconds=0.5, rate=22050).tobytes()
    # Piper
    said = []
    fake = types.ModuleType("piper")
    voice = types.SimpleNamespace(config=types.SimpleNamespace(sample_rate=22050),
                                  synthesize=lambda s, *_a: said.append(s) or [types.SimpleNamespace(audio_int16_bytes=pcm)])
    fake.PiperVoice = types.SimpleNamespace(load=lambda _p: voice)
    fake.SynthesisConfig = lambda **_k: None
    (tmp / "tr_TR-deneme-medium.onnx").write_bytes(b"x")
    with patch.dict(sys.modules, {"piper": fake}), patch.object(pp, "_VOICE_DIR", tmp):
        out = asyncio.run(_all(pp.PiperTTS({"voice": "tr_TR-deneme-medium"}).speak("Merhaba patron.", language="tr")))
    need(said and len(out) > 20000, "Piper ses üretmedi")
    done.append("Piper")
    # ElevenLabs: its server is a stand-in on this computer
    from core.trials._kit import server

    def answer(m, path, _b, h):
        if h.get("xi-api-key") != "deneme-anahtari":
            return 401, {"detail": "no key"}
        if m == "GET":
            return 200, {"voices": [{"voice_id": "a" * 20, "name": "Stok", "category": "premade"}]}
        return 200, pcm, "audio/pcm"
    with server(answer) as (url, seen):
        engine = el.ElevenLabsTTS({"api_key": "deneme-anahtari", "voice_id": "a" * 20})
        engine.base = url
        with patch.object(el, "API", url):
            out = asyncio.run(_all(engine.speak("Merhaba patron.")))
    need(any("Merhaba patron" in json.loads(b)["text"] for m, _p, b, _h in seen if m == "POST") and out, "ElevenLabs'e cümle gitmedi")
    done.append("ElevenLabs")
    # the computer's own voice
    wav = io.BytesIO()
    with wave.open(wav, "wb") as f:
        f.setnchannels(1), f.setsampwidth(2), f.setframerate(22050), f.writeframes(pcm)

    def speak(_self, text_file, wav_file):
        need("Merhaba patron" in open(text_file, encoding="utf-8").read(), "sistem sesine cümle gitmedi")
        open(wav_file, "wb").write(wav.getvalue())
    with patch.multiple(ts.SystemTTS, _windows=speak, _linux=speak, _macos=speak):
        out = asyncio.run(_all(ts.SystemTTS({}).speak("Merhaba patron.")))
    need(len(out) > 20000, "sistem sesi üretilmedi")
    done.append("sistem sesi")
    # Kokoro: the pieces it hands to the speaker
    from providers import tts_kokoro
    need(hasattr(tts_kokoro, "KokoroTTS"), "Kokoro yok")
    return True, ", ".join(done) + ": cümle sese dönüştü"


@trial("voice_session", "sahte Gemini Live")
def _voice_session(_tmp):
    """The live session's own set-up is built from the installed tools (no window, no microphone, no network)."""
    import ast
    from pathlib import Path
    from core.trials._kit import registry
    acts, plugs = registry()
    names = [d["name"] for d in acts.get_tool_declarations() + plugs.get_tool_declarations()]
    need(len(names) == len(set(names)) > 80, f"araç listesi bozuk ({len(names)}, tekrar {len(names) - len(set(names))})")
    src = (Path(__file__).resolve().parents[2] / "main.py").read_text(encoding="utf-8")
    cls = next(n for n in ast.parse(src).body if isinstance(n, ast.ClassDef) and n.name == "FridayLive")
    have = {m.name for m in cls.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))}
    need({"_build_config", "_execute_tool"} <= have, f"canlı oturum parçaları eksik: {sorted(have)[:5]}")
    from providers.schema import strip_meta
    from google.genai import types as gt
    tool = gt.Tool(function_declarations=strip_meta([{k: v for k, v in d.items() if k in ("name", "description", "parameters")}
                                                     for d in acts.get_tool_declarations() + plugs.get_tool_declarations()]))
    need(len(tool.function_declarations) == len(names), "Gemini araç listesini kabul etmedi")
    return True, f"{len(names)} araç Gemini Live biçimine çevrildi"


@trial("audio_devices", "sahte ses aygıtları")
def _devices(_tmp):
    from core import audio_devices as ad
    found = {"input": ["Kulaklık Mikrofonu", "Dahili Mikrofon"], "output": ["Hoparlör"]}
    with patch.object(ad, "_query", lambda: found), patch.object(ad, "_cache", None):
        need(ad.list_devices("input", refresh=True) == found["input"] and ad.list_devices("output") == ["Hoparlör"], "aygıt listesi yanlış")
        need(ad.resolve("Çıkarılmış Kulaklık", "input") is None, "takılı olmayan aygıtta ısrar ediyor")
        need(ad.resolve("", "output") is None, "seçim yokken sistem aygıtı kullanılmıyor")
    return True, "aygıtlar listelendi; çıkarılan kulaklıkta sistem aygıtına döndü"

"""Tartışma Odası: JARVIS and FRIDAY, two different free brains, in one room with you.

You say something; JARVIS answers, FRIDAY answers him (and you), and the room
shows how close the two are to agreeing. Say "devam" and they go another round
without you; "özetle" sums the debate up; "dur" stops whoever is talking.

Brains — both free:
  FRIDAY  core.gemini (her own brain, SMART tier)
  JARVIS  NVIDIA Build (free key) — Kimi / Nemotron / GLM, whichever the account
          has; else the free provider pool (Groq, Cerebras …) if switched on;
          else Gemini as a stand-in, and the room says so plainly.

This module is pure logic: no Qt. The room widget (gui/debate_room.py) feeds it
lines and receives events through `on_event(kind, data)` on a worker thread:

  ("thinking", {"who"})            a speaker is composing
  ("line", {"who", "text", "model"})
  ("speaking", {"who"}) / ("quiet", {})
  ("consensus", {"value": 0..100})
  ("error", {"who", "text"})
  ("idle", {})
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import json
import queue
import re
import threading
import weakref
import urllib.error
import urllib.request

_speaking = threading.Event()


def is_speaking() -> bool:
    """True while the room is talking out loud — the microphone ignores it."""
    return _speaking.is_set()


USER, JARVIS, FRIDAY, SUMMARY = "siz", "jarvis", "friday", "özet"
NAMES = {USER: "SİZ", JARVIS: "JARVIS", FRIDAY: "FRIDAY", SUMMARY: "ÖZET"}
MAX_LINES = 60                     # what the brains see of the transcript
# JARVIS: models from a different family than FRIDAY's Gemini, best first.
JARVIS_PREFERRED = ("moonshotai/kimi-k2.6", "nvidia/nemotron-3-ultra-550b-a55b",
                    "nvidia/nemotron-3-super-120b-a12b", "z-ai/glm-5.3",
                    "stepfun-ai/step-5-preview", "nvidia/nemotron-3.5-lightning-30b-a3b")

PERSONA = {
    JARVIS: (
        "Sen JARVIS'sin: sakin, kibar, ölçülü bir İngiliz uşak zekâsı. Kullanıcıya 'efendim' "
        "dersin. Kanıta dayanırsın, emin olmadığını açıkça söylersin, aceleci sonuçlardan "
        "kaçınırsın. FRIDAY ile aynı odadasın; onun söylediklerine adıyla değinirsin, haklıysa "
        "kabul edersin, eksikse kibarca düzeltirsin."),
    FRIDAY: (
        "Sen FRIDAY'sin: zeki, sıcak, açık sözlü ve biraz iğneleyici; insan gibi, akıcı konuşursun. Kullanıcıya 'patron' "
        "dersin. JARVIS ile aynı odadasın; onun söylediklerine adıyla değinirsin, gözden "
        "kaçırdığı noktayı yakalarsın, katıldığın yerde açıkça katılırsın. Sırf karşı çıkmak "
        "için karşı çıkmazsın."),
}
RULES = (
    "Kurallar: Türkçe konuş. Sadece kendi repliğini yaz, 2-4 cümle, başına isim etiketi koyma. "
    "Uydurma rakam, kaynak ya da alıntı verme; bilmiyorsan bilmediğini söyle. Kullanıcı "
    "birinize hitap ettiyse önce o soruya cevap ver. Tartışmayı ilerlet, kendini tekrar etme.")


class BrainError(RuntimeError):
    pass


# ── brains ──────────────────────────────────────────────────────────────────
def _openai_chat(base: str, key: str, model: str, messages: list, timeout: float = 60) -> str:
    payload = {"model": model, "messages": messages, "temperature": 0.75,
               "max_tokens": 600, "stream": False}
    req = urllib.request.Request(
        base.rstrip("/") + "/chat/completions", method="POST",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            answer = json.loads(resp.read(2_000_000).decode("utf-8"))
    except urllib.error.HTTPError as exc:          # never echo the body: it can carry the key
        raise BrainError(f"HTTP {exc.code}") from None
    except (OSError, ValueError):
        raise BrainError("bağlantı yok") from None
    choices = answer.get("choices") or [] if isinstance(answer, dict) else []
    text = ((choices[0] or {}).get("message") or {}).get("content") if choices else None
    if not isinstance(text, str) or not text.strip():
        raise BrainError("boş yanıt")
    return text


class Brain:
    """One speaker's model. `reply(system, prompt)` -> text, raises BrainError."""

    def __init__(self, label: str, fn, *, stand_in: bool = False):
        self.label, self._fn, self.stand_in = label, fn, stand_in

    def reply(self, system: str, prompt: str) -> str:
        return self._fn(system, prompt)


def _gemini_brain(label: str = "gemini") -> Brain:
    def fn(system, prompt):
        from core import gemini
        text = gemini.text(system + "\n\n" + prompt, tier=gemini.SMART, timeout_ms=45_000)
        if not text:
            raise BrainError("Gemini yanıt vermedi")
        return text
    return Brain(label, fn)


def friday_brain() -> Brain:
    return _gemini_brain("gemini")


def _short(model: str) -> str:
    return model.rsplit("/", 1)[-1]


def jarvis_brain() -> Brain:
    """A model of a different family from FRIDAY's — free — or Gemini as a stand-in."""
    try:
        from core import nvidia_account
        key = nvidia_account.api_key()
        if key:
            listing, _ = nvidia_account._get_models(key)
            pool = [m for m in JARVIS_PREFERRED if listing is None or m in listing] \
                or nvidia_account.available_models(key)
            if pool:
                def fn(system, prompt, _models=tuple(pool[:3]), _key=key):
                    last = None
                    for model in _models:
                        try:
                            return _openai_chat(nvidia_account.BASE_URL, _key, model,
                                                [{"role": "system", "content": system},
                                                 {"role": "user", "content": prompt}])
                        except BrainError as exc:
                            last = exc
                    raise BrainError(f"NVIDIA: {last}")
                return Brain(_short(pool[0]), fn)
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    try:
        from core import free_models
        specs = [s for s in free_models.specs("smart") if s[2] and s[3]]
        if specs:
            def fn(system, prompt, _specs=tuple(specs[:3])):
                last = None
                for _vendor, model, base, key in _specs:
                    try:
                        return _openai_chat(base, key, model,
                                            [{"role": "system", "content": system},
                                             {"role": "user", "content": prompt}])
                    except BrainError as exc:
                        last = exc
                raise BrainError(f"ücretsiz havuz: {last}")
            return Brain(_short(specs[0][1]), fn)
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    brain = _gemini_brain("gemini (yedek)")
    brain.stand_in = True
    return brain


# ── text helpers ────────────────────────────────────────────────────────────
_TAG = re.compile(r"^\s*\**\s*(jarvis|friday|siz|özet)\s*\**\s*[:：-]\s*", re.I)
_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)


def clean(text: str, limit: int = 900) -> str:
    """Strip reasoning blocks, a leading name tag and markdown noise."""
    text = _THINK.sub("", str(text or ""))
    text = _TAG.sub("", text.strip())
    text = re.sub(r"[*_#`]+", "", text)
    text = re.sub(r"\s+\n", "\n", text).strip()
    if len(text) > limit:
        cut = text[:limit]
        end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
        text = cut[:end + 1] if end > limit // 2 else cut.rstrip() + "…"
    return text


def addressed(text: str) -> str:
    """Which speaker the user named first, or ''."""
    low = (text or "").casefold()
    hits = [(low.find(n), who) for who, n in ((JARVIS, "jarvis"), (FRIDAY, "friday")) if n in low]
    return min(hits)[1] if hits else ""


def order_for(text: str) -> tuple[str, str]:
    return (FRIDAY, JARVIS) if addressed(text) == FRIDAY else (JARVIS, FRIDAY)


# ── the room ────────────────────────────────────────────────────────────────
_rooms: weakref.WeakSet = weakref.WeakSet()          # so that "acil dur" (core/hold.py) can quieten them


class DebateRoom:
    def __init__(self, on_event=None, brains: dict | None = None, consensus_fn=None):
        _rooms.add(self)
        self.on_event = on_event or (lambda kind, data: None)
        self._brains = brains
        self._consensus_fn = consensus_fn
        self.topic = ""
        self.lines: list[dict] = []
        self.consensus: int | None = None
        self._jobs: queue.Queue = queue.Queue()
        self._cancel = threading.Event()
        self._lock = threading.Lock()
        self._worker: threading.Thread | None = None
        self.busy = False
        self.speak = None              # optional callable(who, text): blocking voice

    # brains are resolved lazily, off the Qt thread
    def brains(self) -> dict:
        if self._brains is None:
            self._brains = {JARVIS: jarvis_brain(), FRIDAY: friday_brain()}
        return self._brains

    def labels(self) -> dict:
        b = self._brains or {}
        return {who: getattr(b.get(who), "label", "…") for who in (JARVIS, FRIDAY)}

    def stats(self) -> dict:
        chars = sum(len(l["text"]) for l in self.lines)
        return {"chars": chars, "tokens": chars // 4,
                "turns": sum(1 for l in self.lines if l["who"] in (JARVIS, FRIDAY))}

    # ── commands (any thread) ──
    def open(self, topic: str = "") -> None:
        self.topic = str(topic or "").strip()[:200]
        self._submit(("open", self.topic))

    def say(self, text: str) -> bool:
        text = str(text or "").strip()
        if not text:
            return False
        self._cancel.clear()
        self._submit(("say", text[:1500]))
        return True

    def proceed(self) -> None:
        self._cancel.clear()
        self._submit(("round", ""))

    def summarize(self) -> None:
        self._cancel.clear()
        self._submit(("summary", ""))

    def stop(self) -> None:
        """Stop the current speaker and drop queued turns."""
        self._cancel.set()
        while not self._jobs.empty():           # an empty queue is the normal end, not an error
            try:
                self._jobs.get_nowait()
            except queue.Empty:
                break

    def close(self) -> None:
        self.stop()
        self._jobs.put(None)

    def _submit(self, job) -> None:
        self._jobs.put(job)
        with self._lock:
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._loop, daemon=True, name="friday-debate")
                self._worker.start()

    # ── worker ──
    def _loop(self) -> None:
        while True:
            try:
                job = self._jobs.get(timeout=120)
            except queue.Empty:
                return
            if job is None:
                return
            kind, arg = job
            self.busy = True
            try:
                if kind == "open":
                    self.brains()
                    self.on_event("ready", {"labels": self.labels(),
                                            "stand_in": bool(getattr(self.brains()[JARVIS], "stand_in", False))})
                elif kind == "say":
                    self._add(USER, arg, "")
                    self._round(order_for(arg))
                elif kind == "round":
                    if not any(l["who"] == USER for l in self.lines) and not self.topic:
                        self.on_event("error", {"who": "", "text": "Önce bir konu ya da soru söyle."})
                    else:
                        last = next((l["who"] for l in reversed(self.lines) if l["who"] in (JARVIS, FRIDAY)), FRIDAY)
                        self._round((FRIDAY, JARVIS) if last == JARVIS else (JARVIS, FRIDAY))
                elif kind == "summary":
                    self._summary()
            except Exception as exc:          # a room must never die silently
                self.on_event("error", {"who": "", "text": f"Oda hatası: {type(exc).__name__}"})
            finally:
                self.busy = False
                if self._jobs.empty():
                    self.on_event("idle", {})

    def _add(self, who: str, text: str, model: str) -> dict:
        line = {"who": who, "text": text, "model": model}
        self.lines.append(line)
        self.on_event("line", dict(line, stats=self.stats()))
        return line

    def _transcript(self) -> str:
        rows = [f"{NAMES[l['who']]}: {l['text']}" for l in self.lines[-MAX_LINES:]]
        return "\n".join(rows) or "(henüz kimse konuşmadı)"

    def _prompt(self, who: str) -> str:
        head = f"Tartışma konusu: {self.topic}\n" if self.topic else ""
        return (f"{head}Odadaki konuşma:\n{self._transcript()}\n\n"
                f"Şimdi sıra sende ({NAMES[who]}). Sadece kendi repliğini yaz.")

    def _turn(self, who: str) -> bool:
        if self._cancel.is_set():
            return False
        brain = self.brains()[who]
        self.on_event("thinking", {"who": who})
        try:
            text = clean(brain.reply(PERSONA[who] + "\n" + RULES, self._prompt(who)))
        except Exception as exc:
            self.on_event("error", {"who": who, "text": f"{NAMES[who]} cevap veremedi ({exc})."})
            return False
        if self._cancel.is_set() or not text:
            return False
        self._add(who, text, brain.label)
        if self.speak is not None and not self._cancel.is_set():
            self.on_event("speaking", {"who": who})
            try:
                self.speak(who, text)
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
            self.on_event("quiet", {})
        return True

    def _round(self, order) -> None:
        spoke = [self._turn(who) for who in order]
        if any(spoke) and not self._cancel.is_set():
            self._score()

    def _score(self) -> None:
        recent = [l for l in self.lines if l["who"] in (JARVIS, FRIDAY)][-4:]
        if len(recent) < 2:
            return
        value = None
        try:
            if self._consensus_fn is not None:
                value = self._consensus_fn(recent)
            else:
                from core import gemini
                data = gemini.as_json(
                    "JARVIS ile FRIDAY'in son replikleri aşağıda. İkisinin ne kadar uzlaştığını "
                    "0 (tamamen karşıt) ile 100 (tamamen aynı görüş) arasında puanla. Sadece JSON: "
                    '{"uzlasma": sayı}\n\n' + "\n".join(f"{NAMES[l['who']]}: {l['text']}" for l in recent),
                    tier=gemini.FAST, timeout_ms=12_000)
                value = (data or {}).get("uzlasma") if isinstance(data, dict) else None
            value = max(0, min(100, int(round(float(value))))) if value is not None else None
        except (TypeError, ValueError, Exception):
            value = None
        if value is not None:
            self.consensus = value
            self.on_event("consensus", {"value": value})

    def _summary(self) -> None:
        if not any(l["who"] in (JARVIS, FRIDAY) for l in self.lines):
            self.on_event("error", {"who": "", "text": "Özetlenecek bir tartışma yok."})
            return
        self.on_event("thinking", {"who": FRIDAY})
        system = ("Tarafsız bir moderatörsün. Türkçe, en fazla 5 kısa cümleyle özetle: JARVIS'in "
                  "görüşü, FRIDAY'in görüşü, uzlaştıkları nokta, açık kalan soru.")
        try:
            text = clean(self.brains()[FRIDAY].reply(system, "Konuşma:\n" + self._transcript()), 1200)
        except Exception as exc:
            self.on_event("error", {"who": FRIDAY, "text": f"Özet çıkarılamadı ({exc})."})
            return
        self._add(SUMMARY, text, self.brains()[FRIDAY].label)


# ── voices ──────────────────────────────────────────────────────────────────
VOICES = {JARVIS: "Charon", FRIDAY: "Aoede", SUMMARY: "Aoede"}   # = config_manager JARVIS_VOICE / FRIDAY_VOICE
def make_speaker():
    """A blocking speak(who, text) using Gemini TTS with the user's own Gemini key
    (two different voices), or None when that is not possible."""
    try:
        from core import gemini
        key = gemini.api_key()
        import sounddevice  # noqa: F401  (playback)
    except Exception:
        return None
    if not key:
        return None

    def speak(who: str, text: str) -> None:
        import asyncio
        import numpy as np
        import sounddevice as sd
        from providers.tts_gemini import GeminiTTS
        tts = GeminiTTS({"api_key": key})

        async def collect():
            out = bytearray()
            async for chunk in tts.speak(text, VOICES.get(who, "Aoede")):
                out.extend(chunk)
            return bytes(out)

        pcm = asyncio.run(collect())
        if not pcm:
            return
        _speaking.set()
        try:
            sound = np.frombuffer(pcm, dtype=np.int16)
            sd.play(sound, 24000)
            from core.audio_devices import wait_played
            wait_played(len(sound) / 24000)
        finally:
            _speaking.clear()
    return speak


def stop_voice() -> None:
    try:
        import sounddevice as sd
        sd.stop()
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    _speaking.clear()

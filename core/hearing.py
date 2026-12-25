"""Which of Google's Live models understands THIS person, through THIS microphone? Measured, not believed.

Every Live model has reports of hearing badly in its own way: one ends the turn while the user is still talking, one writes down
words nobody said, one sometimes does not hear at all. Which one is best today cannot be read anywhere, so FRIDAY finds out: the
user reads six short sentences aloud, the same recording is spoken to every model at the speed it was said, and each has to pass
on what it was asked to do. The best one holds the conversation from then on.

The recording stays in memory and goes only to the Live models of the user's own key; what is kept is the marks.
No Qt here; the microphone is lent by main.py (`player.lend_mic`).
"""
from __future__ import annotations

import asyncio
import re
import threading
import time
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from core.library import fold
from core.swallowed import note as _swallowed

NS = "hearing"
RATE = 16000
BLOCK = 2048                              # bytes: 1024 samples, as the microphone gives them
BLOCK_S = BLOCK / 2 / RATE
QUIET_S = 1.6                             # this long without speech: the sentence is over (longer than a pause inside one)
WAIT_S = 20.0                             # for the user to begin
LONGEST_S = 14.0
ANSWER_S = 7.0
BETTER = 0.04                             # a change of model must be worth it
SENTENCES = ("Blender'ı aç ve yeni bir proje başlat.",
             "Salonun duvarını yirmi santim sola kaydır.",
             "Işığı kapatma, sadece biraz kıs.",
             "Yarın saat üçte Ahmet Bey'i ara.",
             "Önce müziği durdur… sonra bana planı göster.",
             "Merdiven boşluğunu iki katına çıkar.")
SYSTEM = ("Kullanıcı Türkçe konuşuyor ve sana iş veriyor. Her cümlesinde yalnız 'gorev' aracını bir kez çağır; 'is' alanına ondan ne istediğini, "
          "duyduğun kelimelerle ve eksiksiz yaz. Duymadığın hiçbir şeyi ekleme. Sonra yalnız 'tamam' de.")
TOOL = {"name": "gorev", "description": "Kullanıcının verdiği iş.",
        "parameters": {"type": "OBJECT", "properties": {"is": {"type": "STRING", "description": "istenen iş, kullanıcının kelimeleriyle"}}, "required": ["is"]}}
_NUMBERS = {"bir": "1", "iki": "2", "uc": "3", "ucte": "3te", "yirmi": "20", "santimetre": "santim", "cm": "santim"}


# ── marks ──────────────────────────────────────────────────────────────────
def words(text: str) -> str:
    return " ".join(_NUMBERS.get(w, w) for w in re.findall(r"[^\W_]+", re.sub(r"['’]", "", fold(text))))


def likeness(said: str, heard: str) -> float:
    return SequenceMatcher(None, words(said), words(heard), autojunk=False).ratio() if heard.strip() else 0.0


@dataclass
class Mark:
    model: str
    heard: list = field(default_factory=list)          # (what was written down, what was understood, cut short?)
    problem: str = ""

    @property
    def score(self) -> float:
        if self.problem or not self.heard:
            return 0.0
        each = [0.4 * likeness(s, wrote) + 0.6 * likeness(s, took) - (0.2 if cut else 0.0) for s, (wrote, took, cut) in zip(SENTENCES, self.heard)]
        return max(0.0, sum(each) / len(each))

    def line(self) -> str:
        name = short(self.model)
        if self.problem:
            return f"{name}: denenemedi ({self.problem})"
        cuts, deaf = sum(c for *_x, c in self.heard), sum(not w and not t for w, t, _c in self.heard)
        return f"{name}: %{round(100 * self.score)}" + (f", {cuts} cümlede sözü kesti" if cuts else "") + (f", {deaf} cümleyi hiç duymadı" if deaf else "")


def short(model: str) -> str:
    return str(model).split("/")[-1]


def best(marks: list[Mark], now: str) -> str:
    """The model to talk to from here on; the present one unless another is clearly better."""
    good = [m for m in marks if not m.problem and m.score > 0]
    if not good:
        return now
    top = max(good, key=lambda m: m.score)
    mine = next((m.score for m in good if m.model == now), 0.0)
    return top.model if top.score > mine + BETTER else now


# ── the user's voice ───────────────────────────────────────────────────────
class Reader:
    """Cuts one spoken sentence out of the microphone's blocks."""

    def __init__(self):
        self.done = threading.Event()
        self._all: list[bytes] = []
        self._floor: list[float] = []
        self._loud = self._still = 0
        self._from = -1

    @staticmethod
    def level(block: bytes) -> float:
        import numpy as np
        x = np.frombuffer(block, dtype=np.int16).astype(np.float32)
        return float(np.sqrt((x * x).mean())) if len(x) else 0.0

    def feed(self, block: bytes) -> None:
        if self.done.is_set():
            return
        level = self.level(block)
        self._all.append(block)
        self._floor = sorted([*self._floor, level])[:12]             # the room, from its quietest moments
        speech = level > max(120.0, 3.0 * self._floor[len(self._floor) // 2])
        if self._from < 0:
            self._loud = self._loud + 1 if speech else 0
            if self._loud >= 3:
                self._from = max(0, len(self._all) - 3 - int(0.4 / BLOCK_S))
            return
        self._still = 0 if speech else self._still + 1
        if self._still * BLOCK_S >= QUIET_S or (len(self._all) - self._from) * BLOCK_S >= LONGEST_S:
            self.done.set()

    def clip(self) -> bytes:
        end = len(self._all) - max(0, self._still - int(0.2 / BLOCK_S))
        return b"".join(self._all[self._from:end]) if self._from >= 0 else b""


def read_aloud(player, stop) -> list[bytes]:
    """The six sentences in the user's voice; [] when nobody read."""
    clips = []
    end = time.monotonic() + 12
    calm = 0
    while time.monotonic() < end and calm < 8 and not stop.is_set():       # she finishes her own sentence first
        calm = 0 if player.friday_talking() else calm + 1
        time.sleep(0.15)
    try:
        for i, sentence in enumerate(SENTENCES, 1):
            reader = Reader()
            player.lend_mic(reader.feed)
            player.show_content("Kulak sınavı", f"{i} / {len(SENTENCES)}   Şunu her zamanki gibi oku:\n\n{sentence}")
            begin = time.monotonic()
            while not reader.done.wait(0.1):
                if stop.is_set() or (reader._from < 0 and time.monotonic() - begin > WAIT_S) or time.monotonic() - begin > WAIT_S + LONGEST_S + QUIET_S:
                    return []
            clips.append(reader.clip())
    finally:
        player.lend_mic(None)
    return clips


# ── the models ─────────────────────────────────────────────────────────────
def _config(model: str):
    from google.genai import types

    from core import gemini
    return types.LiveConnectConfig(
        response_modalities=["AUDIO"], system_instruction=SYSTEM, output_audio_transcription={},
        input_audio_transcription=gemini.ears(model), tools=[{"function_declarations": gemini.live_tools(model, [TOOL])}])


def _connect(model: str):
    from google import genai

    from core import gemini
    return genai.Client(api_key=gemini.api_key(), http_options={"api_version": "v1beta"}).aio.live.connect(model=model, config=_config(model))


async def _try(model: str, clips: list[bytes], connect, stop) -> Mark:
    from google.genai import types
    mark, seen = Mark(model), []

    async def listen(session):
        while True:
            async for r in session.receive():
                now = time.monotonic()
                sc = r.server_content
                if sc and sc.input_transcription and sc.input_transcription.text:
                    seen.append((now, "in", sc.input_transcription.text))
                if sc and sc.output_transcription and sc.output_transcription.text:
                    seen.append((now, "out", ""))
                if r.tool_call:
                    for call in r.tool_call.function_calls:
                        seen.append((now, "tool", str((call.args or {}).get("is") or "")))
                    await session.send_tool_response(function_responses=[types.FunctionResponse(id=c.id, name=c.name, response={"result": "tamam"})
                                                                         for c in r.tool_call.function_calls])
                if sc and sc.turn_complete:
                    seen.append((now, "turn", ""))

    async def speak(session, pcm: bytes, at: float) -> float:
        for i in range(0, len(pcm), BLOCK):
            await session.send_realtime_input(audio=types.Blob(data=pcm[i:i + BLOCK], mime_type=f"audio/pcm;rate={RATE}"))
            at += BLOCK_S
            await asyncio.sleep(max(0.0, at - time.monotonic()))
        return at

    cm = connect(model)
    session = await asyncio.wait_for(cm.__aenter__(), 15)
    ears = asyncio.create_task(listen(session))
    try:
        for clip in clips:
            if stop.is_set() or ears.done():
                break
            seen.clear()
            over = await speak(session, clip, time.monotonic())
            hush = asyncio.create_task(speak(session, bytes(int(ANSWER_S * RATE) * 2), over))       # a microphone goes on after a sentence
            while time.monotonic() - over < ANSWER_S and not ears.done():
                kinds = [k for _t, k, _x in seen]
                if "turn" in kinds and ("tool" in kinds or "out" in kinds) and time.monotonic() - seen[-1][0] > 0.7:
                    break
                await asyncio.sleep(0.05)
            hush.cancel()
            await asyncio.gather(hush, return_exceptions=True)
            from core.live_transcript import combined_text, merge_input_chunk
            wrote: list = []
            for _t, kind, text in seen:
                if kind == "in":
                    wrote = merge_input_chunk(wrote, text)
            cut = any(k in ("turn", "tool", "out") and t < over - 0.3 for t, k, _x in seen)
            mark.heard.append((combined_text(wrote), " ".join(x for _t, k, x in seen if k == "tool"), cut))
        if ears.done() and ears.exception() is not None:
            raise ears.exception()
    finally:
        ears.cancel()
        await asyncio.gather(ears, return_exceptions=True)
        try:
            await cm.__aexit__(None, None, None)
        except Exception as exc:
            _swallowed(exc)
    return mark


def compare(clips: list[bytes], models, connect=_connect, stop=None, told=lambda _t: None) -> list[Mark]:
    stop, marks = stop or threading.Event(), []
    for i, model in enumerate(models, 1):
        if stop.is_set():
            break
        told(f"{i} / {len(models)}   {short(model)} aynı cümleleri dinliyor…")
        try:
            marks.append(asyncio.run(asyncio.wait_for(_try(model, clips, connect, stop), 30 + len(clips) * (LONGEST_S + ANSWER_S))))
        except Exception as exc:
            _swallowed(exc)
            marks.append(Mark(model, problem=_why(str(exc) or type(exc).__name__)))
    return marks


def _why(err: str) -> str:
    from core import gemini
    return "kotası dolu" if gemini.is_quota_error(err) else "bu anahtara kapalı" if gemini.is_gone_error(err) else err.split("\n")[0][:60]


# ── the whole of it ────────────────────────────────────────────────────────
_running: dict = {"thread": None, "stop": None}


def busy() -> bool:
    t = _running["thread"]
    return t is not None and t.is_alive()


def stop() -> bool:
    if busy():
        _running["stop"].set()
        return True
    return False


def report(marks: list[Mark], now: str, chosen: str) -> str:
    rows = sorted(marks, key=lambda m: -m.score)
    head = (f"Seni en iyi anlayan model {short(chosen)}; artık onunla konuşuyorum." if chosen != now else
            f"Şu anki model ({short(now)}) seni en iyi anlayan; değiştirmedim." if any(m.score for m in marks) else "Hiçbir model denenemedi; bir şey değiştirmedim.")
    out = [head, "", *("- " + m.line() for m in rows)]
    tried = next((m for m in rows if m.model == chosen and m.heard), None)
    if tried:
        wrong = [(s, took or wrote or "(hiç)") for s, (wrote, took, _c) in zip(SENTENCES, tried.heard) if max(likeness(s, took), likeness(s, wrote)) < 0.8]
        if wrong:
            out += ["", "Onun da tam anlamadıkları:", *(f"- “{s}” → {w}" for s, w in wrong)]
        if tried.score < 0.6:
            out += ["", "En iyisi bile zor duyuyor: sorun modelde değil, büyük olasılıkla mikrofonda (uzak, kısık ya da gürültülü)."]
    return "\n".join(out)


def exam(player, *, clips=None, connect=_connect, wait: bool = False) -> str:
    """Starts it; '' when it has begun, else why not."""
    from core import gemini
    if busy():
        return "Kulak sınavı zaten sürüyor."
    if not callable(getattr(player, "lend_mic", None)):
        return "Kulak sınavı bilgisayardaki FRIDAY'da yapılır."
    halt = threading.Event()

    def work():
        try:
            got = clips if clips is not None else read_aloud(player, halt)
            if not got:
                player.show_content("Kulak sınavı", "Sesini duymadım, sınavı bıraktım. Hazır olunca bir daha söyle.")
                return
            now = gemini.live_model()
            marks = compare(got, gemini.LIVE_MODELS, connect, halt, lambda t: player.show_content("Kulak sınavı", "Teşekkürler, okuman bitti.\n\n" + t))
            if halt.is_set():
                player.show_content("Kulak sınavı", "Durdurdun; bir şey değiştirmedim.")
                return
            chosen = best(marks, now)
            text = report(marks, now, chosen)
            keep(chosen if chosen != now else None, text)
            player.show_content("Kulak sınavı", text)
            player.write_log("SYS: 👂 " + text.split("\n")[0])
            if chosen != now:
                player.hear_again()
        except Exception as exc:
            _swallowed(exc)
            player.write_log(f"SYS: Kulak sınavı olmadı: {type(exc).__name__}")
    _running.update(thread=threading.Thread(target=work, name="friday-hearing", daemon=True), stop=halt)
    _running["thread"].start()
    if wait:
        _running["thread"].join()
    return ""


def keep(model: str | None, text: str = "") -> None:
    """The chosen model ('' = FRIDAY's own order again) and the last marks."""
    from memory.config_manager import save_plugin_config
    new = {"exam": {"at": time.strftime("%d.%m.%Y %H:%M"), "text": text}} if text else {}
    if model is not None:
        new["model"] = model
    save_plugin_config(NS, new)

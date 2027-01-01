"""The debate room as fluent as FRIDAY: JARVIS and ULTRON speak over Live lines of their own, and the user's words are written down well.

Before (1.1.2027) every sentence of theirs went through two services, one after the other: a text model wrote it, then a second one made the
whole sentence into sound, and only then did it begin. FRIDAY has no such wait because one Live model thinks and speaks at once. Here the
two do the same:

  ONE STEP   the model speaks by itself; its sound is played from the first piece on, and the words come beside it.
  OPEN LINE  each has a line open before his turn, so that nobody waits for a connection.
  ONE EACH   never more than one line for each of them, beside the user's own conversation: a free key has only a few.
  SPARE      when no Live line can be had, core/debate.py goes on as before: written first, then voiced.

`write_down` is the other half: what the Live line writes down of Turkish speech is a rough guess. When a sentence is over, its recording
is written down once more by a model that knows the topic, the last lines and the user's own words.

No Qt here. The sound goes where the microphone's sound goes anyway; nothing of it is kept.
"""
from __future__ import annotations

import asyncio
import threading
import time
from collections import deque

from core.swallowed import note as _swallowed

RATE = 24000
FIRST_SOUND_S = 4.0                # a model that says nothing by then is passed over
OPEN_S = 8.0
OLD_S = 480.0                      # an unused line is made anew after this: the server shuts it after some ten minutes
REST_S = 120.0                     # no line could be had: the old way for so long
LATE_WORDS_S = 0.6                 # the last words may come behind the sound
STYLE = ("Bu canlı bir sesli sohbet. Hiç bekletmeden söze gir; akıcı, canlı ve doğal bir konuşma hızında, gerçek bir insan gibi konuş. Yavaş, tane tane ya da "
         "metin okur gibi konuşma, cümle aralarında uzun durma. Yalnız Türkçe konuş ve ne yapacağını anlatma: doğrudan repliğini söyle.")


def short(model: str) -> str:
    return str(model).split("/")[-1].removeprefix("gemini-").split("-preview")[0]


def _config(model: str, voice: str, system: str):
    from google.genai import types
    from core import gemini
    out = dict(response_modalities=["AUDIO"], output_audio_transcription={}, system_instruction=system + "\n" + STYLE,
               speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice))))
    if "2.5" in model and not gemini.new_ears(model):          # it thinks before it speaks unless told not to; the others begin at once by themselves
        out["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
    return types.LiveConnectConfig(**out)


def _connect(key: str, model: str, voice: str, system: str):
    from google import genai
    return genai.Client(api_key=key, http_options={"api_version": "v1beta"}).aio.live.connect(model=model, config=_config(model, voice, system))


class _Line:
    """One open line; it is used for one turn. What is said in a turn that is dropped can so never be remembered by the next."""

    def __init__(self, model: str):
        self.model, self.at, self.cm, self.session, self.slot = model, time.monotonic(), None, None, False


class Lines:
    """The Live lines of the two. Every method may be called from any thread and returns at once."""

    def __init__(self, key: str, voices: dict, systems: dict, connect=_connect):
        self._key, self._voices, self._systems, self._connect = key, voices, systems, connect
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock = threading.Lock()
        self._ready: dict = {}                       # who -> the task that opens (or has opened) his line; touched on the loop only
        self._rest: dict[str, float] = {}            # model -> until when it is not asked
        self._rest_until = 0.0

    def works(self) -> bool:
        return bool(self._key) and time.monotonic() >= self._rest_until

    def model(self) -> str:
        """The one FRIDAY speaks with, or the next that does not rest."""
        from core import gemini
        first, now = gemini.live_model(), time.monotonic()
        return next((m for m in dict.fromkeys((first, *gemini.LIVE_MODELS)) if self._rest.get(m, 0.0) <= now), "")

    def _run(self, work) -> None:
        with self._lock:
            if self._loop is None:
                self._loop = asyncio.new_event_loop()
                threading.Thread(target=self._loop.run_forever, daemon=True, name="debate-live").start()
        asyncio.run_coroutine_threadsafe(work, self._loop)

    def warm(self, *who: str) -> None:
        """Their lines are opened now, so that the next turn begins without a connection to wait for."""
        if self.works():
            self._run(self._warm(who or tuple(self._voices)))

    def ask(self, who: str, parts: list, turn) -> None:
        """`who` speaks. `turn` is told: sound(pcm), words(text), sound_over(), end(why); it says `stopped()` when nobody wants to hear it any more."""
        self._run(self._ask(who, parts, turn))

    def close(self) -> None:
        if self._loop is not None:
            self._run(self._close())

    # ── on the loop ──
    async def _warm(self, whom) -> None:
        for who in whom:
            there = self._ready.get(who)
            if there is not None and there.done() and (there.exception() is not None or time.monotonic() - there.result().at > OLD_S):
                del self._ready[who]
                if there.exception() is None:
                    await self._shut(there.result())
                there = None
            model = self.model()
            if there is None and model and who not in self._ready:
                task = self._ready[who] = asyncio.ensure_future(self._open(who, model))
                task.add_done_callback(lambda t: None if t.cancelled() else t.exception())     # looked at when the line is taken

    async def _open(self, who: str, model: str) -> _Line:
        from core import gemini
        line = _Line(model)
        line.slot = gemini._LIVE_SLOTS.acquire(blocking=False)
        if not line.slot:
            raise RuntimeError("no free line")
        try:
            line.cm = self._connect(self._key, model, self._voices[who], self._systems[who])
            line.session = await asyncio.wait_for(line.cm.__aenter__(), OPEN_S)
            line.at = time.monotonic()
            return line
        except BaseException:
            line.cm = None                           # it was never open
            await self._shut(line)
            raise

    async def _shut(self, line: _Line) -> None:
        cm, line.cm = line.cm, None
        try:
            if cm is not None:
                await asyncio.wait_for(cm.__aexit__(None, None, None), 3)
        except Exception as exc:                     # noqa: BLE001 - it was broken already
            _swallowed(exc)
        finally:
            if line.slot:
                from core import gemini
                line.slot = False
                gemini._LIVE_SLOTS.release()

    async def _close(self) -> None:
        ready, self._ready = self._ready, {}
        for task in ready.values():
            try:
                await self._shut(await task)
            except Exception as exc:                 # noqa: BLE001
                _swallowed(exc)

    async def _ask(self, who: str, parts: list, turn) -> None:
        why = "canlı hat yok"
        try:
            for _try in range(3):
                if turn.stopped():
                    why = ""
                    return
                waiting, line = self._ready.pop(who, None), None
                old, model = waiting is not None, self.model()
                if waiting is None and not model:
                    break
                try:
                    line = await (waiting if waiting is not None else self._open(who, model))
                    model = line.model
                    if old and time.monotonic() - line.at > OLD_S:
                        continue
                    turn.label(short(model))
                    await self._one(line.session, parts, turn)
                    why = ""
                    return
                except Exception as exc:             # noqa: BLE001 - the next line is tried
                    why = str(exc)[:120] or type(exc).__name__
                    print(f"[Tartışma] canlı hat {short(model)}: {type(exc).__name__}: {why}")
                    if turn.begun:                   # half a line stands; two halves of two would be heard as one
                        why = ""
                        return
                    if not old and model:            # a line that had waited may simply have been shut
                        self._rest[model] = time.monotonic() + REST_S
                finally:
                    if line is not None:
                        await self._shut(line)
            self._rest_until = time.monotonic() + REST_S
        finally:
            turn.end(why)
            if self.works() and not turn.stopped():
                await self._warm((who,))

    async def _one(self, session, parts: list, turn) -> None:
        await session.send_client_content(turns={"role": "user", "parts": parts}, turn_complete=True)
        last = [""]

        async def hear():
            async for piece in session.receive():
                if piece.data:
                    turn.sound(piece.data)
                said = getattr(getattr(piece, "server_content", None), "output_transcription", None)
                if said is not None and said.text:
                    last[0] = said.text
                    turn.words(said.text)

        async def watched(seconds: float | None) -> bool:
            """Listens until the turn is over; False when nobody wants it any more or `seconds` are over."""
            task, end = asyncio.ensure_future(hear()), time.monotonic() + (FIRST_SOUND_S if seconds is None else seconds)
            try:
                while not (await asyncio.wait({task}, timeout=0.05))[0]:
                    if turn.stopped():
                        return False
                    if time.monotonic() > end and not (seconds is None and turn.begun):
                        if seconds is None:
                            raise TimeoutError("geç kaldı")
                        return False
                task.result()
                return True
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        if not await watched(None):
            return
        if not turn.begun:
            raise RuntimeError("boş yanıt")
        turn.sound_over()
        if not last[0].rstrip().endswith((".", "!", "?", "…", '"', "”")):
            try:
                await watched(LATE_WORDS_S)
            except Exception as exc:                 # noqa: BLE001 - the line was shut behind the last word
                _swallowed(exc)


# ── the user's words, written down well ─────────────────────────────────────
class Sentence:
    """The sentence being said, from a little before its first word to its end, however long it is and whatever pauses it has."""
    BEFORE, LONGEST = 8, 940                         # blocks of 64 ms: half a second, a minute

    def __init__(self):
        self._lock = threading.Lock()
        self._before: deque = deque(maxlen=self.BEFORE)
        self._said: deque = deque(maxlen=self.LONGEST)

    def feed(self, pcm: bytes, speech: bool) -> None:
        with self._lock:
            if speech and not self._said:
                self._said.extend(self._before)
                self._before.clear()
            (self._said if speech or self._said else self._before).append(pcm)

    def take(self) -> bytes:
        """It is over: as a wav file, b"" when nobody spoke."""
        with self._lock:
            said = b"".join(self._said)
            self._said.clear()
        if not said:
            return b""
        from core.skydive_hear import wav
        return wav(said)


WRITE = ("Ekteki ses kaydında bir kişi Türkçe konuşuyor. Söylediğini kelimesi kelimesine, doğru imla ve noktalamayla yaz. Yalnız onun söylediğini yaz: açıklama, "
         "tırnak, çeviri ya da cevap ekleme; söylenmeyeni uydurma, düzeltip güzelleştirme. Anlaşılır bir söz yoksa yalnız [YOK] yaz.\n"
         "Konuşma JARVIS ile ULTRON'un olduğu bir tartışma odasında geçiyor; FRIDAY de kullanıcının asistanı. Aşağıdakiler yalnız duyduğunu doğru yazman için: "
         "kayıtta geçmeyen hiçbir şeyi buradan alma.\n")


def write_down(clip: bytes, topic: str = "", lately: str = "", rough: str = "") -> str:
    """The recording (wav) in words; "" when nothing could be made of it. The caller then keeps the rough words."""
    from google.genai import types
    from core import gemini
    if not clip:
        return ""
    try:
        from core import my_words
        known = my_words.words()
    except Exception as exc:                         # noqa: BLE001
        _swallowed(exc)
        known = []
    ask = (WRITE + f"Sık geçen adlar: {', '.join(dict.fromkeys([*known[-60:], *gemini.WORDS]))}\n" + (f"Konu: {topic}\n" if topic else "")
           + (f"Son konuşulanlar:\n{lately}\n" if lately else "") + (f"Otomatik kaba döküm (yanlış olabilir): {rough}\n" if rough else ""))
    said = "".join(gemini.stream([ask, types.Part.from_bytes(data=clip, mime_type="audio/wav")], tier=gemini.FAST, timeout_ms=10_000, first_s=2.5, hedge_s=0.9, swift=True))
    said = " ".join(said.split()).strip(" \"“”")
    seconds = max(0.0, len(clip) - 44) / 2 / 16000
    if not said or "[YOK]" in said.upper() or len(said) > 30 + 28 * seconds:        # nobody speaks that fast: the model answered instead of writing
        return ""
    return said

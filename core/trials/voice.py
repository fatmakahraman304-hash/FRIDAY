"""Trials: hearing and speaking. Microphone, speaker and downloaded voices are stand-ins; the code between is real."""
from __future__ import annotations

import json
import sys
import time
import types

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
        (root / part).write_text("x", encoding="utf-8")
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


class Listener:
    """A Live model that hears in its own way: `hears(sentence)` is (what it writes, what it understood, does it cut in?)."""

    def __init__(self, clips, hears):
        self.clips, self.hears, self.n, self.got, self.out = clips, hears, 0, 0, None

    async def __aenter__(self):
        import asyncio
        self.out = asyncio.Queue()
        return self

    async def __aexit__(self, *_a):
        return False

    def _say(self, **kw):
        from types import SimpleNamespace as S
        sc = S(input_transcription=S(text=kw.get("wrote", "")), output_transcription=S(text=kw.get("said", "")), turn_complete=kw.get("turn", False))
        call = [S(id="1", name="gorev", args={"is": kw["took"]})] if kw.get("took") else None
        self.out.put_nowait(S(server_content=sc, tool_call=S(function_calls=call) if call else None))

    async def send_realtime_input(self, audio):
        from core import hearing
        if not any(audio.data):                          # the quiet after a sentence
            return
        self.got += len(audio.data)
        wrote, took, cuts = self.hears(hearing.SENTENCES[self.n])
        whole = len(self.clips[self.n])
        if self.got >= (whole // 4 if cuts else whole) and self.got - len(audio.data) < (whole // 4 if cuts else whole):
            self._say(wrote=wrote)
            if took:
                self._say(took=took)
                self._say(said="tamam")
            self._say(turn=True)
        if self.got >= whole:
            self.n, self.got = self.n + 1, 0

    async def send_tool_response(self, function_responses):
        pass

    async def receive(self):
        while True:
            yield await self.out.get()


@trial("hearing", "sahte modeller ve okuma")
def _hearing(_tmp):
    """Four stand-in models hear the same reading: one well, one cutting in, one writing other words, one shut."""
    import types
    from core import gemini, hearing
    clips = [b"\x01\x02" * 6000] * len(hearing.SENTENCES)
    a, b, c, d = gemini.LIVE_MODELS
    ways = {a: lambda s: (s[:12], s[:12], True), b: lambda s: ("la patata", "bir şey", False), c: lambda s: (s, s, False)}

    def connect(model):
        if model == d:
            raise RuntimeError("404 model not found")
        return Listener(clips, ways[model])
    seen, again = [], []
    player = types.SimpleNamespace(lend_mic=lambda _f: None, show_content=lambda _t, text: seen.append(text), write_log=lambda _t: None, hear_again=lambda: again.append(1))
    need(gemini.live_model() == a, "baştaki model değişmiş")
    need(hearing.exam(player, clips=clips, connect=connect, wait=True) == "", "sınav başlamadı")
    need(gemini.live_model() == c and again, f"en iyi anlayana geçmedi: {seen[-1]}")
    need("sözü kesti" in seen[-1] and "kapalı" in seen[-1], f"sonuç eksik: {seen[-1]}")
    need("gemini-4-live" in use("hearing", {"action": "status"}), "durum söylemedi")
    with patch.object(hearing, "read_aloud", lambda _p, stop: stop.wait(5) and []):
        need("[STARTED]" in use("hearing", {"action": "test"}, player), "araçla başlamadı")
        need("durdurdum" in use("hearing", {"action": "stop"}), "araçla durmadı")
        hearing._running["thread"].join(5)
    use("hearing", {"action": "reset"})
    need(gemini.live_model() == a, "eski sıraya dönmedi")
    return True, "dört modelden en iyi anlayanı seçti ve ona geçti; kapalı olanı söyledi"


@trial("pace", "sahte sunucu")
def _pace(_tmp):
    """The same sentence said to a server that waits 0.8 s of quiet, as Google's does, and answers sooner when told it is over."""
    from core import pace
    block = 1024 / 16000

    def hear(words, told):
        p, quiet = pace.Pace(), 0.0
        for n, level in enumerate([20] * 20 + [900] * 15 + [20] * 40):
            if n == 30:
                p.words(words)
            ended = p.block(level, block, n * block)
            quiet = quiet + block if n >= 35 else 0.0
            if (ended and told) or quiet >= 0.8:
                return quiet
    slow, quick, half = hear("salonu büyüt", False), hear("salonu büyüt", True), hear("salonu büyüt ve", True)
    need(quick <= 0.55 and slow - quick > 0.25, f"hızlanmadı: {quick:.2f} / {slow:.2f}")
    need(half == slow, "yarım cümleyi bitti sandı")
    p = pace.Pace()
    for n, level in enumerate([20] * 20 + [900] * 15 + [20] * 12 + [900] * 5):
        p.block(level, block, n * block)
    need(p.pause > pace.PAUSE_S, "sözü kesilince beklemeyi uzatmadı")
    return True, f"cümle {slow:.2f} yerine {quick:.2f} saniye sonra bitti sayıldı; yarım cümlede bekledi; sözü kesilene daha çok süre verdi"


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


def _speech(seed: int, pitch: float, seconds: float, rate: int):
    """Something that moves like talking: syllables with their own formants, a gliding pitch, short gaps. The same seed gives
    the same words at any sample rate."""
    import numpy as np
    rng, out, done = np.random.default_rng(seed), [], 0.0
    while done < seconds:
        length, gap = rng.uniform(0.09, 0.22), rng.uniform(0.02, 0.09) if rng.random() < 0.8 else rng.uniform(0.15, 0.3)
        formants, f0, glide = (rng.uniform(280, 850), rng.uniform(900, 2400), rng.uniform(2500, 3600)), pitch * rng.uniform(0.85, 1.2), rng.uniform(-0.15, 0.15)
        t = np.arange(int(length * rate)) / rate
        phase = 2 * np.pi * f0 * (t + glide * t * t / (2 * length))
        x = sum(np.sin(k * phase) * sum(a * np.exp(-((k * f0 - f) / (90 + 0.06 * f)) ** 2) for a, f in zip((1, 0.6, 0.3), formants))
                for k in range(1, int(6000 / f0)))
        out += [x * np.hanning(len(t)) ** 0.4, np.zeros(int(gap * rate))]
        done += length + gap
    x = np.concatenate(out)[:int(seconds * rate)]
    return x / np.abs(x).max()


def talk_over(person_at: float = 0.0, loud: float = 1.0, delay: float = 0.3, seconds: float = 14.0, echo: float = 0.12,
              quieter_until: float = 0.0, guard=None, start: float = 100.0, typing_at: float = 0.0, turned_up_at: float = 0.0):
    """FRIDAY speaks for `seconds` out of a speaker into a room; from `person_at` on somebody else talks too, `loud` times as
    loud as the echo; from `typing_at` somebody types that loud; at `turned_up_at` Windows turns the microphone up tenfold.
    Returns the moments the guard would have stopped her."""
    import numpy as np
    from core.echo import EchoGuard
    guard, rng = guard or EchoGuard(), np.random.default_rng(4)
    ours, back = _speech(1, 210, seconds, 24000), _speech(1, 210, seconds, 16000)
    room = rng.normal(size=4000) * np.exp(-np.arange(4000) / 600) * 0.12
    room[0] = 1.0
    back = np.convolve(back, room)[:len(back)] * echo
    level = float(np.sqrt((back ** 2).mean()))
    if quieter_until:
        back[:int(quieter_until * 16000)] = 0.0                  # headphones, until they are pulled out
    mic = np.concatenate([np.zeros(int(delay * 16000)), back])
    if person_at:
        other = _speech(9, 120, 3.0, 16000)
        at = int(person_at * 16000)
        other = other[:len(mic) - at]
        mic[at:at + len(other)] += other * level / float(np.sqrt((other ** 2).mean())) * loud
    if typing_at:
        t = typing_at
        while t < len(mic) / 16000 - 0.2:
            at, key = int(t * 16000), rng.normal(size=1600) * np.exp(-np.arange(1600) / rng.uniform(60, 160))
            mic[at:at + 1600] += key * level * loud * 2.5 * rng.uniform(0.6, 1.2)
            t += rng.uniform(0.09, 0.26)
    mic += rng.normal(size=len(mic)) * 0.001
    if turned_up_at:
        mic *= 0.1
        mic[int(turned_up_at * 16000):] *= 10
    out16, mic16 = (ours * 0.5 * 32767).astype(np.int16), (np.clip(mic, -1, 1) * 32767).astype(np.int16)
    events = [(max(0.0, i / 24000 - 0.2), 0, i) for i in range(0, len(out16), 2400)]         # the device is fed ahead
    events += [((i + 1024) / 16000 + rng.random() * 0.03, 1, i) for i in range(0, len(mic16) - 1024, 1024)]
    stops = []
    for t, kind, i in sorted(events):
        if kind == 0:
            guard.note_output(out16[i:i + 2400], 24000, start + t)
        elif guard.cutting_in(guard.is_user_speech(mic16[i:i + 1024], 16000, 1.0, start + t)) == "yes":
            stops.append(round(t, 2))
    return stops


@trial("echo", "üretilmiş ses")
def _echo(tmp):
    """FRIDAY's own sentence coming back from the speaker is ignored; another voice on top of it stops her."""
    alone = talk_over()
    need(not alone, f"kendi sesini kullanıcı sandı ({alone[:3]}. saniyede)")
    stops = talk_over(person_at=8.0, loud=1.5)
    need(stops and 8.0 < stops[0] < 9.2, f"üstüne konuşulunca susmadı ({stops[:3] or 'hiç'})")
    from core import echo
    from core.echo import EchoGuard
    learned, fresh = EchoGuard(), EchoGuard()
    talk_over(guard=learned)
    with patch.object(echo, "_rooms_file", lambda: tmp / "odalar.json"):            # kept on disk, and only for this microphone, speaker and loudness
        need(echo.keep_room("mikrofon|hoparlör", 40, learned), "odayı kaydetmedi")
        need(echo.known_room("mikrofon|hoparlör", 80) is None and echo.known_room("mikrofon|kulaklık", 40) is None, "başka hoparlörü aynı oda sandı")
        kept = echo.known_room("mikrofon|hoparlör", 42)
    need(kept and fresh.begin_with(kept), "öğrendiği odayı hatırlamadı")
    first = talk_over(person_at=1.0, loud=1.5, seconds=6, guard=fresh, start=500.0)
    need(first and 1.0 < first[0] < 2.0, f"tanıdığı odada ilk cümlesi kesilemedi ({first[:3] or 'hiç'})")
    typed = talk_over(typing_at=6.0, loud=1.5)
    need(not typed, f"yanında yazı yazılınca susuyor ({typed[:4]}. saniyede)")
    up = talk_over(turned_up_at=6.0)
    need(not up, f"mikrofon kendini açınca kendi sesini kullanıcı sandı ({up[:3]}. saniyede)")
    return True, (f"14 saniye kendi yankısında susmadı, yanında yazı yazılınca da, mikrofon kendini açınca da; üstüne konuşulunca {stops[0] - 8.0:.1f} saniyede sustu; "
                  f"yeniden açılınca ilk cümlesi {first[0] - 1.0:.1f} saniyede kesildi")


@trial("snap", "kayıtlı şıklatma sesleri")
def _snap(_tmp):
    """Asleep, she does not wake for typing or for people talking, and does for every one of four real finger snaps; in a meeting for two."""
    from pathlib import Path

    import numpy as np

    from core.snap_wake import SnapDetector
    rng, snaps = np.random.default_rng(2), np.load(Path(__file__).with_name("snaps.npy")).astype(float) / 20000

    def woken(sound, twice=False):
        ear, z = SnapDetector(16000, twice=twice), np.clip(sound, -32768, 32767).astype(np.int16)
        return sum(ear.feed(z[i:i + 1024]) for i in range(0, len(z), 1024))
    room = rng.normal(size=160000) * 20
    typing, t = room.copy(), 0.5
    while t < 9.5:
        at, key = int(t * 16000), rng.normal(size=1600) * np.exp(-np.arange(1600) / rng.uniform(60, 160))
        typing[at:at + len(key)] += (key / np.abs(key).max() * 9000)[:len(typing) - at]
        t += rng.uniform(0.09, 0.3)
    need(not woken(typing), "yanında yazı yazılınca uyandı")
    need(not woken(room + _speech(9, 120, 10.0, 16000) * 12000), "yanında konuşulunca uyandı")
    for n, snap in enumerate(snaps, 1):
        sound = room[:48000].copy()
        sound[16000:16000 + len(snap)] += snap * 6000
        need(woken(sound) == 1, f"{n}. şıklatma duyulmadı")
        need(not woken(sound, twice=True), f"toplantıda tek ses uyandırdı ({n})")
        sound[28000:28000 + len(snap)] += snap * 6000
        need(woken(sound, twice=True) == 1, f"toplantıda iki şıklatma duyulmadı ({n})")
    return True, f"10 saniye yazı ve 10 saniye konuşma uyandırmadı; {len(snaps)} gerçek şıklatmanın hepsi uyandırdı; toplantıda bir tanesi değil, ikisi uyandırdı"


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
    from google.genai import types as gt
    tool = gt.Tool(function_declarations=[{k: v for k, v in d.items() if k in ("name", "description", "parameters")}
                                                     for d in acts.get_tool_declarations() + plugs.get_tool_declarations()])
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


@trial("line_breaks", "sahte bağlantı ve ses")
def _line_breaks(_tmp):
    """The line goes in the middle of a sentence: the next one hears that sentence, once; a quiet microphone is raised on the way."""
    import asyncio
    import time

    import numpy as np

    from core.trials.deep import _session
    _main, live = _session()
    sent = []

    class Line:
        async def send_realtime_input(self, audio=None, **_k):
            if audio is not None:
                sent.append(audio.data)
    voice = [(3000 * np.sin(np.arange(1024) * (.05 + i / 900))).astype(np.int16).tobytes() for i in range(14)]
    live._awake, live.session = True, Line()
    live.ui.muted = False

    async def talk(blocks, again=False):
        live.out_queue = asyncio.Queue(maxsize=200)
        if again:
            live._say_again()
        for b in blocks:
            live.out_queue.put_nowait({"data": b, "mime_type": "audio/pcm"})
        task = asyncio.create_task(live._send_realtime())
        while not live.out_queue.empty():
            await asyncio.sleep(.01)
        await asyncio.sleep(.02)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    live._last_sound.answered()
    asyncio.run(talk([bytes(2048)] * 12 + voice))
    sent.clear()
    asyncio.run(talk([], again=True))
    need([b for b in sent if b in voice] == voice, f"yarım kalan söz yeniden gitmedi: {len(sent)} parça")
    sent.clear()
    asyncio.run(talk([], again=True))
    need(not sent, "aynı söz ikinci kez gönderildi; komut iki kez çalışabilirdi")
    asyncio.run(talk([bytes(2048)] * 12 + voice))
    live._last_sound.answered()
    sent.clear()
    asyncio.run(talk([], again=True))
    need(not sent and time.monotonic(), "cevaplanmış söz yeniden gönderildi")
    return True, "bağlantı koparken söylenen cümle yenisine bir kez iletildi; cevaplanan söz yinelenmedi"


@trial("one_friday", "ayrı süreçler")
def _one_friday(tmp):
    """Four starts at once: one stays, the others go; the lock is free again when it ends."""
    import os
    import subprocess
    import sys

    from pathlib import Path
    ROOT = Path(__file__).resolve().parent.parent.parent
    code = ("import sys, time\nfrom core import one_friday as o\nif not o.enter('.'):\n    print('gitti', flush=True); sys.exit()\n"
            "o.stage('open'); print('burada', flush=True)\nend = time.time() + 30\nwhile time.time() < end:\n    time.sleep(.05)\n    o.called()")
    env = {**os.environ, "LOCALAPPDATA": str(tmp), "XDG_DATA_HOME": str(tmp), "PYTHONIOENCODING": "utf-8", "PYTHONPATH": str(ROOT)}
    all_of = [subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, env=env, stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace") for _ in range(4)]
    try:
        said = sorted(p.stdout.readline().strip() for p in all_of)
        need(said == ["burada", "gitti", "gitti", "gitti"], f"dört başlatmadan sonra: {said}")
        for p in all_of:
            p.kill()
            p.wait(10)
        again = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, env=env, stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        all_of.append(again)
        need(again.stdout.readline().strip() == "burada", "kapanandan sonra yenisi açılmadı")
        again.kill()
        again.wait(10)
        with patch.dict(os.environ, {"LOCALAPPDATA": str(tmp), "XDG_DATA_HOME": str(tmp)}):
            from core import one_friday
            need(one_friday.enter(".") and one_friday._holder()["pid"] == os.getpid() and not one_friday.called(), "kilit alınamadı")
            lock, one_friday._held = one_friday._held, None
            lock.__exit__(None, None, None)
    finally:
        for p in all_of:
            p.kill()
            p.wait(10)
            p.stdout.close()
    return True, "dört başlatmadan biri kaldı; kapanınca yenisi açılabildi"


@trial("one_answer", "sahte ses oturumu")
def _one_answer(_tmp):
    """Five notes are one reply; a tool asked for again while it works runs once; after the goodbye not a word."""
    import asyncio
    import time

    from core import friday_chrome, whatsapp_call
    from core.trials.deep import _session
    _main, live = _session()
    sent, answers, ran = [], [], []

    class Line:
        async def send_client_content(self, turns=None, **_k):
            sent.append(turns["parts"][0]["text"])

        async def send_tool_response(self, function_responses):
            answers.extend(r.id for r in function_responses)
    live.session, live._awake, live._pending_vision = Line(), True, None

    async def slow(fc):
        ran.append(fc.id)
        await asyncio.sleep(.15)
        return _main.types.FunctionResponse(id=fc.id, name=fc.name, response={"result": "18 derece"})
    live._execute_tool = slow

    async def asked_three_times():
        work = []
        for n in range(3):
            if n:
                live._calls_cancelled([f"k{n - 1}"])
            work.append(asyncio.create_task(live._answer_calls(live.session, [_main.types.FunctionCall(id=f"k{n}", name="weather", args={"city": "Girne"})])))
            await asyncio.sleep(.02)
        await asyncio.gather(*work)
    asyncio.run(asked_three_times())
    need((ran, answers) == (["k0"], ["k2"]), f"aynı soru {len(ran)} kez yapıldı, {len(answers)} kez cevaplandı")

    async def drain():
        live._turn_open, live._last_user_speech, live._last_said_at = 0.0, -100.0, float("-inf")
        task = asyncio.create_task(live._drain_say())
        await asyncio.sleep(.9)
        task.cancel()
    for n in range(5):
        live._say_queue.append((time.monotonic(), f"bilgi {n}"))
    asyncio.run(drain())
    need(len(sent) == 1 and all(f"bilgi {n}" in sent[0] for n in range(5)), f"beş bilgi {len(sent)} ayrı cevap oldu")
    hushed = []
    with patch.object(friday_chrome, "hush", lambda: hushed.append("chrome")), patch.object(whatsapp_call, "leave", lambda: hushed.append("arama")):
        live.leave()
        live._silenced.join(5)
    live.plugin_say("geç kalan")
    live.audio_in_queue, live._interrupted = asyncio.Queue(), False
    asyncio.run(live._queue_playback_audio(b"\0" * 4800))
    need(not live._say_queue and live.audio_in_queue.empty() and sorted(hushed) == ["arama", "chrome"], "kapandıktan sonra ses kaldı")
    return True, "beş bilgi tek cevap oldu; üç kez sorulan tek kez yapıldı; kapanınca söz, arama ve Chrome sustu"


@trial("own_names", "geçici ayar")
def _own_names(_tmp):
    from core import mic_tone, my_words
    need("öğrendim" in use("hearing", {"action": "word", "word": "Saklıkent", "heard": "sıklıkent"}), "adı öğrenmedi")
    need("Saklıkent" in use("hearing", {"action": "words"}) and my_words.fix("sıklıkent'i aç") == "Saklıkent'i aç", "adı düzeltmedi")
    need("unuttum" in use("hearing", {"action": "forget_word", "word": "saklıkent"}) and "Henüz" in use("hearing", {"action": "words"}), "adı unutmadı")
    need("duymadım" in use("hearing", {"action": "mic"}) or mic_tone.current().line(), "mikrofonu anlatmadı")
    return True, "özel adı öğrendi, yanlış yazılanı düzeltti, isteyince unuttu; mikrofonun durumunu söyledi"

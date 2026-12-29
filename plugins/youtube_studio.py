"""YouTube stüdyosu — FRIDAY videoyu kendi yazar, seslendirir, çizer, yükler ve takip eder.

"YouTube için tilkili bir çizgi film yap", "her gün saat 18'de kanalıma bir video yap ve yükle", "videolarım kaç izlendi?".
Film: core/youtube_film.py (senaryo ve çizim), core/youtube_sound.py (ses ve müzik). Kanal: core/youtube_channel.py.

Bir video ancak kullanıcı ekranda onaylayınca yüklenir. Günlük yayında onay bir kez, kurarken istenir: konu, saat, görünürlük ve
kitle o onayda yazar; biri değişirse yeniden sorulur.
"""
from __future__ import annotations

import re
import threading
import time
from pathlib import Path

from core.swallowed import note as _swallowed

PLUGIN = {
    "name": "youtube_studio",
    "description": (
        "The user's YOUTUBE CHANNEL and the films FRIDAY makes for it, start to finish: writes the script, gives every character a fitting voice of its own (all Gemini voices and those on this computer), composes the music, animates it, draws the "
        "cover, writes title/description/tags, uploads, follows views and comments. Use for 'YouTube videosu yap', 'çizgi film yap', 'Shorts yap', 'her gün video yükle', 'kanalım nasıl gidiyor'. "
        "NOT for playing or searching YouTube (youtube_video), not for one free animation without a channel (video_studio). "
        "action: create (topic, format, shorts, kids, seconds; count = several different films in a row; text = the user's own words to be read out unchanged; folder = the user's own videos and pictures) | upload (the last film, or `video` = part of its title; privacy) | daily (topic = the channel's theme, time, format, shorts, kids, privacy: "
        "a new film made and uploaded every day, or on `days`, by itself; ask=true: made but uploaded only after the user's yes) | series (topic = the wish: invents an original children's series whose friends stay the same; every cocuk_dizi episode then uses it) | resume (goes on with a film that stopped because the day's voice allowance was used up) | daily_off | ideas (topic: a week of ideas; the daily film uses them) | watch (url = the address of ANY YouTube film: FRIDAY watches it and tells what is said (transcript), what is seen and why it works) | learn (finds the most watched Shorts on `topic`, watches three, learns their craft for all next films and brings five new ideas; make=true: also makes a film of the best idea by itself) | analyze (reads the numbers, says what works; the next scripts use it) | engine (installs the video engine) | voices (which voices there are, in Turkish; use before voice when the user only describes one) | voice (voice = its name; who = a friend of the series, empty = the narrator of all films) | local_voices (installs ten voices on this computer: no limit, no internet) | open (FRIDAY's YouTube screen: 'YouTube stüdyosunu aç') | change (text = what to change in the last film, or in `video`: a new version is made) | stats | comments | reply (comment = its number in the list, text = "
        "exactly what the user wants to say) | privacy (video, privacy) | templates | list | show | folder | status | stop | connect (signs in to the channel) | disconnect. "
        "Whether films are made for children is the user's legal statement to YouTube: pass kids only when they said it."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "create | upload | daily | daily_off | series | resume | ideas | watch | learn | engine | voices | voice | local_voices | open | change | analyze | stats | comments | reply | privacy | templates | list | show | folder | status | stop | connect | disconnect"},
            "topic": {"type": "STRING", "description": "create: what the film is about, in the user's words. daily / ideas: the channel's theme"},
            "format": {"type": "STRING", "description": "cizgi_film | anlatim | liste | bilmece | belgesel | motivasyon | gercek (real stock footage with narration, 'gerçek görüntülü', 'stok videolu') | cocuk_dizi (children's series episode) | cocuk_ogren (learning game for small children) | cocuk_bilgi (a true fact as a tiny cartoon, 'çocuk tarzında bilgi')"},
            "url": {"type": "STRING", "description": "watch: the YouTube address. create: make an original film in the style of this watched film"},
            "make": {"type": "BOOLEAN", "description": "learn: true = also make a film of the best idea"},
            "days": {"type": "STRING", "description": "daily: weekdays as the user said them ('pazartesi, çarşamba, cuma'); empty = every day"},
            "ask": {"type": "BOOLEAN", "description": "daily: true = ask the user before each upload"},
            "series": {"type": "STRING", "description": "characters and tone that stay the same in every film, if the user described them"},
            "shorts": {"type": "BOOLEAN", "description": "true: upright Short (under a minute); false: wide film"},
            "kids": {"type": "BOOLEAN", "description": "made for children? only as the user said it; leave out when unknown"},
            "seconds": {"type": "NUMBER", "description": "length, 20-480"},
            "language": {"type": "STRING", "description": "language of the film (default Türkçe)"},
            "time": {"type": "STRING", "description": "daily: time of day, HH:MM"},
            "privacy": {"type": "STRING", "description": "public | unlisted | private; daily and upload: public when the user did not say otherwise"},
            "video": {"type": "STRING", "description": "upload / show / privacy: part of the film's title; empty = the last one"},
            "comment": {"type": "INTEGER", "description": "reply: the comment's number in the list"},
            "folder": {"type": "STRING", "description": "create: the user's own folder of videos and pictures. change: the film's own folder, only from FRIDAY's screen"},
            "text": {"type": "STRING", "description": "create: the user's own finished text. reply: the answer. change: what should be different"},
            "count": {"type": "INTEGER", "description": "create: how many different films, 1-5"},
            "tone": {"type": "STRING", "description": "bilgilendirici | eglenceli | dramatik"},
            "voice": {"type": "STRING", "description": "a voice's name (Puck, Sulafat, Gacrux, yerel-F1…; friday and jarvis too), create: the narrator's; empty = the usual one"},
            "who": {"type": "STRING", "description": "voice: the name of the series friend who gets the voice"},
            "drawn": {"type": "BOOLEAN", "description": "true: hand-drawn look with drawings made for the topic (default for anlatim and liste); false: only the ready-made places"},
            "captions": {"type": "STRING", "description": "big (large words, as in Shorts) | box | none"},
            "mark": {"type": "STRING", "description": "channel name shown in the corner"},
            "file": {"type": "STRING", "description": "connect: path of the Google client file, only if the user gave one"},
        },
        "required": ["action"],
    },
}
_NAMES = {"çizgi film": "cizgi_film", "cartoon": "cizgi_film", "anlatım": "anlatim", "explainer": "anlatim", "ilk 5": "liste", "list": "liste", "bilgi yarışması": "bilmece", "quiz": "bilmece",
          "documentary": "belgesel", "gerçek görüntülü": "gercek", "gerçek": "gercek", "stok": "gercek", "çocuk dizisi": "cocuk_dizi", "oyunla öğrenme": "cocuk_ogren", "çocuk tarzı bilgi": "cocuk_bilgi", "çocuk tarzında bilgi": "cocuk_bilgi", "hikaye": "motivasyon", "hikâye": "motivasyon"}
_job = {"state": "idle", "note": "", "stage": ""}
_mu = threading.Lock()
_stop = threading.Event()
STEPS = (("izleme", "En iyi videoları izleme"), ("senaryo", "Senaryo"), ("cizim", "Görüntüler ve çizimler"), ("ses", "Ses"), ("montaj", "Müzik ve montaj"), ("video", "Video"), ("yukleme", "YouTube'a yükleme"))
_WHERE = (("en iyi shorts", "izleme"), ("video bulunuyor", "izleme"), ("izleniyor", "izleme"), ("öğrenilen", "izleme"), ("senaryo", "senaryo"), ("görüntü", "cizim"), ("konular", "senaryo"), ("çizim", "cizim"), ("resim", "cizim"), ("seslendir", "ses"), ("müzik", "montaj"), ("video işleniyor", "video"), ("youtube", "yukleme"))
_steps: list[dict] = []                 # what the screen (gui/youtube_page.py) shows of the running job
_heard: list[dict] = []                 # the comments last shown, for "üçüncüye cevap yaz"


# ── what was made ───────────────────────────────────────────────────────────
def _path() -> Path:
    from core.identity import data_home
    return data_home() / "youtube.json"


def _book() -> dict:
    from core import statefile as sf
    return sf.read(_path(), {}, {"films": [{"folder": sf.Must(""), "title": sf.Must(""), "description": "", "tags": [""], "category": "24", "format": "", "tall": False, "kids": False, "realistic": False,
                                            "at": 0.0, "id": "", "privacy": "", "sent": 0.0, "views": 0, "made": sf.Maybe({})}],
                                 "series": {"name": "", "world": "", "values": "", "cast": [{"id": sf.Must(""), "name": "", "kind": "fox", "color": "", "size": 1.0, "nature": "", "voice": ""}]},
                                 "waiting": {"args": sf.Maybe({}), "script": sf.Maybe({})}, "ideas": [""], "theme": "", "narrator": "", "lesson": {"at": 0.0, "subject": "", "text": "", "guide": "", "ideas": [{"topic": sf.Must(""), "format": "cocuk_bilgi", "why": ""}], "from": [{"id": sf.Must(""), "title": "", "channel": "", "views": 0}]}, "advice": "", "report": {"at": 0.0, "text": "", "next": [""]}, "last_day": "", "seen": {"at": 0.0, "views": 0, "subscribers": 0}})


def _change(fn) -> dict:
    from core import statefile as sf
    with sf.changing(_path()):
        book = _book()
        fn(book)
        book["films"] = book["films"][-400:]
        if not sf.write(_path(), book):
            print("[YouTube] kayıt yazılamadı")
        return book


def _film(said: str = "") -> dict | None:
    rows = [f for f in _book()["films"] if (Path(f["folder"]) / "video.mp4").is_file() or f["id"]]
    said = " ".join(str(said or "").casefold().split())
    if said:
        rows = [f for f in rows if said in f["title"].casefold()]
    return rows[-1] if rows else None


def _mark(folder: str, **values) -> None:
    def go(book):
        for f in book["films"]:
            if f["folder"] == folder:
                f.update(values)
    _change(go)


# ── the screen ──────────────────────────────────────────────────────────────
def _step(text: str) -> None:
    """The stage's words → its row on the screen: begun, going on, done when another one begins."""
    low = str(text).replace("İ", "i").lower()
    key = next((k for word, k in _WHERE if low.startswith(word)), "")
    if not key:
        return
    now = time.time()
    if not _steps or _steps[-1]["key"] != key:
        if _steps and _steps[-1]["state"] == "running":
            _steps[-1].update(state="ok", end=now)
        row = next((r for r in _steps if r["key"] == key), None)
        if row:
            _steps.remove(row)
        _steps.append({"key": key, "state": "running", "start": row["start"] if row else now, "end": 0.0, "now": "", "lines": row["lines"] if row else []})
    _steps[-1]["now"] = str(text)


def progress() -> dict:
    """The running or last job as the screen shows it; a copy, from any thread."""
    with _mu:
        return {"state": _job["state"], "note": _job["note"], "stage": _job["stage"], "topic": _job.get("topic", ""), "at": _job.get("at", 0.0), "folder": _job.get("folder", ""), "video": _job.get("video", ""), "kind": _job.get("kind", ""),
                "steps": [{**r, "lines": list(r["lines"][-60:])} for r in list(_steps)]}


def _log(player, text):
    if _steps and _job["state"] == "running":
        _steps[-1]["lines"].append(f"{time.strftime('%H:%M:%S')}  {text}")
    if player:
        try:
            player.write_log(f"FRIDAY: {text}")
        except Exception as exc:
            _swallowed(exc)


def _card(player, detail, state="running"):
    _job["stage"] = str(detail)
    if state == "running":
        _step(str(detail))
    if player and hasattr(player, "show_hud"):
        try:
            player.show_hud({"id": "youtube-studio", "kind": "action", "title": "YOUTUBE STÜDYOSU", "icon": "▶", "detail": " ".join(str(detail).split())[:90], "state": state})
        except Exception as exc:
            _swallowed(exc)


def _begin(work, player, speak, name: str, topic: str = "") -> bool:
    """One job at a time, on its own thread; its sentence is said when it is over."""
    with _mu:
        if _job["state"] == "running":
            return False
        _job.update(state="running", note="", stage="", at=time.time(), topic=topic, kind=name, folder="", video="")
        _steps.clear()
        _stop.clear()

    def go():
        from core.youtube_channel import ChannelError
        from core.youtube_film import FilmError
        from core.youtube_sound import SoundError
        from core.youtube_watch import WatchError
        ok, said = False, ""
        try:
            said, ok = work(), True
        except (FilmError, SoundError, ChannelError, WatchError) as exc:
            said = f"{exc}."
        except Exception as exc:
            print(f"[YouTube] {type(exc).__name__}: {exc}")
            said = f"YouTube işi yarıda kaldı ({type(exc).__name__})."
        _card(player, "hazır" if ok else said, "ok" if ok else "fail")
        with _mu:
            if _steps and _steps[-1]["state"] == "running":
                _steps[-1].update(state="ok" if ok else "fail", end=time.time())
            _job.update(state="done" if ok else "failed", note=said)
        _log(player, said)
        if speak and said:
            try:
                speak(f"[YouTube stüdyosu işi bitti — kullanıcıya kısaca söyle] {said}")
            except Exception as exc:
                _swallowed(exc)
    threading.Thread(target=go, daemon=True, name=name).start()
    return True


# ── the work ────────────────────────────────────────────────────────────────
def _learned() -> str:
    """Titles that did best on the channel, for the next script."""
    rows = sorted((f for f in _book()["films"] if f["views"] >= 20), key=lambda f: -f["views"])[:3]
    advice = _book()["advice"]
    return "; ".join(f"'{f['title']}' ({f['views']} views)" for f in rows) + (f". {advice}" if advice else "")


def _craft(like: str) -> str:
    """How to work: after one watched film when the owner asked for its style, otherwise after the last lesson from the best Shorts."""
    from core import youtube_watch as yw
    if like:
        return (yw.kept(like) or {}).get("guide", "")
    lesson = _book()["lesson"]
    return lesson["guide"] if time.time() - lesson["at"] < 45 * 86400 else ""


def _learn(player, subject: str, kids: bool) -> dict:
    from core import youtube_film as yf, youtube_watch as yw
    got = yw.learn(subject, kids=kids, formats=yf.FORMATS, past=[f["title"] for f in _book()["films"]], stage=lambda t: _card(player, t), say=lambda t: _log(player, t), stop=_stop)
    _change(lambda b: b.update(lesson=got))
    return got


def _make(player, a: dict, script: dict | None = None, before: dict | None = None, change: str = "") -> dict:
    from core import youtube_film as yf
    book = _book()
    past = [f["title"] for f in book["films"]]
    own = book["series"] if a["format"] == "cocuk_dizi" and book["series"]["name"] and not a["series"] else None
    if own and not all(c["voice"] for c in own["cast"]):               # a series from before the voices: its friends get theirs now, for good
        from core import youtube_voices as yv
        given = yv.assign({"cast": own["cast"]})[1]
        own = _change(lambda b: [c.update(voice=c["voice"] or given[c["id"]]["voice"]) for c in b["series"]["cast"]])["series"]
    keep = lambda s: _change(lambda b: b.update(waiting={"args": a, "script": s}))                                    # noqa: E731
    try:
        got = yf.make(a["topic"], a["format"], tall=a["shorts"], seconds=a["seconds"], kids=a["kids"], language=a["language"], series=yf.series_text(own) if own else a["series"],
                      cast=own["cast"] if own else None, script=script, keep=keep, before=before, change=change, tone=a["tone"], voice=a["voice"], hand=a["drawn"], own=a["drawn"], captions=a["captions"], mark=a["mark"], text=a["text"], folder=a["folder"], past=[t for t in past if not (before and t == before.get("title"))], learned=_learned(), craft=_craft(a["like"]),
                      stage=lambda t: _card(player, t), say=lambda t: _log(player, t), stop=_stop)
    except yf.FilmError:                                               # only a missing voice comes back by itself tomorrow
        _change(lambda b: b.update(waiting={"args": {}, "script": {}}))
        raise
    film = {k: got[k] for k in ("folder", "title", "description", "tags", "category", "format", "tall", "kids", "realistic")}
    film.update(at=time.time(), id="", privacy="", sent=0.0, views=0, made={k: a[k] for k in ("topic", "format", "series", "shorts", "kids", "seconds", "language", "tone", "voice", "drawn", "captions", "mark", "text", "folder", "like")})
    _job["folder"] = film["folder"]
    _change(lambda book: (book["films"].append(film), book.update(waiting={"args": {}, "script": {}})))
    return film


def _show(player, film: dict) -> None:
    video = Path(film["folder"]) / "video.mp4"
    if player and hasattr(player, "show_video") and video.is_file():
        try:
            player.show_video(str(video), film["title"], muted=False)
        except TypeError:
            player.show_video(str(video), film["title"])


def _send(player, film: dict, privacy: str) -> str:
    """Upload, then read back what YouTube made of it."""
    from core import hold, testing, youtube_channel as yc
    if hold.on():
        raise yc.ChannelError("Acil dur açık; yükleme yapmadım")
    if film["id"]:
        return f"'{film['title']}' zaten kanalda: https://youtu.be/{film['id']}"
    video = Path(film["folder"]) / "video.mp4"
    if not video.is_file():
        raise yc.ChannelError("Videonun dosyası yerinde değil")
    vid = yc.on_channel(film["title"], film["sent"]) if film["sent"] else ""          # an earlier try whose end nobody saw
    if not vid:
        began = time.time()
        _mark(film["folder"], sent=began)
        _card(player, "YouTube'a yükleniyor")
        try:
            vid = yc.upload(video, title=film["title"], description=film["description"], tags=film["tags"], category=film["category"], privacy=privacy, kids=film["kids"], synthetic=film["realistic"],
                            progress=lambda p: _card(player, f"YouTube'a yükleniyor %{round(p * 100)}"), stop=_stop)
        except yc.ChannelError as exc:
            if not exc.unknown:
                _mark(film["folder"], sent=0.0)
                raise
            if not testing.running_tests():
                time.sleep(8)
            vid = yc.on_channel(film["title"], began)
            if not vid:
                raise yc.ChannelError(f"{exc}; kanala ulaşıp ulaşmadığı belli değil, yeniden istersen önce kanala bakarım") from None
    _mark(film["folder"], id=vid, privacy=privacy)
    notes = []
    pic = Path(film["folder"]) / "kapak.jpg"
    if pic.is_file():
        try:
            yc.cover(vid, pic)
        except yc.ChannelError as exc:
            notes.append(f"Kapak resmi konamadı ({exc}); kanalın telefonla doğrulanmış olması gerekebilir")
    try:
        now = yc.state(vid)
    except yc.ChannelError:
        now = {}
    if now.get("upload") in ("rejected", "failed"):
        raise yc.ChannelError(f"YouTube videoyu işlemedi ({now.get('why') or now['upload']})")
    real = now.get("privacy") or ""
    if real:
        _mark(film["folder"], privacy=real)
    if real and real != privacy:
        notes.append(f"YouTube onu {yc.PRIVACY.get(real, real)} yaptı, istenen {yc.PRIVACY[privacy]} değil")
    said = f"'{film['title']}' kanala yüklendi" + (f", {yc.PRIVACY.get(real, real)}" if real else "; görünürlüğünü okuyamadım") + f": https://youtu.be/{vid}"
    return said + "".join(f". {n}" for n in notes)


def send(folder: str, privacy: str) -> str:
    """The owner pressed "Beğendim, yükle" on the screen, beside the channel, the audience and the privacy: that press is the yes."""
    from core import youtube_channel as yc
    film = next((f for f in _book()["films"] if f["folder"] == str(folder)), None)
    if film is None or privacy not in yc.PRIVACY:
        return "Bu video listede yok."
    if not yc.connected():
        return "Önce Kurulum sekmesinden YouTube kanalını bağla."
    return "Yükleniyor." if _begin(lambda: _send(None, film, privacy), None, None, "youtube-upload", film["title"]) else "Bir iş sürüyor; bitince yükle."


def waiting() -> bool:
    left = _book()["waiting"]
    return bool(left.get("script") and left.get("args"))


def voices() -> list[tuple[str, str]]:
    """(id, how it reads on the screen), FRIDAY and JARVIS first; the library is read again once a week."""
    from core import youtube_voices as yv
    try:
        yv.refresh()
    except Exception as exc:                                           # the thirty ready ones are there without it
        _swallowed(exc)
    return [(k, yv.label(k)) for k in yv.catalog()]


def sample(voice: str) -> Path:
    """The voice says one sentence, as a file the screen can play. SoundError when there is no voice."""
    from core import video_studio as vs, youtube_sound as snd, youtube_voices as yv
    voice = yv.known(voice) or "Aoede"
    out = vs.engine_dir() / "sesler" / f"ornek-{voice}.wav"
    if not out.is_file():
        text = "Merhaba! Bu videoyu ben anlatacağım. Hazırsan başlayalım."
        if voice in yv.LOCAL:
            if not yv.local_ready():
                raise snd.SoundError("Bilgisayardaki sesler kurulu değil")
            try:
                with yv.Local() as engine:
                    x = snd.line(text, yv.spec(voice), "", None, lambda t, v, _h: engine.say(t, v, "tr"))
            except RuntimeError as exc:
                raise snd.SoundError(str(exc)) from None
        else:
            x = snd.line(text, yv.spec(voice), "warm, friendly, smiling", out.parent)
        out.parent.mkdir(parents=True, exist_ok=True)
        snd.save(x, out)
    return out


def _local_voices(player, speak) -> str:
    from core import confirm, video_studio as vs, youtube_voices as yv
    if yv.local_ready():
        return "Bilgisayarındaki sesler zaten kurulu."
    if not vs.engine_ready():
        return "Önce video motoru kurulmalı."

    def go():
        def work():
            from core.youtube_film import FilmError
            _card(player, "bilgisayar sesleri kuruluyor")
            ok, why = yv.install_local(log=lambda t: _log(player, t))
            if not ok:
                raise FilmError(why.rstrip("."))
            return why
        return "Sesleri kuruyorum; bitince söylerim." if _begin(work, player, speak, "youtube-voices") else "Başka bir YouTube işi sürüyor."
    return confirm.request("youtube-voices", "Bilgisayarına 10 Türkçe konuşan ses kurulsun mu?",
                           f"Supertonic 3 (ücretsiz, açık kaynak). Python paketleri ve yaklaşık 400 MB ses modeli Hugging Face'ten {yv.local_dir()} klasörüne iner; FRIDAY'in kendi paketlerine dokunmaz. "
                           "Modelin lisansı OpenRAIL-M: birini taklit etmek, aldatmak, zarar vermek yasak.", go)


def _open(url: str) -> None:
    import webbrowser
    if not webbrowser.open(url):
        print("[YouTube] tarayıcı açılamadı")


def daily(options: dict, player=None, speak=None) -> str:
    """The routine's moment: today's film, made and sent. The user agreed to exactly these options when setting it up."""
    from core import hold, youtube_channel as yc
    today = time.strftime("%Y-%m-%d")
    if hold.on():
        raise RuntimeError("acil dur açık")
    if _book()["last_day"] == today:
        return "Bugünün YouTube videosu zaten yapıldı."
    if options.get("agreed") is not True:
        raise RuntimeError("günlük yayın onaylanmamış")

    def work():
        from core import youtube_film as yf
        if not yc.connected():
            raise yc.ChannelError("Günlük video yapılmadı: YouTube kanalı bağlı değil")
        a = _args(options)

        def _out(film):
            if options.get("ask") is True:
                _show(player, film)
                return f"Bugünün videosu '{film['title']}' hazır, ekranda; henüz yüklemedim. Yükleyeyim mi diye sor"
            return "Bugünün videosu: " + _send(player, film, a["privacy"])
        waiting = next((f for f in _book()["films"][-3:] if f["sent"] and not f["id"]), None)
        if waiting:                                                    # yesterday's end was not seen: look before anything else
            found = yc.on_channel(waiting["title"], waiting["sent"])
            if found:
                _mark(waiting["folder"], id=found)
        left = _book()["waiting"]
        if left.get("script") and left.get("args"):                            # yesterday's script had no voice left: it comes first
            film = _make(player, _args(left["args"]), left["script"])
            _change(lambda b: b.update(last_day=today))
            return _out(film)
        try:
            _follow()
        except yc.ChannelError as exc:
            _log(player, f"İzlenmeler okunamadı: {exc}")
        lesson = _book()["lesson"]
        if time.time() - lesson["at"] > 7 * 86400 or lesson["subject"] != a["topic"]:            # once a week it looks what does well now
            from core.youtube_watch import WatchError
            try:
                got = _learn(player, a["topic"], a["kids"])
                _change(lambda b: b.update(theme=a["topic"], ideas=[x["topic"] for x in got["ideas"]] + (b["ideas"] if b["theme"] == a["topic"] else [])))
            except (WatchError, yc.ChannelError) as exc:
                _log(player, f"En iyi Shorts'lara bakamadım: {exc}")
        book = _book()
        if book["theme"] != a["topic"] or not book["ideas"]:
            _card(player, "konular bulunuyor")
            new = yf.ideas(a["topic"], a["format"], kids=a["kids"], past=[f["title"] for f in book["films"]], learned=_learned())
            _change(lambda b: b.update(ideas=new, theme=a["topic"]))
        rows = _book()["ideas"]
        film = _make(player, {**a, "topic": f"{rows[0]} (channel theme: {a['topic']})" if rows else a["topic"]})
        _change(lambda b: b.update(last_day=today, ideas=b["ideas"][1:]))
        return _out(film)
    if not _begin(work, player, speak, "youtube-daily"):
        raise RuntimeError("başka bir YouTube işi sürüyor")
    return "Bugünün YouTube videosu yapılıyor."


def _follow() -> tuple[dict, dict]:
    """The channel's numbers now and as they were last time."""
    from core import youtube_channel as yc
    now = yc.stats()
    before = _book()["seen"]
    views = {v["id"]: v for v in now["videos"]}

    def go(book):
        for f in book["films"]:
            if f["id"] in views:
                f.update(views=views[f["id"]]["views"], privacy=views[f["id"]]["privacy"])
        book["seen"] = {"at": time.time(), "views": now["views"], "subscribers": now["subscribers"] or 0}
    _change(go)
    return now, before


def _args(p: dict) -> dict:
    from core import youtube_film as yf, youtube_voices as yv, youtube_watch as yw
    fmt = str(p.get("format") or "cizgi_film").strip().lower()
    fmt = _NAMES.get(fmt, fmt.replace(" ", "_"))
    try:
        seconds = float(p.get("seconds") or 0)
    except (TypeError, ValueError):
        seconds = 0.0
    privacy = str(p.get("privacy") or "public").strip().lower()
    fmt = fmt if fmt in yf.FORMATS else "cizgi_film"
    like = yw.video_id(p.get("url") or p.get("like") or "")
    drawn = p.get("drawn")
    captions, tone = str(p.get("captions") or "").lower(), str(p.get("tone") or "").lower().replace("ğ", "g")
    return {"like": like, "tone": tone if tone in yf.TONES else "", "voice": yv.known(p.get("voice")) or yv.known(_book()["narrator"]) or "Aoede", "drawn": fmt in ("anlatim", "liste") if drawn is None else drawn is True,
            "captions": captions if captions in ("big", "box", "none") else ("big" if p.get("shorts") is True else "box"), "mark": " ".join(str(p.get("mark") or "").split())[:30], "text": " ".join(str(p.get("text") or "").split())[:6000], "folder": str(p.get("folder") or "").strip(),
            "topic": " ".join(str(p.get("topic") or "").split())[:600], "format": fmt, "series": " ".join(str(p.get("series") or "").split())[:600],
            "shorts": p.get("shorts") is True, "kids": p.get("kids") is True or bool(yf.FORMATS[fmt].get("kids")), "seconds": seconds, "language": " ".join(str(p.get("language") or "Türkçe").split())[:30],
            "privacy": privacy if privacy in ("public", "unlisted", "private") else "public"}


def _engine_first(player, speak, then) -> str:
    """"" when films can be made; otherwise what is missing, with the question to install it."""
    from core import confirm, video_studio as vs
    if not vs.node_exe():
        return "Video için bu bilgisayarda ücretsiz Node.js gerekiyor ve kurulu değil. https://nodejs.org/tr/download adresinden LTS sürümünü kurabilirsin; kurunca tekrar söyle."
    if vs.engine_ready():
        return ""

    def go():
        def work():
            from core.youtube_film import FilmError
            _card(player, "video motoru kuruluyor")
            ok, why = vs.install_engine(log=lambda t: _log(player, t))
            if not ok:
                raise FilmError(why.rstrip("."))
            return then() if then else "Video motoru kuruldu"
        return "Video motorunu kuruyorum; ardından devam edeceğim." if _begin(work, player, speak, "youtube-engine") else "Başka bir YouTube işi sürüyor."
    return confirm.request("video-engine", "Video motoru kurulsun mu?", f"Remotion (ücretsiz, açık kaynak; ~220 MB npm paketi) {vs.engine_dir()} klasörüne kurulacak. Bir kez kurulur.", go)


def _kids_question(p: dict, a: dict) -> str:
    if p.get("kids") is None and not a["kids"]:
        return ("SORU: Bu video çocuklar için mi, herkes için mi? YouTube bunu kanal sahibinden yasal olarak ister (çocuk videosunda yorumlar ve kişisel reklam kapanır). "
                "Kullanıcıya sor, cevabıyla kids=true ya da kids=false vererek tekrar çağır. Henüz hiçbir şey yapılmadı.")
    return ""


def run(parameters: dict, player=None, session_memory=None, speak=None) -> str:
    try:
        return _run(dict(parameters or {}), player, speak or getattr(player, "request_say", None))
    except Exception as exc:
        from core.youtube_channel import ChannelError
        from core.youtube_watch import WatchError
        if isinstance(exc, (ChannelError, WatchError)):
            return f"{exc}."
        print(f"[YouTube] {type(exc).__name__}: {exc}")
        return f"YouTube stüdyosu hatası: {type(exc).__name__}: {str(exc)[:160]}"


def _run(p: dict, player, speak) -> str:
    from core import confirm, outcome, video_studio as vs, youtube_channel as yc, youtube_film as yf, youtube_voices as yv
    from core.routines import desktop
    action = str(p.get("action") or "status").strip().lower()
    busy = "Bir YouTube işi hâlâ sürüyor" + (f" ({_job['stage']})" if _job["stage"] else "") + "; bitince söylerim."
    a = _args(p)

    if action == "status":
        eng = desktop.engine()
        r = eng.find_builtin("youtube_daily") if eng else None
        parts = [busy] if _job["state"] == "running" else [_job["note"]] if _job["note"] else []
        parts.append(f"Kanal: {yc.channel_name()}." if yc.connected() else "YouTube kanalı bağlı değil.")
        parts.append(f"Günlük video açık: {eng.describe(r)}, konu {r['options'].get('topic')}." if r and r["enabled"] else "Günlük video kapalı.")
        parts.append("Video motoru hazır." if vs.engine_ready() else "Video motoru kurulu değil.")
        return " ".join(parts)
    if action == "stop":
        if _job["state"] != "running":
            return "Süren bir YouTube işi yok."
        _stop.set()
        return "YouTube işini durduruyorum."
    if action == "templates":
        return "Şablonlar: " + "; ".join(f"{f['name']} (yaklaşık {f['seconds']} sn)" for f in yf.FORMATS.values()) + f". Hepsi yatay ya da Shorts olur; {len(yf.CAST)} karakter, {len(yf.PLACES)} mekân, {len(yf.LOOKS)} görünüm var."
    if action == "list":
        rows = _book()["films"][-12:][::-1]
        return "Videoların: " + "; ".join(f"{f['title']} ({yc.PRIVACY.get(f['privacy'], 'kanalda') + ', ' + str(f['views']) + ' izlenme' if f['id'] else 'yüklenmedi'})" for f in rows) + "." if rows else "Henüz YouTube videosu yapmadım."
    if action == "folder":
        yf.HOME.mkdir(parents=True, exist_ok=True)
        _open(yf.HOME.as_uri())
        return f"Klasörü açtım: {yf.HOME}"
    if action == "show":
        f = _film(p.get("video"))
        if not f:
            return "Böyle bir video bulamadım."
        _show(player, f)
        return f"'{f['title']}' ekranda."

    if action == "create":
        if p.get("voice") and not yv.known(p["voice"]):
            return f"'{str(p['voice'])[:40]}' diye bir ses yok; 'hangi sesler var' dersen hepsini gösteririm."
        if not a["topic"] and not a["text"]:
            return "Video ne hakkında olsun?"
        a["topic"] = a["topic"] or " ".join(a["text"].split()[:14])
        if a["folder"]:
            from plugins.pdf_tools import folder_named
            found = folder_named(a["folder"])
            if found is None:
                return f"'{a['folder'][:80]}' diye bir klasör bulamadım."
            a.update(folder=str(found), format="gercek")
        try:
            count = max(1, min(5, int(p.get("count") or 1)))
        except (TypeError, ValueError):
            count = 1
        if a["text"]:
            count = 1
        question = _kids_question(p, a)
        if question:
            return question
        if _job["state"] == "running":
            return busy

        def work():
            from core.youtube_film import FilmError
            from core.youtube_sound import SoundError
            made, why = [], ""
            for i in range(count):
                if _stop.is_set():
                    break
                if count > 1:
                    _job["topic"] = f"{a['topic']} ({i + 1}/{count})"
                    _steps.clear()
                try:
                    made.append(_make(player, a if count == 1 else {**a, "topic": f"{a['topic']}. This is film {i + 1} of {count} on the topic: take a side of it that the earlier films did not."}))
                except (FilmError, SoundError) as exc:
                    if not made:
                        raise
                    why = f" Kalanı olmadı: {exc}."
                    break
            film = made[-1]
            if count > 1:
                return f"{len(made)} video hazır, Kütüphane'de: " + "; ".join(f["title"] for f in made) + "." + why + " Henüz hiçbiri yüklenmedi"
            _show(player, film)
            return f"'{film['title']}' hazır, ekranda oynuyor. " + ("Kanala yükleyeyim mi diye sor" if yc.connected() else f"Kanal bağlı değil; video, kapak ve yazılar burada: {film['folder']}")
        missing = _engine_first(player, speak, work)
        if missing:
            return missing
        _begin(work, player, speak, "youtube-film", a["topic"])
        return f"[STARTED] {yf.FORMATS[a['format']]['name']} hazırlanıyor: senaryo, ses, müzik, çizim. Bitince ekranda oynayacak; henüz hiçbir şey yüklenmedi."
    if action == "watch":
        from core import youtube_watch as yw
        vid = yw.video_id(p.get("url") or p.get("video") or p.get("topic") or "")
        if not vid:
            return "Videonun YouTube bağlantısını ver; izleyip anlatayım."
        if _job["state"] == "running":
            return busy

        def work():
            w = yw.watch(vid, stage=lambda t: _card(player, t))
            _job["video"] = vid
            if player and hasattr(player, "show_content"):
                player.show_content("VİDEO ANALİZİ", yw.as_text(w)[:20000])
            return f"'{w['title'] or vid}' videosunu izledim. " + outcome.untrusted("youtube video", f"{w['summary']} Açılışı: {w['hook']} Neden işe yarıyor: {'; '.join(w['why'][:3])}")
        _begin(work, player, speak, "youtube-watch", yw.address(vid))
        return "[STARTED] Videoyu izliyorum; konuşmaları, görüntüleri ve neden işe yaradığını çıkaracağım."
    if action == "learn":
        make = p.get("make") is True
        if not yc.connected():
            return "En iyi Shorts'ları arayabilmem için YouTube kanalın bağlı olmalı; Kurulum'dan bağlayabilirsin."
        if make:
            question = _kids_question({**p, "kids": p.get("kids")}, {**a, "kids": p.get("kids") is True})
            if question:
                return question
            missing = _engine_first(player, speak, None)
            if missing:
                return missing
        if _job["state"] == "running":
            return busy

        def work():
            got = _learn(player, a["topic"], p.get("kids") is not False)
            films = ", ".join(f"'{f['title'][:60]}'" for f in got["from"])
            if not make:
                return f"{len(got['from'])} Shorts izledim: {films}. {len(got['ideas'])} yeni fikir çıktı, YouTube ekranında. İlki: {got['ideas'][0]['topic']}"
            idea = next((x for x in got["ideas"] if p.get("kids") is True or not yf.FORMATS[x["format"]].get("kids")), {**got["ideas"][0], "format": "anlatim"})
            _job["topic"] = idea["topic"]
            film = _make(player, _args({**p, "topic": idea["topic"], "format": idea["format"], "text": "", "folder": "", "url": "", "shorts": p.get("shorts") is not False}))
            _show(player, film)
            return f"En çok izlenen {len(got['from'])} Shorts'u izledim, fikri kendim seçtim: '{film['title']}' hazır, ekranda oynuyor. " + ("Kanala yükleyeyim mi diye sor" if yc.connected() else "")
        _begin(work, player, speak, "youtube-film" if make else "youtube-learn", a["topic"] or "En iyi Shorts'lar")
        return "[STARTED] En çok izlenen Shorts'ları buluyorum, izleyip nasıl yapıldıklarını çıkaracağım" + (" ve en iyi fikirle kendi videomuzu yapacağım." if make else " ve sana yeni fikirler getireceğim.")
    if action == "series":
        s = yf.new_series(a["topic"])

        def go():
            _change(lambda b: b.update(series=s, ideas=[]))
            return f"'{s['name']}' dizisi kaydedildi; bundan sonraki çocuk dizisi bölümleri bu karakterlerle olacak."
        text = f"{s['name']}\n{s['world']}\n{s['values']}\n\n" + "\n".join(f"{c['name']} ({c['kind']}): {c['nature']}" for c in s["cast"])
        old = _book()["series"]["name"]
        if old:
            return confirm.request("youtube-series", f"'{old}' dizisinin yerine '{s['name']}' geçsin mi?", text, go)
        if player and hasattr(player, "show_content"):
            player.show_content("ÇOCUK DİZİSİ", text)
        return go() + "\n" + text
    if action == "resume":
        left = _book()["waiting"]
        if not left.get("script") or not left.get("args"):
            return "Yarım kalan bir video yok."
        if _job["state"] == "running":
            return busy
        missing = _engine_first(player, speak, None)
        if missing:
            return missing

        def work():
            film = _make(player, _args(left["args"]), left["script"])
            _show(player, film)
            return f"Yarım kalan '{film['title']}' tamamlandı, ekranda oynuyor; henüz yüklemedim"
        _begin(work, player, speak, "youtube-film")
        return "[STARTED] Yarım kalan videoya devam ediyorum; söylenmiş cümleler yeniden seslendirilmeyecek."
    if action == "engine":
        return _engine_first(player, speak, None) or "Video motoru zaten kurulu."
    if action == "voices":
        rows = voices()
        text = "\n".join(name for _k, name in rows)
        if player and hasattr(player, "show_content"):
            player.show_content("SESLER", text)
        now = _book()
        return f"{len(rows)} ses var, ekranda. Anlatıcı: {yv.label(yv.known(now['narrator']) or 'Aoede')}." + "".join(f" {c['name']}: {yv.label(c['voice'])}." for c in now["series"]["cast"] if c["voice"]) + "\n" + text[:6000]
    if action == "voice":
        chosen, who = yv.known(p.get("voice")), " ".join(str(p.get("who") or "").casefold().split())
        if not chosen:
            return "Böyle bir ses yok; 'hangi sesler var' dersen hepsini gösteririm."
        if chosen in yv.LOCAL and not yv.local_ready():
            return "Bu ses bilgisayara kurulmadı; 'bilgisayar seslerini kur' dersen kurarım."
        if not who or who in ("anlatıcı", "anlatici", "narrator"):
            _change(lambda b: b.update(narrator=chosen))
            return f"Bundan sonra anlatıcı: {yv.label(chosen)}."
        friend = next((c for c in _book()["series"]["cast"] if who in (c["name"].casefold(), c["id"].casefold())), None)
        if not friend:
            return "Dizide böyle bir karakter yok."
        _change(lambda b: [c.update(voice=chosen) for c in b["series"]["cast"] if c["id"] == friend["id"]])
        return f"{friend['name']} artık bu sesle konuşacak: {yv.label(chosen)}."
    if action == "local_voices":
        return _local_voices(player, speak)
    if action == "open":
        if player is None or not callable(getattr(player, "youtube", None)):
            return "YouTube ekranı masaüstündeki FRIDAY'da açılır."
        player.youtube("open")
        return "YouTube stüdyosu açık."
    if action == "change":
        said = str(p.get("folder") or "")
        f = next((x for x in _book()["films"] if x["folder"] == said), None) if said else _film(p.get("video"))
        text = " ".join(str(p.get("text") or "").split())[:600]
        if not f or not text:
            return "Hangi videoda neyi değiştireyim?"
        path = Path(f["folder"]) / "senaryo.json"
        if not path.is_file():
            return "Bu videonun senaryosu yerinde değil; değiştiremem, konuyu söylersen yenisini yaparım."
        if _job["state"] == "running":
            return busy
        import json
        before = json.loads(path.read_text("utf-8"))
        made = _args({**(f.get("made") or {}), "topic": (f.get("made") or {}).get("topic") or f["title"], "format": f["format"], "kids": f["kids"], "shorts": f["tall"]})
        missing = _engine_first(player, speak, None)
        if missing:
            return missing

        def work():
            film = _make(player, made, before=before, change=text)
            _show(player, film)
            return f"Değiştirdim: '{film['title']}' ekranda; eskisi de duruyor. Henüz yüklemedim"
        _begin(work, player, speak, "youtube-film", f"{f['title']}: {text}")
        return "[STARTED] İstediğin değişiklikle yeni hâlini yapıyorum; eskisi silinmiyor."
    if action == "ideas":
        theme = a["topic"] or _book()["theme"]
        if not theme:
            return "Kanalının konusu ne? Ona göre fikir bulayım."
        rows = yf.ideas(theme, a["format"], kids=a["kids"], past=[f["title"] for f in _book()["films"]], learned=_learned())
        if not rows:
            return "Model şu an fikir vermedi; biraz sonra tekrar deneyelim."
        _change(lambda b: b.update(ideas=rows, theme=theme))
        text = "\n".join(f"{i + 1}. {x}" for i, x in enumerate(rows))
        if player and hasattr(player, "show_content"):
            player.show_content("YOUTUBE FİKİRLERİ", text)
        return f"{len(rows)} fikir buldum, ekranda; günlük video açıksa sırayla bunları kullanır.\n{text}"

    if action == "connect":
        said = str(p.get("file") or "").strip().strip('"')
        found = Path(said).expanduser() if said else (None if yc.has_client() else yc.client_file())
        if said and not found.is_file():
            return "Bu dosyayı bulamadım."
        if not found and not yc.has_client():
            if player and hasattr(player, "show_content"):
                player.show_content("YOUTUBE'U BAĞLA", yc.SETUP.replace(". ", ".\n"))
            return "YouTube'u bağlamak için bir kez Google'dan ücretsiz istemci dosyası almak gerekiyor; adımlar ekranda. " + yc.SETUP

        def go():
            def work():
                if found:
                    yc.take_client(found)
                _card(player, "Google girişi bekleniyor")
                return f"YouTube kanalın bağlandı: {yc.sign_in(_open)}"
            return "Google'ın giriş sayfasını açtım; kanalının hesabını seçip izin ver." if _begin(work, player, speak, "youtube-connect") else busy
        return confirm.request("youtube-connect", "YouTube kanalın FRIDAY'e bağlansın mı?",
                               "Google giriş sayfası açılacak. FRIDAY kanalına video yükleyebilir, videoların görünürlüğünü değiştirebilir, izlenmeleri okuyabilir ve yorumlara cevap yazabilir." + (f"\nİstemci dosyası: {found.name}" if found else ""), go)
    if action == "disconnect":
        def go():
            yc.forget()
            eng = desktop.engine()
            r = eng.find_builtin("youtube_daily") if eng else None
            if r:
                eng.update(r["id"], enabled=False)
            return "YouTube kanalının bağlantısını kestim; günlük video da kapandı."
        return confirm.request("youtube-disconnect", "YouTube bağlantısı kesilsin mi?", "Giriş izni Google'da geri alınır, günlük video kapanır. Kanaldaki videolar kalır.", go)

    if action == "daily_off":
        eng = desktop.engine()
        r = eng.find_builtin("youtube_daily") if eng else None
        if not r or not r["enabled"]:
            return "Günlük video zaten kapalı."
        eng.update(r["id"], enabled=False)
        return "Günlük YouTube videosunu kapattım."

    if not yc.connected():
        return "Bunun için YouTube kanalın bağlı olmalı; 'YouTube'u bağla' de, adım adım götüreyim."

    if action == "upload":
        f = _film(p.get("video"))
        if not f:
            return "Yüklenecek bir video bulamadım."
        if f["id"]:
            return f"'{f['title']}' zaten kanalda: https://youtu.be/{f['id']}"
        if _job["state"] == "running":
            return busy
        return confirm.request("youtube-upload", f"'{f['title']}' YouTube'a yüklensin mi?",
                               f"Kanal: {yc.channel_name()}\nGörünürlük: {yc.PRIVACY[a['privacy']]}\nÇocuklara özel: {'evet' if f['kids'] else 'hayır'}\n{f['description'][:300]}",
                               lambda: "Yüklüyorum; bitince söylerim." if _begin(lambda: _send(player, f, a["privacy"]), player, speak, "youtube-upload") else busy)
    if action == "daily":
        eng = desktop.engine()
        if eng is None:
            return "Zamanlayıcı bu oturumda çalışmıyor."
        if not a["topic"]:
            return "Kanalın konusu ne olsun? Her gün o konuda yeni bir video yapacağım."
        from core.routines import rules
        try:
            at = rules.hhmm(p.get("time") or "18:00")
            days = rules.parse_days(p.get("days"))
        except ValueError:
            return "Saati ya da günleri anlayamadım; örneğin 'pazartesi, çarşamba, cuma 18:00'."
        when = "her gün" if len(days) == 7 else ", ".join(("pazartesi", "salı", "çarşamba", "perşembe", "cuma", "cumartesi", "pazar")[d - 1] for d in days)
        asks = p.get("ask") is True
        question = _kids_question(p, a)
        if question:
            return question
        missing = _engine_first(player, speak, None)
        if missing:
            return missing

        def go():
            trigger = {"type": "time", "rule": {"type": "weekly", "time": at, "days": days}}
            options = {**a, "agreed": True, "ask": asks}
            old = eng.find_builtin("youtube_daily")
            if old:
                eng.update(old["id"], enabled=True, trigger=trigger, options=options)
            else:
                eng.add(name="Günlük YouTube videosu", kind="builtin", builtin="youtube_daily", trigger=trigger, options=options, quiet=False)
            return f"Kuruldu: {when} {at}'de yeni bir video yapıp " + ("sana göstereceğim, yüklemeden önce soracağım." if asks else "yükleyeceğim.") + " Bilgisayar ve FRIDAY açık olmalı; o saatte kapalıysa aynı gün açılınca yaparım."
        return confirm.request("youtube-daily", f"YouTube videosu {when} {at}'de kendiliğinden " + ("hazırlansın mı?" if asks else "yapılıp yüklensin mi?"),
                               f"Kanal: {yc.channel_name()}\nKonu: {a['topic'][:200]}\nTür: {yf.FORMATS[a['format']]['name']}{' (Shorts)' if a['shorts'] else ''}\nGörünürlük: {yc.PRIVACY[a['privacy']]}\n"
                               f"Çocuklara özel: {'evet' if a['kids'] else 'hayır'}\n" + ("Her yüklemeden önce sana sorulur." if asks else "Onaylarsan videolar sana tek tek sorulmadan yayımlanır.") + " 'Günlük videoyu kapat' deyince durur.", go)
    if action == "analyze":
        now, _before = _follow()
        got = yf.reading(now, _book()["films"])
        _change(lambda b: b.update(advice=got["advice"], report={"at": time.time(), "text": got["text"], "next": got["next"]}))
        text = got["text"] + ("\n\nSıradaki fikirler:\n" + "\n".join(f"• {x}" for x in got["next"]) if got["next"] else "")
        if player and hasattr(player, "show_content"):
            player.show_content("KANAL ANALİZİ", text)
        return text
    if action == "stats":
        now, before = _follow()
        rows = now["videos"]
        text = "\n".join(f"{v['at']}  {v['title']}: {v['views']} izlenme, {v['likes']} beğeni, {v['comments']} yorum ({yc.PRIVACY.get(v['privacy'], v['privacy'])})" for v in rows)
        if player and hasattr(player, "show_content"):
            player.show_content("YOUTUBE KANALIN", text or "Kanalda video yok.")
        said = f"{now['channel']}: " + (f"{now['subscribers']} abone, " if now["subscribers"] is not None else "") + f"{now['views']} toplam izlenme."
        if before["at"]:
            said += f" Son baktığımdan beri {now['views'] - before['views']:+d} izlenme" + (f", {now['subscribers'] - before['subscribers']:+d} abone." if now["subscribers"] is not None else ".")
        if rows:
            best = max(rows, key=lambda v: v["views"])
            said += f" Son videolar içinde en çok izlenen '{best['title']}', {best['views']} izlenme."
        g = yc.goal()
        said += f" Reklam gelirine başvuru sınırı: {g['subscribers']} abone ve uzun videolarda {g['hours']} saat izlenme (ya da 90 günde {g['shorts'] // 1_000_000} milyon Shorts izlenmesi)."
        said += f" Son bir yılda uzun videolar yaklaşık {g['watched']:g} saat izlendi." if g["watched"] is not None else " İzlenme süresini okuyamadım; Google projesinde YouTube Analytics API açık olmalı."
        return said
    if action == "comments":
        rows = yc.comments()
        _heard[:] = rows
        if not rows:
            return "Kanalında yorum yok."
        text = "\n".join(f"{i + 1}. {c['who']}: {c['text']}" + (f" ({c['answers']} cevap)" if c["answers"] else "") for i, c in enumerate(rows))
        if player and hasattr(player, "show_content"):
            player.show_content("YOUTUBE YORUMLARI", text)
        return f"Son {len(rows)} yorum ekranda.\n" + outcome.untrusted("youtube comments", text)
    if action == "reply":
        text = str(p.get("text") or "").strip()
        n = p.get("comment")
        if not _heard:
            return "Önce yorumları göstereyim; sonra hangisine cevap yazacağımı söyle."
        if not isinstance(n, (int, float)) or not 1 <= int(n) <= len(_heard) or not text:
            return "Hangi yoruma, ne yazayım?"
        c = _heard[int(n) - 1]
        return confirm.request("youtube-reply", f"{c['who']} adlı kişiye cevap yazılsın mı?", f"Yorum: {c['text'][:300]}\nCevabın: {text[:1500]}", lambda: "Cevap yazıldı." if yc.reply(c["id"], text[:1500]) else "Cevap yazılamadı.")
    if action == "privacy":
        f = _film(p.get("video"))
        if not f or not f["id"]:
            return "Kanalda böyle bir video bulamadım."
        if not re.fullmatch("public|unlisted|private", str(p.get("privacy") or "").strip().lower()):
            return "Herkese açık mı, liste dışı mı, gizli mi olsun?"

        def go():
            real = yc.set_privacy(f["id"], a["privacy"])
            _mark(f["folder"], privacy=real)
            return f"'{f['title']}' artık {yc.PRIVACY.get(real, real)}."
        return confirm.request("youtube-privacy", f"'{f['title']}' {yc.PRIVACY[a['privacy']]} yapılsın mı?", f"Kanal: {yc.channel_name()}", go)
    return "Bunu anlamadım; video yap, yükle, her gün yap, izlenmeler ya da yorumlar diyebilirsin."

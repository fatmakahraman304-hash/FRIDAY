"""FRIDAY action — Arena Stüdyosu — resmi, videoyu, web sitesini Arena yapar, FRIDAY gösterir.

"Arena'da bana gün batımında bir kartal resmi yap", "Arena'da 5 saniyelik okyanus
videosu oluştur", "Arena'ya bir mimarlık ofisi sitesi yaptır". FRIDAY isteği
arka planda arena.ai'ye yazar, Arena'nın iki modeli (A ve B) üretir, bitince
sonuç HUD'da açılır: resimler yan yana, video oynatıcıda, site canlı önizlemede.
"A daha iyi" deyince oyu Arena'ya FRIDAY verir.

Arena'nın kendi sayfası, FRIDAY'in Chrome'unda (core/friday_chrome.py — kullanıcının
bir kez oturum açtığı Chrome) Arena'ya ayrılmış bir pencerede kullanılır. Pencere küçültülmüş durur; Arena giriş ya da CAPTCHA
isterse öne gelir ve kullanıcı halleder — FRIDAY bunu atlatmaya çalışmaz.
İş core/arena_driver.py'de.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

_DECL = {
    "name": "arena_studio",
    "description": (
        "Make something WITH ARENA (arena.ai) and show it on FRIDAY's HUD. Use ONLY when the user "
        "names Arena ('Arena'da', 'Arena'ya yaptır', 'Arena ile'): an image (kind='image'), a "
        "video (kind='video'), a website / web app / game (kind='web'), a text answer from two "
        "models (kind='text') or a web-searched answer (kind='search'). Arena does the work in the "
        "background in its own Chrome window; results open on the HUD by themselves (two results, "
        "A and B). action='create' starts a job (returns at once), 'refine' changes the last result "
        "in the same Arena chat ('daha koyu yap'), 'vote' with which=a|b|tie|bad gives Arena the "
        "user's vote ('A daha iyi'), 'show' with which=a|b shows that result again, 'login' opens "
        "the Arena window so the user can sign in once, 'status' says how the job is going, "
        "'hide' / 'close' hides or closes the Arena window. Write the prompt in English, detailed, "
        "keeping any text the user wants to appear in their exact words. For FRIDAY's own drawing "
        "without Arena use generate_image instead. Arena has no audio/music generation."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING",
                       "description": "create | refine | vote | show | status | login | hide | close"},
            "kind": {"type": "STRING", "description": "image | video | web | text | search"},
            "prompt": {"type": "STRING", "description": "what Arena should make or change (English)"},
            "which": {"type": "STRING", "description": "vote: a | b | tie | bad; show: a | b"},
        },
        "required": ["action"],
    },
}

_KIND_TR = {"image": "resim", "video": "video", "web": "web sitesi",
            "text": "cevap", "search": "araştırma"}
_job: dict = {"state": "idle"}      # what `status` reports
_jlock = threading.Lock()


def _say(player, text: str) -> None:
    if player:
        try:
            player.write_log(f"FRIDAY: {text}")
        except Exception:
            pass


def _card(player, title: str, detail: str, state: str = "running") -> None:
    """One HUD card for the whole job: spinner while Arena works, then ✓ / ✕."""
    if player and hasattr(player, "show_hud"):
        try:
            player.show_hud({"id": "arena-job", "kind": "action", "title": title, "icon": "◆",
                             "detail": " ".join(detail.split())[:90], "state": state})
        except Exception:
            pass


def _driver():
    from core.arena_driver import ArenaDriver
    return ArenaDriver.get()


# ----------------------------------------------------------------- results
def _side_by_side(paths: list[Path], dest: Path) -> Path:
    """A and B in one picture with their letters, so one glance compares them."""
    from PIL import Image, ImageDraw, ImageFont
    ims = [Image.open(p).convert("RGB") for p in paths]
    h = 1024
    ims = [im.resize((max(1, int(im.width * h / im.height)), h)) for im in ims]
    gap = 24
    canvas = Image.new("RGB", (sum(i.width for i in ims) + gap * (len(ims) + 1), h + 2 * gap),
                       (8, 12, 18))
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("arial.ttf", 56)
    except Exception:
        font = ImageFont.load_default()
    x = gap
    for letter, im in zip("AB", ims):
        canvas.paste(im, (x, gap))
        draw.rectangle([x + 16, gap + 16, x + 96, gap + 96], fill=(0, 0, 0))
        draw.text((x + 38, gap + 22), letter, fill=(120, 220, 255), font=font)
        x += im.width + gap
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dest)
    return dest


def _collect(drv, result: dict, player) -> str:
    """Download / show what Arena made. Returns the sentence to report."""
    from core.arena_driver import OUT_DIR
    kind = result["kind"]
    answers = result.get("answers") or {}
    stamp = time.strftime("%Y%m%d-%H%M%S")
    shown: dict = {"kind": kind, "url": result.get("url", "")}

    if kind == "image":
        srcs = [(k, a["imgs"][-1]) for k, a in sorted(answers.items()) if a.get("imgs")]
        files = []
        for letter, src in srcs:
            try:
                files.append(drv.call(drv.download(src, OUT_DIR / f"{stamp}-{letter}.png"), 180))
            except Exception as e:
                _say(player, f"Arena resmi {letter} indirilemedi: {e}")
        if not files:
            return "Arena bitti ama resmi sayfadan alamadım; Arena penceresinde duruyor."
        shown["files"] = {letter: str(p) for (letter, _), p in zip(srcs, files)}
        show = files[0]
        if len(files) > 1:
            try:
                show = _side_by_side(files, OUT_DIR / f"{stamp}-AB.png")
            except Exception:
                pass
        shown["combined"] = str(show)
        if player:
            player.show_image(str(show), "ARENA · A | B" if len(files) > 1 else "ARENA")
        drv.last = shown
        return (f"Arena iki resim yaptı, ekranda A solda, B sağda. Hangisi daha iyi?"
                if len(files) > 1 else "Arena resmi yaptı, ekranda.")

    if kind == "video":
        srcs = [(k, a["vids"][-1]) for k, a in sorted(answers.items()) if a.get("vids")]
        files = {}
        for letter, src in srcs:
            try:
                files[letter] = str(drv.call(drv.download(src, OUT_DIR / f"{stamp}-{letter}.mp4"), 600))
            except Exception as e:
                _say(player, f"Arena videosu {letter} indirilemedi: {e}")
        if not files:
            return "Arena bitti ama videoyu sayfadan alamadım; Arena penceresinde duruyor."
        shown["files"] = files
        first = sorted(files)[0]
        if player:
            player.show_video(files[first], f"ARENA · {first}")
        drv.last = shown
        more = " B'yi görmek için 'B'yi göster' de." if len(files) > 1 else ""
        return f"Arena videoyu yaptı, {first} ekranda oynuyor.{more}"

    if kind == "web":
        previews = result.get("previews") or {}
        shown["previews"] = previews
        drv.last = shown
        if previews and player and hasattr(player, "show_web"):
            first = sorted(previews)[0]
            player.show_web(previews[first], f"ARENA · {first}")
            more = " B için 'B'yi göster' de." if len(previews) > 1 else ""
            return f"Arena siteyi yaptı, {first} ekranda canlı açık.{more}"
        shot = drv.call(drv.screenshot_preview(OUT_DIR / f"{stamp}-site.png"), 30)
        if shot and player:
            player.show_image(str(shot), "ARENA · SİTE")
            return "Arena siteyi yaptı; ekranda önizlemesi var, canlı hâli Arena penceresinde."
        return "Arena siteyi yaptı; önizlemeyi alamadım, 'Arena penceresini aç' dersen orada."

    # text / search
    parts = []
    for letter, a in sorted(answers.items()):
        body = (a.get("text") or "").strip()
        if body:
            parts.append(f"━━ {letter} ━━\n{body[:6000]}")
    if not parts:
        return "Arena bitti ama cevabı sayfadan okuyamadım."
    shown["texts"] = {k: (v.get("text") or "") for k, v in answers.items()}
    drv.last = shown
    if player:
        player.show_content("ARENA · A | B", "\n\n".join(parts))
    first = parts[0].split("\n", 1)[1]
    return f"Arena'nın iki cevabı ekranda. A kısaca: {first[:300]}"


def _work(kind: str, prompt: str, player, speak=None, refine: bool = False) -> None:
    drv = _driver()
    with drv.busy:
        with _jlock:
            _job.update(state="running", kind=kind, prompt=prompt, started=time.time())
        title = f"ARENA · {_KIND_TR.get(kind, kind).upper()}"
        _card(player, title, prompt)
        say = lambda t: _say(player, t)      # noqa: E731
        try:
            if refine:
                result = drv.call(drv.follow_up(prompt, say, kind), 1800)
            else:
                result = drv.call(drv.run(kind, prompt, say), 1800)
            sentence = _collect(drv, result, player)
            _card(player, title, "hazır", "ok")
            with _jlock:
                _job.update(state="done", note=sentence)
        except Exception as e:
            sentence = str(e) if e.__class__.__name__ == "ArenaError" else f"Arena işi yarıda kaldı: {e}"
            _card(player, title, sentence, "fail")
            with _jlock:
                _job.update(state="failed", note=sentence)
        _say(player, sentence)
        # The tool call returned long ago, so speak() is a real later report.
        if speak:
            try:
                speak(f"[Arena işi bitti — kullanıcıya kısaca söyle] {sentence}")
            except Exception:
                pass


def arena_studio(parameters: dict = None, player=None, speak=None) -> str:
    try:
        p = parameters or {}
        action = str(p.get("action") or "create").strip().lower()
        kind = str(p.get("kind") or "").strip().lower()
        prompt = str(p.get("prompt") or "").strip()
        which = str(p.get("which") or "").strip().lower()
        kind = {"img": "image", "resim": "image", "picture": "image", "site": "web",
                "website": "web", "code": "web", "webdev": "web", "chat": "text"}.get(kind, kind)

        if action == "status":
            with _jlock:
                j = dict(_job)
            if j.get("state") == "running":
                mins = int((time.time() - j.get("started", time.time())) // 60)
                return f"Arena {_KIND_TR.get(j.get('kind'), '')} üzerinde çalışıyor, {mins} dakikadır."
            return j.get("note") or "Arena'da bekleyen bir iş yok."

        if action in ("audio", "music", "ses") or kind in ("audio", "music", "ses", "müzik"):
            return "Arena'da ses ya da müzik üretme bölümü yok; resim, video, web sitesi ve metin var."

        drv = None
        if action in ("login", "open", "hide", "close", "vote", "show"):
            drv = _driver()

        if action in ("login", "open"):
            threading.Thread(target=lambda: drv.call(drv.show_window("https://arena.ai/"), 90),
                             daemon=True).start()
            return "Arena penceresini açıyorum. Bir kez giriş yaparsan sonra hep arka planda çalışırım."
        if action == "hide":
            drv.call(drv.hide_window(), 15)
            return "Arena penceresi arka plana alındı."
        if action == "close":
            if drv.busy.locked():
                return "Arena şu an bir iş yapıyor; bitince kapatırım."
            drv.call(drv.close(), 20)
            return "Arena penceresi kapandı."

        if action == "vote":
            if which not in ("a", "b", "tie", "bad"):
                return "Hangisine oy vereyim: A mı, B mi, ikisi de iyi mi, ikisi de kötü mü?"
            if drv.busy.locked():
                return "Arena hâlâ üretiyor, bitince oy verebilirim."
            ok = drv.call(drv.vote(which), 20)
            if not ok:
                return "Arena'da oy düğmesini bulamadım."
            return "Oyunu Arena'ya verdim; artık hangi modellerin yaptığını görebilirsin."

        if action == "show":
            last = drv.last or {}
            letter = (which or "a").upper()
            if not player:
                return "Gösterecek ekran yok."
            files = last.get("files") or {}
            if last.get("kind") == "image" and letter in files:
                player.show_image(files[letter], f"ARENA · {letter}")
                return f"{letter} ekranda."
            if last.get("kind") == "video" and letter in files:
                player.show_video(files[letter], f"ARENA · {letter}")
                return f"{letter} oynuyor."
            prev = last.get("previews") or {}
            if last.get("kind") == "web" and letter in prev and hasattr(player, "show_web"):
                player.show_web(prev[letter], f"ARENA · {letter}")
                return f"{letter} sitesi ekranda."
            if last.get("kind") in ("text", "search") and letter in (last.get("texts") or {}):
                player.show_content(f"ARENA · {letter}", last["texts"][letter])
                return f"{letter} cevabı ekranda."
            return f"Son Arena işinde {letter} yok."

        if action in ("create", "refine"):
            if not prompt:
                return "Arena'ya ne yaptırayım?"
            if action == "create" and kind not in ("image", "video", "web", "text", "search"):
                return "Arena'da resim, video, web sitesi ya da metin yaptırabilirim; hangisi?"
            if action == "refine":
                kind = kind or (_driver().last or {}).get("kind") or "text"
            if _driver().busy.locked():
                return "Arena hâlâ önceki işi yapıyor; bitince sıradakine geçerim, biraz bekle."
            threading.Thread(target=_work, args=(kind, prompt, player, speak, action == "refine"),
                             name="arena-job", daemon=True).start()
            wait = {"image": "bir dakika kadar", "video": "birkaç dakika",
                    "web": "birkaç dakika"}.get(kind, "biraz")
            return (f"Arena'ya verdim, {_KIND_TR.get(kind, kind)} hazırlanıyor — {wait} sürer, "
                    f"bitince ekranda açarım.")

        return "Arena için ne yapayım: oluştur, değiştir, oy ver ya da göster?"
    except Exception as e:
        return f"Arena stüdyosunda bir hata oldu: {e}"


TOOL = dict(_DECL, handler=arena_studio)

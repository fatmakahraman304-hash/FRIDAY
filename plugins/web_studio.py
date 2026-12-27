"""Web Stüdyosu — FRIDAY bir web sitesini arka planda tasarlar, sonucu HUD'da açar.

"Bana bir mimarlık ofisi sitesi tasarla", "başlığı büyüt", "renkleri koyulaştır",
"geri al", "siteyi göster", "sitelerimi listele". Tasarım, kod, kapak resmi ve
denetim arka planda yapılır (core/web_studio.py); kullanıcı yalnız HUD'daki canlı
önizlemeyi görür. Ücretsiz: FRIDAY'in kendi modeli ve bu bilgisayar.
"""
from core.swallowed import note as _swallowed

import threading
import time
from pathlib import Path

PLUGIN = {
    "name": "web_studio",
    "description": (
        "THE tool for every WEBSITE and every GAME the user wants made — always use this (not background "
        "tasks, not the coding agent, not ai_chat, not generate_image) for 'web sitesi yap / tasarla', "
        "'web sayfası oluştur / yap', 'site yap', 'landing page', 'portfolyo', "
        "'bir oyun yap', 'yılan oyunu', 'platform oyunu', 'uzay oyunu'. kind='site' (default) designs a "
        "website; kind='game' makes a complete PLAYABLE browser game (title screen, score, levels, "
        "keyboard + touch). It is ALWAYS built in ARENA's Code mode (two top models side by side) in the user's "
        "own Chrome — FRIDAY opens Chrome and its bridge itself if needed; Gemini writes it only when the user "
        "explicitly says 'Gemini ile yap' (engine='gemini'). Pictures stay with Gemini. "
        "It works in the background and shows the result live on FRIDAY's HUD, where "
        "the user can play / click it. action='create' with prompt = what the site or game is, in the "
        "user's words plus any details (business, style, sections, colours); 'edit' with prompt = "
        "the change ('başlığı büyüt', 'iletişim bölümü ekle', 'daha koyu yap') changes the site on "
        "screen (or the named one); 'undo' goes back one version; 'show' opens a site again; 'list' "
        "lists the user's sites; 'check' looks the site over before it is published (dead links, missing pictures, sample phone numbers); 'pack' makes the .zip a hosting company asks for ('siteyi yayına hazırla'); "
        "'folder' opens the site's folder; 'status' says how the job is "
        "going. images=false skips the hero picture. The work takes a minute or two and the result "
        "opens by itself — tell the user it is being designed, don't wait."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING",
                       "description": "create | edit | undo | show | other (the second Arena design) | list | check | pack | folder | status"},
            "prompt": {"type": "STRING", "description": "create: what to design; edit: the change"},
            "site": {"type": "STRING", "description": "optional: which site (its name); empty = the last one"},
            "images": {"type": "BOOLEAN", "description": "create: make a hero picture (default true; sites only)"},
            "kind": {"type": "STRING", "description": "site | game"},
            "engine": {"type": "STRING", "description": "arena (default — always) | gemini only when the user "
                                                         "explicitly says 'Gemini ile yap'"},
        },
        "required": ["action"],
    },
}

_job = {"state": "idle", "note": "", "dir": ""}
_lock = threading.Lock()


def _log(player, text):
    if player:
        try:
            player.write_log(f"FRIDAY: {text}")
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


def _card(player, title, detail, state="running"):
    if player and hasattr(player, "show_hud"):
        try:
            player.show_hud({"id": "web-studio", "kind": "action", "title": title, "icon": "◇",
                             "detail": " ".join(str(detail).split())[:90], "state": state})
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


def _show(player, url, name, game=False):
    if player and hasattr(player, "show_web"):
        try:
            player.show_web(url, f"{'OYUN' if game else 'WEB'} STÜDYOSU · {name}")
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


def _pick(site: str):
    from core import web_studio as ws
    sites = sorted(ws.list_sites() + ws.list_sites(games=True),
                   key=lambda p: (p / "index.html").stat().st_mtime, reverse=True)
    if site:
        key = ws.slug(site)
        for d in sites:
            if d.name == key or key in d.name:
                return d
        return None
    last = _job.get("dir")
    if last and (Path(last) / "index.html").is_file():
        return Path(last)
    return sites[0] if sites else None


def _run(kind, player, speak, **kw):
    from core import web_studio as ws
    game = kw.get("what") == "game" or (kind == "edit" and "Oyunlar" in str(kw.get("dir", "")))
    title = "OYUN STÜDYOSU" if game else "WEB STÜDYOSU"
    stage = lambda t: _card(player, title, t)            # noqa: E731
    say = lambda t: _log(player, t)                      # noqa: E731
    with _lock:
        _job.update(state="running", started=time.time(), note="")
    try:
        if kind == "create":
            res = ws.build(kw["prompt"], images=kw.get("images", True), say=say, stage=stage,
                           kind="game" if game else "site", engine=kw.get("engine", ""))
        else:
            res = ws.revise(kw["dir"], kw["prompt"], stage=stage)
        if res.get("ok"):
            _show(player, res["url"], res.get("name", ""), game)
            _card(player, title, "hazır · " + str(res.get("name", "")), "ok")
            what = "Oyun" if game else "Site"
            sentence = (f"{what} hazır, ekranda: {res.get('name', '')}."
                        + (" Başlamak için Enter'a bas ya da ekrana dokun." if game else "")
                        if kind == "create" else "Değişikliği yaptım, ekranda.")
            if res.get("note"):
                sentence += " Not: " + res["note"][:200]
        else:
            _card(player, title, res.get("note", "olmadı"), "fail")
            sentence = res.get("note") or "Web tasarımı yapılamadı."
        with _lock:
            _job.update(state="done" if res.get("ok") else "failed", note=sentence,
                        dir=res.get("dir") or _job.get("dir", ""))
    except Exception as e:
        sentence = f"Web tasarımı yarıda kaldı: {e}"
        _card(player, title, sentence, "fail")
        with _lock:
            _job.update(state="failed", note=sentence)
    _log(player, sentence)
    if speak:
        try:
            speak(f"[Web stüdyosu işi bitti — kullanıcıya kısaca söyle] {sentence}")
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


def run(parameters: dict, player=None, session_memory=None, speak=None) -> str:
    try:
        from core import web_studio as ws
        p = parameters or {}
        action = str(p.get("action") or "create").strip().lower()
        prompt = str(p.get("prompt") or "").strip()
        site = str(p.get("site") or "").strip()
        speak = speak or getattr(player, "request_say", None)

        if action == "status":
            if _job["state"] == "running":
                return f"Siteyi tasarlıyorum, {int((time.time() - _job.get('started', time.time())) // 60)} dakikadır."
            return _job.get("note") or "Bekleyen bir web tasarımı yok."
        if action == "list":
            sites, games = ws.list_sites(), ws.list_sites(games=True)
            if not sites and not games:
                return "Henüz yapılmış bir site ya da oyun yok."
            out = []
            if sites:
                out.append("Sitelerin: " + ", ".join(d.name for d in sites[:10]) + ".")
            if games:
                out.append("Oyunların: " + ", ".join(d.name for d in games[:10]) + ".")
            return " ".join(out)
        if action in ("create", "edit") and _job["state"] == "running":
            return "Bir siteyi hâlâ tasarlıyorum; bitince söylerim."
        if action == "create":
            if not prompt:
                return "Nasıl bir site istiyorsun? Ne için olduğunu söyle."
            kind = str(p.get("kind") or "site").strip().lower()
            kind = "game" if kind in ("game", "oyun", "games") else "site"
            threading.Thread(target=_run, args=("create", player, speak),
                             kwargs={"prompt": prompt, "images": p.get("images", True) is not False, "what": kind,
                                     "engine": str(p.get("engine") or "")},
                             daemon=True, name="web-studio").start()
            return ("Oyunu arka planda yapıyorum; bir iki dakika içinde ekranda oynanır hâlde açılacak."
                    if kind == "game" else "Siteyi arka planda tasarlıyorum; bir iki dakika içinde ekranda açılacak.")
        d = _pick(site)
        if d is None:
            return "Böyle bir site bulamadım." if site else "Henüz tasarlanmış bir site yok; önce bir tane yapayım mı?"
        if action == "edit":
            if not prompt:
                return "Neyi değiştireyim?"
            threading.Thread(target=_run, args=("edit", player, speak), kwargs={"prompt": prompt, "dir": d},
                             daemon=True, name="web-studio").start()
            return "Değiştiriyorum; az sonra ekranda."
        if action == "undo":
            if not ws.undo(d):
                return "Geri alınacak önceki bir sürüm yok."
            _show(player, ws.url_for(d), d.name)
            return "Bir önceki sürüme döndüm, ekranda."
        if action == "other":
            info = ws.arena_info(d)
            prev = info.get("previews") or {}
            if len(prev) < 2:
                return "Bu tasarımın ikinci bir sürümü yok."
            _show(player, prev.get("B"), f"{d.name} · B", "Oyunlar" in str(d))
            return "Arena'daki ikinci modelin tasarımı ekranda."
        if action == "show":
            _job["dir"] = str(d)
            _show(player, ws.url_for(d), d.name, "Oyunlar" in str(d))
            return f"{d.name} ekranda."
        if action in ("check", "pack"):
            if ws.arena_info(d).get("previews"):
                return f"{d.name} Arena'nın kendi sayfasında duruyor; dosyaları bu bilgisayarda değil. 'Gemini ile yap' dersen dosyaları burada olan bir site yaparım."
            got = ws.publish_check(d)
            size = f"{got['bytes'] / 1048576:.1f} MB" if got["bytes"] >= 1048576 else f"{got['bytes'] / 1024:.0f} KB"
            lines = ([f"Yayından önce düzeltilmeli: {'; '.join(got['wrong'])}."] if got["wrong"] else []) + ([f"İyileştirilebilir: {'; '.join(got['better'])}."] if got["better"] else [])
            said = "\n".join(lines) or "Kopuk bağlantı, eksik resim ya da unutulmuş örnek bilgi yok."
            if player and hasattr(player, "show_content"):
                player.show_content(f"SİTE KONTROLÜ · {d.name}", said)
            if action == "check":
                return f"{d.name} ({size}):\n{said}"
            out = ws.pack(d)
            return f"{d.name} yüklemeye hazır ({size}). Dosya: {out}\n{said}\nHiçbir yere yüklemedim; barındırma panelinde bu .zip açılınca index.html en üstte durur."
        if action == "folder":
            import webbrowser
            webbrowser.open(d.as_uri())
            return f"Klasörü açtım: {d}"
        return "Bunu anlamadım; oluştur, değiştir, geri al, göster ya da listele diyebilirsin."
    except Exception as e:
        return f"Web stüdyosu hatası: {e}"

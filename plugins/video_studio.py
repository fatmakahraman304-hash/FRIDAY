"""Video Stüdyosu — animasyon, anlatım videosu, oyun fragmanı, sosyal medya klibi: gerçek MP4, ücretsiz.

"Bana 15 saniyelik bir oyun fragmanı yap", "mimarlık ofisim için logo intro videosu",
"dikey bir Instagram klibi". Sahneyi FRIDAY'in modeli yazar, Remotion bu bilgisayarda
MP4'e çevirir (core/video_studio.py, video_engine/). Bitince video HUD'da oynar.
Motorun ilk kurulumu (~220 MB) kullanıcının onayıyla yapılır.
"""
from core.swallowed import note as _swallowed

import threading
import time

PLUGIN = {
    "name": "video_studio",
    "description": (
        "Make a VIDEO from a description — a motion-graphics animation, an animated explainer, an "
        "original game-style trailer, a vertical social clip or a logo intro — as a real MP4 rendered "
        "on this computer (free, Remotion), and play it on FRIDAY's HUD. action='create' with prompt "
        "(what the video shows, the user's words plus details), kind = animation | explainer | game | "
        "social | intro, seconds (2-120, default 10), aspect = 16:9 | 9:16 | 1:1 | 4:5, pictures = "
        "0-4 pictures FRIDAY should draw first and use in the video. action='slides' makes a film from the user's OWN "
        "pictures ('bu klasördeki renderlardan video yap', 'fotoğraflardan slayt videosu'): folder, title (only if they gave one), aspect, each = seconds per picture. "
        "'status' says how it is going; "
        "'list' lists made videos; 'show' plays the last one again; 'folder' opens the folder; "
        "'setup' installs the video engine (asks the user first). The work runs in the background "
        "and the video opens by itself — tell the user it is being made."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "create | slides | status | list | show | folder | setup"},
            "folder": {"type": "STRING", "description": "slides: the folder with the pictures"},
            "title": {"type": "STRING", "description": "slides: words on the first picture, only if the user gave them"},
            "each": {"type": "NUMBER", "description": "slides: seconds per picture (default 4)"},
            "prompt": {"type": "STRING", "description": "create: what the video is"},
            "kind": {"type": "STRING", "description": "animation | explainer | game | social | intro"},
            "seconds": {"type": "NUMBER", "description": "length in seconds (default 10)"},
            "aspect": {"type": "STRING", "description": "16:9 | 9:16 | 1:1 | 4:5"},
            "pictures": {"type": "INTEGER", "description": "0-4 pictures to draw and use (default 0)"},
        },
        "required": ["action"],
    },
}

NODE_URL = "https://nodejs.org/tr/download"
_job = {"state": "idle", "note": "", "path": ""}
_jlock = threading.Lock()


def _log(player, text):
    if player:
        try:
            player.write_log(f"FRIDAY: {text}")
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


def _card(player, detail, state="running"):
    if player and hasattr(player, "show_hud"):
        try:
            player.show_hud({"id": "video-studio", "kind": "action", "title": "VİDEO STÜDYOSU", "icon": "▶",
                             "detail": " ".join(str(detail).split())[:90], "state": state})
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


def _videos():
    from core import video_studio as vs
    if not vs.HOME.is_dir():
        return []
    return sorted(vs.HOME.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)


def _work(player, speak, args: dict, install_first: bool):
    from core import video_studio as vs
    with _jlock:
        _job.update(state="running", started=time.time(), note="")
    sentence = ""
    try:
        if install_first:
            _card(player, "video motoru kuruluyor")
            ok, msg = vs.install_engine(log=lambda t: _log(player, t))
            if not ok:
                sentence = msg
                _card(player, msg, "fail")
                return
            if not args.get("prompt"):
                sentence = "Video motoru kuruldu; artık video yapabilirim."
                _card(player, "motor hazır", "ok")
                return
        res = vs.make(args["prompt"], kind=args.get("kind", "animation"), seconds=args.get("seconds", 10),
                      aspect=args.get("aspect", "16:9"), pictures=args.get("pictures", 0),
                      say=lambda t: _log(player, t), stage=lambda t: _card(player, t))
        if res.get("ok"):
            _card(player, "hazır", "ok")
            if player and hasattr(player, "show_video"):
                try:
                    player.show_video(res["path"], "VİDEO STÜDYOSU", muted=False)
                except TypeError:
                    player.show_video(res["path"], "VİDEO STÜDYOSU")
            sentence = f"Video hazır, ekranda oynuyor ({res.get('seconds', 0):g} saniye). Dosya: {res['path']}"
        else:
            sentence = res.get("note") or "Video yapılamadı."
            _card(player, sentence, "fail")
        with _jlock:
            _job["path"] = res.get("path") or _job.get("path", "")
    except Exception as e:
        sentence = f"Video işi yarıda kaldı: {e}"
        _card(player, sentence, "fail")
    finally:
        with _jlock:
            _job.update(state="done" if sentence.startswith(("Video hazır", "Video motoru kuruldu")) else "failed",
                        note=sentence)
        _log(player, sentence)
        if speak and sentence:
            try:
                speak(f"[Video stüdyosu işi bitti — kullanıcıya kısaca söyle] {sentence}")
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)


def _slides(player, speak, paths, args):
    """The user's own pictures as a film (core/slide_film.py)."""
    from core import slide_film, video_studio as vs
    from core.media import MediaError
    with _jlock:
        _job.update(state="running", started=time.time(), note="")
    sentence, ok = "", False
    try:
        out = vs.HOME / f"{time.strftime('%Y%m%d-%H%M%S')}-{args['name']}.mp4"
        res = slide_film.make(paths, out, args["aspect"], args["each"], args["title"], stage=lambda t: _card(player, t))
        ok = True
        sentence = (f"Video hazır, ekranda: {res['pictures']} resim, {res['seconds']:.0f} saniye."
                    + (f" Açılamayan: {', '.join(res['left'][:3])}." if res["left"] else "") + (f" Klasörde {res['more']} resim daha vardı; ilk {slide_film.MOST} tanesini aldım." if res["more"] else "")
                    + (f" {res['note']}" if res["note"] else "") + f" Dosya: {res['path']}")
        _card(player, "hazır", "ok")
        if player and hasattr(player, "show_video"):
            player.show_video(res["path"], "VİDEO STÜDYOSU")
        with _jlock:
            _job["path"] = res["path"]
    except MediaError as e:
        sentence = f"Video olmadı: {e}."
    except Exception as e:
        print(f"[Video] {type(e).__name__}: {e}")
        sentence = f"Video olmadı ({type(e).__name__})."
    finally:
        if not ok:
            _card(player, sentence, "fail")
        with _jlock:
            _job.update(state="done" if ok else "failed", note=sentence)
        _log(player, sentence)
        if speak and sentence:
            speak(f"[Video stüdyosu işi bitti — kullanıcıya kısaca söyle] {sentence}")


def _start(player, speak, args, install_first):
    threading.Thread(target=_work, args=(player, speak, args, install_first),
                     daemon=True, name="video-studio").start()


def run(parameters: dict, player=None, session_memory=None, speak=None) -> str:
    try:
        from core import video_studio as vs
        p = parameters or {}
        action = str(p.get("action") or "create").strip().lower()
        speak = speak or getattr(player, "request_say", None)
        if action == "status":
            if _job["state"] == "running":
                return f"Video üzerinde çalışıyorum, {int((time.time() - _job.get('started', time.time())) // 60)} dakikadır."
            return _job.get("note") or ("Video motoru hazır." if vs.engine_ready() else "Video motoru henüz kurulu değil.")
        if action == "list":
            v = _videos()
            return ("Videoların: " + ", ".join(x.name for x in v[:10]) + ".") if v else "Henüz yapılmış bir video yok."
        if action == "show":
            v = _videos()
            if not v:
                return "Henüz yapılmış bir video yok."
            if player and hasattr(player, "show_video"):
                player.show_video(str(v[0]), "VİDEO STÜDYOSU")
            return f"{v[0].name} ekranda."
        if action == "folder":
            import webbrowser
            vs.HOME.mkdir(parents=True, exist_ok=True)
            webbrowser.open(vs.HOME.as_uri())
            return f"Klasörü açtım: {vs.HOME}"
        if action == "slides":
            from core import slide_film
            from core.web_studio import slug
            from plugins.pdf_tools import folder_named
            if _job["state"] == "running":
                return "Bir video hâlâ yapılıyor; bitince söylerim."
            said = str(p.get("folder") or "").strip()
            folder = folder_named(said)
            if folder is None:
                return f"'{said[:80]}' diye bir klasör bulamadım." if said else "Resimler hangi klasörde?"
            paths = slide_film.pictures_in(folder)
            if len(paths) < 2:
                return f"{folder.name} klasöründe video yapacak kadar resim yok ({len(paths)} tane buldum)."
            try:
                each = max(1.5, min(15.0, float(p.get("each") or 4)))
            except (TypeError, ValueError):
                each = 4.0
            aspect = str(p.get("aspect") or "16:9")
            args = {"aspect": aspect if aspect in slide_film.SIZES else "16:9", "each": each, "title": " ".join(str(p.get("title") or "").split())[:60], "name": slug(folder.name)}
            threading.Thread(target=_slides, args=(player, speak, paths, args), daemon=True, name="video-slides").start()
            return f"[STARTED] {folder.name} klasöründeki {min(len(paths), slide_film.MOST)} resimden video yapıyorum; bitince ekranda oynayacak."
        if action not in ("create", "setup"):
            return "Bunu anlamadım; video yap, durum, listele, göster ya da klasör diyebilirsin."
        if _job["state"] == "running":
            return "Bir video hâlâ yapılıyor; bitince söylerim."
        args = {"prompt": str(p.get("prompt") or "").strip() if action == "create" else "",
                "kind": str(p.get("kind") or "animation").strip().lower(),
                "seconds": p.get("seconds") or 10, "aspect": str(p.get("aspect") or "16:9"),
                "pictures": int(p.get("pictures") or 0)}
        if action == "create" and not args["prompt"]:
            return "Nasıl bir video istiyorsun? Ne göstereceğini anlat."
        if not vs.node_exe():
            return ("Video için bu bilgisayarda ücretsiz Node.js gerekiyor ve kurulu değil. "
                    f"{NODE_URL} adresinden LTS sürümünü kurabilirsin; kurunca tekrar söyle, gerisini ben hallederim.")
        if vs.engine_ready():
            if action == "setup":
                return "Video motoru zaten kurulu."
            _start(player, speak, args, install_first=False)
            return "Videoyu arka planda hazırlıyorum; bitince ekranda oynayacak."
        from core import confirm

        def go():
            _start(player, speak, args, install_first=True)
            return "Video motorunu kuruyorum; ardından " + ("videoyu yapacağım." if args["prompt"] else "hazır olacak.")
        return confirm.request(
            "video-engine", "Video motoru kurulsun mu?",
            f"Remotion (ücretsiz, açık kaynak; ~220 MB npm paketi) {vs.engine_dir()} klasörüne kurulacak. "
            "Bir kez kurulur, sonra her video bu bilgisayarda yapılır.", go)
    except Exception as e:
        return f"Video stüdyosu hatası: {e}"

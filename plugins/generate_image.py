"""
Resim üret ve değiştir — FRIDAY'ın kendi çizimi.

"Bana gün batımında bir kartal çiz", sonra "gökyüzünü mor yap", "kartalın
üstüne bir taç koy". Önce FRIDAY'in Chrome'unda Gemini'nin kendi sayfası çizer; bir Google
hesabının günlük sınırı dolunca sıradaki hesaba geçer (core/gemini_web.py).
Hepsi doluysa Gemini API, o da yoksa ücretsiz ressam (core/image_studio.py). Resim HUD'da açılır ve Resimler/FRIDAY'e kaydedilir.
"""
from core.swallowed import note as _swallowed

import threading

PLUGIN = {
    "name": "generate_image",
    "description": (
        "Draw a NEW picture from a description, or CHANGE a picture: the last one FRIDAY drew, "
        "or a file the user gives / uploaded. Use mode='new' for 'çiz', 'resim yap', 'görsel "
        "oluştur', 'logo tasarla'; mode='edit' for changes to the picture just made or a given "
        "image ('rengini değiştir', 'arka planı sil', 'şunu ekle', 'yazıyı kaldır'). Write the "
        "prompt in English, detailed (subject, style, light, composition) and add the user's "
        "exact wording for any text that must appear. The picture opens on screen by itself. "
        "mode='download' when the user likes the picture and says 'indir', 'kaydet', 'beğendim indir': "
        "it copies the last picture (or image_path) into their Downloads folder (no prompt needed)."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "prompt": {"type": "STRING", "description": "what to draw, or what to change (detailed)"},
            "mode": {"type": "STRING", "description": "new | edit | download"},
            "aspect_ratio": {"type": "STRING",
                             "description": "optional: 1:1, 16:9, 9:16, 4:3, 3:4, 3:2, 2:3, 21:9"},
            "image_path": {"type": "STRING",
                           "description": "edit only: a picture file to change; empty = the last one drawn "
                                          "or the file in the upload box"},
        },
        "required": [],
    },
}

_busy = threading.Lock()


def _say(player, text: str) -> None:
    if player:
        try:
            player.write_log(f"FRIDAY: {text}")
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import image_studio
        p = parameters or {}
        prompt = str(p.get("prompt") or "").strip()
        mode = str(p.get("mode") or "new").strip().lower()
        aspect = str(p.get("aspect_ratio") or "").strip()
        if mode == "download":
            import shutil
            from pathlib import Path
            from core import image_studio
            src = str(p.get("image_path") or "").strip() or str(image_studio.last_image() or "")
            if not src or not Path(src).is_file():
                return "İndirilecek bir resim yok; önce bir resim yapayım mı?"
            dl = Path.home() / "Downloads"
            dl.mkdir(parents=True, exist_ok=True)
            target = dl / Path(src).name
            n = 2
            while target.exists():
                target = dl / f"{Path(src).stem}-{n}{Path(src).suffix}"
                n += 1
            shutil.copy2(src, target)
            return f"Resmi İndirilenler klasörüne kaydettim: {target.name}"
        if not prompt:
            return "Ne çizmemi istersin?"
        source = None
        if mode == "edit":
            source = str(p.get("image_path") or "").strip()
            if not source and player is not None:
                try:
                    cur = player.current_file
                    if cur and str(cur).lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                        source = cur
                except Exception as _swallowed_exc:
                    _swallowed(_swallowed_exc)
            if not source:
                last = image_studio.last_image()
                source = str(last) if last else ""
            if not source:
                return "Değiştireceğim bir resim yok; önce bir resim çizeyim mi?"
        if not _busy.acquire(blocking=False):
            return "Bir önceki resmi hâlâ çiziyorum, birazdan biter."

        def work():
            try:
                path, info = image_studio.make(prompt, edit_from=source, aspect=aspect,
                                               say=lambda t: _say(player, t))
                if path is None:
                    _say(player, info)
                    return
                if player:
                    try:
                        player.show_image(str(path), "Düzenlenen resim" if source else "FRIDAY çizdi")
                    except Exception as _swallowed_exc:
                        _swallowed(_swallowed_exc)
                route = dict(image_studio.last_route)
                how = image_studio.engine_name(route.get("engine"))
                why = ""
                if not str(route.get("engine")).startswith("gemini-web"):
                    parts = [f"Gemini sayfası: {route['web']}" if route.get("web") else "",
                             f"API: {route['api']}" if route.get("api") else ""]
                    why = " (" + "; ".join(p for p in parts if p) + ")" if any(parts) else ""
                _say(player, f"Resim hazır ({how}){why}: {path}" + (f" — {info[:200]}" if info else ""))
                say = getattr(player, "request_say", None)
                if callable(say):
                    try:     # the model must not guess where the picture came from
                        say(f"[RESİM BİTTİ] Kullanıcıya tek kısa cümleyle resmin hazır olduğunu ve onu kimin çizdiğini söyle; başka bir şey uydurma. Çizen: {how}.{why}")
                    except Exception as _swallowed_exc:
                        _swallowed(_swallowed_exc)
                try:
                    from core import activity
                    activity.record("image", f"Resim {'değiştirildi' if source else 'çizildi'}: {prompt[:60]}", "info")
                except Exception as _swallowed_exc:
                    _swallowed(_swallowed_exc)
            finally:
                _busy.release()

        threading.Thread(target=work, daemon=True, name="generate-image").start()
        return ("Resmi değiştiriyorum; birkaç saniye içinde ekranda olacak."
                if source else "Çiziyorum; birkaç saniye içinde ekranda olacak.")
    except Exception as exc:
        return f"Resim üretilemedi: {exc}"

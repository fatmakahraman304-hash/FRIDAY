"""Arrange explicitly selected windows, keep and bring back a whole arrangement, or politely close selected apps."""

from pathlib import Path
import sys
import threading

PLUGIN = {
    "name": "workspace_mode",
    "description": (
        "Pencere düzeni: 'Blender'ı sola koy', 'Chrome ikinci ekrana' → place (main_app, side, screen); 'Blender ile Chrome'u yan yana koy', tasarım modu → design (main_app, reference_app); "
        "'bu düzeni proje diye kaydet' → save (name); 'proje düzenimi aç' → restore (kapalı programları da açar); list | forget. "
        "For oyun modu (game), ask which apps the user wants closed if they did not specify. "
        "Never infer what is expendable, close a system process, or claim improved FPS."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "mode": {"type": "STRING", "enum": ["place", "design", "save", "restore", "list", "forget", "game"]},
        "main_app": {"type": "STRING", "description": "Primary app executable name, e.g. blender.exe"},
        "reference_app": {"type": "STRING", "description": "Reference app executable name, e.g. firefox.exe"},
        "side": {"type": "STRING", "description": "place: sol | sağ | üst | alt | sol üst | sağ alt | orta | tam"},
        "screen": {"type": "INTEGER", "description": "place: 1 = ana ekran, 2 = ikinci (boş: bulunduğu ekran)"},
        "name": {"type": "STRING", "description": "save / restore / forget: düzenin adı"},
        "close_apps": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "Only apps explicitly named by the user."},
    }, "required": ["mode"]},
}


def _visible(name):
    from core import appidentity

    exact = Path(name).stem.casefold()
    return [
        entry for entry in appidentity.running(name)
        if Path(entry.name).stem.casefold() == exact and entry.titles and not entry.is_self
    ]


def arrange(main, reference):
    from core import layouts
    return layouts.beside(main, reference)


def close_selected(names):
    from core.appidentity import request_close

    lines = []
    for name in names:
        matches = _visible(name)
        if len(matches) != 1:
            lines.append(f"{name}: tek bir açık pencere bulunamadı.")
            continue
        closed, detail = request_close(matches[0])
        lines.append(f"{name}: kapandı." if closed else f"{name}: {detail}")
    return "\n".join(lines)


def _layout(mode, p):
    from core import layouts
    name = " ".join(str(p.get("name") or "").split())[:40]
    try:
        if mode == "place":
            app, side = str(p.get("main_app") or "").strip()[:80], layouts.place_of(str(p.get("side") or "tam"))
            if not app or not side:
                return "Hangi program, nereye? Örneğin: Blender sola."
            try:
                screen = max(0, int(float(p.get("screen") or 0)))
            except (TypeError, ValueError):
                screen = 0
            return layouts.put(app, side, screen)
        if mode == "save":
            return layouts.save(name) if name else "Düzenin adı ne olsun?"
        if mode == "restore":
            return layouts.restore(name)
        if mode == "forget":
            return layouts.forget(name) if name else "Hangi düzeni sileyim?"
        rows = layouts.kept()
        return "\n".join(f"{n}: {', '.join(dict.fromkeys(layouts._name(w['exe']) for w in v))}" for n, v in rows.items()) or "Kayıtlı pencere düzeni yok."
    except Exception as exc:
        return f"Pencere işlemi tamamlanamadı: {exc}"


def run(parameters, player=None, session_memory=None):
    if sys.platform != "win32":
        return "Bu pencere düzeni Windows’ta çalışır."
    parameters = parameters or {}
    mode = parameters.get("mode")
    if mode in ("place", "save", "restore", "list", "forget"):
        return _layout(mode, parameters)
    if mode == "design":
        names = [parameters.get("main_app"), parameters.get("reference_app")]
        handler = arrange
    elif mode == "game":
        names = parameters.get("close_apps")
        handler = close_selected
    else:
        return "place, design, save, restore, list, forget ya da game."
    if not isinstance(names, list) or not 1 <= len(names) <= 5 or any(
        not isinstance(name, str) or not name.strip() or len(name) > 80 for name in names
    ):
        return "Taşınacak veya kapatılacak uygulamaların adlarını belirt."
    if mode == "design":
        try:
            result = arrange(*names)
        except Exception as exc:
            result = f"Pencere işlemi tamamlanamadı: {exc}"
        if player is not None:
            player.write_log("ÇALIŞMA ALANI: " + result)
        return result
    if player is None:
        return "Pencere işlemleri için FRIDAY arayüzü gerekli."

    def work():
        try:
            result = handler(names)
        except Exception as exc:
            result = f"Pencere işlemi tamamlanamadı: {exc}"
        player.write_log("ÇALIŞMA ALANI: " + result)

    threading.Thread(target=work, daemon=True, name="friday-workspace").start()
    return "Pencere işlemi başladı. Sonuç etkinlik günlüğünde görünecek."

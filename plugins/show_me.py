"""Göstererek öğretme: 'sana göstereyim, faturayı böyle indiriyoruz' … 'bitti'; sonra 'faturayı indir'."""
from __future__ import annotations

PLUGIN = {
    "name": "show_me",
    "description": (
        "Kullanıcı bir işi kendisi yaparak öğretir: 'sana göstereyim', 'izle ve öğren', 'bu işi öğren' → start (name = işin adı, kullanıcının sözüyle); 'bitti', 'işte bu kadar' → stop; "
        "'gösterdiğim işler' → list; 'faturayı nasıl yapıyorduk' → show; 'onu unut' → forget; 'gösterdiğim gibi yap' → run. YALNIZ kullanıcı göstermek istediğini söyleyince başlat. "
        "Tek tek tuşları, parolaları ve kart numaralarını kaydetmez."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "start | stop | list | show | forget | run"},
        "name": {"type": "STRING", "description": "İşin adı: 'faturayı indir'"},
    }, "required": ["action"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        import os

        from core import demonstration as demo, screen_agent as sa
        p = parameters or {}
        action, name = str(p.get("action") or "list").strip().lower(), " ".join(str(p.get("name") or "").split())[:120]

        def hud(state, detail):
            if player is not None and hasattr(player, "show_hud"):
                player.show_hud({"id": "show-me", "kind": "action", "title": "İZLİYORUM", "icon": "◉", "detail": detail[:110], "state": state})

        def keep(why="") -> str:
            title, app, steps, problem = demo.stop()
            demo.clear()
            if problem or not steps:
                hud("failed", problem or "hiçbir adım görmedim")
                return f"Kaydetmedim: {problem or 'hiçbir adım görmedim'}."
            sa.save_shown(title, app, steps)
            hud("done", f"{title}: {len(steps)} adım")
            text = demo.in_words(steps)
            if player is not None and hasattr(player, "show_content"):
                player.show_content(f"ÖĞRENDİM — {title}", text)
            return (f"Öğrendim: {title}, {len(steps)} adım{' (' + why + ')' if why else ''}. Adımlar ekranda. Bir yanlışlık varsa yeniden göstersin; "
                    f"yapmamı isterse '{title}' demesi yeter.")
        if action == "start":
            if not name:
                return "Bu işe ne ad verelim?"
            if os.name != "nt":
                return "İzleyerek öğrenme yalnız Windows'ta çalışır."
            agent = __import__("plugins.screen_agent", fromlist=["_current"])._current.get("thread")
            if agent is not None and agent.is_alive():
                return "Şu an ben çalışıyorum; önce bitsin ya da 'dur' de."

            def ended(why):
                line = keep(why)
                say = getattr(player, "request_say", None)
                if callable(say):
                    say("[TOOL_LATE_RESULT] show_me: " + line)
            try:
                demo.start(name, told=ended)
            except RuntimeError as exc:
                return f"Başlayamadım: {exc}."
            hud("running", f"{name} · tıkladığın yerleri not alıyorum")
            return "İzliyorum. Kullanıcı işi yapsın, bitince 'bitti' desin. Bu arada konuşma ve hiçbir araç çağırma."
        if action == "stop":
            return keep() if demo.on() or demo._now["steps"] else "Şu an izlediğim bir iş yok."
        if action not in ("list", "show", "forget", "run"):
            return "start, stop, list, show, forget ya da run."
        shown = [r for r in sa.load_recipes(sa.RECIPES) if r.get("shown")]
        if not shown:
            return "Bana gösterdiğin bir iş yok."
        if action == "list":
            return "\n".join(f"{r['goal']}: {len(r['steps'])} adım ({r.get('app') or '?'})" for r in shown)
        hits = [r for r in shown if name.casefold() in r["goal"].casefold()] if name else shown
        hits = [r for r in hits if r["goal"].casefold() == name.casefold()] or hits
        if len(hits) != 1:
            return ("Hangisi? " if hits else "Bu adla gösterdiğin bir iş yok. Olanlar: ") + ", ".join(r["goal"] for r in hits or shown) + "."
        r = hits[0]
        if action == "show":
            return f"{r['goal']}:\n{demo.in_words(r['steps'])}"
        if action == "forget":
            sa.forget_recipe(r["goal"])
            return f"Unuttum: {r['goal']}."
        from plugins import screen_agent
        return screen_agent.run({"action": "start", "goal": r["goal"]}, player=player)
    except Exception as exc:
        return f"error: göstererek öğrenme: {exc}"

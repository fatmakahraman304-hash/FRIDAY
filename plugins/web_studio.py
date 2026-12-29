"""Web siteleri ve oyunlar, sesle: hepsi Kod Ajanı'nda yapılır ve orada görünür (code_chat/arena.py).

"Bana bir mimarlık ofisi sitesi tasarla", "başlığı büyüt", "geri al", "siteyi göster", "sitelerimi listele". Bu araç isteği Kod Ajanı'na yazar ve
doğru projeyi açar; tasarımı Arena yapar, "Gemini ile yap" denirse Gemini.
"""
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
        "keyboard + touch). The request is written into KOD AJANI, where ARENA builds it (two top models side by side, in the user's own "
        "Chrome) and both designs open beside the talk with their code; Gemini writes it only when the user "
        "explicitly says 'Gemini ile yap' (engine='gemini'). action='create' with prompt = what the site or game is, in the "
        "user's words plus any details (business, style, sections, colours); 'edit' with prompt = "
        "the change ('başlığı büyüt', 'iletişim bölümü ekle', 'daha koyu yap') changes the last site "
        "(or the named one); 'undo' takes the last change back; 'show' opens a site in Kod Ajanı; 'other' shows the second design; 'list' "
        "lists the user's sites; 'check' looks the site over before it is published (dead links, missing pictures, sample phone numbers); 'pack' makes the .zip a hosting company asks for ('siteyi yayına hazırla'); "
        "'folder' opens the site's folder; 'status' says how the job is going. The work takes minutes — tell the user it began in Kod Ajanı, don't wait."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING",
                       "description": "create | edit | undo | show | other (the second Arena design) | list | check | pack | folder | status"},
            "prompt": {"type": "STRING", "description": "create: what to design; edit: the change"},
            "site": {"type": "STRING", "description": "optional: which site (its name); empty = the last one"},
            "kind": {"type": "STRING", "description": "site | game"},
            "engine": {"type": "STRING", "description": "arena (default — always) | gemini only when the user "
                                                         "explicitly says 'Gemini ile yap'"},
        },
        "required": ["action"],
    },
}

_last = {"dir": ""}


def _pick(site: str):
    from core import web_studio as ws
    sites = ws.list_sites() + ws.list_sites(games=True)
    if site:
        key = ws.slug(site)
        return next((d for d in sites if d.name == key), None) or next((d for d in sites if key in d.name), None)
    last = Path(_last["dir"]) if _last["dir"] else None
    if last in sites:
        return last
    return max(sites, key=lambda d: d.stat().st_mtime, default=None)


def _open(player, d: Path, page: str = "design") -> bool:
    """The project's conversation in Kod Ajanı, with the design beside it."""
    show = getattr(player, "code_chat", None)
    if not callable(show):
        return False
    from code_chat import hub
    _last["dir"] = str(d)
    show("open", {"session": hub.for_folder(d).id, "page": page})
    return True


def begin(prompt: str, game: bool, gemini: bool = False) -> tuple[Path, str]:
    """(its new folder, what Kod Ajanı is asked) — the same from the laptop and from the phone (core/phone_jobs.py)."""
    from core import web_studio as ws
    d = ws.site_dir(prompt, ws.GAMES_ROOT if game else ws.ROOT)
    if d.exists() and any(d.iterdir()):
        d = d.with_name(d.name + "-" + time.strftime("%H%M%S"))
    d.mkdir(parents=True, exist_ok=True)
    _last["dir"] = str(d)
    how = "Gemini ile yap." if gemini else "Arena'da tasarlat."
    return d, f"{prompt}\n\n({'Baştan bir web oyunu' if game else 'Baştan bir web sitesi'}. {how})"


def run(parameters: dict, player=None, session_memory=None, speak=None) -> str:
    try:
        from actions import dev_agent
        from code_chat import arena
        from core import web_studio as ws
        p = parameters or {}
        action = str(p.get("action") or "create").strip().lower()
        prompt = str(p.get("prompt") or "").strip()
        site = str(p.get("site") or "").strip()
        speak = speak or getattr(player, "request_say", None)

        if action == "status":
            return dev_agent.status_text()
        if action == "list":
            sites, games = ws.list_sites(), ws.list_sites(games=True)
            if not sites and not games:
                return "Henüz yapılmış bir site ya da oyun yok."
            return " ".join(f"{what}: " + ", ".join(d.name for d in rows[:10]) + "." for what, rows in (("Sitelerin", sites), ("Oyunların", games)) if rows)
        if action == "create":
            if not prompt:
                return "Nasıl bir site istiyorsun? Ne için olduğunu söyle."
            game = str(p.get("kind") or "site").strip().lower() in ("game", "oyun", "games")
            d, wish = begin(prompt, game, str(p.get("engine") or "").lower() == "gemini")
            said = dev_agent.start(d, wish, "build", speak, player)
            if not said.startswith("[STARTED]") and not any(d.iterdir()):
                d.rmdir()                                    # nothing began: no empty project is left behind
            return said
        d = _pick(site)
        if d is None:
            return "Böyle bir site bulamadım." if site else "Henüz tasarlanmış bir site yok; önce bir tane yapayım mı?"
        if action == "edit":
            if not prompt:
                return "Neyi değiştireyim?"
            _last["dir"] = str(d)
            return dev_agent.start(d, prompt, "improve", speak, player)
        if action == "undo":
            said = dev_agent.take_back(str(d))
            if "yok" in said or "bulamadım" in said:         # one of the sites from before Kod Ajanı made them
                said = f"{d.name}: bir önceki sürüme döndüm." if ws.undo(d) else "Geri alınacak önceki bir sürüm yok."
            _open(player, d)
            return said
        if action == "other":
            if len(arena.designs(d)) < 2:
                return "Bu tasarımın ikinci bir sürümü yok."
            return "Öbür tasarım Kod Ajanı'nda açık." if _open(player, d, "B") else "Kod Ajanı yalnız FRIDAY'in bilgisayardaki penceresinde açılır."
        if action == "show":
            return f"{d.name} Kod Ajanı'nda açık." if _open(player, d) else "Kod Ajanı yalnız FRIDAY'in bilgisayardaki penceresinde açılır."
        if action in ("check", "pack"):
            home = arena.home(d)
            if not (home / "index.html").is_file() or home == d and arena.designs(d):
                return f"{d.name} yalnız Arena'nın kendi sayfasında duruyor; dosyaları bu bilgisayarda değil. 'Bunu kendin yeniden kur' dersen Kod Ajanı dosyalarıyla yapar."
            got = ws.publish_check(home)
            size = f"{got['bytes'] / 1048576:.1f} MB" if got["bytes"] >= 1048576 else f"{got['bytes'] / 1024:.0f} KB"
            lines = ([f"Yayından önce düzeltilmeli: {'; '.join(got['wrong'])}."] if got["wrong"] else []) + ([f"İyileştirilebilir: {'; '.join(got['better'])}."] if got["better"] else [])
            said = "\n".join(lines) or "Kopuk bağlantı, eksik resim ya da unutulmuş örnek bilgi yok."
            if action == "check":
                return f"{d.name} ({size}):\n{said}"
            out = ws.pack(home, d.name)
            return f"{d.name} yüklemeye hazır ({size}). Dosya: {out}\n{said}\nHiçbir yere yüklemedim; barındırma panelinde bu .zip açılınca index.html en üstte durur."
        if action == "folder":
            import webbrowser
            webbrowser.open(d.as_uri())
            return f"Klasörü açtım: {d}"
        return "Bunu anlamadım; oluştur, değiştir, geri al, göster ya da listele diyebilirsin."
    except Exception as e:
        return f"Web stüdyosu hatası: {e}"

"""FRIDAY's own updates: "yeni sürüm var mı?", "neler yeni?", "kendini güncelle".

check: asks GitHub (read-only) and lists what the new version changes.
update: the same updater as the GÜNCELLE button — a backup branch first, then the
update, then a restart. Also the background watcher in main.py uses check().
"""
from __future__ import annotations

PLUGIN = {
    "name": "self_update",
    "description": (
        "FRIDAY's own software updates from GitHub. action=check: is there a newer version and what changed ('yeni sürüm "
        "var mı?', 'neler yeni?', 'güncelleme var mı?'). action=update: update and restart FRIDAY now ('kendini güncelle', "
        "'güncelle', 'evet güncelle' after you offered an update). action=back: "
        "return to the version before the last update ('önceki sürüme dön', 'güncellemeyi geri al'). action=history: when it was updated "
        "('en son ne zaman güncellendin'). action=auto_on / auto_off: update automatically when idle."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "check | update | back | history | auto_on | auto_off"},
    }, "required": ["action"]},
}


def summary(info: dict) -> str:
    if info.get("ahead"):
        if info.get("behind"):
            return "Yerel dal ile GitHub dalı ayrı ayrı ilerlemiş. Güncellemek için önce commitleri birleştirmek gerekiyor."
        return "Yerel dal GitHub sürümünün ilerisinde. Alınacak güncelleme yok."
    if not info.get("newer"):
        sec = info.get("security") or {}
        warn = f" {sec['label']}" if sec.get("stale") else ""
        return f"FRIDAY güncel (sürüm {info.get('current', '')[:8]}).{warn}"
    ch = info.get("changes") or []
    lines = "\n".join(f"- {c}" for c in ch[:10])
    count = f", {info['behind']} değişiklik" if info.get('behind') else ""
    sec = (info.get("security") or {}).get("label", "")
    return (f"Yeni bir FRIDAY sürümü var ({info.get('sha', '')[:8]}{count}).\n{lines}\n"
            + (f"{sec}\n" if sec else "") +
            "(Kullanıcıya en önemli yenilikleri bir iki cümleyle anlat ve şimdi güncelleyip yeniden başlatayım mı diye sor.)")


def history() -> str:
    import time

    from core import app_updater, boot_watch
    rows = boot_watch.versions(app_updater.ROOT)
    if not rows:
        return "Bu bilgisayarda kayıtlı bir güncelleme yok; kayıt bundan sonraki güncellemeyle başlar."
    words = {"ok": "sorunsuz çalışıyor", "new": "yeni kuruldu, henüz denenmedi", "back": "geri alındı"}
    return "Son güncellemeler:\n" + "\n".join(
        f"- {time.strftime('%d.%m.%Y %H:%M', time.localtime(float(r.get('at') or 0)))} · {r['after'][:8]} · {words.get(r.get('state'), '')}"
        for r in reversed(rows[-6:]))


def back(player) -> str:
    from core import app_updater, boot_watch, confirm
    rows = boot_watch.versions(app_updater.ROOT)
    if not rows or rows[-1].get("state") == "back":
        return "Dönülecek kayıtlı bir önceki sürüm yok."
    if player is None or not hasattr(player, "go_back_a_version"):
        return "Önceki sürüme dönemedim: FRIDAY penceresi yok."

    def go():
        player.go_back_a_version()
        return "Önceki sürüme dönüyorum, sonra yeniden başlayacağım. Bu sürümü bir daha önermem; bir sonrakini söylerim."
    was = (rows[-1].get("before") or "")[:8] or "yedekteki sürüm"
    return confirm.request("version-back", "Önceki FRIDAY sürümüne dön", f"{rows[-1]['after'][:8]} → {was}; ardından yeniden başlar", go)


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        action = str((parameters or {}).get("action") or "check").lower().strip()
        if action in ("auto_on", "auto_off"):
            from memory.config_manager import save_plugin_config
            save_plugin_config("self_update", {"auto": action == "auto_on"})
            return ("Tamam, yeni sürümleri boştayken kendim kurup yeniden başlayacağım." if action == "auto_on"
                    else "Tamam, yeni sürüm çıkınca önce sana soracağım.")
        if action == "history":
            return history()
        if action == "back":
            return back(player)
        if action == "update":
            if player is None or not hasattr(player, "start_update"):
                return "Güncellemeyi başlatamadım: FRIDAY penceresi yok."
            player.start_update()
            return "Güncellemeyi başlattım: önce yedek alıyorum, sonra kurup yeniden başlayacağım."
        from core import app_updater
        return summary(app_updater.check())
    except Exception as exc:
        return f"GitHub'a ulaşıp sürümü kontrol edemedim: {exc}"

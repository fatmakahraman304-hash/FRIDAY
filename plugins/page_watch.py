"""Sayfa takibi: 'bu ihale sayfası değişince haber ver', 'şu saatin fiyatı 2000'in altına inince söyle', 'hangi sayfaları izliyorsun'."""
from __future__ import annotations

PLUGIN = {
    "name": "page_watch",
    "description": (
        "Bir web sayfasını izler, değişince kendiliğinden haber verir: 'bu sayfa değişince haber ver' → add (url); 'şu ürünün fiyatı 2000'in altına "
        "inince söyle' → add + about (sayfadaki ad) + below; 'ne izliyorsun', 'fiyat ne kadar değişti' → list (geçmişiyle); 'onu izleme' → remove; 'şimdi bak' → check. "
        "Giriş isteyen sayfaları okuyamaz. Bir KONUNUN haberlerini izlemek için bunu değil manage_monitor aracını kullan. url bilinmiyorsa önce bul ya da sor."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "add | list | remove | check"},
        "url": {"type": "STRING", "description": "add: sayfanın tam adresi"},
        "name": {"type": "STRING", "description": "Kısa ad: 'belediye ihaleleri'; remove için de"},
        "about": {"type": "STRING", "description": "add: yalnız bu sözlerin geçtiği satır izlensin"},
        "below": {"type": "NUMBER", "description": "add: about satırındaki sayı bunun altına inince haber ver"},
        "hours": {"type": "NUMBER", "description": "add: kaç saatte bir bakılsın (varsayılan 3)"},
    }, "required": ["action"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import outcome, page_watch as pw
        p = parameters or {}
        action = str(p.get("action") or "list").strip().lower()
        if action == "add":
            url = str(p.get("url") or "").strip()
            if not url:
                return "Hangi sayfa? Adresini söyle ya da açık sayfanın bağlantısını ver."
            below = p.get("below")
            try:
                w = pw.add(url if "://" in url else "https://" + url, str(p.get("name") or ""), str(p.get("about") or ""), p.get("hours"),
                           None if below in (None, "") else float(below))
            except Exception as exc:
                return f"Bu sayfayı izleyemiyorum: {exc}."
            now = "\nŞu an: " + outcome.untrusted("page", w["last"][0]) if w["about"] and w["last"] else ""
            return f"{w['name']} izleniyor; {w['hours']:g} saatte bir bakıp değişince söyleyeceğim.{now}"
        items = pw.load()
        if action not in ("list", "remove", "check"):
            return "add, list, remove ya da check."
        if not items:
            return "Şu an izlediğim sayfa yok."
        if action == "remove":
            gone = pw.remove(str(p.get("name") or p.get("url") or ""))
            return f"{gone[0]} artık izlenmiyor." if len(gone) == 1 else "Hangisi? " + ", ".join(gone or [w["name"] for w in items]) + "."
        if action == "check":
            told = pw.check(force=True)
            return outcome.untrusted("page", "\n".join(f"{w['name']}: {what}" for w, what in told)) if told else f"{len(items)} sayfaya baktım, yeni bir şey yok."
        text = "\n".join(f"{w['name']}" + (f" ({w['about']}" + (f", {w['below']:g} altı" if w.get("below") is not None else "") + ")" if w.get("about") else "")
                         + f" — {w['hours']:g} saatte bir" + (f" ({pw.history(w)})" if pw.history(w) else "") + (", son denemede okunamadı" if w.get("fails") else "") for w in items)
        if player is not None and hasattr(player, "show_content"):
            player.show_content("İZLENEN SAYFALAR", text)
        return text
    except Exception as exc:
        return f"Sayfa takibine ulaşamadım: {exc}"

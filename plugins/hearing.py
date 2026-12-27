"""Kulak sınavı: FRIDAY'in seni hangi canlı modelle en iyi anladığını kendi sesinle ölçer ve ona geçer. The work is core/hearing.py."""
from __future__ import annotations

PLUGIN = {
    "name": "hearing",
    "description": (
        "KULAK SINAVI: FRIDAY kullanıcıyı yanlış anlıyorsa ('beni hep yanlış anlıyorsun', 'dediklerimi duymuyorsun', 'kulak sınavı yap', 'beni daha iyi anla') → test: "
        "kullanıcı ekranda çıkan altı kısa cümleyi okur, bütün canlı ses modelleri aynı kaydı dinler, en iyi anlayana geçilir. Tek bir yanlış kelimede çağırma; önce düzelt. "
        "Son sonuç, kullanılan model ve ne kadar hızlı cevap verdiğin ('kaç saniyede cevap veriyorsun') → status. Sınavı bırakmak → stop. Eski sıraya dönmek → reset. "
        "ÖZEL ADLAR: 'şu kelimeyi öğren: Saklıkent', 'Saklıkent'i yanlış yazıyorsun' → word (word: doğrusu; heard: yanlış duyduğun hâli, belliyse); 'öğrettiğim kelimeler' → words; 'o kelimeyi unut' → forget_word. "
        "Mikrofonun nasıl geldiği ('sesim iyi geliyor mu', 'mikrofonum kısık mı') → mic. Hoparlör ya da mikrofon seçmek bu değildir."
    ),
    "parameters": {"type": "OBJECT", "properties": {"action": {"type": "STRING", "description": "test | status | mic | word | words | forget_word | stop | reset"},
        "word": {"type": "STRING", "description": "word / forget_word: adın doğru yazılışı"},
        "heard": {"type": "STRING", "description": "word: FRIDAY'in onu yanlış yazdığı hâli (belliyse)"}}, "required": ["action"]},
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import gemini, hearing, mic_tone, my_words, pace
        from memory.config_manager import get_plugin_config
        action = str((parameters or {}).get("action") or "test").strip().lower()
        if action == "mic":
            return mic_tone.current().line() or "Sesini henüz yeterince duymadım; birkaç cümle konuşunca söylerim."
        if action == "word":
            p = parameters or {}
            why = my_words.teach(p.get("word") or "", p.get("heard") or "")
            if why:
                return why
            word = my_words.words()[-1]
            return f"'{word}' adını öğrendim; şu andan sonra böyle anlar ve yazarım."
        if action == "words":
            rows = my_words.rows()
            return "Öğrettiğin adlar: " + ", ".join(r["word"] + (f" ({', '.join(r['heard'])} değil)" if r["heard"] else "") for r in rows) + "." if rows else "Henüz bir ad öğretmedin."
        if action == "forget_word":
            gone = my_words.forget((parameters or {}).get("word") or "")
            return f"'{gone}' adını unuttum." if gone else "Böyle bir ad öğretmemiştin."
        if action == "status":
            last = get_plugin_config(hearing.NS).get("exam") or {}
            return f"Dinleyen model: {hearing.short(gemini.live_model())}." + (f" Son kulak sınavı ({last['at']}):\n{last['text']}" if last.get("text") else " Kulak sınavı henüz yapılmadı.") + (" " + pace.mine().line()).rstrip() + (" " + mic_tone.current().line()).rstrip()
        if action == "stop":
            return "Kulak sınavını durdurdum." if hearing.stop() else "Süren bir kulak sınavı yok."
        if action == "reset":
            hearing.keep("")
            again = getattr(player, "hear_again", None)
            if callable(again):
                again()
            return "Dinleme modelini eski sırasına aldım."
        if action != "test":
            return "test, status, mic, word, words, forget_word, stop ya da reset."
        if player is None:
            return "Kulak sınavı bilgisayardaki FRIDAY'da yapılır."
        return hearing.exam(player) or ("[STARTED] Kulak sınavı başladı. Kullanıcıya TEK kısa cümle söyle: ekranda çıkan altı cümleyi sırayla okusun, sonra iki üç dakika beklesin. "
                                        "Cümleleri sen okuma, sonuç ekranda görünecek.")
    except Exception as exc:
        return f"Kulak sınavı başlayamadı: {exc}"

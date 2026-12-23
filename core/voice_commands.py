"""Türkçe öncelikli, yalnızca açıkça belirtilen FRIDAY uygulama komutları.

Komutlar hem ses dökümünden hem de yazılı girişten gelir. Burada yalnızca
FRIDAY uygulamasını kapatan kesin ifadeler eşleştirilir; "bilgisayarı kapat",
"pencereyi kapat" gibi başka hedeflere dokunulmaz.
"""

import re
import unicodedata


def normalize_command(text: str) -> str:
    """Türkçe büyük/küçük harf, noktalama ve aksan farklarını eşitle."""
    value = (text or "").replace("İ", "i").replace("I", "ı").casefold()
    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.replace("ı", "i")
    return " ".join(re.findall(r"[^\W_]+", value, re.UNICODE))


_CLOSE_COMMANDS = {
    "friday uygulamasini kapat",
    "friday uygulamasini kapatir misin",
    "friday uygulamasini kapatin",
    "friday uygulamasini kapat lutfen",
    "lutfen friday uygulamasini kapat",
    "friday uygulamasindan cik",
    "friday programini kapat",
    "friday programindan cik",
    "friday i kapat",
    "friday i kapatir misin",
    "fridayi kapat",
    "fridayi kapatir misin",
    "friday kapat kendini",
    "friday kendini kapat",
    "friday kapan",
    "friday cik",
    "friday cikis yap",
    "fridaytan cik",
    "friday tan cik",
    "friday i sonlandir",
    "fridayi sonlandir",
    "uygulamadan cik",
    "programdan cik",
    # Eski komutları kullananlar için geriye dönük uyumluluk.
    "close the friday app",
    "quit friday",
}


def is_close_command(text: str) -> bool:
    """Yalnızca FRIDAY'ı kapatma niyeti açık olan tam komutları kabul et."""
    return normalize_command(text) in _CLOSE_COMMANDS


# WhatsApp takibi ve rehberi: modelin "zaten takipte" deyip aracı çağırmadığı görüldü (23.12.2026); bu kesin
# ifadeler modele bırakılmaz.
_WA = r"(?:friday )?(?:lutfen )?(?:whats? ?ap+|vats? ?ap+|wats? ?ap+|wp)(?:i|yi|u)?(?: (?:i|yi|u))?(?: (?:mesajlarim[ia]|mesajlari|takibini|takibi))?"
_WA_END = r"(?: lutfen| artik| simdi)?"
_WHATSAPP = [(re.compile(rf"{_WA} (?:{verbs}){_WA_END}"), action) for verbs, action in (
    ("takip et|takip eder misin|takip etmeye basla|takibe al|izle|dinle|ac|baslat", "watch_on"),
    ("takip etme|takip etmeyi birak|takibi birak|izleme|dinleme|birak|kapat|durdur", "watch_off"),
    ("rehberim?i? ?(?:al|kaydet|oku|cek|esitle|analiz et)", "sync_contacts"))]


_CALLS = [(re.compile(r"(?:friday )?(?:lutfen )?(?:" + rx + r")(?: lutfen| artik| simdi)?"), action) for rx, action in (
    (r"whats? ?ap+ ?(?:tan |dan )?(?:aramalar\w*|gelen aramalar\w*) (?:sen )?(?:bak|cevap ver|cevapla|ac|yanitla)", "calls_on"),
    (r"whats? ?ap+ ?(?:tan |dan )?(?:aramalar\w*|gelen aramalar\w*) (?:sen )?(?:bakma|cevap verme|cevaplama|acma)", "calls_off"),
    (r"(?:whats? ?ap+ )?arama(?:yi|ya) sen (?:ac|cevapla|cevap ver|bak|al)|sen ac aramayi", "answer"),
    (r"arama(?:yi)? bana (?:ver|aktar|bagla)|aramayi ben(?: devr)? ?aliyorum|bana bagla", "take"),
    (r"(?:whats? ?ap+ )?arama(?:yi|lari|larini) (?:dinlemeyi birak|dinlemeyecegim|dinleme)|dinlemeyi birak", "listen_off"),
    (r"(?:whats? ?ap+ )?arama(?:yi|lari|larini) kulaklik(?:la|tan) (?:ben de |bende )?dinle(?:yeyim|yecegim)?", "listen_headset"),
    (r"(?:whats? ?ap+ )?(?:ben de |bende )?arama(?:yi|lari|larini) (?:ben de |bende )?dinle(?:yeyim|yecegim|mek istiyorum)?|"
     r"(?:ben de |bende )?aramaya gireyim|(?:ben de |bende |beni de )aramaya al|aramaya beni de al", "listen"),
    (r"(?:whats? ?ap+ )?(?:aramaya|grup aramasina) (?:sen )?(?:de )?(?:gir|katil|dahil ol)", "join"),
    (r"(?:whats? ?ap+ )?aramayi (?:kapat|bitir|sonlandir)", "hangup"))]


_OTHER = re.compile(r"(?:friday )?(?:lutfen )?(telegram|instagram|messenger)(?: ?(?:i|u|in|un))? (?:"
                    r"(?P<on>takip et|takibe al|takibini ac|takip etmeye basla)|(?P<off>takip etme|takibi birak|takip etmeyi birak|takibini kapat)|"
                    r"(?P<learn>sayfasini (?:ogren|tani|kaydet)))(?: lutfen| artik| simdi)?")


def other_message_command(text: str) -> tuple[str, str]:
    """("telegram", "watch_on") for an unmistakable order about another messaging app, else ("", "")."""
    m = _OTHER.fullmatch(normalize_command(text))
    if not m:
        return "", ""
    return m[1], "watch_on" if m["on"] else "watch_off" if m["off"] else "learn"


def whatsapp_call_command(text: str) -> str:
    """The whatsapp_call tool's action for an unmistakable order, else ''. answer / take / hangup mean something
    only while a WhatsApp call rings or runs: the caller checks that."""
    said = normalize_command(text)
    return next((action for rx, action in _CALLS if rx.fullmatch(said)), "")


def whatsapp_command(text: str) -> str:
    """The whatsapp tool's action for an unmistakable order, else ''. Opening the app itself is not one."""
    said = normalize_command(text)
    for rx, action in _WHATSAPP:
        if rx.fullmatch(said):
            if re.search(r" (ac|baslat|birak|kapat|durdur)\b", said) and "taki" not in said:
                return ""                             # "WhatsApp'ı aç / kapat": the application
            return action
    return ""

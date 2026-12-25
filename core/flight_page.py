"""Google Flights: the address of the search that was asked for, and what its page says, read without a model.

Seen on the real page (25.12.2026):
  · A sentence that does not say "one way" opens a ROUND TRIP with a return day of Google's own choosing, and every
    price on the page is then for both ways.
  · A sentence with "returning <day>", a class or a number of people is not understood at all: the empty front page opens.
  · The page's own code for a trip ("tfs") carries all of it, but wants airport codes. Known places go that way; for the
    rest the sentence is used, and what it could not carry is said with the prices.
  · Trains are listed between the flights, with hours and prices of their own.
"""
from __future__ import annotations

import base64
import re
from urllib.parse import urlencode

from core import turkish

PLACES = {
    # Türkiye
    "adana": "COV", "cukurova": "COV", "mersin": "COV", "adiyaman": "ADF", "agri": "AJI", "amasya": "MZH", "merzifon": "MZH",
    "ankara": "ESB", "esenboga": "ESB", "antalya": "AYT", "alanya": "GZP", "gazipasa": "GZP", "edremit": "EDO", "balikesir": "EDO",
    "batman": "BAL", "bingol": "BGG", "bodrum": "BJV", "milas": "BJV", "bursa": "YEI", "canakkale": "CKZ", "dalaman": "DLM",
    "fethiye": "DLM", "marmaris": "DLM", "denizli": "DNZ", "diyarbakir": "DIY", "elazig": "EZS", "erzincan": "ERC", "erzurum": "ERZ",
    "eskisehir": "AOE", "gaziantep": "GZT", "antep": "GZT", "hakkari": "YKO", "yuksekova": "YKO", "hatay": "HTY", "antakya": "HTY",
    "igdir": "IGD", "isparta": "ISE", "istanbul": "IST SAW", "istanbul havalimani": "IST", "sabiha gokcen": "SAW",
    "izmir": "ADB", "adnan menderes": "ADB", "kahramanmaras": "KCM", "maras": "KCM", "kars": "KSY", "kastamonu": "KFS",
    "kayseri": "ASR", "konya": "KYA", "kutahya": "KZR", "malatya": "MLX", "mardin": "MQM", "mus": "MSR", "nevsehir": "NAV",
    "kapadokya": "NAV", "ordu": "OGU", "giresun": "OGU", "rize": "RZV", "artvin": "RZV", "samsun": "SZF", "siirt": "SXZ",
    "sinop": "NOP", "sivas": "VAS", "sanliurfa": "GNY", "urfa": "GNY", "sirnak": "NKT", "tokat": "TJK", "trabzon": "TZX",
    "usak": "USQ", "van": "VAN", "zonguldak": "ONQ",
    # Kıbrıs
    "ercan": "ECN", "lefkosa": "ECN", "girne": "ECN", "gazimagusa": "ECN", "kuzey kibris": "ECN", "larnaka": "LCA", "larnaca": "LCA",
    "baf": "PFO", "paphos": "PFO",
    # elsewhere
    "londra": "LHR LGW STN LTN", "london": "LHR LGW STN LTN", "paris": "CDG ORY", "berlin": "BER", "frankfurt": "FRA", "munih": "MUC",
    "munich": "MUC", "dusseldorf": "DUS", "koln": "CGN", "cologne": "CGN", "hamburg": "HAM", "stuttgart": "STR",
    "amsterdam": "AMS", "bruksel": "BRU", "brussels": "BRU", "viyana": "VIE", "vienna": "VIE", "zurih": "ZRH", "zurich": "ZRH",
    "cenevre": "GVA", "geneva": "GVA", "roma": "FCO", "rome": "FCO", "milano": "MXP LIN BGY", "milan": "MXP LIN BGY",
    "venedik": "VCE", "venice": "VCE", "barselona": "BCN", "barcelona": "BCN", "madrid": "MAD", "lizbon": "LIS", "lisbon": "LIS",
    "atina": "ATH", "athens": "ATH", "selanik": "SKG", "thessaloniki": "SKG", "prag": "PRG", "prague": "PRG", "budapeste": "BUD",
    "budapest": "BUD", "varsova": "WAW", "warsaw": "WAW", "bukres": "OTP", "bucharest": "OTP", "sofya": "SOF", "sofia": "SOF",
    "belgrad": "BEG", "belgrade": "BEG", "saraybosna": "SJJ", "sarajevo": "SJJ", "uskup": "SKP", "skopje": "SKP", "tiran": "TIA",
    "tirana": "TIA", "kopenhag": "CPH", "copenhagen": "CPH", "stockholm": "ARN", "oslo": "OSL", "helsinki": "HEL", "dublin": "DUB",
    "moskova": "SVO DME VKO", "moscow": "SVO DME VKO", "baku": "GYD", "tiflis": "TBS", "tbilisi": "TBS", "batum": "BUS",
    "dubai": "DXB", "abu dabi": "AUH", "abu dhabi": "AUH", "doha": "DOH", "riyad": "RUH", "riyadh": "RUH", "cidde": "JED",
    "jeddah": "JED", "medine": "MED", "medina": "MED", "kahire": "CAI", "cairo": "CAI", "beyrut": "BEY", "beirut": "BEY",
    "amman": "AMM", "erbil": "EBL", "bagdat": "BGW", "baghdad": "BGW", "taskent": "TAS", "tashkent": "TAS", "almati": "ALA",
    "almaty": "ALA", "new york": "JFK EWR LGA", "boston": "BOS", "miami": "MIA", "los angeles": "LAX", "san francisco": "SFO",
    "chicago": "ORD MDW", "sikago": "ORD MDW", "toronto": "YYZ", "tokyo": "HND NRT", "seul": "ICN", "seoul": "ICN",
    "sanghay": "PVG", "shanghai": "PVG", "hong kong": "HKG", "singapur": "SIN", "singapore": "SIN", "bangkok": "BKK DMK",
    "kuala lumpur": "KUL", "bali": "DPS", "delhi": "DEL", "mumbai": "BOM",
}
CABINS = {"economy": 1, "premium": 2, "business": 3, "first": 4}
_JOINED = ("AirAsia", "airBaltic", "AnadoluJet", "easyJet", "FlyArystan", "flydubai", "FlyOne", "JetBlue", "SkyUp", "SunExpress",
           "WestJet")


def airports(place: str) -> list[str]:
    """The airport codes of a place, [] when it is not known ("İstanbul, Türkiye", "Ankara (ESB)", "SAW")."""
    said = str(place or "").strip()
    if m := re.search(r"\(([A-Z]{3})\)", said):
        return [m[1]]
    if re.fullmatch(r"[A-Z]{3}", said):
        return [said]
    name = turkish.fold(said.split(",")[0])
    name = re.sub(r"['’].*$", "", name).strip()          # "İstanbul'dan"
    if name not in PLACES:
        name = re.sub(r"\s+(havalimani|havaalani|airport|sehri|city)$", "", name)
    return PLACES.get(name, "").split()


# ── the address ──────────────────────────────────────────────────────────────
def _number(n: int) -> bytes:
    out = bytearray()
    while n > 127:
        out.append(n & 127 | 128)
        n >>= 7
    return bytes(out) + bytes([n])


def _text(field: int, value: bytes) -> bytes:
    return _number(field << 3 | 2) + _number(len(value)) + value


def _trip(legs, people: int, cabin: int) -> str:
    """The page's own code for a trip: a day and the airports of each way, one mark per grown-up, class, one way or both."""
    code = b""
    for day, start, end in legs:
        way = _text(2, day.encode()) + b"".join(_text(13, _text(2, a.encode())) for a in start) + b"".join(_text(14, _text(2, a.encode())) for a in end)
        code += _text(3, way)
    code += (_number(8 << 3) + b"\x01") * people + _number(9 << 3) + _number(cabin) + _number(19 << 3) + _number(2 if len(legs) == 1 else 1)
    return base64.urlsafe_b64encode(code).decode().rstrip("=")


def address(origin: str, destination: str, date: str, back: str | None = None, people: int = 1, cabin: str = "economy") -> str:
    start, end = airports(origin), airports(destination)
    if start and end:
        legs = [(date, start, end)] + ([(back, end, start)] if back else [])
        code = _trip(legs, min(9, max(1, people)), CABINS.get(cabin, 1))
        return "https://www.google.com/travel/flights/search?" + urlencode({"tfs": code, "hl": "tr", "curr": "TRY"})
    said = f"Flights from {origin} to {destination} on {date} " + (f"through {back}" if back else "one way")
    return "https://www.google.com/travel/flights?" + urlencode({"q": said, "hl": "tr", "curr": "TRY"})


# ── what the page says ───────────────────────────────────────────────────────
_CLOCK = r"(\d{1,2}):(\d{2})(?:\s?([AP])M)?(\s?\+\d)?"
_WAY = re.compile(_CLOCK + r"\s*[–—-]\s*" + _CLOCK)
_LONG = re.compile(r"(?:(\d+)\s*(?:sa\b\.?|hr\b|h\b))?\s*(?:(\d+)\s*(?:dk\b\.?|min\b|m\b))?")
_ROUTE = re.compile(r"\b([A-Z]{3})\s*[–—-]\s*([A-Z]{3})\b")
_MONEY = re.compile(r"(?:₺|€|£|US\$|\$|TRY|USD|EUR|GBP)\s?\d[\d.,]*\d|\d[\d.,]*\d\s?(?:TL|TRY|₺|€|£|USD|EUR|GBP)\b")
_ENDS = re.compile(r"Fiyat analizleri|Fiyatları takip et|Tercih edebileceğiniz|Diğer (?:gidiş )?uçuş|Price insights|Track prices|Other (?:departing )?flights")
_HEAD = re.compile(r"(Tek yön|Gidiş dönüş|Çok şehirli|One way|Round trip|Multi-city)\s+(\d)\s+(Premium ekonomi|Ekonomi|Business|First|Birinci sınıf|Premium economy|Economy)")


def _clock(h: str, m: str, half: str | None, late: str | None) -> str:
    hour = int(h) % 12 + (12 if half == "P" else 0) if half else int(h)
    return f"{hour:02d}:{m}" + (late or "").strip()


def _airline(text: str) -> str:
    name = re.split(r"İşleten|Operated by", text)[0]
    for word in _JOINED:                                   # "Turkish AirlinesJetBlue" is two names; "SunExpress" is one
        name = name.replace(word, "\0" + "\1".join(word) + "\0")
    name = re.sub(r"(?<=[a-zçğıöşü])(?=[A-ZÇĞİÖŞÜ])", "\0", name).replace("\1", "")
    return ", ".join(dict.fromkeys(" ".join(p.split()).strip(" ,") for p in name.split("\0") if p.strip(" ,\n")))


def read(text: str, start: list[str] = (), end: list[str] = ()) -> dict:
    """{"way": "one"|"round"|"", "people", "lowest", "flights": […]}. A row counts only when it has its hours, its length and its
    two airports; with the airports known, a row of another route (the page of an earlier search) is left out."""
    text = str(text or "").replace("\u202f", " ").replace("\xa0", " ")
    head = _HEAD.search(text)
    page = {"way": "", "people": 0, "cabin": "", "lowest": "", "hours": bool(_WAY.search(text)), "flights": []}
    if head:
        page.update(way="one" if head[1] in ("Tek yön", "One way") else "round" if head[1] in ("Gidiş dönüş", "Round trip") else "",
                    people=int(head[2]), cabin=head[3])
    if m := re.search(r"(?:En ucuz|Cheapest)\s+(?:en düşük:|from)\s*(" + _MONEY.pattern + ")", text):
        page["lowest"] = m[1]
    ways = list(_WAY.finditer(text))
    seen = set()
    for i, w in enumerate(ways):
        rest = text[w.end(): ways[i + 1].start() if i + 1 < len(ways) else w.end() + 600]
        if cut := _ENDS.search(rest):
            rest = rest[:cut.start()]
        route = _ROUTE.search(rest)
        lasts = next((m for m in _LONG.finditer(rest) if m[1] or m[2]), None)
        if not route or not lasts or lasts.start() > route.start():
            continue                                       # a train, or a line about something else
        if start and route[1] not in start or end and route[2] not in end:
            continue
        after = rest[route.end():]
        stops = re.search(r"Aktarmasız|Nonstop|(\d+)\s*(?:aktarma|stop)", after)
        money = _MONEY.search(after)
        row = {"airline": _airline(rest[:lasts.start()]) or "?", "departure": _clock(*w.groups()[:4]), "arrival": _clock(*w.groups()[4:]),
               "duration": " ".join(p for p in (lasts[1] and lasts[1] + "h", lasts[2] and lasts[2] + "m") if p),
               "stops": int(stops[1] or 0) if stops else None, "from": route[1], "to": route[2], "price": money[0] if money else ""}
        key = (row["airline"], row["departure"], row["arrival"], row["from"])
        if key not in seen:
            seen.add(key)
            page["flights"].append(row)
    return page

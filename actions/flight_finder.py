from core import flight_page, outcome
from core.swallowed import note as _swallowed
#flight_finder.py
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from config import is_windows, is_mac, is_linux

def _get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


BASE_DIR        = _get_base_dir()
API_CONFIG_PATH = BASE_DIR / "config" / "api_keys.json"


def _get_api_key() -> str:
    from memory.config_manager import read_config
    return read_config(API_CONFIG_PATH)["gemini_api_key"]

_MONTH_MAP: dict[str, int] = {

    "january": 1, "february": 2, "march": 3,     "april": 4,
    "may": 5,     "june": 6,     "july": 7,       "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
}

_MONTHS_TR = ("ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık")
_MONTH_MAP.update({name: n for n, name in enumerate(_MONTHS_TR, 1)})


def _next(day: int, month: int, today: datetime) -> str:
    """The next time that day comes (today counts); "" for a day that does not exist."""
    for year in (today.year, today.year + 1):
        try:
            d = datetime(year, month, day)
        except ValueError:
            continue
        if d.date() >= today.date():
            return d.strftime("%Y-%m-%d")
    return ""


def _parse_date(raw: str) -> str:
    """YYYY-MM-DD, or "" when it cannot be told — the caller asks then. (It used to answer "today" and search the
    wrong day without a word.)"""
    raw   = raw.strip()
    lower = raw.replace("I", "ı").replace("İ", "i").lower()
    today = datetime.now()

    m = re.match(r"\d{4}-\d{2}-\d{2}", raw)
    if m:
        return m.group(0)
    from core import turkish
    said = turkish.day(raw, today.date())          # "haftaya cuma", "ayın 15'i"
    if said:
        return said.strftime("%Y-%m-%d")
    for fmt in ("%d/%m/%Y", "%d.%m.%Y", "%d-%m-%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    for words, days in ((("öbür gün", "ertesi gün", "day after tomorrow"), 2), (("yarın", "tomorrow"), 1), (("bugün", "today"), 0)):
        if any(w in lower for w in words):
            return (today + timedelta(days=days)).strftime("%Y-%m-%d")
    for name, month in _MONTH_MAP.items():
        m = re.search(r"(\d{1,2})\s*" + name, lower) or re.search(name + r"\s*(\d{1,2})\b", lower)
        if m:
            year = re.search(r"\b(20\d{2})\b", lower)
            if year:
                try:
                    return datetime(int(year.group(1)), month, int(m.group(1))).strftime("%Y-%m-%d")
                except ValueError:
                    return ""
            return _next(int(m.group(1)), month, today)

    try:
        from core import gemini
        result = gemini.text(
            f"Today is {today.strftime('%Y-%m-%d')}. "
            f"Convert this date expression to YYYY-MM-DD: '{raw}'. "
            f"Return ONLY the date string, nothing else.",
            tier=gemini.FAST,
        )
        m = re.match(r"\d{4}-\d{2}-\d{2}", str(result or "").strip())
        if m:
            return m.group(0)
    except Exception as e:
        print(f"[FlightFinder] ⚠️ Gemini date parse failed: {e}")

    return ""


_CABINS = ("economy", "premium", "business", "first")
_PAGE_WAIT_S = 24          # a slow line: the list comes some seconds after the page


def _open(url: str):
    """Opens the page and gives back what reads it, None when it did not open. In the owner's Chrome it is a window of its own:
    "the tab in front" may be another one by the time the list is there."""
    from core import chrome_bridge
    if chrome_bridge.available():
        bridge = chrome_bridge.Bridge.get()
        bridge.call("open", 60, job="flights", url=url, show=True)
        return lambda: str((bridge.call("page_text", 30, job="flights") or {}).get("text") or "")
    from actions.browser_control import browser_control
    if str(browser_control({"action": "go_to", "url": url}) or "").startswith("status=failed"):
        return None

    def words() -> str:
        text = str(browser_control({"action": "get_text"}) or "")
        return "" if text.startswith("status=failed") else text
    return words


def _search_flights_browser(
    origin:      str,
    destination: str,
    date:        str,
    return_date: str | None,
    passengers:  int,
    cabin:       str,
) -> tuple[str, str]:
    """The page's words once the list is on it. It used to be read after five seconds, whatever was there."""
    url = flight_page.address(origin, destination, date, return_date, passengers, cabin)
    start, end = flight_page.airports(origin), flight_page.airports(destination)
    print(f"[FlightFinder] 🌐 Opening: {url}")
    words = _open(url)
    raw, seen, until = "", 0, time.monotonic() + _PAGE_WAIT_S
    while words and time.monotonic() < until:
        time.sleep(2)
        raw = words()
        now = len(flight_page.read(raw, start, end)["flights"])
        if now and now == seen:                       # the list has stopped growing
            break
        seen = now
    return raw, url

def _parse_flights_with_gemini(
    raw_text:    str,
    origin:      str,
    destination: str,
    date:        str,
) -> list[dict]:
    from google import genai as _genai
    from google.genai import types

    prompt  = (
        f"Extract flight options from {origin} to {destination} on {date} "
        f"from this Google Flights page text:\n\n{raw_text[:12000]}\n\n"
        f"Return a JSON array of up to 5 flights:\n"
        f'[{{"airline":"...","departure":"HH:MM","arrival":"HH:MM",'
        f'"duration":"Xh Ym","stops":0,"price":"...","currency":"USD"}}]\n'
        f"If no flights found, return: []"
    )

    try:
        from core import gemini
        response = gemini.call(
            prompt,
            tier=gemini.SMART,
            timeout_ms=30_000,
            config=types.GenerateContentConfig(
                system_instruction=(
                    "You are a flight data extraction expert. "
                    "Extract flight information from raw webpage text. "
                    "Return ONLY valid JSON — no markdown, no explanation."
                )
            ),
        )
        text     = re.sub(r"```(?:json)?", "", response.text).strip().rstrip("`").strip()
        flights  = json.loads(text)
        return flights if isinstance(flights, list) else []
    except Exception as e:
        print(f"[FlightFinder] ⚠️ Gemini parse failed: {e}")
        return []

def _price(text) -> float:
    """"1.250,50 TL" and "₺1,300" compared as sums, not as strings of digits."""
    t = re.sub(r"[^\d.,]", "", str(text)).strip(".,")
    if m := re.fullmatch(r"(\d{1,3}(?:[.,]\d{3})+)(?:[.,](\d{1,2}))?", t):
        t = re.sub(r"[.,]", "", m[1]) + "." + (m[2] or "0")
    try:
        return float(t.replace(",", ".")) or float("inf")
    except ValueError:
        return float("inf")


def _said_with_prices(page: dict, return_date: str | None, passengers: int, cabin: str) -> str:
    """What the page's prices are for, where that is not what was asked. Nothing when the page was not understood that far."""
    said = []
    if page.get("way") == "round" and not return_date:
        said.append("The page shows ROUND TRIP prices although one way was asked for: say so with every price")
    if page.get("way") == "one" and return_date:
        said.append("The page shows ONE WAY prices only, the way back is not in them")
    people = page.get("people") or 0
    if people and people != min(9, passengers):
        said.append(f"The prices are for {people} person, not for {passengers}")
    elif people > 1:
        said.append(f"The prices are for all {people} people together")
    names = {"economy": ("ekonomi", "economy"), "premium": ("premium ekonomi", "premium economy"), "business": ("business",), "first": ("first", "birinci sınıf")}
    if page.get("cabin") and page["cabin"].lower() not in names.get(cabin, ()):
        said.append(f"The prices are for the class '{page['cabin']}', not for {cabin}")
    if page.get("lowest"):
        said.append(f"The lowest price the page names for that day is {page['lowest']} (its 'cheapest' tab)")
    return "".join(f" {s}." for s in said)


def _format_spoken(
    flights:     list[dict],
    origin:      str,
    destination: str,
    date:        str,
) -> str:
    if not flights:
        return (
            f"status=unverified No flight from {origin} to {destination} on {date} could be read from the page. "
            "That does not mean there is none: say that the page is open in the browser for the user to look at, and do not make up a flight or a price."
        )

    lines = [f"Here are the top flights from {origin} to {destination} on {date}."]

    for i, f in enumerate(flights[:5], 1):
        airline   = f.get("airline",   "Unknown airline")
        departure = f.get("departure", "--:--")
        arrival   = f.get("arrival",   "--:--")
        duration  = f.get("duration",  "")
        stops     = f.get("stops",     0)
        price     = f.get("price",     "")
        currency  = f.get("currency",  "")

        stop_str  = "stops not readable" if stops is None else "non-stop" if stops == 0 else f"{stops} stop{'s' if stops > 1 else ''}"
        price_str = f"{price} {currency}".strip() if price else "price unavailable"
        dur_str   = f", {duration}" if duration else ""

        lines.append(
            f"Option {i}: {airline}, departing {departure}{' from ' + f['from'] if f.get('from') else ''}, "
            f"arriving {arrival}{' at ' + f['to'] if f.get('to') else ''}{dur_str}, {stop_str}, {price_str}."
        )

    # Cheapest — strip non-digits for comparison
    priced = [f for f in flights if f.get("price")]
    if priced:
        cheapest = min(
            priced,
            key=lambda x: _price(x["price"]),
        )
        lines.append(
            f"The cheapest of the {len(flights)} flights read is {cheapest.get('airline')} at {cheapest.get('departure', '--:--')} "
            f"for {cheapest.get('price')} {cheapest.get('currency', '')}."
        )

    return " ".join(lines)


def _format_text_report(
    flights:     list[dict],
    origin:      str,
    destination: str,
    date:        str,
    return_date: str | None,
    page_url:    str,
) -> str:
    lines = [
        "FRIDAY — Flight Search Results",
        "─" * 50,
        f"Route     : {origin} → {destination}",
        f"Date      : {date}",
    ]
    if return_date:
        lines.append(f"Return    : {return_date}")
    lines += [
        f"Searched  : {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"Source    : {page_url}",
        "─" * 50,
        "",
    ]

    if not flights:
        lines.append("No flights found.")
    else:
        for i, f in enumerate(flights, 1):
            stops    = f.get("stops", 0)
            stop_str = "N/A" if stops is None else "Non-stop" if stops == 0 else f"{stops} stop(s)"
            lines += [
                f"Flight {i}:",
                f"  Airline   : {f.get('airline',   'N/A')}",
                f"  Departure : {f.get('departure', 'N/A')}",
                f"  Arrival   : {f.get('arrival',   'N/A')}",
                f"  Duration  : {f.get('duration',  'N/A')}",
                f"  Stops     : {stop_str}",
                f"  Price     : {f.get('price', 'N/A')} {f.get('currency', '')}",
                "",
            ]

    return "\n".join(lines)

def _save_to_desktop(content: str, origin: str, destination: str) -> str:
    ts       = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"flights_{origin}_{destination}_{ts}.txt".replace(" ", "_")
    from core import places
    desktop  = places.known("desktop")
    desktop.mkdir(parents=True, exist_ok=True)
    filepath = desktop / filename

    filepath.write_text(content, encoding="utf-8")
    print(f"[FlightFinder] 💾 Saved: {filepath}")

    try:
        if is_windows():
            subprocess.Popen(["notepad.exe", str(filepath)])
        elif is_mac():
            subprocess.Popen(["open", "-t", str(filepath)])
        else:
            subprocess.Popen(["xdg-open", str(filepath)])
    except Exception as e:
        print(f"[FlightFinder] ⚠️ Could not open text editor: {e}")

    return str(filepath)


def flight_finder(parameters: dict, player=None, speak=None) -> str:
    params = parameters or {}

    origin      = params.get("origin",      "").strip()
    destination = params.get("destination", "").strip()
    date_raw    = params.get("date",        "").strip()
    return_raw  = (params.get("return_date") or "").strip()
    passengers  = max(1, int(params.get("passengers", 1)))
    cabin       = params.get("cabin", "economy").strip().lower()
    save        = bool(params.get("save", False))

    if not origin or not destination:
        return "Please provide both origin and destination."
    if not date_raw:
        return "Please provide a departure date."

    # Normalise cabin value
    if cabin not in _CABINS:
        cabin = "economy"

    date        = _parse_date(date_raw)
    return_date = _parse_date(return_raw) if return_raw else None
    if not date or return_raw and not return_date:
        return f"I could not tell which day '{return_raw if date else date_raw}' is. Ask the user for the day and month."
    if date < datetime.now().strftime("%Y-%m-%d") or return_date and return_date < date:
        return f"status=failed {'The return day ' + return_date + ' is before the departure' if return_date and return_date < date else 'The day ' + date + ' has passed'}. Ask the user for the right day."

    if player:
        player.write_log(f"✈ Uçuş arıyorum: {origin} → {destination} · {date}")

    if speak:
        speak(f"Searching flights from {origin} to {destination} on {date}.")

    print(
        f"[FlightFinder] ▶️ {origin} → {destination} | {date}"
        f"{' → ' + return_date if return_date else ''}"
        f" | {cabin} | {passengers} pax"
    )

    try:
        raw_text, page_url = _search_flights_browser(
            origin, destination, date, return_date, passengers, cabin
        )

        if not raw_text:
            return outcome.failed("flight_finder", "the Google Flights page could not be opened or read")

        if speak:
            speak("Analysing the results now.")

        page    = flight_page.read(raw_text, flight_page.airports(origin), flight_page.airports(destination))
        flights = page["flights"]
        if not flights and page["hours"]:             # there are hours on the page, laid out in a way that is not known
            flights = _parse_flights_with_gemini(raw_text, origin, destination, date)
        spoken  = _format_spoken(flights, origin, destination, date)
        about   = _said_with_prices(page, return_date, passengers, cabin) if flights else ""
        spoken += about

        if speak:
            speak(spoken)

        result = outcome.untrusted("web", spoken)

        if save and flights:
            report     = _format_text_report(flights, origin, destination, date, return_date, page_url) + about.strip() + "\n"
            saved_path = _save_to_desktop(report, origin, destination)
            result    += f" Results saved to Desktop: {saved_path}"

        return result

    except Exception as e:
        print(f"[FlightFinder] ❌ {e}")
        return outcome.failed("flight_finder", str(e) or type(e).__name__)


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "flight_finder",
    "description": "Searches Google Flights and speaks the best options.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "origin": {
                "type": "STRING",
                "description": "Departure city or airport code"
            },
            "destination": {
                "type": "STRING",
                "description": "Arrival city or airport code"
            },
            "date": {
                "type": "STRING",
                "description": "Departure day, YYYY-MM-DD"
            },
            "return_date": {
                "type": "STRING",
                "description": "Return day for round trips, YYYY-MM-DD"
            },
            "passengers": {
                "type": "INTEGER",
                "description": "Number of passengers (default: 1)"
            },
            "cabin": {
                "type": "STRING",
                "description": "economy | premium | business | first"
            },
            "save": {
                "type": "BOOLEAN",
                "description": "Save results to Notepad"
            }
        },
        "required": [
            "origin",
            "destination",
            "date"
        ]
    },
    "handler": flight_finder,
}

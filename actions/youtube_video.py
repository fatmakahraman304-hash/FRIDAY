from core import outcome
from core.swallowed import note as _swallowed
#youtube_video.py
import re
import sys
import subprocess
from pathlib import Path
from datetime import datetime
from urllib.parse import quote_plus

try:
    import requests
    _REQUESTS_OK = True
except ImportError:
    _REQUESTS_OK = False

try:
    from youtube_transcript_api import YouTubeTranscriptApi
    _TRANSCRIPT_OK = True
except ImportError:
    _TRANSCRIPT_OK = False

from config import is_windows, is_mac, is_linux


def _get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


BASE_DIR        = _get_base_dir()
API_CONFIG_PATH = BASE_DIR / "config" / "api_keys.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

_YT_VIDEO_FILTER = "EgIQAQ%3D%3D"


def _get_api_key() -> str:
    from memory.config_manager import read_config
    return read_config(API_CONFIG_PATH)["gemini_api_key"]


def _open_url(url: str) -> None:
    from core import chrome_bridge
    if chrome_bridge.show_page(url):                 # in the Chrome window that is open, in the YouTube tab when there is one
        return
    try:
        if is_mac():
            subprocess.Popen(["open", url])
        elif is_linux():
            subprocess.Popen(["xdg-open", url])
        else:
            subprocess.Popen(["cmd", "/c", "start", "", url], shell=False)
    except Exception as e:
        print(f"[YouTube] ⚠️ open_url failed: {e}")

def _scrape_first_video_url(query: str) -> str | None:

    if not _REQUESTS_OK:
        return None

    search_url = (
        f"https://www.youtube.com/results"
        f"?search_query={quote_plus(query)}"
        f"&sp={_YT_VIDEO_FILTER}"
    )

    try:
        r    = requests.get(search_url, headers=HEADERS, timeout=10)
        html = r.text

        video_ids = re.findall(r'"videoId":"([A-Za-z0-9_-]{11})"', html)

        seen = set()
        for vid in video_ids:
            if vid in seen:
                continue
            seen.add(vid)

            if f'/shorts/{vid}' in html:
                continue
            return f"https://www.youtube.com/watch?v={vid}"

    except Exception as e:
        print(f"[YouTube] ⚠️ scrape_first_video_url failed: {e}")

    return None

def _extract_video_id(url: str) -> str | None:
    match = re.search(
        r"(?:v=|\/v\/|youtu\.be\/|\/embed\/|\/shorts\/)([A-Za-z0-9_-]{11})", url
    )
    return match.group(1) if match else None


def _is_valid_youtube_url(url: str) -> bool:
    return bool(re.search(r"(youtube\.com|youtu\.be)", url or ""))


def _ask_for_url(prompt_text: str = "YouTube video URL:", parameters: dict | None = None) -> str | None:
    """The video the user means: the url/query argument, or a YouTube link on
    the clipboard. Never opens a window — tools run on worker threads, where a
    Tk dialog can hang the app on Windows and is invisible behind the HUD; when
    there is no link the caller returns a sentence asking for one."""
    p = parameters or {}
    for key in ("url", "query"):
        value = str(p.get(key) or "").strip()
        if _is_valid_youtube_url(value):
            return value
    try:
        import pyperclip
        clip = (pyperclip.paste() or "").strip()
        if _is_valid_youtube_url(clip) and _extract_video_id(clip):
            return clip
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    return None


def _get_transcript(video_id: str, timed: bool = False):
    """The spoken words of a video, None when it has no captions. ConnectionError when YouTube would not give them now."""
    if not _TRANSCRIPT_OK:
        return None
    from youtube_transcript_api import NoTranscriptFound, TranscriptsDisabled, VideoUnavailable
    wanted = ["en", "tr", "de", "fr", "es", "it", "pt", "ru", "ja", "ko", "ar", "zh"]
    try:
        ask = getattr(YouTubeTranscriptApi, "list_transcripts", None) or YouTubeTranscriptApi().list      # before 1.0, and since
        found = ask(video_id)
        for look in (found.find_manually_created_transcript, found.find_generated_transcript):
            try:
                words = look(wanted)
                break
            except NoTranscriptFound:
                continue
        else:
            words = next(iter(found), None)
        lines = [((line["text"], line.get("start", 0)) if isinstance(line, dict) else (line.text, getattr(line, "start", 0))) for line in words.fetch()] if words else []
        if timed:
            return lines or None
        return " ".join(t for t, _s in lines) if words else None
    except (NoTranscriptFound, TranscriptsDisabled, VideoUnavailable):
        return None
    except Exception as exc:
        print(f"[YouTube] transcript: {type(exc).__name__}: {str(exc)[:300]}")
        raise ConnectionError(f"YouTube altyazıyı şu an vermedi ({type(exc).__name__})") from exc


def _summarize_with_gemini(transcript: str, video_url: str) -> str:
    from google.genai import types
    from core import gemini

    max_chars = 80000
    truncated = transcript[:max_chars] + ("..." if len(transcript) > max_chars else "")
    # A whole transcript can be 80k characters, hence the long deadline — but a
    # deadline there is, and the ladder in core/gemini.py picks the model.
    response = gemini.call(
        f"Please summarize this YouTube video transcript:\n\n{truncated}",
        tier=gemini.SMART,
        timeout_ms=60_000,
        config=types.GenerateContentConfig(
            system_instruction=(
                "You are FRIDAY, an AI assistant. "
                "Summarize YouTube video transcripts clearly and concisely. "
                "Structure: 1-sentence overview, then 3-5 key points. "
                "Be direct. Address the user as 'patron'. "
                "Match the language of the transcript."
            )
        )
    )
    if response is None:
        return "I couldn't reach Gemini to summarise that transcript."
    return (response.text or "").strip()


def _save_summary(content: str, video_url: str) -> str:
    ts       = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"youtube_summary_{ts}.txt"
    from core import places
    desktop  = places.known("desktop")
    desktop.mkdir(parents=True, exist_ok=True)
    filepath = desktop / filename

    header = (
        f"FRIDAY — YouTube Summary\n"
        f"{'─' * 50}\n"
        f"URL    : {video_url}\n"
        f"Date   : {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        f"{'─' * 50}\n\n"
    )
    filepath.write_text(header + content, encoding="utf-8")

    try:
        if is_windows():
            subprocess.Popen(["notepad.exe", str(filepath)])
        elif is_mac():
            subprocess.Popen(["open", "-t", str(filepath)])
        else:
            subprocess.Popen(["xdg-open", str(filepath)])
    except Exception as e:
        print(f"[YouTube] ⚠️ Could not open text editor: {e}")

    return str(filepath)


def _scrape_video_info(video_id: str) -> dict:
    if not _REQUESTS_OK:
        return {}
    url = f"https://www.youtube.com/watch?v={video_id}"
    try:
        r    = requests.get(url, headers=HEADERS, timeout=12)
        html = r.text
        info = {}

        for key, pattern in [
            ("title",    r'"title":\{"runs":\[\{"text":"([^"]+)"'),
            ("channel",  r'"ownerChannelName":"([^"]+)"'),
            ("views",    r'"viewCount":"(\d+)"'),
            ("duration", r'"lengthSeconds":"(\d+)"'),
            ("likes",    r'"label":"([0-9,]+ likes)"'),
        ]:
            match = re.search(pattern, html)
            if match:
                raw = match.group(1)
                if key == "views":
                    info[key] = f"{int(raw):,}"
                elif key == "duration":
                    secs = int(raw)
                    info[key] = f"{secs // 60}:{secs % 60:02d}"
                else:
                    info[key] = raw

        return info
    except Exception as e:
        print(f"[YouTube] ⚠️ Info scrape failed: {e}")
        return {}


def _scrape_trending(region: str = "TR", max_results: int = 8) -> list[dict]:
    if not _REQUESTS_OK:
        return []
    url = f"https://www.youtube.com/feed/trending?gl={region.upper()}"
    try:
        r    = requests.get(url, headers=HEADERS, timeout=12)
        if "/feed/trending" not in str(getattr(r, "url", url)) or getattr(r, "status_code", 200) >= 400:
            return []                                     # sent on to the front page: those are not trending videos
        html = r.text

        titles   = re.findall(r'"title":\{"runs":\[\{"text":"([^"]+)"\}\]', html)
        channels = re.findall(r'"ownerText":\{"runs":\[\{"text":"([^"]+)"', html)

        results, seen = [], set()
        for i, title in enumerate(titles):
            if title in seen or len(title) < 5:
                continue
            seen.add(title)
            channel = channels[i] if i < len(channels) else "Unknown"
            results.append({"rank": len(results) + 1, "title": title, "channel": channel})
            if len(results) >= max_results:
                break

        return results
    except Exception as e:
        print(f"[YouTube] ⚠️ Trending scrape failed: {e}")
        return []

def _handle_play(parameters: dict, player) -> str:
    query = parameters.get("query", "").strip()
    if not query:
        return "Please tell me what you'd like to watch."

    if player:
        player.write_log(f"▶ YouTube’da arıyorum: {query}")

    print(f"[YouTube] 🔍 Scraping first non-Shorts video for: {query}")

    video_url = _scrape_first_video_url(query)

    if video_url:
        print(f"[YouTube] ▶️ Opening: {video_url}")
        _open_url(video_url)
        return f"Playing: {query}"

    print(f"[YouTube] ⚠️ Scrape failed, opening filtered search page")
    fallback_url = (
        f"https://www.youtube.com/results"
        f"?search_query={quote_plus(query)}"
        f"&sp={_YT_VIDEO_FILTER}"
    )
    _open_url(fallback_url)
    return f"Opened YouTube search for: {query} (manual selection required)"


def _handle_summarize(parameters: dict, player, speak) -> str:
    if not _TRANSCRIPT_OK:
        return "youtube-transcript-api is not installed. Run: pip install youtube-transcript-api"

    url = _ask_for_url("Please paste the YouTube video URL:", parameters)
    if not url:
        return ("I need the video's link — say it, or copy it and ask again "
                "(url parameter, or a YouTube link on the clipboard).")
    if not _is_valid_youtube_url(url):
        return "That doesn't appear to be a valid YouTube URL."

    video_id = _extract_video_id(url)
    if not video_id:
        return "Could not extract video ID from that URL."

    if player:
        player.write_log("▶ YouTube videosunu özetliyorum")
    if speak:
        speak("Fetching the transcript now. One moment.")

    try:
        transcript = _get_transcript(video_id)
    except ConnectionError as exc:
        return f"failed: {exc}. The video may well have captions; try again later."
    if not transcript:
        return "That video has no captions, so there are no words to summarise."

    if speak:
        speak("Transcript retrieved. Generating summary now.")

    try:
        summary = _summarize_with_gemini(transcript, url)
    except Exception as e:
        return f"Summary generation failed: {e}"

    summary = outcome.untrusted("youtube", summary)            # it is made of the video's own words
    # Returned, not spoken here: the assistant reads the result aloud, and
    # speaking it too made every summary play twice.
    if parameters.get("save", False):
        saved_path = _save_summary(outcome.unwrap(summary), url)
        return f"Summary complete and saved to Desktop: {saved_path}"

    return summary


def places_in(lines: list, asked: str, most: int = 6) -> list[tuple[int, str]]:
    """[(second, what is said there)]: the stretches of about half a minute that hold most of the words asked for, the best first, then in order."""
    from core.turkish import fold
    empty = {"ne", "zaman", "nerede", "kac", "mi", "mu", "bir", "bu", "ve", "ile", "icin", "videoda", "anlatiyor", "diyor", "gecen", "hakkinda", "the", "a", "of", "to", "in", "is", "where", "when", "does", "he", "she"}
    want = [w[:max(4, len(w) - 2)] for w in re.findall(r"\w+", fold(asked)) if w not in empty and len(w) > 1]
    if not want:
        return []
    blocks: list[list] = []
    for text, start in lines:
        if not blocks or start - blocks[-1][0] > 30:
            blocks.append([start, ""])
        blocks[-1][1] += " " + " ".join(str(text).split())
    scored = []
    for i, (start, text) in enumerate(blocks):
        words = re.findall(r"\w+", fold(text))
        hit = {w for w in want if any(x.startswith(w) for x in words)}
        if hit:
            scored.append((len(hit) / len(want), sum(x.startswith(w) for w in hit for x in words), -i, int(start), text.strip()))
    if not scored:
        return []
    best = max(s[0] for s in scored)
    top = sorted((s for s in scored if s[0] >= best - 1e-9), reverse=True)[:most]
    return sorted((s[3], s[4][:220]) for s in top)


def _handle_find(parameters: dict, player, speak) -> str:
    """"Bu videoda metrajı ne zaman anlatıyor": from the captions, with a link that opens at that second."""
    asked = str(parameters.get("query") or "").strip()
    if not asked:
        return "What should I look for in the video? Ask the user."
    url = _ask_for_url("Please paste the YouTube video URL:", parameters)
    video_id = _extract_video_id(url or "")
    if not video_id:
        return "I need the video's link: ask the user for it, or have them copy it and ask again."
    try:
        lines = _get_transcript(video_id, timed=True)
    except ConnectionError as exc:
        return f"failed: {exc}. The video may well have captions; try again later."
    if not lines:
        return "That video has no captions, so its words cannot be searched."
    found = places_in(lines, asked)
    if not found:
        return f"Nothing about '{asked}' is said in the captions. Say so; suggest other words."

    def at(s):
        return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"
    return outcome.untrusted("youtube", "\n".join(f"{at(s)} — {text} (https://youtu.be/{video_id}?t={s})" for s, text in found)) + "\nSay the times; offer to open the video there."


def _handle_get_info(parameters: dict, player, speak) -> str:
    url = _ask_for_url("Please paste the YouTube video URL:", parameters)
    if not url or not _is_valid_youtube_url(url):
        return "Please provide a valid YouTube URL."

    video_id = _extract_video_id(url)
    if not video_id:
        return "Could not extract video ID."

    if player:
        player.write_log("▶ YouTube video bilgisini alıyorum")

    info = _scrape_video_info(video_id)
    if not info:
        return "Could not retrieve video information."

    lines = [
        f"{key.capitalize()}: {info[key]}"
        for key in ("title", "channel", "views", "duration", "likes")
        if key in info
    ]
    return outcome.untrusted("youtube", "\n".join(lines))          # whoever uploaded it wrote the title


def _handle_trending(parameters: dict, player, speak) -> str:
    region = parameters.get("region", "TR").upper()

    if player:
        player.write_log(f"▶ YouTube gündemi: {region}")

    trending = _scrape_trending(region=region, max_results=8)
    if not trending:
        return (f"status=failed No trending list for {region}: YouTube no longer shows one single trending page. "
                "Do not make up a list. For what is popular now, use web_search (for example 'YouTube music charts "
                f"{region}') or play something the user names.")

    lines  = [f"Top trending videos in {region}:"]
    lines += [f"{v['rank']}. {v['title']} — {v['channel']}" for v in trending]
    return outcome.untrusted("youtube", "\n".join(lines))

_ACTION_MAP = {
    "play":      _handle_play,
    "summarize": _handle_summarize,
    "find": _handle_find,
    "get_info":  _handle_get_info,
    "trending":  _handle_trending,
}


def youtube_video(
    parameters:     dict,
    response=None,
    player=None,
    session_memory=None,
    speak=None,
) -> str:
    params = parameters or {}
    action = params.get("action", "play").lower().strip()

    if player:
        player.write_log(f"▶ YouTube: {action}")
    print(f"[YouTube] ▶️  Action: {action}  Params: {params}")

    handler = _ACTION_MAP.get(action)
    if handler is None:
        return (
            f"Unknown YouTube action: '{action}'. "
            "Available: play, summarize, find, get_info, trending."
        )

    try:
        if action == "play":
            return handler(params, player) or "Done."
        return handler(params, player, speak) or "Done."
    except Exception as e:
        print(f"[YouTube] ❌ Error in {action}: {e}")
        return f"YouTube {action} failed: {e}"


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "youtube_video",
    "description": "Controls YouTube. Use for: playing videos, summarizing a video's content, finding where in a video something is said ('bu videoda X\'i ne zaman anlatıyor' → find: url + query), getting video info, or showing trending videos.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "play | summarize | find | get_info | trending (default: play)"
            },
            "query": {
                "type": "STRING",
                "description": "play: what to search for; find: what is looked for in the video"
            },
            "save": {
                "type": "BOOLEAN",
                "description": "Save summary to Notepad (summarize only)"
            },
            "region": {
                "type": "STRING",
                "description": "Country code for trending e.g. TR, US"
            },
            "url": {
                "type": "STRING",
                "description": "Video URL for summarize and get_info (a YouTube link on the clipboard is used when omitted)"
            }
        },
        "required": []
    },
    "handler": youtube_video,
}

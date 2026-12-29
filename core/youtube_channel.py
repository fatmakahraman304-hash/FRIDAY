"""The user's YouTube channel, over Google's own YouTube Data API v3: sign in, upload, follow, answer.

Sign-in   the user's own Google client (console.cloud.google.com, free), in their browser, with PKCE and a door on 127.0.0.1 that
          is open only while they sign in. FRIDAY never sees the password; the key Google hands back lies with the other keys
          (memory/config_manager) and can be given back at any time (`forget`).
Upload    in pieces that go on where the line broke. A film whose end is not known is looked for on the channel first and never
          sent a second time blindly. What YouTube then says about it is read back: "yayında" is said only when it is.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import secrets
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

NS = "youtube"
API = "https://www.googleapis.com/youtube/v3/"
UP = "https://www.googleapis.com/upload/youtube/v3/"
AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
REVOKE = "https://oauth2.googleapis.com/revoke"
SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
WATCHED = "https://www.googleapis.com/auth/yt-analytics.readonly"        # how long the films were watched; without it the rest works
PIECE = 8 * 1024 * 1024
PRIVACY = {"public": "herkese açık", "unlisted": "liste dışı", "private": "gizli"}
SETUP = ("1) console.cloud.google.com'da ücretsiz bir proje aç. 2) 'YouTube Data API v3' ile 'YouTube Analytics API'yi etkinleştir. 3) OAuth izin ekranını 'Harici' kur. Branding sayfasına ana sayfa olarak "
         "https://github.com/fatmakahraman304-hash/FRIDAY , gizlilik bağlantısı olarak https://github.com/fatmakahraman304-hash/FRIDAY/blob/main/GIZLILIK.md , yetkili alan olarak github.com yazıp kaydet; "
         "sonra Audience sayfasında YAYINLA (deneme durumunda kalırsa giriş 7 günde düşer). 4) Kimlik bilgileri → OAuth istemci kimliği → 'Masaüstü uygulaması' → JSON'u indir. "
         "5) 'YouTube'u bağla' de; İndirilenler'deki dosyayı kendim bulurum.")
_token = {"value": "", "until": 0.0}
_lock = threading.Lock()


class ChannelError(RuntimeError):
    """A sentence for the user. `unknown`: it may have happened all the same."""

    def __init__(self, text: str, unknown: bool = False):
        super().__init__(text)
        self.unknown = unknown


def _http():
    import httpx
    return httpx


# ── the client and the sign-in ──────────────────────────────────────────────
def _cfg() -> dict:
    from memory.config_manager import get_plugin_config
    return get_plugin_config(NS)


def _keep(**values) -> None:
    from memory.config_manager import save_plugin_config
    save_plugin_config(NS, values)


def connected() -> bool:
    return bool(_cfg().get("refresh_token"))


def channel_name() -> str:
    return str(_cfg().get("channel") or "")


def client_file(folder: Path | None = None) -> Path | None:
    """The newest Google client file the user downloaded."""
    rows = [p for base in ([folder] if folder else [Path.home() / "Downloads", Path.home() / "İndirilenler", Path.home() / "Desktop"]) if base.is_dir()
            for p in base.glob("client_secret*.json") if p.is_file()]
    return max(rows, key=lambda p: p.stat().st_mtime) if rows else None


def take_client(path: Path) -> None:
    try:
        got = json.loads(Path(path).read_text("utf-8"))
        got = got.get("installed") if isinstance(got, dict) else None
        cid, secret = str(got["client_id"]), str(got.get("client_secret") or "")
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise ChannelError("Bu dosya 'Masaüstü uygulaması' türünde bir Google istemci dosyası değil") from None
    if not cid.endswith(".apps.googleusercontent.com"):
        raise ChannelError("Dosyadaki istemci kimliği Google'ın değil")
    _keep(client_id=cid, client_secret=secret, refresh_token="", channel="", channel_id="")


def has_client() -> bool:
    return bool(_cfg().get("client_id"))


def sign_in(open_page, wait: float = 300.0) -> str:
    """Google's page in the user's browser; the channel's name when they agreed. Blocks: call it on a thread."""
    cfg = _cfg()
    if not cfg.get("client_id"):
        raise ChannelError("Önce Google istemci dosyası gerekli")
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
    answer: dict = {}

    class Door(BaseHTTPRequestHandler):
        def do_GET(self):                                             # noqa: N802
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
            mine = secrets.compare_digest(q.get("state", "").encode(), state.encode())
            if mine and (q.get("code") or q.get("error")):
                answer.update(q)
            text = "Bağlandı. Bu sekmeyi kapatabilirsin." if mine and q.get("code") else "Giriş tamamlanmadı."
            body = f"<!doctype html><meta charset=utf-8><title>FRIDAY</title><body style='font:20px sans-serif;padding:3em'>{html.escape(text)}".encode()
            self.send_response(200 if mine else 400)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_a):                                   # the address holds the code: it is not written down
            return
    with HTTPServer(("127.0.0.1", 0), Door) as door:
        door.timeout = 1.0
        back = f"http://127.0.0.1:{door.server_port}"
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        open_page(AUTH + "?" + urllib.parse.urlencode({"client_id": cfg["client_id"], "redirect_uri": back, "response_type": "code", "scope": f"{SCOPE} {WATCHED}", "state": state,
                                                       "code_challenge": challenge, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent select_account"}))
        end = time.monotonic() + wait
        while not answer and time.monotonic() < end:
            door.handle_request()
    if not answer:
        raise ChannelError("Giriş sayfasında onay gelmedi; süre doldu")
    if not answer.get("code"):
        raise ChannelError("Google girişine izin verilmedi")
    got = _post_token({"grant_type": "authorization_code", "code": answer["code"], "redirect_uri": back, "code_verifier": verifier})
    if not got.get("refresh_token"):
        raise ChannelError("Google kalıcı giriş izni vermedi; bağlantıyı yeniden dene")
    if SCOPE not in str(got.get("scope") or SCOPE).split():
        raise ChannelError("YouTube iznini işaretlemeden devam edilmiş; yeniden bağlanırken kutuyu işaretle")
    with _lock:
        _token.update(value=got["access_token"], until=time.time() + float(got.get("expires_in") or 3600) - 120)
    rows = _call("GET", "channels", params={"part": "snippet,contentDetails", "mine": "true"}).get("items") or []
    if not rows:
        raise ChannelError("Bu Google hesabında YouTube kanalı yok; youtube.com'da bir kanal oluşturup yeniden bağla")
    _keep(refresh_token=got["refresh_token"], channel=rows[0]["snippet"]["title"], channel_id=rows[0]["id"], uploads=rows[0]["contentDetails"]["relatedPlaylists"]["uploads"])
    return channel_name()


def forget() -> None:
    """Sign out: the key is given back to Google and removed here."""
    old = _cfg().get("refresh_token")
    if old:
        try:
            _http().post(REVOKE, data={"token": old}, timeout=15)
        except Exception as exc:                                      # offline: removed here all the same
            print(f"[YouTube] izin Google'da geri alınamadı: {type(exc).__name__}")
    _keep(refresh_token="", channel="", channel_id="", uploads="")
    with _lock:
        _token.update(value="", until=0.0)


def _post_token(fields: dict) -> dict:
    cfg = _cfg()
    try:
        r = _http().post(TOKEN, data={"client_id": cfg.get("client_id", ""), "client_secret": cfg.get("client_secret", ""), **fields}, timeout=30)
        data = r.json()
    except Exception as exc:
        raise ChannelError(f"Google'a ulaşılamadı ({type(exc).__name__})") from None
    if r.status_code != 200 or not data.get("access_token"):
        if data.get("error") == "invalid_grant":
            raise ChannelError("YouTube girişinin süresi dolmuş; 'YouTube'u bağla' de (izin ekranı 'deneme'deyse yayınla, yoksa her hafta düşer)")
        raise ChannelError(f"Google girişi kabul etmedi ({str(data.get('error') or r.status_code)[:60]})")
    return data


def _bearer(fresh: bool = False) -> str:
    with _lock:
        if not fresh and _token["value"] and time.time() < _token["until"]:
            return _token["value"]
    old = _cfg().get("refresh_token")
    if not old:
        raise ChannelError("YouTube kanalı bağlı değil")
    got = _post_token({"grant_type": "refresh_token", "refresh_token": old})
    with _lock:
        _token.update(value=got["access_token"], until=time.time() + float(got.get("expires_in") or 3600) - 120)
        return _token["value"]


_WHY = {
    "quotaExceeded": "YouTube'un bugünkü kullanım hakkı doldu; yarın yenilenir", "uploadLimitExceeded": "Kanalın bugünkü yükleme sınırı doldu",
    "youtubeSignupRequired": "Bu hesapta YouTube kanalı yok", "accessNotConfigured": "Google projesinde 'YouTube Data API v3' etkin değil",
    "commentsDisabled": "Bu videoda yorumlar kapalı", "invalidTitle": "YouTube başlığı kabul etmedi", "invalidDescription": "YouTube açıklamayı kabul etmedi",
    "invalidTags": "YouTube etiketleri kabul etmedi", "videoNotFound": "Video kanalda bulunamadı",
}


def _why(r) -> str:
    try:
        err = r.json().get("error") or {}
        reason = str((err.get("errors") or [{}])[0].get("reason") or "")
        said = str(err.get("message") or "")
    except (ValueError, AttributeError, IndexError):
        reason = said = ""
    return _WHY.get(reason) or f"YouTube kabul etmedi ({r.status_code}{': ' + reason if reason else ''}{' — ' + said[:120] if said else ''})"


def _call(method: str, path: str, *, params=None, body=None, content=None, headers=None, base: str = API, timeout: float = 40) -> dict:
    for turn in range(2):
        try:
            r = _http().request(method, base + path, params=params, json=body, content=content, timeout=timeout, headers={"Authorization": "Bearer " + _bearer(turn > 0), **(headers or {})})
        except ChannelError:
            raise
        except Exception as exc:
            raise ChannelError(f"YouTube'a ulaşılamadı ({type(exc).__name__})", unknown=method != "GET") from None
        if r.status_code == 401 and turn == 0:
            continue
        if r.status_code >= 400:
            raise ChannelError(_why(r), unknown=method != "GET" and r.status_code >= 500)
        return r.json() if r.content else {}
    raise ChannelError("YouTube girişi kabul etmedi")


# ── upload ──────────────────────────────────────────────────────────────────
def on_channel(title: str, since: float) -> str:
    """The id of a film of this title sent after `since`, "" when the channel has none."""
    cfg = _cfg()
    if not cfg.get("uploads"):
        return ""
    for it in _call("GET", "playlistItems", params={"part": "snippet", "playlistId": cfg["uploads"], "maxResults": 15}).get("items") or []:
        sn = it.get("snippet") or {}
        try:
            when = time.mktime(time.strptime(sn.get("publishedAt", "")[:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
        except ValueError:
            continue
        if sn.get("title") == title and when > since - 300:
            return str((sn.get("resourceId") or {}).get("videoId") or "")
    return ""


def upload(video: Path, *, title: str, description: str, tags: list[str], category: str = "24", privacy: str = "private", kids: bool = False, synthetic: bool = False,
           language: str = "tr", progress=lambda p: None, stop=None) -> str:
    """Send one film; its id. ChannelError.unknown: it may have arrived."""
    video = Path(video)
    size = video.stat().st_size
    if privacy not in PRIVACY:
        raise ChannelError("Görünürlük belli değil")
    meta = {"snippet": {"title": title[:100], "description": description, "tags": tags, "categoryId": category, "defaultLanguage": language, "defaultAudioLanguage": language},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": bool(kids), "containsSyntheticMedia": bool(synthetic), "embeddable": True}}
    httpx = _http()
    try:
        r = httpx.post(UP + "videos", params={"uploadType": "resumable", "part": "snippet,status"}, json=meta, timeout=60,
                       headers={"Authorization": "Bearer " + _bearer(), "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})
    except ChannelError:
        raise
    except Exception as exc:
        raise ChannelError(f"YouTube'a ulaşılamadı ({type(exc).__name__})") from None
    if r.status_code >= 400:
        raise ChannelError(_why(r))
    where = r.headers.get("location", "")
    host = urllib.parse.urlsplit(where)
    if host.scheme != "https" or not (host.hostname or "").endswith(".googleapis.com"):
        raise ChannelError("YouTube yükleme adresi vermedi")
    at, failed = 0, 0
    with video.open("rb") as f:
        while True:
            if stop is not None and stop.is_set():
                raise ChannelError("Yüklemeyi durdurdun")
            f.seek(at)
            part = f.read(PIECE)
            last = at + len(part) >= size
            try:
                r = httpx.put(where, content=part, timeout=300, headers={"Content-Range": f"bytes {at}-{at + len(part) - 1}/{size}"}) if failed == 0 \
                    else httpx.put(where, content=b"", timeout=60, headers={"Content-Range": f"bytes */{size}"})        # how much did arrive?
                code = r.status_code
            except Exception as exc:
                code, r = 0, None
                print(f"[YouTube] parça gitmedi: {type(exc).__name__}")
            if code in (200, 201):
                vid = str(r.json().get("id") or "")
                if not vid:
                    raise ChannelError("YouTube videonun numarasını vermedi", unknown=True)
                progress(1.0)
                return vid
            if code == 308:
                got = r.headers.get("range", "")
                at = int(got.rsplit("-", 1)[1]) + 1 if "-" in got else 0
                failed = 0
                progress(at / size)
                continue
            if code and code < 500 and code not in (408, 429):
                raise ChannelError(_why(r), unknown=last)
            failed += 1
            if failed > 5:
                raise ChannelError("Bağlantı düzelmedi, yükleme yarıda kaldı", unknown=last)
            time.sleep(min(60, 2 ** failed))


def cover(video_id: str, picture: Path) -> None:
    _call("POST", "thumbnails/set", base=UP, params={"videoId": video_id}, content=Path(picture).read_bytes(), headers={"Content-Type": "image/jpeg"}, timeout=90)


def state(video_id: str) -> dict:
    """What YouTube itself says about the film now: {privacy, upload, why}. {} when it is not there."""
    rows = _call("GET", "videos", params={"part": "status", "id": video_id}).get("items") or []
    s = rows[0].get("status") or {} if rows else {}
    return {"privacy": s.get("privacyStatus", ""), "upload": s.get("uploadStatus", ""), "why": s.get("rejectionReason") or s.get("failureReason") or ""} if s else {}


def set_privacy(video_id: str, privacy: str) -> str:
    rows = _call("GET", "videos", params={"part": "status", "id": video_id}).get("items") or []
    if not rows:
        raise ChannelError("Video kanalda bulunamadı")
    old = rows[0]["status"]
    _call("PUT", "videos", params={"part": "status"}, body={"id": video_id, "status": {**{k: old[k] for k in ("embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids") if k in old}, "privacyStatus": privacy}})
    return state(video_id).get("privacy", "")


# ── follow ──────────────────────────────────────────────────────────────────
def _i(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def stats(count: int = 25) -> dict:
    """{"channel", "subscribers", "views", "videos": [{id, title, views, likes, comments, privacy, at}]}, newest first."""
    rows = _call("GET", "channels", params={"part": "snippet,statistics,contentDetails", "mine": "true"}).get("items") or []
    if not rows:
        raise ChannelError("Kanal okunamadı")
    ch = rows[0]
    items = _call("GET", "playlistItems", params={"part": "contentDetails", "playlistId": ch["contentDetails"]["relatedPlaylists"]["uploads"], "maxResults": min(50, count)}).get("items") or []
    ids = [i["contentDetails"]["videoId"] for i in items]
    films = _call("GET", "videos", params={"part": "snippet,statistics,status", "id": ",".join(ids)}).get("items") or [] if ids else []
    s = ch.get("statistics") or {}
    return {"channel": ch["snippet"]["title"], "subscribers": None if s.get("hiddenSubscriberCount") else _i(s.get("subscriberCount")), "views": _i(s.get("viewCount")),
            "videos": [{"id": v["id"], "title": v["snippet"]["title"], "views": _i((v.get("statistics") or {}).get("viewCount")), "likes": _i((v.get("statistics") or {}).get("likeCount")),
                        "comments": _i((v.get("statistics") or {}).get("commentCount")), "privacy": (v.get("status") or {}).get("privacyStatus", ""), "at": v["snippet"].get("publishedAt", "")[:10]} for v in films]}


def goal(today: str = "") -> dict:
    """How far it is to a share of the ads. The rule for new channels doubles on 1 February 2027 (Google's announcement of 2026)."""
    today = today or time.strftime("%Y-%m-%d")
    new = today >= "2027-02-01"
    out = {"subscribers": 1000, "hours": 8000 if new else 4000, "shorts": 20_000_000 if new else 10_000_000, "watched": None}
    start = time.strftime("%Y-%m-%d", time.localtime(time.time() - 365 * 86400))
    try:
        got = _call("GET", "reports", base="https://youtubeanalytics.googleapis.com/v2/", params={"ids": "channel==MINE", "startDate": start, "endDate": today, "metrics": "estimatedMinutesWatched", "dimensions": "creatorContentType"})
        minutes = {str(r[0]).replace("_", "").lower(): float(r[1]) for r in got.get("rows") or []}
        out["watched"] = round((minutes.get("videoondemand", 0) + minutes.get("livestream", 0)) / 60, 1)
    except (ChannelError, ValueError, TypeError, IndexError) as exc:
        print(f"[YouTube] izlenme süresi okunamadı: {exc}")
    return out


def comments(count: int = 15) -> list[dict]:
    rows = _call("GET", "commentThreads", params={"part": "snippet", "allThreadsRelatedToChannelId": _cfg().get("channel_id", ""), "maxResults": min(50, count), "order": "time", "textFormat": "plainText"}).get("items") or []
    out = []
    for r in rows:
        top = r["snippet"]["topLevelComment"]
        out.append({"id": top["id"], "who": top["snippet"].get("authorDisplayName", ""), "text": top["snippet"].get("textDisplay", "")[:500], "video": r["snippet"].get("videoId", ""), "answers": _i(r["snippet"].get("totalReplyCount"))})
    return out


def reply(comment_id: str, text: str) -> str:
    got = _call("POST", "comments", params={"part": "snippet"}, body={"snippet": {"parentId": comment_id, "textOriginal": text}})
    if not got.get("id"):
        raise ChannelError("YouTube cevabı onaylamadı", unknown=True)
    return got["id"]

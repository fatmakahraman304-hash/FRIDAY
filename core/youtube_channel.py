"""The user's YouTube channel, over Google's own YouTube Data API v3: sign in, upload, follow, answer.

Sign-in   the user's own Google client (console.cloud.google.com, free), in their browser, with PKCE and a door on 127.0.0.1 that
          is open only while they sign in. FRIDAY never sees the password; the key Google hands back lies with the other keys
          (memory/config_manager) and can be given back at any time (`forget`).
Channels  any number of them, each with its own key (`channels`, `use`). A job keeps the channel it began with (`on`), whatever is
          chosen on the screen meanwhile.
Upload    in pieces that go on where the line broke. A film whose end is not known is looked for on the channel first and never
          sent a second time blindly. What YouTube then says about it is read back: "yayında" is said only when it is.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import html
import json
import secrets
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from core.swallowed import note as _swallowed

NS = "youtube"
API = "https://www.googleapis.com/youtube/v3/"
UP = "https://www.googleapis.com/upload/youtube/v3/"
AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
REVOKE = "https://oauth2.googleapis.com/revoke"
SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
WATCHED = "https://www.googleapis.com/auth/yt-analytics.readonly"        # how long the films were watched; without it the rest works
EARNED = "https://www.googleapis.com/auth/yt-analytics-monetary.readonly"  # what the ads brought; only a channel that shares in them has it
PIECE = 8 * 1024 * 1024
PRIVACY = {"public": "herkese açık", "unlisted": "liste dışı", "private": "gizli"}
SETUP = ("1) console.cloud.google.com'da ücretsiz bir proje aç. 2) 'YouTube Data API v3' ile 'YouTube Analytics API'yi etkinleştir. 3) OAuth izin ekranını 'Harici' kur. Branding sayfasına ana sayfa olarak "
         "https://github.com/fatmakahraman304-hash/FRIDAY , gizlilik bağlantısı olarak https://github.com/fatmakahraman304-hash/FRIDAY/blob/main/GIZLILIK.md , yetkili alan olarak github.com yazıp kaydet; "
         "sonra Audience sayfasında YAYINLA (deneme durumunda kalırsa giriş 7 günde düşer). 4) Kimlik bilgileri → OAuth istemci kimliği → 'Masaüstü uygulaması' → JSON'u indir. "
         "5) 'YouTube'u bağla' de; İndirilenler'deki dosyayı kendim bulurum.")
_token = {"value": "", "until": 0.0, "for": ""}
_lock = threading.Lock()
_here = threading.local()                      # the channel this thread works for, when it is not the chosen one
_OWN = ("refresh_token", "channel", "channel_id", "uploads", "scopes")          # what belongs to a channel; the client belongs to the owner


class ChannelError(RuntimeError):
    """A sentence for the user. `unknown`: it may have happened all the same."""

    def __init__(self, text: str, unknown: bool = False):
        super().__init__(text)
        self.reason = getattr(text, "reason", "")                     # YouTube's own word for it, see REACH in core/youtube_fleet.py
        self.unknown = unknown


class Why(str):
    """A sentence that remembers Google's own word for the fault."""
    reason = ""


def _said(text: str, reason: str) -> Why:
    out = Why(text)
    out.reason = reason
    return out


class WrongChannel(ChannelError):
    """Leave was given for another channel than the one asked about; nothing was kept."""


def _http():
    import httpx
    return httpx


# ── the client and the sign-in ──────────────────────────────────────────────
def _cfg() -> dict:
    from memory.config_manager import get_plugin_config
    cfg = get_plugin_config(NS)
    pinned = getattr(_here, "id", "")
    if pinned and pinned != cfg.get("channel_id"):
        cfg = {**cfg, **dict.fromkeys(_OWN, ""), **_vault(cfg).get(pinned, {})}
    return cfg


def _keep(**values) -> None:
    from memory.config_manager import save_plugin_config
    save_plugin_config(NS, values)


def _vault(cfg: dict) -> dict[str, dict]:
    """Every channel with its key. A channel from before there could be several is in it too."""
    rows = {str(k): v for k, v in (cfg.get("channels") or {}).items() if isinstance(v, dict) and v.get("refresh_token")} if isinstance(cfg.get("channels"), dict) else {}
    if cfg.get("refresh_token") and cfg.get("channel_id") and cfg["channel_id"] not in rows:
        rows[cfg["channel_id"]] = {k: cfg.get(k, "") for k in _OWN}
    return rows


def channels() -> list[dict]:
    """[{id, name, chosen}], the chosen one first."""
    from memory.config_manager import get_plugin_config
    cfg = get_plugin_config(NS)
    return sorted(({"id": k, "name": str(v.get("channel") or k), "chosen": k == cfg.get("channel_id")} for k, v in _vault(cfg).items()), key=lambda c: (not c["chosen"], c["name"].casefold()))


def channel_id() -> str:
    return str(_cfg().get("channel_id") or "")


def find(said: str) -> dict | None:
    """The channel the owner names: its id, its name, or a part of the name that fits only one."""
    from core.action_risk import fold
    said = " ".join(fold(said or "").lstrip("@").split())
    rows = channels()
    exact = [c for c in rows if said and said in (fold(c["id"]), fold(c["name"]))]
    part = [c for c in rows if said and said in fold(c["name"])]
    return exact[0] if exact else part[0] if len(part) == 1 else None


def use(cid: str) -> str:
    """From now on this is the chosen channel; its name."""
    from memory.config_manager import get_plugin_config
    cfg = get_plugin_config(NS)
    rows = _vault(cfg)
    if cid not in rows:
        raise ChannelError("Bu kanal bağlı değil")
    _keep(channels=rows, **{k: rows[cid].get(k, "") for k in _OWN})
    return str(rows[cid].get("channel") or cid)


@contextlib.contextmanager
def on(cid: str):
    """This thread works for that channel until the end of the block. "" = the chosen one, as it is now."""
    from memory.config_manager import get_plugin_config
    cfg = get_plugin_config(NS)
    cid = cid or str(cfg.get("channel_id") or "")
    if cid and cid not in _vault(cfg):
        raise ChannelError("Bu işin kanalı artık bağlı değil")
    old, _here.id = getattr(_here, "id", ""), cid
    try:
        yield
    finally:
        _here.id = old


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
    _keep(client_id=cid, client_secret=secret, refresh_token="", channel="", channel_id="", uploads="", scopes="", channels={})


def has_client() -> bool:
    return bool(_cfg().get("client_id"))


def sign_in(open_page, wait: float = 300.0, *, expect: str = "", account: str = "", trouble=None) -> str:
    """Google's page in the user's browser; the channel's name when they agreed. Blocks: call it on a thread.

    expect: the id of the channel this is for; another one that is chosen by mistake is not taken. account: the Google address it belongs
    to. trouble: says why Google's page will never answer, so that nobody waits for it."""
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
        open_page(AUTH + "?" + urllib.parse.urlencode({"client_id": cfg["client_id"], "redirect_uri": back, "response_type": "code", "scope": f"{SCOPE} {WATCHED} {EARNED}", "state": state,
                                                       "code_challenge": challenge, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent" if account else "consent select_account", **({"login_hint": account} if account else {})}))
        end = time.monotonic() + wait
        while not answer and time.monotonic() < end:
            door.handle_request()
            why = "" if answer or trouble is None else trouble()
            if why:
                raise ChannelError(why)
    if not answer:
        raise ChannelError("Google sayfasında onay gelmedi, süre doldu. Sayfada '403 access_denied' yazdıysa Google Cloud → Audience'ta uygulamayı yayınla; yoksa yeniden bağla")
    if not answer.get("code"):
        raise ChannelError("Google girişine izin verilmedi")
    got = _post_token({"grant_type": "authorization_code", "code": answer["code"], "redirect_uri": back, "code_verifier": verifier})
    if not got.get("refresh_token"):
        raise ChannelError("Google kalıcı giriş izni vermedi; bağlantıyı yeniden dene")
    if SCOPE not in str(got.get("scope") or SCOPE).split():
        raise ChannelError("YouTube iznini işaretlemeden devam edilmiş; yeniden bağlanırken kutuyu işaretle")
    _here.bearer = got["access_token"]
    try:
        rows = _call("GET", "channels", params={"part": "snippet,contentDetails", "mine": "true"}).get("items") or []
    finally:
        _here.bearer = ""
    if not rows:
        raise ChannelError("Bu Google hesabında YouTube kanalı yok; youtube.com'da bir kanal oluşturup yeniden bağla")
    if expect and rows[0]["id"] != expect:
        raise WrongChannel(f"Google sayfasında '{rows[0]['snippet']['title']}' kanalını seçtin; bu izin başka bir kanal içindi. Hiçbir ayarı değiştirmedim")
    new = {"refresh_token": got["refresh_token"], "channel": rows[0]["snippet"]["title"], "channel_id": rows[0]["id"], "uploads": rows[0]["contentDetails"]["relatedPlaylists"]["uploads"], "scopes": str(got.get("scope") or "")}
    _keep(channels={**_vault(_cfg()), new["channel_id"]: new}, **new)
    with _lock:
        _token.update(value="", until=0.0, **{"for": ""})
    return new["channel"]


def forget() -> None:
    """Sign out of the chosen channel: the key is given back to Google and removed here. Another connected one is chosen then."""
    cfg = _cfg()
    old, left = cfg.get("refresh_token"), {k: v for k, v in _vault(cfg).items() if k != cfg.get("channel_id")}
    if old:
        try:
            _http().post(REVOKE, data={"token": old}, timeout=15)
        except Exception as exc:                                      # offline: removed here all the same
            print(f"[YouTube] izin Google'da geri alınamadı: {type(exc).__name__}")
    _keep(channels=left, **(dict.fromkeys(_OWN, "") | (next(iter(left.values())) if left else {})))
    with _lock:
        _token.update(value="", until=0.0, **{"for": ""})


def gone(cid: str) -> bool:
    """Is this channel's public page no longer there? Not knowing is no."""
    try:
        r = _http().get(f"https://www.youtube.com/channel/{cid}", timeout=20, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "tr"})
    except Exception as exc:
        _swallowed(exc)
        return False
    return r.status_code == 404


def drop(cid: str) -> None:
    """A channel that is no more is no longer connected, whichever one is chosen and whichever this thread works for. Its key is not given
    back to Google: that could take the leave of another channel in the same account with it."""
    from memory.config_manager import get_plugin_config
    cfg = get_plugin_config(NS)
    rows = _vault(cfg)
    if rows.pop(cid, None) is None:
        return
    chosen = cfg.get("channel_id") if cfg.get("channel_id") in rows else next(iter(rows), "")
    _keep(channels=rows, **(dict.fromkeys(_OWN, "") | {k: rows.get(chosen, {}).get(k, "") for k in _OWN}))
    with _lock:
        _token.update(value="", until=0.0, **{"for": ""})


def _post_token(fields: dict) -> dict:
    cfg = _cfg()
    try:
        r = _http().post(TOKEN, data={"client_id": cfg.get("client_id", ""), "client_secret": cfg.get("client_secret", ""), **fields}, timeout=30)
        data = r.json()
    except Exception as exc:
        raise ChannelError(f"Google'a ulaşılamadı ({type(exc).__name__})") from None
    if r.status_code != 200 or not data.get("access_token"):
        if data.get("error") == "invalid_grant":
            raise ChannelError(_said("YouTube girişinin süresi dolmuş; 'YouTube'u bağla' de (izin ekranı 'deneme'deyse yayınla, yoksa her hafta düşer)", "invalid_grant"))
        raise ChannelError(_said(f"Google girişi kabul etmedi ({str(data.get('error') or r.status_code)[:60]})", str(data.get("error") or "")))
    return data


def _bearer(fresh: bool = False) -> str:
    if getattr(_here, "bearer", ""):                                  # in the middle of a sign-in
        return _here.bearer
    cfg = _cfg()
    old, mine = cfg.get("refresh_token"), str(cfg.get("channel_id") or "")
    with _lock:
        if not fresh and _token["value"] and time.time() < _token["until"] and _token["for"] == mine:
            return _token["value"]
    if not old:
        raise ChannelError("YouTube kanalı bağlı değil")
    got = _post_token({"grant_type": "refresh_token", "refresh_token": old})
    with _lock:
        _token.update(value=got["access_token"], until=time.time() + float(got.get("expires_in") or 3600) - 120, **{"for": mine})
        return got["access_token"]


_WHY = {
    "quotaExceeded": "YouTube'un bugünkü kullanım hakkı doldu; yarın yenilenir", "uploadLimitExceeded": "Kanalın bugünkü yükleme sınırı doldu",
    "youtubeSignupRequired": "Bu hesapta YouTube kanalı yok", "accessNotConfigured": "Google projesinde 'YouTube Data API v3' etkin değil",
    "commentsDisabled": "Bu videoda yorumlar kapalı", "invalidTitle": "YouTube başlığı kabul etmedi", "invalidDescription": "YouTube açıklamayı kabul etmedi",
    "invalidTags": "YouTube etiketleri kabul etmedi", "videoNotFound": "Video kanalda bulunamadı",
    "dailyLimitExceeded": "Google projesinin bugünkü kullanım hakkı doldu; yarın yenilenir", "rateLimitExceeded": "YouTube çok hızlı gittiğimizi söylüyor; biraz sonra yeniden denenir", "userRateLimitExceeded": "YouTube çok hızlı gittiğimizi söylüyor; biraz sonra yeniden denenir",
    "authenticatedUserAccountClosed": "Bu Google hesabı kapatılmış", "authenticatedUserAccountSuspended": "YouTube bu hesabı askıya almış; youtube.com'da hesabın durumuna bak", "accountClosed": "Bu kanal kapatılmış", "channelClosed": "Bu kanal kapatılmış", "channelSuspended": "YouTube bu kanalı askıya almış; Studio'da nedenine bak",
    "insufficientPermissions": "FRIDAY'in bu kanalda izni eksik; kanalı yeniden bağla ve bütün kutuları işaretle", "ACCESS_TOKEN_SCOPE_INSUFFICIENT": "FRIDAY'in bu kanalda izni eksik; kanalı yeniden bağla ve bütün kutuları işaretle",
    "forbidden": "YouTube bu kanalda bu işe izin vermiyor; Studio'da kanalın durumuna bak", "invalidPublishAt": "YouTube açılış saatini kabul etmedi", "invalidCategoryId": "YouTube video türünü kabul etmedi", "invalidVideoMetadata": "YouTube video bilgilerini kabul etmedi",
    "mediaBodyRequired": "Video dosyası boş gitti", "backendError": "YouTube şu an cevap veremiyor; biraz sonra yeniden denenir", "processingFailure": "YouTube şu an cevap veremiyor; biraz sonra yeniden denenir",
}


def _why(r) -> str:
    try:
        err = r.json().get("error") or {}
        reason = str((err.get("errors") or [{}])[0].get("reason") or "")
        said = str(err.get("message") or "")
    except (ValueError, AttributeError, IndexError):
        reason = said = ""
    return _said(_WHY.get(reason) or f"YouTube kabul etmedi ({r.status_code}{': ' + reason if reason else ''}{' — ' + said[:120] if said else ''})", reason)


def _call(method: str, path: str, *, params=None, body=None, content=None, headers=None, base: str = API, timeout: float = 40) -> dict:
    slow = 0
    turn = 0
    while turn < 2:
        try:
            r = _http().request(method, base + path, params=params, json=body, content=content, timeout=timeout, headers={"Authorization": "Bearer " + _bearer(turn > 0), **(headers or {})})
        except ChannelError:
            raise
        except Exception as exc:
            if method == "GET" and slow < 2:                           # reading may be tried again; a deed might have happened
                slow += 1
                time.sleep(slow * 1.5)
                continue
            raise ChannelError(f"YouTube'a ulaşılamadı ({type(exc).__name__})", unknown=method != "GET") from None
        if r.status_code >= 500 and method == "GET" and slow < 2:
            slow += 1
            time.sleep(slow * 1.5)
            continue
        if r.status_code == 401 and turn == 0:
            turn += 1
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


def upload(video: Path, *, title: str, description: str, tags: list[str], category: str = "24", privacy: str = "private", kids: bool = False, synthetic: bool = False, publish_at: str = "", paid: bool = False,
           language: str = "tr", progress=lambda p: None, stop=None) -> str:
    """Send one film; its id. ChannelError.unknown: it may have arrived."""
    video = Path(video)
    size = video.stat().st_size
    if privacy not in PRIVACY:
        raise ChannelError("Görünürlük belli değil")
    meta = {"snippet": {"title": title[:100], "description": description, "tags": tags, "categoryId": category, "defaultLanguage": language, "defaultAudioLanguage": language},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": bool(kids), "containsSyntheticMedia": bool(synthetic), "embeddable": True}}
    if paid:                                                          # YouTube shows "includes paid promotion"
        meta["paidProductPlacementDetails"] = {"hasPaidProductPlacement": True}
    if publish_at:                                                    # YouTube opens it by itself at that moment; until then it is private
        meta["status"].update(privacyStatus="private", publishAt=publish_at)
    httpx = _http()
    try:
        r = httpx.post(UP + "videos", params={"uploadType": "resumable", "part": ",".join(meta)}, json=meta, timeout=60,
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


def opens(video_id: str) -> str:
    """The moment a waiting film opens by itself, as YouTube holds it."""
    rows = _call("GET", "videos", params={"part": "status", "id": video_id}).get("items") or []
    return str((rows[0].get("status") or {}).get("publishAt") or "") if rows else ""


def set_privacy(video_id: str, privacy: str) -> str:
    rows = _call("GET", "videos", params={"part": "status", "id": video_id}).get("items") or []
    if not rows:
        raise ChannelError("Video kanalda bulunamadı")
    old = rows[0]["status"]
    _call("PUT", "videos", params={"part": "status"}, body={"id": video_id, "status": {**{k: old[k] for k in ("embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids") if k in old}, "privacyStatus": privacy}})
    return state(video_id).get("privacy", "")


# ── what is on the channel ──────────────────────────────────────────────────
def films(count: int = 200) -> list[dict]:
    """Everything on the channel, newest first, whoever made it: {id, title, views, likes, comments, privacy, at, seconds}."""
    from core.youtube_watch import _seconds
    ids, token = [], ""
    while len(ids) < count:
        got = _call("GET", "playlistItems", params={"part": "contentDetails", "playlistId": _cfg().get("uploads", ""), "maxResults": 50, **({"pageToken": token} if token else {})})
        ids += [i["contentDetails"]["videoId"] for i in got.get("items") or []]
        token = str(got.get("nextPageToken") or "")
        if not token:
            break
    out = []
    for a in range(0, min(len(ids), count), 50):
        for v in _call("GET", "videos", params={"part": "snippet,statistics,status,contentDetails", "id": ",".join(ids[a: a + 50])}).get("items") or []:
            n = v.get("statistics") or {}
            out.append({"id": v["id"], "title": v["snippet"]["title"], "views": _i(n.get("viewCount")), "likes": _i(n.get("likeCount")), "comments": _i(n.get("commentCount")), "privacy": (v.get("status") or {}).get("privacyStatus", ""),
                        "opens": (v.get("status") or {}).get("publishAt", ""), "at": v["snippet"].get("publishedAt", "")[:10], "seconds": _seconds((v.get("contentDetails") or {}).get("duration")), "tags": v["snippet"].get("tags") or [], "description": v["snippet"].get("description", "")})
    return out


def edit(video_id: str, *, title: str = "", description: str = "", tags: list[str] | None = None) -> dict:
    """Change only what is given; YouTube empties what is left out, so the rest is read first and sent back."""
    rows = _call("GET", "videos", params={"part": "snippet", "id": video_id}).get("items") or []
    if not rows:
        raise ChannelError("Video kanalda bulunamadı")
    old = rows[0]["snippet"]
    sn = {k: old[k] for k in ("title", "description", "tags", "categoryId", "defaultLanguage", "defaultAudioLanguage") if k in old}
    sn.update({k: v for k, v in (("title", title[:100]), ("description", description[:4900]), ("tags", tags)) if v})
    _call("PUT", "videos", params={"part": "snippet"}, body={"id": video_id, "snippet": sn})
    now = (_call("GET", "videos", params={"part": "snippet", "id": video_id}).get("items") or [{}])[0].get("snippet") or {}
    return {"title": now.get("title", ""), "description": now.get("description", ""), "tags": now.get("tags") or []}


def delete(video_id: str) -> bool:
    """Gone for good. True when YouTube no longer has it."""
    _call("DELETE", "videos", params={"id": video_id})
    return not _call("GET", "videos", params={"part": "status", "id": video_id}).get("items")


def playlists() -> list[dict]:
    rows = _call("GET", "playlists", params={"part": "snippet,contentDetails", "mine": "true", "maxResults": 50}).get("items") or []
    return [{"id": p["id"], "title": p["snippet"]["title"], "count": _i((p.get("contentDetails") or {}).get("itemCount"))} for p in rows]


def new_playlist(title: str, description: str = "", privacy: str = "public") -> str:
    got = _call("POST", "playlists", params={"part": "snippet,status"}, body={"snippet": {"title": title[:150], "description": description[:4900]}, "status": {"privacyStatus": privacy}})
    if not got.get("id"):
        raise ChannelError("YouTube listeyi onaylamadı", unknown=True)
    return got["id"]


def into_playlist(playlist: str, video_id: str) -> None:
    have = _call("GET", "playlistItems", params={"part": "id", "playlistId": playlist, "videoId": video_id}).get("items")
    if not have:
        _call("POST", "playlistItems", params={"part": "snippet"}, body={"snippet": {"playlistId": playlist, "resourceId": {"kind": "youtube#video", "videoId": video_id}}})


def branding() -> dict:
    rows = _call("GET", "channels", params={"part": "snippet,brandingSettings", "mine": "true"}).get("items") or []
    if not rows:
        raise ChannelError("Kanal okunamadı")
    c = (rows[0].get("brandingSettings") or {}).get("channel") or {}
    return {"id": rows[0]["id"], "title": rows[0]["snippet"]["title"], "handle": rows[0]["snippet"].get("customUrl", ""), "channel": c, "image": (rows[0].get("brandingSettings") or {}).get("image") or {}}


def dress(*, description: str = "", keywords: list[str] | None = None, country: str = "", banner: Path | None = None, trailer: str = "") -> list[str]:
    """About text, keywords, country, opening film and banner; what YouTube really took over, in words. Its name and round picture have no door here
    (core/youtube_open.py does them on the page)."""
    now, took = branding(), []
    c = {k: v for k, v in now["channel"].items() if k in ("description", "keywords", "country", "defaultLanguage", "unsubscribedTrailer", "trackingAnalyticsAccountId", "title")}
    c.setdefault("title", now["title"])
    wrote = bool(description or keywords or country or trailer)
    if wrote:
        words = " ".join(f'"{k}"' if " " in k else k for k in (keywords or []))[:490]
        c.update({k: v for k, v in (("description", description[:990]), ("keywords", words), ("country", country), ("unsubscribedTrailer", trailer)) if v})
        if c.get("country") == "TR":                                   # left out, YouTube calls the channel English
            c.setdefault("defaultLanguage", "tr")
        _call("PUT", "channels", params={"part": "brandingSettings"}, body={"id": now["id"], "brandingSettings": {"channel": c}})
    old = now["image"].get("bannerExternalUrl")
    new = lambda b: b["image"].get("bannerExternalUrl") not in (None, "", old)                                        # noqa: E731
    if banner:
        url = _call("POST", "channelBanners/insert", base=UP, content=Path(banner).read_bytes(), headers={"Content-Type": "image/jpeg" if Path(banner).suffix.lower() in (".jpg", ".jpeg") else "image/png"}, timeout=120).get("url")
        if not _seen_by_youtube(new, 12) and url:                      # Google's pages disagree on whether sending it is enough. The texts go along as they were meant, never as read a moment ago
            try:
                _call("PUT", "channels", params={"part": "brandingSettings"}, body={"id": now["id"], "brandingSettings": {"channel": c, "image": {"bannerExternalUrl": url}}})
            except ChannelError as exc:
                _swallowed(exc)
        _seen_by_youtube(new, 20)
    if wrote:
        asked = [(key, name) for key, name, want in (("description", "hakkında yazısı", description), ("keywords", "anahtar kelimeler", keywords), ("country", "ülke", country), ("unsubscribedTrailer", "tanıtım videosu", trailer)) if want]
        same = lambda b, key: " ".join(str(b["channel"].get(key) or "").split()) == " ".join(str(c[key]).split())      # noqa: E731
        _seen_by_youtube(lambda b: all(same(b, key) for key, _n in asked), 30)
        last = branding()
        took = [name for key, name in asked if same(last, key)]
    return took + (["banner"] if banner and new(branding()) else [])


def _seen_by_youtube(there, seconds: float) -> bool:
    """YouTube shows a change only after a while: looked at again until it does, or the time is over."""
    end = time.monotonic() + seconds
    while True:
        if there(branding()):
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(3)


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

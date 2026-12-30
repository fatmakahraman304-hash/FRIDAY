"""Gemini's own web page draws the picture, in the owner's Chrome, out of sight.

The user is signed in to several Google accounts in their Chrome. Google
numbers them in the address: gemini.google.com/u/0/app, /u/1/app, ... This
module types the request into one account's Gemini, waits for the picture and
takes it. When that account says its daily limit is reached, the account rests
until tomorrow and the next one is tried; when every account is resting the
caller (core/image_studio.py) falls back to the API and then the free painter.

The user accepted the risk that Google may restrict accounts used this way.
FRIDAY still behaves like a person: one request at a time, normal pages, and
a sign-in or CAPTCHA is never solved for them — the account is skipped and
the user is told, or the window comes forward when they ask ("Gemini'ye giriş").

The window is one of the owner's own Chrome (core/bg_chrome.py). What reads and
fills the page is the FRIDAY Köprüsü extension's own code; it tolerates English
and Turkish labels and reports clearly when the page changes shape.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed
from core import testing as _testing

import asyncio
import base64
import json
import re
import threading
import time
from pathlib import Path

from core.bg_chrome import BgWindow, PageError

HOME = "https://gemini.google.com"
BASE_DIR = Path(__file__).resolve().parent.parent
_STATE = BASE_DIR / "config" / "gemini_accounts.json"
MAX_ACCOUNTS = 10
REST_SECONDS = 20 * 3600          # a full account rests about a day
TIME_LIMIT = 240                  # seconds for one picture
_slock = threading.Lock()

# Words Gemini uses when an account cannot make more pictures today.
LIMIT_RE = re.compile(
    r"(reached|hit) (your|the) (daily )?(image )?(generation )?limit|limit (resets|will reset)|"
    r"can'?t (create|generate) (more )?images (right now|today)|try again (later|tomorrow)|"
    r"sınırına (ulaştınız|ulaştın)|limitinize ulaştınız|günlük sınır|daha sonra tekrar deneyin|"
    r"şu anda daha fazla (resim|görsel) oluşturamıyorum", re.I)
REFUSE_RE = re.compile(
    r"can'?t (help with|create) (that|this) (image|request)|bu (görseli|resmi) oluşturamıyorum|"
    r"politikalarımız|against (my|our) (policies|guidelines)", re.I)

CODE_TIME_LIMIT = 420        # seconds for one long answer (a whole site or game)


# ----------------------------------------------------------- account state
def _load() -> dict:
    from core import statefile
    return statefile.read(_STATE, {}, {"enabled": statefile.Maybe(True), "accounts": statefile.Maybe([0]), "current": statefile.Maybe(0), "resting": statefile.Maybe({"*": 0.0})})


def _save(d: dict) -> None:
    from core import statefile
    statefile.write(_STATE, d)


def settings() -> dict:
    """{"enabled": bool, "accounts": [0, 1, ...], "current": i, "resting": {i: until}}"""
    with _slock:
        d = _load()
    d.setdefault("enabled", True)
    acc = [int(a) for a in d.get("accounts") or [0] if str(a).isdigit() and 0 <= int(a) < MAX_ACCOUNTS]
    d["accounts"] = sorted(set(acc)) or [0]
    d.setdefault("current", d["accounts"][0])
    d["resting"] = {str(k): float(v) for k, v in (d.get("resting") or {}).items()}
    return d


def set_accounts(accounts: list[int]) -> dict:
    with _slock:
        d = _load()
        d["accounts"] = sorted({int(a) for a in accounts if 0 <= int(a) < MAX_ACCOUNTS}) or [0]
        if d.get("current") not in d["accounts"]:
            d["current"] = d["accounts"][0]
        _save(d)
    return settings()


def set_enabled(on: bool) -> None:
    with _slock:
        d = _load()
        d["enabled"] = bool(on)
        _save(d)


def rest(account: int, seconds: float = REST_SECONDS) -> None:
    with _slock:
        d = _load()
        r = d.get("resting") or {}
        r[str(int(account))] = time.time() + seconds
        d["resting"] = r
        _save(d)


def _mark_current(account: int) -> None:
    with _slock:
        d = _load()
        d["current"] = int(account)
        r = d.get("resting") or {}
        r.pop(str(int(account)), None)
        d["resting"] = r
        _save(d)


def order(now: float | None = None) -> list[int]:
    """Accounts to try, starting at the current one, without resting ones."""
    s = settings()
    now = time.time() if now is None else now
    acc = s["accounts"]
    start = acc.index(s["current"]) if s["current"] in acc else 0
    turn = acc[start:] + acc[:start]
    return [a for a in turn if s["resting"].get(str(a), 0) <= now]


def summary() -> str:
    s = settings()
    now = time.time()
    parts = []
    for a in s["accounts"]:
        until = s["resting"].get(str(a), 0)
        if until > now:
            parts.append(f"hesap {a + 1}: limit doldu, {int((until - now) // 3600) + 1} saat sonra")
        else:
            parts.append(f"hesap {a + 1}: hazır" + (" (sıradaki)" if a == s["current"] else ""))
    head = "Gemini web açık" if s["enabled"] else "Gemini web kapalı"
    return head + " · " + "; ".join(parts)


def account_url(account: int) -> str:
    return f"{HOME}/u/{int(account)}/app"


LATE_IMAGE_SECONDS = 25
NUDGE_NEW = "Lütfen bunu yazıyla anlatma: resmi şimdi görsel olarak oluştur (Generate the image now, as a picture)."
NUDGE_EDIT = "Lütfen yazıyla anlatma: düzenlenmiş resmi şimdi görsel olarak ver (Return the edited picture now)."


class TextOnly(PageError):
    """Gemini answered a picture request with words only."""


class Unavailable(PageError):
    """This account cannot draw now (limit, sign-in); try the next one."""


class GeminiWeb(BgWindow):
    name = "gemini-web"
    job = "gemini"
    _instance: "GeminiWeb | None" = None
    _ilock = threading.Lock()

    @classmethod
    def get(cls) -> "GeminiWeb":
        with cls._ilock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def __init__(self, bridge=None, home: str = HOME):
        super().__init__(bridge)
        self.home = home

    def url_for(self, account: int) -> str:
        return f"{self.home}/u/{int(account)}/app"

    async def state(self) -> dict:
        try:
            return await self.ask("state", 20) or {}
        except Exception as e:
            _swallowed(e)
            return {}

    async def _goto(self, url: str) -> None:
        await self.ensure()
        await self.ask("open", 60, url=url)

    async def _fresh_window(self) -> None:
        """On Windows a window can stay stuck on the page it had: FRIDAY's own window is closed, the next one is new."""
        try:
            await self.ask("close", 10)
        except Exception as e:
            _swallowed(e)

    async def _settle(self, account: int) -> tuple[dict, bool]:
        """(what the page shows, is it this account's page). The last account's page can still be there for a moment."""
        st: dict = {}
        for i in range(30):
            st = await self.state()
            at = re.search(r"/u/(\d+)/", st.get("url", ""))
            mine = bool(st.get("url")) and (int(at.group(1)) if at else 0) == int(account)
            if st.get("login") or st.get("captcha") or (st.get("editor") and (mine or i >= 12)):
                return st, mine
            await asyncio.sleep(0.5)
        return st, False

    async def _open(self, account: int) -> dict:
        for again in range(2):                               # a page that did not come is asked for once more
            if again:
                await self._fresh_window()
            await self._goto(self.url_for(account))
            st, mine = await self._settle(account)
            if mine or st.get("login") or st.get("captcha"):
                break
        url = st.get("url", "")
        if not url:
            raise Unavailable(f"hesap {account + 1} sayfası açılmadı")
        # Google sends an account number it does not know back to /u/0 (or sign-in).
        if account and f"/u/{account}/" not in url and "accounts.google" not in url:
            raise Unavailable(f"hesap {account + 1} bu Chrome'da oturum açmamış")
        if st.get("login"):
            raise Unavailable(f"hesap {account + 1} için Google girişi gerekiyor")
        if st.get("captcha"):
            raise Unavailable(f"hesap {account + 1} doğrulama (CAPTCHA) istiyor")
        if not st.get("editor"):
            raise PageError("Gemini sayfasında yazı kutusunu bulamadım (sayfa değişmiş olabilir).")
        return st

    async def _attach(self, path: str) -> None:
        import mimetypes
        p = Path(path)
        data = p.read_bytes()
        if len(data) > 20 * 1024 * 1024:
            raise PageError("Resim Gemini'ye yüklemek için çok büyük (20 MB'tan büyük).")
        mime = mimetypes.guess_type(p.name)[0] or "image/png"
        got = await self.ask("attach", 30, name=p.name, mime=mime, data=base64.b64encode(data).decode()) or {}
        if not got.get("ok"):
            raise PageError("Resmi Gemini'ye veremedim (yazı kutusu bulunamadı).")
        for _ in range(20):                          # wait until the preview shows the upload
            await asyncio.sleep(0.5)
            try:
                if await self.ask("attached", 10):
                    return
            except Exception as e:
                _swallowed(e)
        raise PageError("Gemini resmi kabul etmedi (yükleme önizlemesi görünmedi).")

    async def _ask(self, text: str, src: str | None) -> None:
        if src:
            await self._attach(src)
            await asyncio.sleep(1.0)
        got = await self.ask("type", 20, text=text) or {}
        if not got.get("ok"):
            raise PageError("Gemini'nin yazı kutusuna yazamadım: " + str(got.get("why") or ""))
        await asyncio.sleep(0.4)
        sent = await self.ask("send", 40)
        if self._stayed(sent) and sent.get("hidden") and not self.visible:
            # A page that is not drawn may never light its button: the window comes up for a moment, and goes away again
            await self.show()
            try:
                await asyncio.sleep(1.5)
                sent = await self.ask("send", 40)
            finally:
                await self.hide()
        if self._stayed(sent):
            raise PageError("Gemini'ye istek gönderilemedi: " + str(sent.get("why") or "sayfa düğmeyi almadı"))

    async def _wait(self, before: int, deadline: float) -> dict:
        seen_work = False
        while time.monotonic() < deadline:
            await asyncio.sleep(1.0)
            st = await self.state()
            if st.get("responses", 0) <= before:
                continue
            if st.get("stop"):
                seen_work = True
                continue
            text = st.get("text", "")
            if LIMIT_RE.search(text):
                raise Unavailable("limit")
            if st.get("imgs"):
                await asyncio.sleep(1.0)          # let the full-size picture settle
                return await self.state()
            if REFUSE_RE.search(text):
                raise PageError("Gemini bu resmi çizmeyi reddetti; isteği başka türlü anlatır mısın?")
            if seen_work or text.strip():
                # words first: Gemini's picture model often writes a line and adds the picture seconds later
                for _ in range(LATE_IMAGE_SECONDS):
                    await asyncio.sleep(1.0)
                    st = await self.state()
                    if st.get("imgs"):
                        await asyncio.sleep(1.0)
                        return await self.state()
                if LIMIT_RE.search(st.get("text", "")):
                    raise Unavailable("limit")
                raise TextOnly(st.get("text", "")[:200])
        raise PageError("Gemini zamanında resim vermedi.")

    async def draw_one(self, account: int, prompt: str, src: str | None,
                       aspect: str = "") -> tuple[bytes, str]:
        st = await self._open(account)
        before = st.get("responses", 0)
        ask = ("Edit this image: " if src else "Generate an image: ") + prompt
        if aspect:
            ask += f" (aspect ratio {aspect})"
        await self._ask(ask, src)
        try:
            st = await self._wait(before, time.monotonic() + TIME_LIMIT)
        except TextOnly as first:
            # it answered in words: ask once more, in the same conversation, for the picture itself
            before = (await self.state()).get("responses", 0)
            await self._ask(NUDGE_EDIT if src else NUDGE_NEW, None)
            try:
                st = await self._wait(before, time.monotonic() + TIME_LIMIT)
            except TextOnly as second:
                raise PageError(f"Gemini iki kez resim yerine yazıyla cevap verdi: {str(second) or str(first)}") from None
        return await self.fetch_image(await self._picture_address(st))

    async def _picture_address(self, st: dict) -> str:
        """The drawn picture's real address — a lazily loaded picture gets it a moment after it appears."""
        for _ in range(15):
            good = [u for u in (st.get("imgs") or []) if re.match(r"^(https?:|blob:|data:image/)", str(u or ""))]
            if good:
                return good[-1]
            await asyncio.sleep(1.0)
            st = await self.state()
        raise PageError("Gemini resmi çizdi ama resmin adresi gelmedi (sayfa resmi yüklemedi).")

    @staticmethod
    def _stayed(sent) -> bool:
        """Seen not to go. (An older extension answers only yes or no, before it could know.)"""
        return isinstance(sent, dict) and not sent.get("sent", True)

    async def fetch_image(self, src: str) -> tuple[bytes, str]:
        got = await self.ask("fetch", 90, url=src) or {}
        if not got.get("data"):
            raise PageError("Gemini resmi çizdi ama dosyasını alamadım.")
        return base64.b64decode(got["data"]), got.get("mime") or "image/png"

    async def snapshot(self, why: str) -> str:
        try:
            from core.identity import pictures_home
            d = pictures_home() / "gemini-hata"
            d.mkdir(parents=True, exist_ok=True)
            st = await self.state()
            st["why"] = why
            p = d / f"{time.strftime('%Y%m%d-%H%M%S')}-kopru.json"
            p.write_text(json.dumps(st, ensure_ascii=False, indent=1), "utf-8")
            return str(p)
        except Exception as e:
            _swallowed(e)
            return ""

    # ── text / code answers (Web and Game Studio use these) ──
    async def answer(self) -> dict:
        try:
            return await self.ask("answer", 30) or {}
        except Exception as e:
            _swallowed(e)
            return {}

    async def _wait_answer(self, before: int, deadline: float) -> dict:
        """Wait until the new answer has stopped growing, then return it."""
        last_len, still = -1, 0.0
        while time.monotonic() < deadline:
            await asyncio.sleep(1.5)
            st = await self.state()
            if st.get("responses", 0) <= before:
                continue
            if LIMIT_RE.search(st.get("text", "")):
                raise Unavailable("limit")
            ans = await self.answer()
            size = len(ans.get("text", "")) + sum(len(c) for c in ans.get("codes", []))
            if st.get("stop") or size != last_len:
                last_len, still = size, 0.0
                continue
            still += 1.5
            if still >= 4.5 and size > 0:
                return ans
        raise PageError("Gemini cevabı zamanında bitirmedi.")

    async def ask_text_one(self, account: int, prompt: str, src: str | None = None) -> dict:
        st = await self._open(account)
        before = st.get("responses", 0)
        await self._ask(prompt, src)
        ans = await self._wait_answer(before, time.monotonic() + CODE_TIME_LIMIT)
        if ans.get("canvas") and not ans.get("codes"):
            raise PageError("Gemini kodu Canvas'ta açtı, sohbete yazmadı.")
        return ans

    async def ask_text(self, prompt: str, say=lambda t: None) -> dict:
        """{"text", "codes", "account"} from the first account that answers."""
        tried = []
        for account in order():
            try:
                ans = await self.ask_text_one(account, prompt)
                _mark_current(account)
                ans["account"] = account
                return ans
            except Unavailable as e:
                if str(e) == "limit":
                    rest(account)
                    tried.append(f"hesap {account + 1} limit doldu")
                    nxt = order()
                    if nxt:
                        say(f"Gemini hesap {account + 1} limiti doldu, hesap {nxt[0] + 1} ile devam ediyorum.")
                else:
                    rest(account, 3600)
                    tried.append(str(e))
        raise PageError("; ".join(tried) or "tüm Gemini hesaplarının limiti dolu")

    async def draw(self, prompt: str, src: str | None = None, aspect: str = "",
                   say=lambda t: None) -> tuple[bytes | None, str, str]:
        """(data, mime, note). data None = no account could draw; note says why."""
        tried = []
        for account in order():
            try:
                data, mime = await self.draw_one(account, prompt, src, aspect)
                _mark_current(account)
                return data, mime, f"gemini-web/u{account}"
            except Unavailable as e:
                if str(e) == "limit":
                    rest(account)
                    tried.append(f"hesap {account + 1} limit doldu")
                    nxt = order()
                    if nxt:
                        say(f"Gemini hesap {account + 1} limiti doldu, hesap {nxt[0] + 1} ile deniyorum.")
                else:
                    rest(account, 3600)            # not signed in: ask again in an hour
                    tried.append(str(e))
            except Exception as e:                   # a page that does not answer too: keep the evidence
                msg = str(e).splitlines()[0][:200] if str(e) else type(e).__name__
                shot = "" if self._given is not None else await self.snapshot(msg)
                raise PageError(msg + (f" (sayfanın durumu: {shot})" if shot else "")) from None
        why = "; ".join(tried) or "tüm Gemini hesaplarının limiti dolu"
        return None, "", why

    async def scan(self) -> list[int]:
        """Which /u/N accounts are signed in here (stops at the first gap)."""
        found, seen = [], set()
        for a in range(MAX_ACCOUNTS):
            try:
                st = await self._open(a)
            except Unavailable:
                break
            who = (st.get("account") or "").lower()
            if who and who in seen:            # Google showed an account we already have
                break
            seen.add(who)
            found.append(a)
        return found


def ask_code(prompt: str, say=lambda t: None, timeout: float = 900) -> str:
    """Blocking, for core/web_studio.py: Gemini in the owner's own Chrome writes the
    page or game. Returns the answer with its code in a fence, or "" (never raises)
    when the bridge is not connected or no account could answer."""
    import os
    if _testing.running_tests() and not os.environ.get("FRIDAY_GEMINI_WEB_IN_TESTS"):
        return ""
    from core import chrome_bridge
    if not chrome_bridge.available() or not settings()["enabled"] or not order():
        return ""
    drv = GeminiWeb.get()
    if not drv.busy.acquire(timeout=timeout):
        return ""
    try:
        ans = drv.call(drv.ask_text(prompt, say), timeout)
        codes = ans.get("codes") or []
        html_codes = [c for c in codes if "<html" in c.lower() or "<!doctype" in c.lower()]
        body = max(html_codes or codes, key=len) if codes else ""
        print(f"[Gemini] kod yazdı: hesap {ans.get('account', 0) + 1}, {len(body)} karakter")
        return ("```html\n" + body + "\n```") if body else ans.get("text", "")
    except Exception as e:
        print(f"[Gemini] kod yazamadı: {str(e)[:200]}")
        say(f"Gemini kodu yazamadı ({str(e)[:120]}); FRIDAY'in kendi modeliyle devam ediyorum.")
        return ""
    finally:
        drv.busy.release()


def draw(prompt: str, src: str | None = None, aspect: str = "",
         say=lambda t: None, timeout: float = 900) -> tuple[bytes | None, str, str]:
    """Blocking entry for core/image_studio.py. Never raises."""
    import os
    if _testing.running_tests() and not os.environ.get("FRIDAY_GEMINI_WEB_IN_TESTS"):
        return None, "", ""            # tests never open a real Chrome by accident
    s = settings()
    if not s["enabled"]:
        return None, "", "Gemini web kapalı"
    if not order():
        return None, "", "tüm Gemini hesaplarının limiti dolu"
    from core import chrome_bridge
    why = chrome_bridge.ready()
    if why:
        return None, "", f"Gemini: {why}"
    drv = GeminiWeb.get()
    if not drv.busy.acquire(timeout=timeout):
        return None, "", "Gemini penceresi meşgul"
    try:
        return drv.call(drv.draw(prompt, src, aspect, say), timeout)
    except Exception as e:
        return None, "", f"Gemini web: {str(e)[:200]}"
    finally:
        drv.busy.release()

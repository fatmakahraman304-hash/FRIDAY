"""Arena (arena.ai) driven in the background, for actions/arena_studio.py.

FRIDAY does not make the picture, video or site itself here: Arena does. This
module types the request into Arena's own page, waits until Arena has finished,
collects what it produced (two answers, A and B, because Arena compares two
models) and hands the files back so the tool can put them on the HUD.

How it stays honest with the site
    * It uses Arena's normal web page in a real Chrome window with the user's
      own Arena sign-in, at the pace a person would — one request at a time.
    * It never solves or skips a CAPTCHA. When Arena asks for one, or asks the
      user to sign in, the window is brought to the front and the user does it;
      FRIDAY waits and carries on afterwards.

Threading
    Playwright's async API runs on one private event loop in one daemon thread.
    Callers (tool worker threads) use `ArenaDriver.submit(coro_fn)` and block
    on the returned future. No Qt here — the tool shows results via `player`.

What was learnt from Arena's page (Dec 2026) and is relied on
    * /image /video /code /text /search open the composer in that modality;
      the modality button's aria-label reads "Modality: Image" etc.
    * The composer is a TipTap/ProseMirror editor (`.ProseMirror`), Enter sends.
    * While a model is still working the composer has a stop button
      (aria-label "Üretimi durdur" / "Stop generation").
    * Each answer sits under a header "Asistan A"/"Seçenek A" (TR) or
      "Assistant A"/"Option A" (EN). Images are <img> from Arena's storage.
    * Vote buttons: "A daha iyi" / "İkisi de iyi" / "İkisi de kötü" /
      "B daha iyi" (EN "A is better", "Tie", "Both are bad", "B is better").
Everything that reads the page is written to tolerate those labels changing
language, and to report clearly rather than hang when they change shape.
"""
from __future__ import annotations

import asyncio
import re
import threading
import time
from concurrent.futures import Future
from pathlib import Path

ARENA = "https://arena.ai"

KINDS = {
    #  kind     path       modality word in aria-label   menu labels (tr, en)       time limit (s)
    "image":  ("image",  "image",  ("Resim", "Image"),                     300),
    "video":  ("video",  "video",  ("Video",),                             900),
    "web":    ("code",   "code",   ("Kod", "Code"),                        1500),
    "text":   ("text",   "text",   ("Metin", "Text"),                      300),
    "search": ("search", "search", ("Web Araması", "Search", "Web Search"), 300),
}

PROFILE = Path.home() / ".aether_profiles" / "arena"
OUT_DIR = Path.home() / "Pictures" / "FRIDAY" / "Arena"

_STOP_RE = r"durdur|stop"
_VOTE = {     # Arena words these differently from page to page ("A daha iyi(dir)")
    "a":    (r"^\s*A daha iyi", r"^\s*A is better", r"^\s*Left is better"),
    "b":    (r"^\s*B daha iyi", r"^\s*B is better", r"^\s*Right is better"),
    "tie":  (r"^\s*İkisi de iyi", r"^\s*Tie", r"^\s*Both are good"),
    "bad":  (r"^\s*İkisi de kötü", r"^\s*Both are bad"),
}
_JS_EAGER = "() => document.querySelectorAll('img[loading=lazy]').forEach(i => i.loading = 'eager')"

# --------------------------------------------------------------------- page JS
_JS_STATE = r"""
() => {
  const vis = e => { const r = e.getBoundingClientRect();
                     return r.width > 40 && r.height > 40 &&
                            getComputedStyle(e).visibility !== 'hidden'; };
  const pm = document.querySelector('.ProseMirror');
  let composer = pm; for (let i = 0; i < 6 && composer; i++) composer = composer.parentElement;
  const stop = !!(composer && [...composer.querySelectorAll('button')]
      .some(b => /durdur|stop/i.test(b.getAttribute('aria-label') || '')));
  const captcha = [...document.querySelectorAll('iframe')].some(f =>
      /recaptcha\/.*bframe|challenges\.cloudflare|hcaptcha/.test(f.src || '') && vis(f));
  const dialogs = [...document.querySelectorAll('[role=dialog],[role=alertdialog]')]
      .filter(vis).map(d => (d.innerText || '').slice(0, 300)).join(' | ');
  const login = /sign in|log in|giriş yap|oturum aç|continue with|ile devam|create an account|hesap oluştur/i
      .test(dialogs);
  const limit = /rate limit|too many|limit reached|sınır|daily limit|günlük/i.test(dialogs);
  const busy = [...document.querySelectorAll('main *, body *')].some(e =>
      e.childElementCount === 0 && /^(Görüntü oluşturuluyor|Oluşturuluyor|Generating|Video oluşturuluyor)/
      .test((e.innerText || '').trim()));
  return { stop, captcha, login, limit, busy, dialogs, url: location.pathname };
}
"""

_JS_ANSWERS = r"""
() => {
  const re = /^(Asistan|Assistant|Seçenek|Option|Model)\s*([AB])$/;
  const heads = [...document.querySelectorAll('span,div,p,h2,h3,h4')]
      .filter(e => e.childElementCount === 0 && re.test((e.innerText || '').trim()));
  const out = {};
  for (const h of heads) {
    const letter = re.exec(h.innerText.trim())[2];
    const others = heads.filter(o => o !== h);
    // The answer card: the largest box around this header that holds no other
    // header.
    let n = h, card = null;
    for (let i = 0; i < 14 && n.parentElement; i++) {
      n = n.parentElement;
      if (others.some(o => n.contains(o))) break;
      card = n;
    }
    if (!card) continue;
    const text = (card.innerText || '').replace(h.innerText, '').trim();
    // Arena's pictures are loading="lazy"; in a minimised window they may not
    // have decoded yet, so their laid-out size counts as much as their pixels.
    const imgs = [...card.querySelectorAll('img')]
        .filter(i => /^https?:/.test(i.src) &&
                     (i.naturalWidth >= 200 || i.getBoundingClientRect().width >= 150))
        .map(i => i.src);
    const vids = [...card.querySelectorAll('video')]
        .map(v => v.currentSrc || v.src || (v.querySelector('source') || {}).src || '')
        .filter(s => /^https?:/.test(s));
    // A real answer has media or real text; the preview tab's copy of the
    // header has neither. Later in the page = newer turn, so the last real one wins.
    const real = imgs.length + vids.length > 0 || text.length > 150;
    if (out[letter] && out[letter]._real && !real) continue;
    out[letter] = { text, imgs, vids, _real: real };
  }
  return out;
}
"""

_JS_PREVIEW = r"""
() => [...document.querySelectorAll('iframe')]
  .filter(f => /^https?:/.test(f.src || '') && !/recaptcha|google\.com|cloudflare/.test(f.src))
  .filter(f => { const r = f.getBoundingClientRect(); return r.width > 200 && r.height > 150; })
  .map(f => f.src)
"""


class ArenaError(RuntimeError):
    """A sentence for the user, already in Turkish."""


class ArenaDriver:
    """One Chrome window on Arena, owned by one background thread."""

    _instance: "ArenaDriver | None" = None
    _ilock = threading.Lock()

    @classmethod
    def get(cls) -> "ArenaDriver":
        with cls._ilock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def __init__(self):
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever,
                                        name="arena-driver", daemon=True)
        self._thread.start()
        self._pw = None
        self._ctx = None
        self._page = None
        self._cdp = None
        self._window_id = None
        self.visible = False
        self.last: dict = {}          # result of the last finished job
        self.busy = threading.Lock()  # one job at a time

    # ------------------------------------------------------------ threading
    def submit(self, coro) -> Future:
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    def call(self, coro, timeout: float):
        return self.submit(coro).result(timeout)

    # ------------------------------------------------------------- browser
    async def _ensure(self):
        if self._ctx is not None:
            try:
                if self._page and not self._page.is_closed():
                    return
            except Exception:
                pass
        try:
            from playwright.async_api import async_playwright
        except ImportError as e:
            raise ArenaError("Arena için playwright gerekiyor: pip install playwright") from e
        if self._pw is None:
            self._pw = await async_playwright().start()
        PROFILE.mkdir(parents=True, exist_ok=True)
        args = [
            "--no-first-run", "--no-default-browser-check",
            "--disable-blink-features=AutomationControlled",
            # The window lives minimised; without these Chrome would slow the
            # page down as "not visible" and Arena's live updates would stall.
            "--disable-backgrounding-occluded-windows",
            "--disable-renderer-backgrounding",
            "--disable-background-timer-throttling",
            "--window-size=1440,900",
        ]
        kw = dict(headless=False, no_viewport=True, args=args, accept_downloads=True,
                  chromium_sandbox=True, timeout=30_000)
        if self._ctx is None:
            try:
                # The user uses Chrome; prefer the installed one over Playwright's.
                self._ctx = await self._pw.chromium.launch_persistent_context(
                    str(PROFILE), channel="chrome", **kw)
            except Exception as first:
                try:
                    self._ctx = await self._pw.chromium.launch_persistent_context(str(PROFILE), **kw)
                except Exception as second:
                    raise ArenaError(f"Arena için Chrome açılamadı: {second or first}") from second
            self._ctx.on("close", lambda *_: self._forget())
        pages = self._ctx.pages
        self._page = pages[0] if pages else await self._ctx.new_page()
        try:
            self._cdp = await self._ctx.new_cdp_session(self._page)
            info = await self._cdp.send("Browser.getWindowForTarget")
            self._window_id = info.get("windowId")
        except Exception:
            self._cdp = None
            self._window_id = None
        await self._hide()

    def _forget(self):
        self._ctx = None
        self._page = None
        self._cdp = None
        self._window_id = None
        self.visible = False

    async def _bounds(self, state: str):
        if self._cdp and self._window_id is not None:
            try:
                await self._cdp.send("Browser.setWindowBounds", {
                    "windowId": self._window_id, "bounds": {"windowState": state}})
                return True
            except Exception:
                return False
        return False

    async def _hide(self):
        await self._bounds("minimized")
        self.visible = False

    async def _show(self):
        await self._bounds("normal")
        try:
            await self._page.bring_to_front()
        except Exception:
            pass
        self.visible = True

    async def show_window(self, url: str = ""):
        await self._ensure()
        if url:
            await self._page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await self._show()

    async def hide_window(self):
        if self._ctx is not None:
            await self._hide()

    async def close(self):
        try:
            if self._ctx is not None:
                await self._ctx.close()
        finally:
            self._forget()

    # ------------------------------------------------------------ the job
    async def _state(self) -> dict:
        try:
            return await self._page.evaluate(_JS_STATE)
        except Exception:
            return {}

    async def _attention(self, say, why: str, deadline: float) -> None:
        """Bring Arena forward and wait until the user has dealt with it."""
        await self._show()
        say(why)
        while time.monotonic() < deadline:
            await asyncio.sleep(2)
            st = await self._state()
            if not (st.get("captcha") or st.get("login")):
                await asyncio.sleep(1.5)
                await self._hide()
                say("Teşekkürler, Arena'ya devam ediyorum.")
                return
        raise ArenaError("Arena'daki doğrulama/giriş tamamlanmadı, isteği bıraktım.")

    async def _select_modality(self, kind: str):
        path, word, labels, _ = KINDS[kind]
        btn = self._page.locator('button[aria-label^="Modality"]').first
        try:
            label = (await btn.get_attribute("aria-label", timeout=8000)) or ""
        except Exception:
            label = ""
        if word in label.lower():
            return
        try:
            await btn.click(timeout=5000)
            for name in labels:
                item = self._page.locator('[role=dialog] button').filter(
                    has=self._page.locator("p", has_text=re.compile(rf"^{re.escape(name)}$")))
                if await item.count():
                    await item.first.click(timeout=5000)
                    return
        except Exception:
            pass
        # Not fatal: the URL already asked for this modality.

    async def run(self, kind: str, prompt: str, say) -> dict:
        """Send one request and wait for Arena to finish. Returns raw answers."""
        if kind not in KINDS:
            raise ArenaError(f"Arena'da '{kind}' diye bir bölüm yok.")
        path, word, labels, limit = KINDS[kind]
        await self._ensure()
        page = self._page
        await page.goto(f"{ARENA}/{path}", wait_until="domcontentloaded", timeout=60_000)
        deadline = time.monotonic() + limit

        editor = page.locator(".ProseMirror").first
        try:
            await editor.wait_for(state="visible", timeout=30_000)
        except Exception:
            st = await self._state()
            if st.get("captcha") or st.get("login"):
                await self._attention(say, "Arena giriş ya da doğrulama istiyor. Pencereyi öne "
                                      "getirdim, bir kez halleder misin?", deadline)
                await editor.wait_for(state="visible", timeout=30_000)
            else:
                raise ArenaError("Arena'nın yazı kutusunu bulamadım; sayfa değişmiş olabilir.")
        await self._select_modality(kind)
        await editor.click()
        await page.keyboard.insert_text(prompt)
        await asyncio.sleep(0.4)
        await page.keyboard.press("Enter")

        # 1) wait for the conversation to start
        started = False
        while time.monotonic() < deadline:
            await asyncio.sleep(1.5)
            st = await self._state()
            if st.get("captcha") or st.get("login"):
                await self._attention(say, "Arena bir doğrulama ya da giriş istiyor. Pencereyi öne "
                                      "getirdim — sen tıklayınca devam edeceğim.", deadline)
                continue
            if st.get("limit"):
                raise ArenaError("Arena bir kullanım sınırına takıldığını söylüyor: "
                                 + (st.get("dialogs") or "")[:160])
            if "/c/" in (st.get("url") or "") or st.get("stop"):
                started = True
                break
        if not started:
            raise ArenaError("Arena isteği başlatmadı.")
        url = page.url

        # 2) wait for both answers to finish (stop button gone twice in a row)
        quiet = 0
        last_note = time.monotonic()
        while time.monotonic() < deadline:
            await asyncio.sleep(3)
            st = await self._state()
            if st.get("captcha") or st.get("login"):
                await self._attention(say, "Arena yine doğrulama istiyor, pencere önde.", deadline)
                continue
            if st.get("stop") or st.get("busy"):
                quiet = 0
                if time.monotonic() - last_note > 90:
                    last_note = time.monotonic()
                    say("Arena hâlâ çalışıyor…")
                continue
            quiet += 1
            if quiet >= 2 and (kind not in ("image", "video") or quiet >= 8
                               or await self._media_ready(kind)):
                break
        else:
            raise ArenaError("Arena zamanında bitiremedi; sonucu Arena penceresinde görebilirsin.")

        await self._settle(kind)
        answers = await page.evaluate(_JS_ANSWERS)
        previews = []
        if kind == "web":
            previews = await self._previews()
        return {"kind": kind, "prompt": prompt, "url": url,
                "answers": answers or {}, "previews": previews}

    async def _media_ready(self, kind: str) -> bool:
        """Both answers hold their picture / video (or the only one does)."""
        try:
            await self._page.evaluate(_JS_EAGER)
            ans = await self._page.evaluate(_JS_ANSWERS) or {}
        except Exception:
            return False
        key = "imgs" if kind == "image" else "vids"
        have = [a for a in ans.values() if a.get(key)]
        return bool(have) and len(have) == len(ans)

    async def _settle(self, kind: str):
        if kind in ("image", "video"):
            try:
                await self._page.evaluate(_JS_EAGER)
            except Exception:
                pass
            await asyncio.sleep(1.5)

    async def _previews(self) -> dict:
        """The live preview address of A and of B (Code Arena)."""
        page = self._page
        found = {}
        tabs = page.locator('[role=tab]')
        for letter in ("A", "B"):
            try:
                tab = tabs.filter(has_text=re.compile(rf"(^|\s){letter}(\s|$)"))
                if await tab.count():
                    await tab.first.click(timeout=4000)
                    await asyncio.sleep(2.5)
            except Exception:
                pass
            srcs = await page.evaluate(_JS_PREVIEW)
            if srcs:
                found[letter] = srcs[0]
        return found

    async def download(self, url: str, dest: Path) -> Path:
        """Fetch a result with the page's own sign-in (Arena's storage links)."""
        await self._ensure()
        resp = await self._ctx.request.get(url, timeout=120_000)
        if not resp.ok:
            raise ArenaError(f"Arena dosyası indirilemedi ({resp.status}).")
        body = await resp.body()
        if len(body) < 512:
            raise ArenaError("Arena boş bir dosya verdi.")
        ctype = (resp.headers or {}).get("content-type", "")
        ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp",
               "video/mp4": ".mp4", "video/webm": ".webm"}.get(ctype.split(";")[0].strip())
        if ext and dest.suffix != ext:
            dest = dest.with_suffix(ext)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        return dest

    async def screenshot_preview(self, dest: Path) -> Path | None:
        """A picture of the preview pane, for when no live address was found."""
        try:
            frame = self._page.locator("iframe").filter(
                has_not=self._page.locator("[src*=recaptcha]")).last
            dest.parent.mkdir(parents=True, exist_ok=True)
            await frame.screenshot(path=str(dest), timeout=10_000)
            return dest
        except Exception:
            return None

    async def vote(self, which: str) -> bool:
        await self._ensure()
        pats = _VOTE.get(which)
        if not pats:
            return False
        for pat in pats:
            btns = self._page.locator("button").filter(has_text=re.compile(pat))
            for i in range(await btns.count() - 1, -1, -1):   # newest turn last
                b = btns.nth(i)
                if await b.is_visible():
                    await b.click(timeout=5000)
                    return True
        return False

    async def follow_up(self, prompt: str, say, kind: str) -> dict:
        """Ask a follow-up in the same Arena conversation ("make it bluer")."""
        await self._ensure()
        page = self._page
        if "/c/" not in page.url:
            raise ArenaError("Devam ettirecek bir Arena sohbeti yok.")
        limit = KINDS.get(kind, KINDS["text"])[3]
        deadline = time.monotonic() + limit
        editor = page.locator(".ProseMirror").first
        await editor.click()
        await page.keyboard.insert_text(prompt)
        await asyncio.sleep(0.3)
        await page.keyboard.press("Enter")
        await asyncio.sleep(4)
        quiet = 0
        while time.monotonic() < deadline:
            await asyncio.sleep(3)
            st = await self._state()
            if st.get("captcha") or st.get("login"):
                await self._attention(say, "Arena doğrulama istiyor, pencere önde.", deadline)
                continue
            if st.get("stop") or st.get("busy"):
                quiet = 0
                continue
            quiet += 1
            if quiet >= 2 and (kind not in ("image", "video") or quiet >= 8
                               or await self._media_ready(kind)):
                break
        await self._settle(kind)
        answers = await page.evaluate(_JS_ANSWERS)
        previews = await self._previews() if kind == "web" else {}
        return {"kind": kind, "prompt": prompt, "url": page.url,
                "answers": answers or {}, "previews": previews}

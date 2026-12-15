"""A window of FRIDAY's own Chrome that works out of sight, driven by one thread.

Gemini image making (core/gemini_web.py) and anything else that has to use a
real web page in the background builds on this. The window belongs to the
same Chrome, profile and sign-ins as every other FRIDAY browser feature
(core/friday_chrome.py) but is a separate WINDOW, so hiding it never hides the
page the user is looking at.

Threading
    Playwright's async API runs on one private event loop in one daemon
    thread. Callers (tool worker threads) use `submit(coro)` / `call(coro, t)`.
    No Qt here.

Honesty with the site
    Normal pages, at a person's pace, one request at a time. A CAPTCHA or a
    sign-in is never solved or skipped: the window comes forward and the user
    does it (`attention`).

Tests hand in their own page with `use_page()` so the whole driver can run
against a local imitation without Chrome or the internet.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import asyncio
import threading
import time
from concurrent.futures import Future


class PageError(RuntimeError):
    """A sentence for the user, already in Turkish."""


class BgWindow:
    """One hidden Chrome window, owned by one background thread."""

    name = "bg-chrome"

    def __init__(self):
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever,
                                        name=self.name, daemon=True)
        self._thread.start()
        self._pw = None
        self._browser = None
        self._ctx = None
        self._page = None
        self._given = False           # a test handed the page in
        self.visible = False
        self.busy = threading.Lock()  # one job at a time

    # ------------------------------------------------------------ threading
    def submit(self, coro) -> Future:
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    def call(self, coro, timeout: float):
        return self.submit(coro).result(timeout)

    # ------------------------------------------------------------- browser
    def use_page(self, page, context=None) -> None:
        """Tests: drive this page instead of FRIDAY's Chrome."""
        self._page, self._ctx, self._given = page, context, True

    async def ensure(self):
        if self._given:
            return
        if self._browser is not None and not self._browser.is_connected():
            self._forget()
        if self._page is not None and not self._page.is_closed():
            return
        try:
            from playwright.async_api import async_playwright
        except ImportError as e:
            raise PageError("Bunun için playwright gerekiyor: pip install playwright") from e
        if self._pw is None:
            self._pw = await async_playwright().start()
        if self._browser is None:
            from core import friday_chrome
            try:
                self._browser, self._ctx = await friday_chrome.attach(self._pw)
            except Exception as e:
                raise PageError(f"FRIDAY'in Chrome'una bağlanamadım: {e}") from e
            self._browser.on("disconnected", lambda *_: self._forget())
        try:
            bcdp = await self._browser.new_browser_cdp_session()
            async with self._ctx.expect_page(timeout=15_000) as info:
                await bcdp.send("Target.createTarget",
                                {"url": "about:blank", "newWindow": True, "background": True})
            self._page = await info.value
        except Exception:
            self._page = await self._ctx.new_page()
        await self.hide()

    def _forget(self):
        self._browser = None
        self._ctx = None
        self._page = None
        self.visible = False

    @property
    def page(self):
        return self._page

    async def hide(self):
        if self._given or self._ctx is None or self._page is None:
            self.visible = False
            return
        from core import friday_chrome
        await friday_chrome.set_window(self._ctx, self._page, "hidden")
        self.visible = False

    async def show(self):
        if self._given or self._ctx is None or self._page is None:
            self.visible = True
            return
        from core import friday_chrome
        await friday_chrome.set_window(self._ctx, self._page, "shown")
        self.visible = True

    async def show_window(self, url: str = ""):
        await self.ensure()
        if url:
            await self._page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await self.show()

    async def close(self):
        """Close this window and let go; FRIDAY's Chrome stays open."""
        if self._given:
            return
        try:
            if self._page is not None and not self._page.is_closed():
                await self._page.close()
            if self._browser is not None:
                await self._browser.close()      # over CDP: disconnect only
        finally:
            self._forget()

    async def attention(self, say, why: str, still_needed, deadline: float,
                        resumed: str = "Teşekkürler, devam ediyorum.") -> None:
        """Bring the window forward and wait until `still_needed()` is False."""
        await self.show()
        say(why)
        while time.monotonic() < deadline:
            await asyncio.sleep(2)
            try:
                need = await still_needed()
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
                need = True
            if not need:
                await asyncio.sleep(1.5)
                await self.hide()
                say(resumed)
                return
        raise PageError("Pencerede beklenen giriş/doğrulama tamamlanmadı, isteği bıraktım.")

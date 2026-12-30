"""A window that works out of sight in the owner's own Chrome, for one job at a time.

Gemini's pictures (core/gemini_web.py) and YouTube's channel pages (core/youtube_open.py) build on this. The window is one of the
Chrome the owner uses every day, with the sites they are signed in to; FRIDAY has no Chrome of her own any more. Every step is a named
one that the FRIDAY Köprüsü extension carries out with its own code (core/chrome_bridge.py). When the extension is not there, the
owner is told how to connect it; no other browser is opened instead.

Threading: one private event loop in one daemon thread. Callers use `submit(coro)` / `call(coro, seconds)`. No Qt here.

A CAPTCHA or a sign-in is never solved or skipped: the window comes forward and the owner does it (`attention`).
"""
from __future__ import annotations

import asyncio
import threading
import time
from concurrent.futures import Future

from core.swallowed import note as _swallowed


class PageError(RuntimeError):
    """A sentence for the user, already in Turkish."""


class BgWindow:
    """One window in the owner's Chrome, owned by one background thread. `job` is the name the extension knows it by."""

    name = "bg-chrome"
    job = "bg-chrome"

    def __init__(self, bridge=None):
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, name=self.name, daemon=True)
        self._thread.start()
        self._given = bridge                   # a test hands its own in
        self.visible = False
        self.busy = threading.Lock()           # one job at a time

    # ------------------------------------------------------------ threading
    def submit(self, coro) -> Future:
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    def call(self, coro, timeout: float):
        return self.submit(coro).result(timeout)

    # -------------------------------------------------------------- window
    @property
    def bridge(self):
        if self._given is not None:
            return self._given
        from core import chrome_bridge
        return chrome_bridge.Bridge.get()

    async def ensure(self) -> None:
        """The owner's Chrome is there (opened when it was closed) and its extension answers; PageError with what to do otherwise."""
        if self._given is not None:
            return
        from core import chrome_bridge
        why = await asyncio.to_thread(chrome_bridge.ready)
        if why:
            raise PageError(why)

    async def ask(self, op: str, seconds: float = 20, **what):
        """One step of the extension in this window."""
        return await self.bridge.acall(op, seconds, job=self.job, **what)

    async def show(self) -> None:
        await self.ask("show", 10)
        self.visible = True

    async def hide(self) -> None:
        try:
            await self.ask("hide", 10)
        except Exception as exc:               # noqa: BLE001 - it is gone already
            _swallowed(exc)
        self.visible = False

    async def show_window(self, url: str) -> None:
        """This page in the window the owner has in front of him."""
        await self.ensure()
        await self.ask("open", 60, url=url, show=True)
        self.visible = True

    async def close(self) -> None:
        self.visible = False
        from core import chrome_bridge
        if self._given is None and not chrome_bridge.available():      # nothing can be open there, and nobody is woken to be told so
            return
        try:
            await self.ask("close", 10)
        except Exception as exc:               # noqa: BLE001 - Chrome was closed: so is the window
            _swallowed(exc)

    async def attention(self, say, why: str, still_needed, deadline: float,
                        resumed: str = "Teşekkürler, devam ediyorum.") -> None:
        """Bring the window forward and wait until `still_needed()` is False."""
        before = self.visible
        await self.show()
        say(why)
        while time.monotonic() < deadline:
            await asyncio.sleep(2)
            try:
                need = await still_needed()
            except Exception as exc:           # noqa: BLE001 - the page is just changing
                _swallowed(exc)
                need = True
            if not need:
                await asyncio.sleep(1.5)
                if not before:
                    await self.hide()
                say(resumed)
                return
        raise PageError("Pencerede beklenen giriş/doğrulama tamamlanmadı, isteği bıraktım.")

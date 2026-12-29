"""Arena's Code mode (arena.ai/code) designs websites and games, in the owner's own Chrome.

The owner asked for design work — websites, games, landing pages — to be done
by Arena, where two of the strongest models build the same request side by
side and each result runs live in Arena's own preview. FRIDAY:

  1. opens arena.ai/code in a window of its own in the owner's Chrome, through
     the FRIDAY Köprüsü extension (core/chrome_bridge.py) — their sign-in;
  2. types the request and sends it;
  3. waits until both models have finished;
  4. collects each answer's live preview address (A and B); Kod Ajanı
     (code_chat/arena.py) brings their files down and shows both;
  5. keeps the conversation's address, so "başlığı büyüt" continues the same
     conversation and both builds are changed.

Pictures stay with Gemini (core/gemini_web.py).

Honest with the site: one request at a time at a person's pace; a sign-in or a
CAPTCHA is never done for the owner — the window comes forward and FRIDAY waits.
The extension holds every step's code (arena_state, arena_type, arena_send,
arena_answers, arena_previews, arena_tab); FRIDAY only names them.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import threading
import time

ARENA = "https://arena.ai"
JOB = "arena"
TIME_LIMIT = 1500            # seconds: Code Arena builds take minutes
_lock = threading.Lock()


class ArenaError(RuntimeError):
    """A sentence for the user, in Turkish."""


def available() -> bool:
    try:
        from core import chrome_bridge
        b = chrome_bridge.Bridge._instance
        return bool(chrome_bridge.available() and b is not None and not chrome_bridge.outdated(b.version))
    except Exception as e:
        _swallowed(e)
        return False


class Arena:
    def __init__(self, bridge=None, home: str = ARENA, poll: float = 3.0, sleep=time.sleep):
        if bridge is None:
            from core import chrome_bridge
            bridge = chrome_bridge.Bridge.get()
        self.bridge = bridge
        self.home = home.rstrip("/")
        self.poll = poll
        self.sleep = sleep

    def call(self, op, timeout=30, **kw):
        return self.bridge.call(op, timeout, job=JOB, **kw)

    def state(self) -> dict:
        try:
            return self.call("arena_state", 20) or {}
        except Exception as e:
            _swallowed(e)
            return {}

    def _attention(self, say, why: str, deadline: float) -> None:
        try:
            self.call("show", 10)
        except Exception as e:
            _swallowed(e)
        say(why)
        while time.monotonic() < deadline:
            self.sleep(self.poll)
            st = self.state()
            if not (st.get("login") or st.get("captcha")) and st.get("editor"):
                say("Teşekkürler, Arena'da devam ediyorum.")
                try:
                    self.call("hide", 10)
                except Exception as e:
                    _swallowed(e)
                return
        raise ArenaError("Arena'da giriş/doğrulama tamamlanmadı; isteği bıraktım.")

    def run(self, prompt: str, *, conversation: str = "", say=lambda t: None, stage=lambda t: None) -> dict:
        """Send one request (a new build, or a change in `conversation`) and wait.
        Returns {"url": conversation address, "previews": {"A": url, "B": url}, "answers": {...}}."""
        deadline = time.monotonic() + TIME_LIMIT
        stage("Arena açılıyor")
        self.call("open", 60, url=conversation or f"{self.home}/code")
        st = {}
        for _ in range(40):
            st = self.state()
            if st.get("editor") or st.get("login") or st.get("captcha"):
                break
            self.sleep(0.5)
        if st.get("login") or st.get("captcha") or not st.get("editor"):
            if st.get("login") or st.get("captcha"):
                self._attention(say, "Arena giriş ya da doğrulama istiyor; Chrome'da Arena penceresini öne getirdim, "
                                     "bir kez halleder misin?", deadline)
            else:
                raise ArenaError("Arena'nın yazı kutusunu bulamadım; sayfa değişmiş olabilir.")
        typed = self.call("arena_type", 20, text=prompt) or {}
        if not typed.get("ok"):
            raise ArenaError("Arena'ya yazamadım: " + str(typed.get("why") or ""))
        self.sleep(0.4)
        self.call("arena_send", 20)
        stage("Arena'da iki model yapıyor")

        started = bool(conversation)
        while not started and time.monotonic() < deadline:
            self.sleep(1.5)
            st = self.state()
            if st.get("captcha") or st.get("login"):
                self._attention(say, "Arena bir doğrulama istiyor; pencere önde, sen tıklayınca devam ederim.",
                                deadline)
                continue
            if st.get("limit"):
                raise ArenaError("Arena bir kullanım sınırına takıldığını söylüyor: " + (st.get("dialogs") or "")[:160])
            if "/c/" in (st.get("url") or "") or st.get("stop"):
                started = True
        if not started:
            raise ArenaError("Arena isteği başlatmadı.")

        quiet, last_note, seen_work = 0, time.monotonic(), False
        while time.monotonic() < deadline:
            self.sleep(self.poll)
            st = self.state()
            if st.get("captcha") or st.get("login"):
                self._attention(say, "Arena yine doğrulama istiyor, pencere önde.", deadline)
                continue
            if st.get("stop") or st.get("busy"):
                quiet, seen_work = 0, True
                if time.monotonic() - last_note > 90:
                    last_note = time.monotonic()
                    say("Arena hâlâ yapıyor…")
                continue
            quiet += 1
            if quiet >= (2 if seen_work else 4):
                break
        else:
            raise ArenaError("Arena zamanında bitiremedi; sonucu Chrome'daki Arena penceresinde görebilirsin.")

        stage("önizlemeler alınıyor")
        url = st.get("href") or ""
        answers = self.call("arena_answers", 30) or {}
        previews = {}
        for letter in ("A", "B"):
            try:
                self.call("arena_tab", 15, letter=letter)
                self.sleep(2.5)
                srcs = self.call("arena_previews", 15) or []
                if srcs and srcs[0] not in previews.values():
                    previews[letter] = srcs[0]
            except Exception as e:
                _swallowed(e)
        if not previews:
            raise ArenaError("Arena bitti ama canlı önizleme bulunamadı; sonucu Chrome'daki Arena penceresinde gör.")
        try:
            self.call("hide", 10)
        except Exception as e:
            _swallowed(e)
        return {"url": url, "previews": previews, "answers": answers}


SITE = ("Design and build a premium, distinctive, fully responsive website for this request. Real, "
        "specific copy in the request's language (Turkish unless it says otherwise) — no lorem ipsum. "
        "Strong typography, generous spacing, a defined palette, subtle motion, working navigation and "
        "mobile menu.")
GAME = ("Build a complete, polished, PLAYABLE browser game for this request: title screen, the game, "
        "score / lives / levels, increasing difficulty, game over and restart, keyboard AND touch "
        "controls, juicy feedback (particles, screen shake, sounds made in code). Original — no real "
        "game's characters or names. Text in the request's language (Turkish unless it says otherwise).")
# A page made of plain files can be brought down and worked on in Kod Ajanı; one that needs a server cannot.
ALONE = " Use plain HTML, CSS and JavaScript files with an index.html, no framework, no build step and no server."


def asked(request: str, kind: str = "site") -> str:
    return (GAME if kind == "game" else SITE) + ALONE + "\n\nREQUEST: " + request


def ready(stage=lambda t: None) -> tuple[bool, str]:
    """Arena needs the FRIDAY Köprüsü in the owner's Chrome: when Chrome is closed it is opened (minimised) and
    the extension waited for. (ready, why not)."""
    if available():
        return True, ""
    try:
        from core import chrome_bridge
        stage("Chrome köprüsü hazırlanıyor")
        if chrome_bridge.ensure() and available():
            return True, ""
        return False, chrome_bridge.why_not() or "Chrome köprüsü kullanılamıyor."
    except Exception as e:
        _swallowed(e)
        return False, str(e)[:160]


def build(prompt: str, *, conversation: str = "", say=lambda t: None, stage=lambda t: None, stop=None) -> dict:
    """Blocking, never raises: {"ok", "url", "previews", "note"}. `stop` (an Event) ends the waiting; Arena itself may go on in Chrome."""
    if not available():
        return {"ok": False, "note": "FRIDAY Köprüsü bağlı değil (ya da uzantı eski)."}
    if not _lock.acquire(blocking=False):
        return {"ok": False, "note": "Arena'da başka bir tasarım sürüyor."}
    try:
        def wait(seconds):
            if stop is None:
                time.sleep(seconds)
            elif stop.wait(seconds):
                raise ArenaError("Durduruldu.")
        res = Arena(sleep=wait).run(prompt, conversation=conversation, say=say, stage=stage)
        return {"ok": True, **res, "note": ""}
    except Exception as e:
        return {"ok": False, "note": str(e)[:300]}
    finally:
        _lock.release()

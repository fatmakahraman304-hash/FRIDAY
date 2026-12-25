"""ChatGPT, Claude, Copilot, Grok, Le Chat and Perplexity — used the way FRIDAY uses Gemini: in the owner's own
Chrome, through the FRIDAY Köprüsü extension (core/chrome_bridge.py), out of sight.

    ask("chatgpt", "…")           types the request, waits for the whole answer, returns its text and code blocks
    ask(..., conversation=url)    goes on in the same conversation (FRIDAY keeps the last one per site)
    limits                        each site is used with the ONE account the owner is signed in to in Chrome.
                                  When a site says its limit is reached it rests until it reopens (free plans:
                                  about five hours) and the question goes to another AI instead — FRIDAY never
                                  rotates accounts to get around a site's own usage limit, and never clicks a
                                  sign-in or consent page for the owner.

Honest with the sites, as with Gemini and Arena: one request at a time per site, a person's pace; a sign-in, a
password, a code or a CAPTCHA is never done for the owner — the window comes forward and FRIDAY waits.
Every step's page code lives in the extension (opChat in browser_bridge/background.js); FRIDAY only names it.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import re
import threading
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
_STATE = BASE_DIR / "config" / "web_chats.json"
NEEDED = "1.8.0"                     # the extension version that knows the chat sites
REST_SECONDS = 5 * 3600              # free plans reset in about five hours
TIME_LIMIT = 900

SIGN_IN = re.compile(r"oturum aç|giriş yap|sign in|log in", re.I)            # page titles that ask for the account
OUT_OF_ORDER = re.compile(r"ters gitti|went wrong|\b50[0-4]\b|unavailable|kullanılamıyor", re.I)      # the site's own error page
SITES = {
    "chatgpt":    {"name": "ChatGPT", "home": "https://chatgpt.com/", "login": "https://chatgpt.com/auth/login",
                   "good_for": "sohbet, fikir geliştirme, metin"},
    "claude":     {"name": "Claude", "home": "https://claude.ai/new", "login": "https://claude.ai/login",
                   "good_for": "kod yazma ve geliştirme, uzun metin"},
    "copilot":    {"name": "Copilot", "home": "https://copilot.microsoft.com/", "login": "https://copilot.microsoft.com/",
                   "good_for": "genel sohbet"},
    "grok":       {"name": "Grok", "home": "https://grok.com/", "login": "https://grok.com/sign-in",
                   "good_for": "güncel konular"},
    "mistral":    {"name": "Vibe (Le Chat, Mistral)", "home": "https://chat.mistral.ai/work", "login": "https://chat.mistral.ai/",
                   "good_for": "hızlı sohbet"},
    "perplexity": {"name": "Perplexity", "home": "https://www.perplexity.ai/", "login": "https://www.perplexity.ai/",
                   "good_for": "kaynaklı araştırma"},
}
ALIASES = {"chatgpt": "chatgpt", "chat gpt": "chatgpt", "gpt": "chatgpt", "openai": "chatgpt", "çetgpt": "chatgpt",
           "claude": "claude", "klod": "claude", "clod": "claude", "anthropic": "claude",
           "copilot": "copilot", "kopilot": "copilot", "grok": "grok", "mistral": "mistral", "le chat": "mistral",
           "lechat": "mistral", "vibe": "mistral", "perplexity": "perplexity", "perpleksiti": "perplexity"}


class ChatError(RuntimeError):
    """A sentence for the user, in Turkish."""


class LimitReached(ChatError):
    def __init__(self, site: str, detail: str = ""):
        self.site = site
        until = resting_until(site)
        super().__init__(f"{SITES[site]['name']} limiti doldu" + (f" (yaklaşık {reopen_text(until)}'de açılır)" if until
                                                                  else "") + (f": {detail[:100]}" if detail else ""))


def site_of(name: str) -> str:
    key = re.sub(r"[^a-zçğıöşü ]", "", str(name or "").lower()).strip()
    if key in SITES:
        return key
    for alias, site in ALIASES.items():
        if alias in key:
            return site
    return ""


# ── state: limit rests and the last conversation per site ───────────────────────
_slock = threading.Lock()


def _load() -> dict:
    from core import statefile
    return statefile.read(_STATE, {}, {"*": {"last": "", "rest_until": statefile.Maybe(0.0)}})


def _save(data: dict) -> None:
    from core import statefile
    statefile.write(_STATE, data)


def _site_state(data: dict, site: str) -> dict:
    st = data.setdefault(site, {"last": ""})
    st.pop("accounts", None)                                   # older state: per-account rotation is gone
    st.pop("current", None)
    return st


def rest(site: str, seconds: float = REST_SECONDS, now: float | None = None) -> None:
    """The site said its limit is reached: leave it alone until it reopens."""
    with _slock:
        data = _load()
        _site_state(data, site)["rest_until"] = (now or time.time()) + seconds
        _save(data)


def resting_until(site: str, now: float | None = None) -> float:
    """When the site reopens (epoch seconds), or 0 when it is usable now."""
    with _slock:
        until = float(_site_state(_load(), site).get("rest_until") or 0)
    return until if until > (now or time.time()) else 0.0


def reopen_text(until: float) -> str:
    return time.strftime("%H:%M", time.localtime(until)) if until else ""


# the order another AI takes over when one is resting — the closest in what it is good at first
FALLBACK = {"chatgpt": ("claude", "mistral", "copilot", "grok"), "claude": ("chatgpt", "mistral", "copilot", "grok"),
            "copilot": ("chatgpt", "claude", "mistral"), "grok": ("chatgpt", "claude", "perplexity"),
            "mistral": ("chatgpt", "claude", "copilot"), "perplexity": ("chatgpt", "claude", "grok")}


def stand_in(site: str, now: float | None = None) -> str:
    """The first other AI that is not resting, '' when none."""
    return next((s for s in FALLBACK.get(site, ()) if not resting_until(s, now)), "")


def _set(site: str, **kw) -> None:
    with _slock:
        data = _load()
        _site_state(data, site).update(kw)
        _save(data)


def last_conversation(site: str) -> str:
    with _slock:
        return _site_state(_load(), site).get("last", "")


def summary() -> str:
    lines = []
    for key, info in SITES.items():
        until = resting_until(key)
        state = f"limiti doldu, yaklaşık {reopen_text(until)}'de açılır" if until else "hazır"
        lines.append(f"{info['name']}: {state} · iyi olduğu: {info['good_for']}")
    return "\n".join(lines) + "\nHer site Chrome'da senin giriş yaptığın hesapla kullanılır."


def available() -> tuple[bool, str]:
    """(usable, why not) — the extension must be connected and new enough to know the chat sites."""
    try:
        from core import chrome_bridge
        if not chrome_bridge.available():
            chrome_bridge.ensure()
        if not chrome_bridge.available():
            return False, chrome_bridge.why_not() or "Chrome köprüsü bağlı değil."
        b = chrome_bridge.Bridge._instance
        if b is not None and _older(getattr(b, "version", ""), NEEDED):
            return False, (f"Chrome'daki FRIDAY Köprüsü eski ({getattr(b, 'version', '?') or '?'}, gereken {NEEDED}); "
                           "birkaç saniyede kendini yeniler, olmazsa chrome://extensions sayfasında ⟳'ye bas.")
        return True, ""
    except Exception as e:
        _swallowed(e)
        return False, str(e)[:160]


def _older(have: str, need: str) -> bool:
    try:
        return tuple(int(x) for x in str(have).split(".")) < tuple(int(x) for x in need.split("."))
    except ValueError:
        return True


class WebChat:
    def __init__(self, site: str, bridge=None, poll: float = 2.0, sleep=time.sleep):
        if site not in SITES:
            raise ChatError(f"Bu sohbet sitesini tanımıyorum: {site}")
        if bridge is None:
            from core import chrome_bridge
            bridge = chrome_bridge.Bridge.get()
        self.site, self.info, self.bridge, self.poll, self.sleep = site, SITES[site], bridge, poll, sleep
        self.job = f"chat-{site}"

    def call(self, op, timeout=30, **kw):
        return self.bridge.call(op, timeout, job=self.job, **kw)

    def state(self) -> dict:
        try:
            st = self.call("chat_state", 20, site=self.site) or {}
            if not st.get("editor") and SIGN_IN.search(str(st.get("title") or "")):
                st["login"] = True                     # a sign-in page the selectors do not know (Copilot, 23.12.2026)
            return st
        except Exception as e:
            _swallowed(e)
            return {}

    def _wait_ready(self, say, deadline) -> dict:
        st = {}
        for _ in range(60):
            st = self.state()
            if st.get("editor") or st.get("login") or st.get("captcha"):
                break
            self.sleep(0.5)
        if st.get("login") or st.get("captcha"):          # signing in is the owner's: the window comes forward
            self._attention(say, f"{self.info['name']} giriş ya da doğrulama istiyor; Chrome'da pencereyi öne "
                                 "getirdim, bir kez halleder misin?", deadline)
            st = self.state()
        if not st.get("editor"):
            raise ChatError(f"{self.info['name']} sayfasında yazı kutusunu bulamadım; sayfa değişmiş olabilir.")
        return st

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
                say(f"Teşekkürler, {self.info['name']} ile devam ediyorum.")
                try:
                    self.call("hide", 10)
                except Exception as e:
                    _swallowed(e)
                return
        raise ChatError(f"{self.info['name']} girişi tamamlanmadı; isteği bıraktım.")

    def ask(self, prompt: str, *, conversation: str = "", say=lambda t: None, stage=lambda t: None) -> dict:
        deadline = time.monotonic() + TIME_LIMIT
        stage(f"{self.info['name']} açılıyor")
        self.call("open", 60, url=conversation or self.info["home"])
        st = self._wait_ready(say, deadline)
        before = int(st.get("answers") or 0)
        typed = self.call("chat_type", 20, site=self.site, text=prompt) or {}
        if not typed.get("ok"):
            raise ChatError(f"{self.info['name']}'e yazamadım: {typed.get('why') or ''}")
        self.sleep(0.5)
        sent = self.call("chat_send", 20, site=self.site) or {}
        if not sent.get("ok"):
            raise ChatError(f"{self.info['name']}'te gönderemedim: {sent.get('why') or ''}")
        stage(f"{self.info['name']} yazıyor")
        answer, limit = self._wait_answer(before, say, deadline)
        if limit:
            rest(self.site)
            raise LimitReached(self.site, limit)
        try:
            self.call("hide", 10)
        except Exception as e:
            _swallowed(e)
        _set(self.site, last=answer.get("url") or "")
        return answer

    def _wait_answer(self, before: int, say, deadline) -> tuple[dict, str]:
        started, last_text, stable, note_at = False, None, 0, time.monotonic()
        while time.monotonic() < deadline:
            self.sleep(self.poll)
            st = self.state()
            if st.get("captcha") or st.get("login"):
                self._attention(say, f"{self.info['name']} doğrulama istiyor, pencere önde.", deadline)
                continue
            if st.get("limit") and not st.get("busy"):
                return {}, st["limit"]
            if st.get("busy") or int(st.get("answers") or 0) > before:
                started = True
            if not started:
                continue
            if st.get("busy"):
                stable = 0
                if time.monotonic() - note_at > 90:
                    note_at = time.monotonic()
                    say(f"{self.info['name']} hâlâ yazıyor…")
                continue
            text = st.get("text") or ""
            stable = stable + 1 if text == last_text else 0
            last_text = text
            if stable >= 2:
                ans = self.call("chat_answer", 30, site=self.site) or {}
                if (ans.get("text") or "").strip():
                    return ans, ""
        raise ChatError(f"{self.info['name']} zamanında cevap vermedi; sonucu Chrome'daki pencerede görebilirsin.")


_locks: dict = {}


def ask(site: str, prompt: str, *, new: bool = False, say=lambda t: None, stage=lambda t: None,
        fallback: bool = True) -> dict:
    """Blocking, never raises: {"ok", "text", "codes", "url", "note", "site"}.
    A site whose limit is reached is not asked again until it reopens; with fallback the question goes to the
    next AI that is free (and the note says so) — never to another account of the same site."""
    site = site_of(site) or site
    if site not in SITES:
        return {"ok": False, "note": f"'{site}' diye bir sohbet sitesini tanımıyorum. Bildiklerim: "
                                     + ", ".join(i["name"] for i in SITES.values())}
    from core import hold
    if hold.on():                                     # every message to another AI goes through here
        return {"ok": False, "note": "'acil dur' açık; yeni mesaj yazmadım.", "site": site}
    ok, why = available()
    if not ok:
        return {"ok": False, "note": why, "site": site}
    notes, asked = [], site
    for _ in range(3):
        until = resting_until(asked)
        if until:
            nxt = stand_in(asked) if fallback else ""
            notes.append(f"{SITES[asked]['name']} limiti dolu (yaklaşık {reopen_text(until)}'de açılır)")
            if not nxt:
                return {"ok": False, "note": "; ".join(notes) + "; şu an boşta başka yapay zekâ yok.", "site": asked}
            say(f"{notes[-1]}; bunu {SITES[nxt]['name']}'a soruyorum.")
            asked, new = nxt, True
            continue
        lock = _locks.setdefault(asked, threading.Lock())
        if not lock.acquire(blocking=False):
            return {"ok": False, "note": f"{SITES[asked]['name']}'te başka bir yazışma sürüyor.", "site": asked}
        try:
            conv = "" if new else last_conversation(asked)
            res = WebChat(asked).ask(prompt, conversation=conv, say=say, stage=stage)
            note = ("; ".join(notes) + f"; cevabı {SITES[asked]['name']} verdi.") if notes else ""
            return {"ok": True, "text": res.get("text", ""), "codes": res.get("codes") or [], "url": res.get("url", ""),
                    "note": note, "site": asked}
        except LimitReached as e:
            if not fallback:
                return {"ok": False, "note": str(e)[:300], "site": asked}
            continue                                         # it rests now: the loop hands the question on
        except Exception as e:
            return {"ok": False, "note": str(e)[:300], "site": asked}
        finally:
            lock.release()
    return {"ok": False, "note": "; ".join(notes) or "Hiçbir yapay zekâ cevap veremedi.", "site": asked}


def open_window(site: str) -> str:
    """Bring the site forward so the owner can sign in himself."""
    site = site_of(site) or site
    ok, why = available()
    if not ok:
        return why
    try:
        WebChat(site).call("open", 60, url=SITES[site]["home"], show=True)
        return f"{SITES[site]['name']} Chrome'da önde; giriş yapınca bana söyle."
    except Exception as e:
        return f"{SITES.get(site, {}).get('name', site)} açılamadı: {str(e)[:120]}"

"""Opening a YouTube channel on YouTube's own page, in FRIDAY's Chrome; Google has no other door for it.

    accounts    which Google accounts are signed in there, each with the number Google gives it
    _enter      YouTube with exactly that account; the page itself says whose session it is, and when it is another one nothing is done
    open        account → channel list → "Kanal oluştur" → name, handle, picture → create → the new channel's id, read from the page
    picture     name and round picture of a channel that is already there (YouTube Studio)

One channel for one yes. A sign-in, a code, a picture puzzle or a phone check is the owner's: the window comes forward and waits. When
the page looks different from what is known here, it comes forward too and says what to press; nothing is guessed, and a channel is
only reported when its id was read.
"""
from __future__ import annotations

import asyncio
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

from core.bg_chrome import BgWindow, PageError
from core.swallowed import note as _swallowed

CHOOSER = "https://accounts.google.com/AccountChooser?service=youtube&continue=https%3A%2F%2Fwww.youtube.com%2Fsignin%3Faction_handle_signin%3Dtrue%26next%3D%252Fchannel_switcher"
SWITCHER = "https://www.youtube.com/channel_switcher"
STUDIO = "https://studio.youtube.com"
ME = "https://myaccount.google.com/u/{n}/"
SIGNIN = "https://www.youtube.com/signin?action_handle_signin=true&authuser={n}&next={next}&skip_identity_prompt=true"
ADD = "https://accounts.google.com/AddSession?continue=https%3A%2F%2Fmyaccount.google.com%2F"
MOST = 10                                  # Google lets ten accounts be signed in side by side
WAIT = 420.0
_NEW = re.compile(r"^\s*\+?\s*((yeni )?(bir )?kanal oluştur(un)?|create a (new )?channel)\s*$", re.I)
_MAKE = re.compile(r"^\s*(kanal(ı)? oluştur|oluştur|create channel|create)\s*$", re.I)
_NAME = re.compile(r"^\s*(ad|isim|kanal ad[ıi]|name|channel name)\b", re.I)
_HANDLE = re.compile(r"(tutamaç|tutamac|kullanıcı adı|handle)", re.I)
_BOXES = 'input[type="text"]:visible, input:not([type]):visible'
_ROUND = """e => { for (let x = e; x; x = x.parentElement || (x.getRootNode() || {}).host) {
  const t = x.tagName.toLowerCase(), s = (x.innerText || '').trim();
  if (/profile-image|avatar/.test(t)) return true;
  if (/banner|watermark/.test(t)) return false;
  if (s.length > 12) return /profil|foto|picture|resim/i.test(s) && !/banner|filigran|watermark/i.test(s);
} return false }"""                        # which file box: told by its own part of the page
_CHANNEL = re.compile(r"/channel/(UC[\w-]{22})")


async def _still(ask) -> bool:
    """is_enabled / is_editable of something that may leave the page between two looks: then it is not there, and nobody waits half a minute for it."""
    from playwright.async_api import TimeoutError as Gone
    try:
        return await ask(timeout=1500)
    except Gone:
        return False


class ChannelOpener(BgWindow):
    name = "youtube-channel"

    def __init__(self, chooser: str = CHOOSER, switcher: str = SWITCHER, studio: str = STUDIO, me: str = ME, signin: str = SIGNIN, add: str = ADD):
        super().__init__()
        self.chooser, self.switcher, self.studio, self.me, self.signin, self.add = chooser, switcher, studio, me, signin, add

        self.pressed = False                   # the one step that cannot be taken back was taken

    async def hide(self):
        await self._window(super().hide())

    async def show(self):
        await self._window(super().show())

    async def _window(self, move) -> None:
        """A window that does not answer is no reason to give the work up."""
        try:
            await asyncio.wait_for(move, 12)
        except TimeoutError as exc:
            _swallowed(exc)

    async def _go(self, url: str) -> None:
        """To this page. A slow one is tried twice, and one that is there but never finishes loading is worked with."""
        from playwright.async_api import Error
        for turn in range(2):
            was = self.page.url
            try:
                await self.page.goto(url, wait_until="domcontentloaded", timeout=5_000 if self._given else 40_000)
                break
            except Error as exc:                                       # its text holds the whole address: only the kind and the site are written down
                print(f"[YouTube] {urlsplit(url).hostname}: {type(exc).__name__} ({turn + 1}. deneme)")
                if self.page.is_closed():
                    raise
                if self.page.url != was and self.page.url.startswith("http") and await self._js("() => !!document.body && document.body.childElementCount > 0", False) is True:
                    break
                await asyncio.sleep(0.2 if self._given else 3)
        else:
            raise PageError(f"{urlsplit(url).hostname} sayfası açılmadı, iki kez denedim; internetine bakıp yeniden dene")
        await asyncio.sleep(0.6 if self._given else 3)

    async def _tick(self, box) -> None:
        from playwright.async_api import TimeoutError as Gone
        try:
            await box.check(timeout=6000)
        except Gone as exc:
            _swallowed(exc)
            if not await box.is_checked():
                await self._press(box)

    async def _js(self, code: str, instead):
        """What the page answers; `instead` when it does not answer in time or is just changing."""
        try:
            return await asyncio.wait_for(self.page.evaluate(code), 10)
        except Exception as exc:
            _swallowed(exc)
            return instead

    async def _press(self, button) -> None:
        """A click that also works where the window is not painted (minimised): then it comes forward, and at last the page itself is told. Never twice once it went through."""
        from playwright.async_api import TimeoutError as Gone
        for _turn in range(2):
            try:
                await button.click(timeout=6000)
                return
            except Gone as exc:
                _swallowed(exc)
            if not await _still(button.is_enabled):                    # it is gone or shut: the click did arrive
                return
            await self.show()
        await button.evaluate("e => e.click()", timeout=6000)

    async def _guard(self) -> str:
        """What only the owner can do now, or ""."""
        url = self.page.url
        if re.search(r"accounts\.google\.com/.*(signin/(v\d/)?(identifier|challenge|rejected)|/challenge/|ServiceLogin)", url) or await self.page.locator('input[type="password"]:visible').count():
            return "Google giriş ya da doğrulama istiyor; açtığım pencerede sen tamamla, ben beklerim."
        if await self.page.locator('iframe[src*="recaptcha"]:visible, #captcha:visible, iframe[title*="captcha" i]:visible').count():
            return "Google robot olmadığını soruyor; açtığım pencerede sen cevapla, ben beklerim."
        if re.search(r"youtube\.com/verify", url):
            return "YouTube telefonla doğrulama istiyor; açtığım pencerede numaranı kendin gir, ben beklerim."
        return ""

    async def _clear(self, say) -> None:
        why = await self._guard()
        if why:
            async def still():
                return bool(await self._guard())
            await self.attention(say, why, still, time.monotonic() + WAIT)

    async def _until(self, look, say, why: str, seconds: float = 25):
        """Wait for something on the page; when it does not come, the owner is shown the page and may do the step himself."""
        end = time.monotonic() + (2 if self._given else seconds)
        while time.monotonic() < end:
            try:
                await self._clear(say)
                got = await look()
            except PageError:
                raise
            except Exception as exc:                                   # the page is just changing
                if self.page.is_closed():
                    raise
                _swallowed(exc)
                got = None
            if got:
                return got
            await asyncio.sleep(0.4)
        found = []

        async def still():
            got = await look()
            if got:
                found.append(got)
            return not got
        await self.attention(say, why, still, time.monotonic() + (3 if self._given else WAIT))
        return found[-1]

    # ── the accounts ────────────────────────────────────────────────────────
    async def _whose(self) -> dict:
        """{"email", "name"} of the account this Google page belongs to; {} when it does not say."""
        said = await self._js(r"""() => [...document.querySelectorAll('a[aria-label*="@"], [data-email], [aria-label*="@"]')].map(e => e.getAttribute('aria-label') || e.getAttribute('data-email') || '')""", [])
        for text in said if isinstance(said, list) else []:
            m = re.search(r"(?:[:：]\s*(?P<name>[^\n(]*?))?\s*\(?(?P<mail>[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+)\)?", str(text))
            if m:
                return {"email": m["mail"].lower(), "name": " ".join((m["name"] or "").split())}
        return {}

    async def _signed_in(self) -> list[dict]:
        """[{"n", "email", "name"}]: Google's own number for every account that is signed in here."""
        out: list[dict] = []
        for n in range(MOST):
            await self._go(self.me.format(n=n))
            if "accounts.google." in self.page.url or await self._guard():
                break
            at = re.search(r"/u/(\d+)", self.page.url)
            if n and at and int(at[1]) != n:                           # an unknown number is sent back to the first account
                break
            who = await self._whose()
            for _i in range(0 if self._given else 6):
                if who:
                    break
                await asyncio.sleep(1)
                who = await self._whose()
            if not who or any(a["email"] == who["email"] for a in out):
                break
            out.append({"n": n, **who})
        return out

    async def accounts(self, say=lambda t: None) -> list[dict]:
        await self.ensure()
        rows = await self._signed_in()
        return rows or await self._more([], say, "FRIDAY'in Chrome'unda açık Google hesabı yok; açtığım pencerede kanalı açacağım hesaba giriş yap, ben beklerim.")

    async def _more(self, known: list[str], say, why: str) -> list[dict]:
        """The owner signs in to one more account; all of them then. Only looked at once the sign-in page is left, so that nothing is taken from under his hands."""
        await self.ensure()
        end = time.monotonic() + (3 if self._given else WAIT)
        while time.monotonic() < end:
            await self._go(self.add)

            async def still():
                return "accounts.google." in self.page.url or "/add" in self.page.url
            await self.attention(say, why, still, end)
            rows = await self._signed_in()
            if any(r["email"] not in known for r in rows):
                await self.hide()
                return rows
            why = "Bu hesap zaten vardı; açtığım pencerede başka bir Gmail hesabına giriş yap, ben beklerim."
        raise PageError("Yeni bir Google hesabına giriş yapılmadı, isteği bıraktım.")

    async def _session(self) -> str:
        """The number of the account YouTube's page works with now, "" when the page does not say."""
        return str(await self._js("() => { const c = window.ytcfg; const v = c && c.get && c.get('SESSION_INDEX'); return v === undefined || v === null ? '' : String(v) }", ""))

    async def _is(self, n: int, account: str) -> None:
        """PageError unless YouTube's page is this account's."""
        now = await self._session()
        for _i in range(0 if self._given else 8):
            if now:
                break
            await asyncio.sleep(1)
            now = await self._session()
        if now != str(n) and not (now == "" and account.lower() in (await self.page.content()).lower()):
            raise PageError(f"YouTube {account} yerine başka bir hesapla açıldı; yanlış hesaba dokunmamak için hiçbir şey yapmadım. Yeniden deneyebilirsin")

    async def _enter(self, account: str, say, then: str = "") -> int:
        """YouTube with exactly this account; its number."""
        from urllib.parse import quote
        row = next((a for a in await self._signed_in() if a["email"] == account.lower()), None)
        if not row:
            row = next((a for a in await self._more([a["email"] for a in await self._signed_in()], say, f"{account} FRIDAY'in Chrome'unda açık değil; açtığım pencerede bu hesaba giriş yap, ben beklerim.") if a["email"] == account.lower()), None)
            if not row:
                raise PageError(f"{account} yerine başka bir hesaba giriş yapıldı; hiçbir şey yapmadım")
        await self._go(self.signin.format(n=row["n"], next=quote(then or self.switcher, safe="")))
        await self._clear(say)
        await self._is(row["n"], account)
        return row["n"]

    async def _channels(self) -> set[str]:
        html = await asyncio.wait_for(self.page.content(), 20)
        return set(re.findall(r"UC[\w-]{22}", html))

    # ── a new channel ───────────────────────────────────────────────────────
    async def _ours(self, hit) -> bool:
        """Not one of the things at the top of every YouTube page: its search box and its own "Oluştur" belong to no form."""
        return await hit.evaluate("""e => !e.closest('ytd-masthead, #masthead, #masthead-container, ytcp-header, header, [role="banner"], [role="search"], form[action="/results"]') && e.name !== 'search_query'""") is not False

    async def _button(self, name: re.Pattern, inside=None):
        for role in ("button", "link"):
            hit = (self.page if inside is None else inside).get_by_role(role, name=name)
            for i in range(await hit.count()):
                if await hit.nth(i).is_visible() and await _still(hit.nth(i).is_enabled) and await self._ours(hit.nth(i)):
                    return hit.nth(i)
        return None

    async def _opening(self):
        """What opens the form for a new channel: a button, or a tile that is only text."""
        got = await self._button(_NEW)
        if got is not None:
            return got
        hit = self.page.get_by_text(_NEW)
        for i in range(await hit.count()):
            if await hit.nth(i).is_visible() and await self._ours(hit.nth(i)):
                return hit.nth(i)
        return None

    async def _form(self):
        """The open dialog or form with a box to write in, None when there is none; the search box on top of the page is no form."""
        for css in ('[role="dialog"]:visible, tp-yt-paper-dialog:visible, ytd-channel-creation-dialog-renderer:visible', "form:visible"):
            hit = self.page.locator(css)
            for i in reversed(range(await hit.count())):
                if await self._ours(hit.nth(i)) and await hit.nth(i).locator(_BOXES).count():
                    return hit.nth(i)
        return None

    async def _field(self, name: re.Pattern, nth: int):
        """The box that carries this label; without labels the nth text box of the open form, never one from elsewhere on the page."""
        form = await self._form()
        hit = (self.page if form is None else form).get_by_label(name)
        for i in range(await hit.count()):
            if await hit.nth(i).is_visible() and await _still(hit.nth(i).is_editable) and await self._ours(hit.nth(i)):
                return hit.nth(i)
        if form is None:
            return None
        rows = form.locator(_BOXES)
        return rows.nth(nth) if await rows.count() > nth else None

    async def open(self, account: str, brand: dict, picture: Path | None, say=lambda t: None) -> dict:
        """{id, name, account, picture: bool}. PageError when there is no new channel."""
        await self.ensure()
        say(f"{account} hesabına giriyorum")
        n = await self._enter(account, say)
        before = await self._channels()
        await self.show()                                              # a minimised window is not painted, and a page that is not painted takes no clicks
        say("Kanal oluşturma penceresi açılıyor")
        new = await self._until(self._opening, say, "'Kanal oluştur' düğmesini bulamadım; açtığım pencerede ona sen bas, devamını ben yaparım.") if not await self._field(_NAME, 0) else None
        if new is not None:
            await self._press(new)
        name = await self._until(lambda: self._field(_NAME, 0), say, f"Kanal adı kutusunu bulamadım; açtığım pencerede kanal oluşturma formunu aç. Ad: {brand['name']}")
        await name.fill(brand["name"])                                  # Google fills in the owner's own name; it must not stay
        if " ".join((await name.input_value()).split()) != brand["name"]:
            raise PageError("Kanal adı kutusu yazdığım adı almadı; hesabındaki ad kanala geçmesin diye durdum, kanal açılmadı")
        tag = await self._field(_HANDLE, 1)
        if tag is not None:
            await tag.fill(brand["handle"])
            await asyncio.sleep(0.3 if self._given else 2.5)
            if await self._refused():                                  # that @name is somebody's
                await tag.fill(f"{brand['handle'][:24]}{time.strftime('%d%H%M')}")
                await asyncio.sleep(0.3 if self._given else 2.5)
        put = False
        form = await self._form()
        for box in await form.get_by_role("checkbox").all() if form is not None else []:     # "yeni bir Google hesabı oluşturduğumu anlıyorum": in the question the owner said yes to
            if await box.is_visible() and not await box.is_checked():
                await self._tick(box)
        say("Kanal oluşturuluyor")
        make = await self._until(lambda: self._button(_MAKE, form), say, "Oluştur düğmesi açılmıyor; açtığım pencerede YouTube'un ne istediğine bak ve kendin bas.")
        await self._is(n, account)                                      # looked at once more, right before the only step that cannot be taken back
        before |= await self._channels()                               # every channel that is there now is an old one
        self.pressed = True
        await self._press(make)
        cid = await self._until(lambda: self._fresh(before), say, "YouTube kanalı henüz açmadı; açtığım pencerede bir şey soruyorsa cevapla, ben beklerim.", 45)
        shown = await self._shown(cid)
        if shown and shown.casefold() != brand["name"].casefold():     # it must not be dressed as the new one
            raise PageError(f"YouTube yeni kanal yerine '{shown}' kanalını gösteriyor; hiçbir kanalın adına ya da resmine dokunmadım. youtube.com/channel_switcher sayfasında '{brand['name']}' var mı bak")
        if picture:                                                    # otherwise the channel would show the account's own picture
            say("Profil resmi Studio'dan konuyor")
            try:
                put = "profil resmi" in await self._dressed(cid, "", picture, say)
            except PageError as exc:
                _swallowed(exc)
        await self.hide()
        return {"id": cid, "name": shown or brand["name"], "right": True, "account": account, "picture": put}

    async def _shown(self, cid: str) -> str:
        """The name everybody sees on the channel's page now."""
        await self._go(f"{self.switcher.rsplit('/', 1)[0]}/channel/{cid}")
        return " ".join(str(await self._js("() => (document.querySelector('meta[property=\"og:title\"]') || {}).content || ''", "")).split())

    async def _refused(self) -> bool:
        return await self.page.get_by_text(re.compile(r"(kullanılamıyor|kullanımda|uygun değil|not available|isn.t available|already taken)", re.I)).locator("visible=true").count() > 0

    async def _face(self, cid: str) -> str:
        """The address of the round picture everybody sees now, "" when the page does not say."""
        await self._go(f"{self.switcher.rsplit('/', 1)[0]}/channel/{cid}")
        return str(await self._js("() => (document.querySelector('meta[property=\"og:image\"]') || {}).content || ''", "")).split("=")[0]

    async def _place(self):
        """The file box of the round picture. YouTube's search has a file box too (search by picture), and Studio one each for banner and watermark: never those."""
        rows = self.page.locator('input[type="file"]')
        for i in range(await rows.count()):
            if await self._ours(rows.nth(i)) and await rows.nth(i).evaluate(_ROUND) is True:
                return rows.nth(i)
        return None

    async def _put(self, picture: Path, say) -> bool:
        end = time.monotonic() + (1 if self._given else 20)
        box = await self._place()
        while box is None and time.monotonic() < end:
            await asyncio.sleep(0.5)
            box = await self._place()
        if box is None:
            return False
        say("Profil resmi yükleniyor")
        await box.set_input_files(str(picture))
        ready = re.compile(r"^\s*(bitti|tamam|done)\s*$", re.I)
        end = time.monotonic() + (1 if self._given else 15)
        done = await self._button(ready)
        while done is None and time.monotonic() < end:                 # the window in which it is cut round
            await asyncio.sleep(0.4)
            done = await self._button(ready)
        if done is not None:
            await self._press(done)
            await asyncio.sleep(0.2 if self._given else 2)
        return True

    async def _as(self, name: str) -> None:
        """On the list of this account's channels: work as the one of this name. Several of one name are the owner's to choose from."""
        rows = self.page.locator("ytd-account-item-renderer")
        hit = [rows.nth(i) for i in range(await rows.count()) if " ".join((await rows.nth(i).inner_text()).strip().split("\n")[0].split()).casefold() == name.casefold()]
        if len(hit) == 1:
            await self._press(hit[0])
            await asyncio.sleep(0.6 if self._given else 4)

    async def _fresh(self, before: set[str]) -> str:
        """The id of the channel that was not there before: from the address, else from the page's own account data."""
        if await self._refused():
            return ""
        m = _CHANNEL.search(self.page.url)
        if m and m.group(1) not in before:
            return m.group(1)
        mine = await self._js("() => (window.ytcfg && window.ytcfg.get && window.ytcfg.get('CHANNEL_ID')) || ''", "")
        return mine if re.fullmatch(r"UC[\w-]{22}", str(mine)) and mine not in before else ""

    # ── a channel that is there ─────────────────────────────────────────────
    async def dress(self, cid: str, *, name: str = "", picture: Path | None = None, account: str = "", say=lambda t: None) -> list[str]:
        """Name and round picture in YouTube Studio's own editor; what was saved."""
        if not re.fullmatch(r"UC[\w-]{22}", cid):
            raise PageError("Kanalın numarası bilinmiyor")
        await self.ensure()
        if account:
            now = await self._shown(cid)
            await self._enter(account, say)
            await self._as(now)
        await self.show()
        took = await self._dressed(cid, name, picture, say)
        await self.hide()
        return took

    async def _dressed(self, cid: str, name: str, picture: Path | None, say) -> list[str]:
        """_studio, and the round picture only counts once everybody sees another one."""
        old = await self._face(cid) if picture else ""
        took = await self._studio(cid, name, picture, say)
        if "profil resmi" in took:
            say("Profil resmi YouTube'da görünüyor mu bakılıyor")
            end = time.monotonic() + (2 if self._given else 60)
            while await self._face(cid) in ("", old):
                if time.monotonic() >= end:
                    took.remove("profil resmi")
                    break
                await asyncio.sleep(0.3 if self._given else 6)
        return took

    async def _studio(self, cid: str, name: str, picture: Path | None, say) -> list[str]:
        await self._go(f"{self.studio}/channel/{cid}/editing/profile")

        async def right():                                             # Studio sends one who may not edit this channel to his own
            if f"/channel/{cid}/" not in self.page.url or "accounts.google." in self.page.url:
                return False
            said = await self._js("() => document.title + ' ' + (document.body ? document.body.innerText.slice(0, 1500) : '')", "")
            return not re.search(r"izniniz yok|don.t have permission|do not have permission", said, re.I)      # the address stays the same on that page
        await self._until(right, say, "Studio bu kanalı açmadı; açtığım pencerede 'Hesap değiştir'e basıp bu kanalı seç. Yanlış kanala dokunmuyorum, beklerim.")
        took = []
        if name:
            box = await self._until(lambda: self._field(_NAME, 0), say, "Studio'da kanal adı kutusunu bulamadım; açtığım pencerede bu kanalın 'Özelleştirme' sayfasını aç.")
            await box.fill(name)
            took.append("ad")
        if picture and await self._put(picture, say):
            took.append("profil resmi")
        if not took:
            raise PageError("Studio sayfasında değiştirilecek yeri bulamadım")
        save = await self._until(lambda: self._button(re.compile(r"^\s*(yayınla|publish)\s*$", re.I)), say, "Yayınla düğmesi açılmadı; açtığım pencerede kontrol edip kendin bas.")
        await self._press(save)

        async def quiet():
            return await self._button(re.compile(r"^\s*(yayınla|publish)\s*$", re.I)) is None
        await self._until(quiet, say, "YouTube değişikliği henüz kaydetmedi; açtığım pencerede bir uyarı varsa cevapla.")
        return took

    # ── the owner's leave for FRIDAY ────────────────────────────────────────
    async def consent(self, url: str) -> None:
        """Google's permission page in this Chrome, where the new channel's account is signed in; the owner presses."""
        await self.ensure()
        await self.show()
        await self._go(url)

    async def trouble(self) -> str:
        """What Google's page says went wrong, in words the owner can act on; "" while it is well."""
        text = await self._js("() => location.hostname.endsWith('accounts.google.com') ? (document.body ? document.body.innerText.slice(0, 3000) : '') : ''", "")
        if re.search(r"access_denied|erişim engellendi|access blocked", str(text), re.I):
            return ("Google bu hesaba izin vermedi, çünkü uygulaman 'deneme' durumunda. console.cloud.google.com → Google Auth Platform → Audience sayfasında 'Uygulamayı yayınla'ya bas ya da bu Gmail'i test kullanıcılarına ekle, sonra yeniden bağla")
        return ""


_one: ChannelOpener | None = None


def opener() -> ChannelOpener:
    global _one
    if _one is None:
        _one = ChannelOpener()
    return _one


def _do(make, seconds: float, what: str, say=lambda t: None, turns: int = 1):
    """One piece of work on the page, `make(told)`. When it stops halfway the owner hears at which step and why, never a bare error name;
    what is safe to do twice (turns=2) is tried once more in a new window first."""
    from playwright.async_api import Error
    o, at = opener(), [what]

    def told(text: str) -> None:
        at[0] = text
        say(text)
    with o.busy:
        for turn in range(turns):
            o.pressed = False
            job = o.submit(make(o, told))
            try:
                return job.result(seconds)
            except PageError:
                raise
            except (TimeoutError, Error) as exc:
                job.cancel()                                           # it must not go on under the next job's hands
                closed = "closed" in str(exc).lower()
                print(f"[YouTube] '{at[0]}' adımında {type(exc).__name__}: {str(exc)[:1500]}")
                if turn + 1 < turns:
                    _new_window(o)
                    continue
                why = "FRIDAY'in Chrome penceresi kapandı" if closed else "sayfa zamanında cevap vermedi"
                more = ". 'Oluştur'a basılmıştı: yeniden denemeden önce YouTube'da kanalın açılıp açılmadığına bak" if o.pressed else ". Hiçbir şey değişmedi; yeniden deneyebilirsin" if turns > 1 or "kanal açma" in what else ". Yeniden deneyebilirsin"
                raise PageError(f"'{at[0]}' adımında durdum: {why}{more}") from exc


def _new_window(o: ChannelOpener) -> None:
    """The window that got stuck is closed; the next job opens another."""
    async def go():
        page, o._page = o._page, None
        if page is not None and not page.is_closed():
            await page.close()
    if o._given:
        return
    try:
        o.call(go(), 15)
    except Exception as exc:
        _swallowed(exc)


def accounts(say=lambda t: None) -> list[dict]:
    """[{"n", "email", "name"}] signed in to FRIDAY's Chrome."""
    return _do(lambda o, told: o.accounts(told), 2 * WAIT, "Google hesaplarına bakma", say, turns=2)


def another(known: list[str], say=lambda t: None) -> list[dict]:
    """The owner signs in to one more Gmail in the window that comes forward; all accounts then."""
    why = "Chrome'umda yalnız senin kendi hesabın açık ve ona dokunmuyorum. Açtığım pencerede kanal için kullanacağım öteki Gmail'e giriş yap, ben beklerim."
    return _do(lambda o, told: o._more(known, told, why), 3 * WAIT, "Öteki Gmail'e giriş", say)


def open_channel(account: str, brand: dict, picture: Path | None, say=lambda t: None) -> dict:
    return _do(lambda o, told: o.open(account, brand, picture, told), 6 * WAIT, "kanal açma", say)


def dress(cid: str, *, name: str = "", picture: Path | None = None, account: str = "", say=lambda t: None) -> list[str]:
    return _do(lambda o, told: o.dress(cid, name=name, picture=picture, account=account, say=told), 5 * WAIT, "Studio'da görünümü değiştirme", say)


def consent(url: str) -> None:
    _do(lambda o, _told: o.consent(url), 150, "Google izin sayfasını açma", turns=2)


def trouble() -> str:
    try:
        return opener().call(opener().trouble(), 20)
    except Exception as exc:                                           # not knowing is no trouble: the owner's answer is still waited for
        _swallowed(exc)
        return ""


def put_away() -> None:
    try:
        opener().call(opener().hide(), 20)
    except Exception as exc:
        _swallowed(exc)

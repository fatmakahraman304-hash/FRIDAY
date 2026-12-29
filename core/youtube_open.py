"""Opening a YouTube channel on YouTube's own page, in FRIDAY's Chrome; Google has no other door for it.

    accounts    which Google accounts are signed in there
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

from core.bg_chrome import BgWindow, PageError
from core.swallowed import note as _swallowed

CHOOSER = "https://accounts.google.com/AccountChooser?service=youtube&continue=https%3A%2F%2Fwww.youtube.com%2Fsignin%3Faction_handle_signin%3Dtrue%26next%3D%252Fchannel_switcher"
SWITCHER = "https://www.youtube.com/channel_switcher"
STUDIO = "https://studio.youtube.com"
WAIT = 420.0
_NEW = re.compile(r"^\s*\+?\s*((yeni )?(bir )?kanal oluştur(un)?|create a (new )?channel)\s*$", re.I)
_MAKE = re.compile(r"^\s*(kanal(ı)? oluştur|oluştur|create channel|create)\s*$", re.I)
_NAME = re.compile(r"^\s*(ad|isim|kanal ad[ıi]|name|channel name)\b", re.I)
_HANDLE = re.compile(r"(tutamaç|tutamac|kullanıcı adı|handle)", re.I)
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

    def __init__(self, chooser: str = CHOOSER, switcher: str = SWITCHER, studio: str = STUDIO):
        super().__init__()
        self.chooser, self.switcher, self.studio = chooser, switcher, studio

    async def _go(self, url: str) -> None:
        await self.page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        await asyncio.sleep(0.6 if self._given else 3)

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
            await self._clear(say)
            got = await look()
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
    async def accounts(self, say=lambda t: None) -> list[str]:
        await self.ensure()
        await self._go(self.chooser)

        async def look():
            rows = await self.page.eval_on_selector_all("[data-identifier]", "els => els.map(e => e.getAttribute('data-identifier'))")
            return list(dict.fromkeys(r.strip().lower() for r in rows if r and "@" in r))
        return await self._until(look, say, "FRIDAY'in Chrome'unda Google hesabı göremiyorum; açtığım pencerede kanalı açacağım hesaba giriş yap, ben beklerim.")

    async def _enter(self, account: str, say) -> None:
        await self._go(self.chooser)
        row = self.page.locator(f'[data-identifier="{account}" i]').first

        async def there():
            return await row.count()
        await self._until(there, say, f"{account} hesabını listede göremiyorum; açtığım pencerede ona giriş yap.")
        await row.click()
        await asyncio.sleep(0.5 if self._given else 4)
        await self._clear(say)
        await self._go(self.switcher)

    async def _channels(self) -> set[str]:
        html = await self.page.content()
        return set(re.findall(r"UC[\w-]{22}", html))

    # ── a new channel ───────────────────────────────────────────────────────
    async def _button(self, name: re.Pattern):
        for role in ("button", "link"):
            hit = self.page.get_by_role(role, name=name)
            for i in range(await hit.count()):
                if await hit.nth(i).is_visible() and await _still(hit.nth(i).is_enabled):
                    return hit.nth(i)
        return None

    async def _form(self):
        """The open dialog, else the page's form: boxes elsewhere on the page are not this form's."""
        inside = self.page.locator('[role="dialog"]:visible, tp-yt-paper-dialog:visible, ytd-channel-creation-dialog-renderer:visible').last
        return inside if await inside.count() else self.page.locator("form").last

    async def _field(self, name: re.Pattern, nth: int):
        """The box that carries this label; without labels the nth text box of the open dialog."""
        hit = self.page.get_by_label(name)
        for i in range(await hit.count()):
            if await hit.nth(i).is_visible() and await _still(hit.nth(i).is_editable):
                return hit.nth(i)
        rows = (await self._form()).locator('input[type="text"]:visible, input:not([type]):visible')
        return rows.nth(nth) if await rows.count() > nth else None

    async def open(self, account: str, brand: dict, picture: Path | None, say=lambda t: None) -> dict:
        """{id, name, account, picture: bool}. PageError when there is no new channel."""
        await self.ensure()
        say(f"{account} hesabına giriyorum")
        await self._enter(account, say)
        before = await self._channels()
        say("Kanal oluşturma penceresi açılıyor")
        new = await self._until(lambda: self._button(_NEW), say, "'Kanal oluştur' düğmesini bulamadım; açtığım pencerede ona sen bas, devamını ben yaparım.") if not await self._field(_NAME, 0) else None
        if new is not None:
            await new.click()
        name = await self._until(lambda: self._field(_NAME, 0), say, f"Kanal adı kutusunu bulamadım; açtığım pencerede kanal oluşturma formunu aç. Ad: {brand['name']}")
        await name.fill(brand["name"])
        tag = await self._field(_HANDLE, 1)
        if tag is not None:
            await tag.fill(brand["handle"])
            await asyncio.sleep(0.3 if self._given else 2.5)
            if await self._refused():                                  # that @name is somebody's
                await tag.fill(f"{brand['handle'][:24]}{time.strftime('%d%H%M')}")
                await asyncio.sleep(0.3 if self._given else 2.5)
        put = await self._put(picture) if picture else False
        for box in await (await self._form()).get_by_role("checkbox").all():     # "yeni bir Google hesabı oluşturduğumu anlıyorum": in the question the owner said yes to
            if await box.is_visible() and not await box.is_checked():
                await box.check()
        say("Kanal oluşturuluyor")
        make = await self._until(lambda: self._button(_MAKE), say, "Oluştur düğmesi açılmıyor; açtığım pencerede YouTube'un ne istediğine bak ve kendin bas.")
        await make.click()
        cid = await self._until(lambda: self._fresh(before), say, "YouTube kanalı henüz açmadı; açtığım pencerede bir şey soruyorsa cevapla, ben beklerim.", 45)
        await self.hide()
        return {"id": cid, "name": brand["name"], "account": account, "picture": put}

    async def _refused(self) -> bool:
        return await self.page.get_by_text(re.compile(r"(kullanılamıyor|kullanımda|uygun değil|not available|isn.t available|already taken)", re.I)).locator("visible=true").count() > 0

    async def _put(self, picture: Path) -> bool:
        box = self.page.locator('input[type="file"]')
        if not await box.count():
            return False
        try:
            await box.last.set_input_files(str(picture))
        except Exception as exc:
            _swallowed(exc)
            return False
        await asyncio.sleep(0.2 if self._given else 3)
        done = await self._button(re.compile(r"^\s*(bitti|tamam|done|save|kaydet)\s*$", re.I))
        if done is not None:
            await done.click()
            await asyncio.sleep(0.2 if self._given else 2)
        return True

    async def _fresh(self, before: set[str]) -> str:
        """The id of the channel that was not there before: from the address, else from the page's own account data."""
        if await self._refused():
            return ""
        m = _CHANNEL.search(self.page.url)
        if m and m.group(1) not in before:
            return m.group(1)
        try:
            mine = await self.page.evaluate("() => (window.ytcfg && window.ytcfg.get && window.ytcfg.get('CHANNEL_ID')) || ''")
        except Exception:                                              # between two pages
            return ""
        return mine if re.fullmatch(r"UC[\w-]{22}", str(mine)) and mine not in before else ""

    # ── a channel that is there ─────────────────────────────────────────────
    async def dress(self, cid: str, *, name: str = "", picture: Path | None = None, say=lambda t: None) -> list[str]:
        """Name and round picture in YouTube Studio's own editor; what was saved."""
        if not re.fullmatch(r"UC[\w-]{22}", cid):
            raise PageError("Kanalın numarası bilinmiyor")
        await self.ensure()
        await self._go(f"{self.studio}/channel/{cid}/editing/profile")
        took = []
        if name:
            box = await self._until(lambda: self._field(_NAME, 0), say, "Studio'da kanal adı kutusunu bulamadım; açtığım pencerede bu kanalın 'Özelleştirme' sayfasını aç.")
            await box.fill(name)
            took.append("ad")
        if picture and await self._put(picture):
            took.append("profil resmi")
        if not took:
            raise PageError("Studio sayfasında değiştirilecek yeri bulamadım")
        save = await self._until(lambda: self._button(re.compile(r"^\s*(yayınla|publish)\s*$", re.I)), say, "Yayınla düğmesi açılmadı; açtığım pencerede kontrol edip kendin bas.")
        await save.click()

        async def quiet():
            return await self._button(re.compile(r"^\s*(yayınla|publish)\s*$", re.I)) is None
        await self._until(quiet, say, "YouTube değişikliği henüz kaydetmedi; açtığım pencerede bir uyarı varsa cevapla.")
        await self.hide()
        return took


_one: ChannelOpener | None = None


def opener() -> ChannelOpener:
    global _one
    if _one is None:
        _one = ChannelOpener()
    return _one


def accounts(say=lambda t: None) -> list[str]:
    o = opener()
    with o.busy:
        return o.call(o.accounts(say), WAIT + 120)


def open_channel(account: str, brand: dict, picture: Path | None, say=lambda t: None) -> dict:
    o = opener()
    with o.busy:
        return o.call(o.open(account, brand, picture, say), 4 * WAIT)


def dress(cid: str, *, name: str = "", picture: Path | None = None, say=lambda t: None) -> list[str]:
    o = opener()
    with o.busy:
        return o.call(o.dress(cid, name=name, picture=picture, say=say), 3 * WAIT)

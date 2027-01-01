"""Opening a YouTube channel on YouTube's own page, in the owner's Chrome; Google has no other door for it.

    accounts    which Google accounts are signed in there, each with the number Google gives it
    _enter      YouTube with exactly that account; the page itself says whose session it is, and when it is another one nothing is done
    open        account → channel list → "Kanal oluştur" → name, handle → create → the new channel's id, read from the page → its picture in Studio
    dress       name and round picture of a channel that is already there (YouTube Studio)
    _back       YouTube is left with the account and channel the owner had been using, for it is his own Chrome

One channel for one yes. A sign-in, a code, a picture puzzle or a phone check is the owner's: the window comes forward and waits. When
the page looks different from what is known here, it comes forward too and says what to press; nothing is guessed, and a channel is
only reported when its id was read. Where the buttons and boxes are is written in the extension (opYoutube in browser_bridge/background.js).
"""
from __future__ import annotations

import asyncio
import base64
import mimetypes
import re
import time
from pathlib import Path
from urllib.parse import quote, urlsplit

from core.bg_chrome import BgWindow, PageError
from core.chrome_bridge import BridgeError
from core.swallowed import note as _swallowed

SWITCHER = "https://www.youtube.com/channel_switcher"
STUDIO = "https://studio.youtube.com"
ME = "https://myaccount.google.com/u/{n}/"
SIGNIN = "https://www.youtube.com/signin?action_handle_signin=true&authuser={n}{brand}&next={next}&skip_identity_prompt=true"
ADD = "https://accounts.google.com/AddSession?continue=https%3A%2F%2Fmyaccount.google.com%2F"
MOST = 10                                  # Google lets ten accounts be signed in side by side
WAIT = 420.0
_CHANNEL = re.compile(r"/channel/(UC[\w-]{22})")
_CID = re.compile(r"UC[\w-]{22}")


def _gone(exc: BaseException) -> bool:
    """The window or Chrome itself was closed; anything else is a page that is just changing."""
    return isinstance(exc, BridgeError) and re.search(r"pencere yok|sekme yok|bağlı değil|No (tab|window) with id", str(exc)) is not None


class ChannelOpener(BgWindow):
    name = job = "youtube-channel"

    def __init__(self, bridge=None, *, switcher: str = SWITCHER, studio: str = STUDIO, me: str = ME, signin: str = SIGNIN, add: str = ADD, pace: float = 1.0):
        super().__init__(bridge)
        self.switcher, self.studio, self.me, self.signin, self.add = switcher, studio, me, signin, add
        self.pace = pace                       # a test's pages need no waiting for
        self.pressed = False                   # the one step that cannot be taken back was taken
        self.his: tuple[str, str] | None = None  # the account and channel the owner's YouTube was with before

    # ── one step on the page ────────────────────────────────────────────────
    async def _step(self, kind: str, **what):
        return await self.ask("youtube", 15, kind=kind, **what)

    async def _look(self) -> dict:
        """What the page shows; {} while it is changing."""
        try:
            return await self._step("look") or {}
        except BridgeError as exc:
            if _gone(exc):
                raise
            _swallowed(exc)
            return {}

    async def _rest(self, seconds: float) -> None:
        await asyncio.sleep(max(0.1, seconds * self.pace))

    async def _go(self, url: str) -> dict:
        """To this page; what it shows. A slow one is tried twice."""
        for turn in range(2):
            try:
                await self._step("mark")                               # the page being left must not be taken for the new one
            except BridgeError as exc:
                _swallowed(exc)                                        # no window yet, or a page of nobody's
            try:
                await self.ask("open", 60, url=url)
            except BridgeError as exc:                                 # an address holds more than it should tell: only the site is written down
                print(f"[YouTube] {urlsplit(url).hostname}: {type(exc).__name__} ({turn + 1}. deneme)")
                if "bağlı değil" in str(exc):
                    raise
            end = time.monotonic() + max(2.0, 20 * self.pace)
            while time.monotonic() < end:
                now = await self._look()
                if now.get("ready"):
                    await self._rest(2)
                    return await self._look() or now
                await asyncio.sleep(0.4)
        raise PageError(f"{urlsplit(url).hostname} sayfası açılmadı, iki kez denedim; internetine bakıp yeniden dene")

    async def _press(self, what: str) -> bool:
        return bool((await self._step("press", what=what) or {}).get("ok"))

    @staticmethod
    def _guard(now: dict) -> str:
        """What only the owner can do now, or ""."""
        url = str(now.get("url") or "")
        if re.search(r"accounts\.google\.com/.*(signin/(v\d/)?(identifier|challenge|rejected)|/challenge/|ServiceLogin)", url) or now.get("password"):
            return "Google giriş ya da doğrulama istiyor; açtığım pencerede sen tamamla, ben beklerim."
        if now.get("captcha"):
            return "Google robot olmadığını soruyor; açtığım pencerede sen cevapla, ben beklerim."
        if re.search(r"youtube\.com/verify", url):
            return "YouTube telefonla doğrulama istiyor; açtığım pencerede numaranı kendin gir, ben beklerim."
        return ""

    async def _clear(self, say) -> None:
        why = self._guard(await self._look())
        if why:
            async def still():
                now = await self._look()
                return not now or bool(self._guard(now))
            await self.attention(say, why, still, time.monotonic() + WAIT * self.pace)

    async def _until(self, look, say, why: str, seconds: float = 25):
        """Wait for something on the page; when it does not come, the owner is shown the page and may do the step himself."""
        end = time.monotonic() + max(2.0, seconds * self.pace)
        while time.monotonic() < end:
            try:
                await self._clear(say)
                got = await look()
            except BridgeError as exc:                                 # the page is just changing
                if _gone(exc):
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
        await self.attention(say, why, still, time.monotonic() + max(3.0, WAIT * self.pace))
        return found[-1]

    async def _has(self, what: str, say, why: str) -> None:
        """Wait until the page has this button or box."""
        await self._until(lambda: self._step("has", what=what), say, why)

    # ── the accounts ────────────────────────────────────────────────────────
    @staticmethod
    def _whose(now: dict) -> dict:
        """{"email", "name"} of the account this Google page belongs to; {} when it does not say."""
        for text in now.get("who") or []:
            m = re.search(r"(?:[:：]\s*(?P<name>[^\n(]*?))?\s*\(?(?P<mail>[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+)\)?", str(text))
            if m:
                return {"email": m["mail"].lower(), "name": " ".join((m["name"] or "").split())}
        return {}

    async def _signed_in(self) -> list[dict]:
        """[{"n", "email", "name"}]: Google's own number for every account that is signed in here."""
        out: list[dict] = []
        for n in range(MOST):
            now = await self._go(self.me.format(n=n))
            if "accounts.google." in now.get("url", "") or self._guard(now):
                break
            at = re.search(r"/u/(\d+)", now.get("url", ""))
            if n and at and int(at[1]) != n:                           # an unknown number is sent back to the first account
                break
            who = self._whose(now)
            for _i in range(6):
                if who:
                    break
                await self._rest(1)
                who = self._whose(await self._look())
            if not who or any(a["email"] == who["email"] for a in out):
                break
            out.append({"n": n, **who})
        return out

    async def _inside(self, rows: list[dict], say) -> list[dict]:
        """Each account with the channels in it, as YouTube's own list shows them; "inside" is left out where the list did not come."""
        if self.his is None:
            now = await self._go(self.switcher)
            if re.fullmatch(r"\d+", str(now.get("session") or "")):
                self.his = (now["session"], str(now.get("brand") or ""))
        for r in rows:
            say(f"{r['email']} hesabının kanallarına bakılıyor")
            try:
                now = await self._go(self._as(r["n"], "", self.switcher))
                await self._is(r["n"], r["email"])
            except PageError as exc:                                   # one account that does not answer hides no other
                _swallowed(exc)
                continue
            for _i in range(6):
                if now.get("listed"):
                    break
                await self._rest(1)
                now = await self._look()
            if now.get("listed"):
                r["inside"] = [str(x) for x in now.get("inside") or []]
        return rows

    async def look_in(self, say=lambda t: None) -> list[dict]:
        """accounts, and the channels of each."""
        return await self._inside(await self.accounts(say), say)

    async def find(self, account: str, name: str, say=lambda t: None) -> str:
        """The id of the channel of this name in this account, "" when there is none: after a creation whose end nobody saw."""
        await self.ensure()
        await self._enter(account, say)
        if name.casefold() not in [str(x).casefold() for x in (await self._look()).get("inside") or []]:
            return ""
        if not await self._step("channel", text=name):
            raise PageError(f"{account} hesabında '{name}' adında birden çok kanal var; hangisi olduğunu bilemedim")
        await self._rest(4)
        await self._go(self.switcher)
        mine = str((await self._look()).get("channel") or "")
        if _CID.fullmatch(mine) and (await self._shown(mine)).casefold() == name.casefold():
            return mine
        raise PageError(f"'{name}' kanalı {account} hesabında var ama numarasını okuyamadım")

    async def accounts(self, say=lambda t: None) -> list[dict]:
        await self.ensure()
        rows = await self._signed_in()
        return rows or await self._more([], say, "Chrome'unda açık Google hesabı yok; açtığım pencerede kanalı açacağım hesaba giriş yap, ben beklerim.")

    async def _more(self, known: list[str], say, why: str) -> list[dict]:
        """The owner signs in to one more account; all of them then. Only looked at once the sign-in page is left, so that nothing is taken from under his hands."""
        await self.ensure()
        end = time.monotonic() + max(3.0, WAIT * self.pace)
        while time.monotonic() < end:
            await self._go(self.add)

            async def still():
                url = (await self._look()).get("url", "")
                return not url or "accounts.google." in url or "/add" in url
            await self.attention(say, why, still, end)
            rows = await self._signed_in()
            if any(r["email"] not in known for r in rows):
                return rows
            why = "Bu hesap zaten vardı; açtığım pencerede başka bir Gmail hesabına giriş yap, ben beklerim."
        raise PageError("Yeni bir Google hesabına giriş yapılmadı, isteği bıraktım.")

    async def _is(self, n: int, account: str) -> None:
        """PageError unless YouTube's page is this account's."""
        now = await self._look()
        for _i in range(8):
            if now.get("session"):
                break
            await self._rest(1)
            now = await self._look()
        if now.get("session") != str(n) and not (now.get("session") == "" and account.lower() in (now.get("mails") or [])):
            raise PageError(f"YouTube {account} yerine başka bir hesapla açıldı; yanlış hesaba dokunmamak için hiçbir şey yapmadım. Yeniden deneyebilirsin")

    async def _enter(self, account: str, say, then: str = "") -> int:
        """YouTube with exactly this account; its number."""
        rows = await self._signed_in()
        row = next((a for a in rows if a["email"] == account.lower()), None)
        if not row:
            rows = await self._more([a["email"] for a in rows], say, f"{account} Chrome'unda açık değil; açtığım pencerede bu hesaba giriş yap, ben beklerim.")
            row = next((a for a in rows if a["email"] == account.lower()), None)
            if not row:
                raise PageError(f"{account} yerine başka bir hesaba giriş yapıldı; hiçbir şey yapmadım")
        if self.his is None:
            now = await self._go(self.switcher)
            if re.fullmatch(r"\d+", str(now.get("session") or "")):
                self.his = (now["session"], str(now.get("brand") or ""))
        await self._go(self._as(row["n"], "", then or self.switcher))
        await self._clear(say)
        await self._is(row["n"], account)
        return row["n"]

    def _as(self, n, brand: str, then: str) -> str:
        return self.signin.format(n=n, brand=f"&pageid={brand}" if re.fullmatch(r"\d+", brand) else "", next=quote(then, safe=""))

    async def _back(self) -> None:
        """The owner's YouTube as it was: his other tabs must not find themselves in the new channel."""
        his, self.his = self.his, None
        if his is None:
            return
        try:
            now = await self._go(self._as(*his, self.switcher))
            if now.get("session") != his[0]:
                print("[YouTube] önceki hesaba dönülemedi; sağ üstten seçilebilir")
        except (BridgeError, PageError) as exc:
            _swallowed(exc)

    async def end(self) -> None:
        """This piece of work is over: his account again, and no window left behind."""
        await self._back()
        await self.close()

    # ── a new channel ───────────────────────────────────────────────────────
    async def _write(self, what: str, text: str, say, why: str) -> str:
        """Into the box that is called so; what stands in it then."""
        async def go():
            got = await self._step("write", what=what, text=text) or {}
            return got if got.get("ok") else None
        return str((await self._until(go, say, why)).get("value") or "")

    async def open(self, account: str, brand: dict, picture: Path | None, say=lambda t: None) -> dict:
        """{id, name, account, picture: bool}. PageError when there is no new channel."""
        await self.ensure()
        say(f"{account} hesabına giriyorum")
        n = await self._enter(account, say)
        before = set((await self._look()).get("channels") or [])
        await self.show()                                              # he sees his channel being opened; a page that is not painted may keep its form shut
        say("Kanal oluşturma penceresi açılıyor")
        if not await self._step("has", what="name"):
            await self._has("new", say, "'Kanal oluştur' düğmesini bulamadım; açtığım pencerede ona sen bas, devamını ben yaparım.")
            await self._press("new")
        got = await self._write("name", brand["name"], say, f"Kanal adı kutusunu bulamadım; açtığım pencerede kanal oluşturma formunu aç. Ad: {brand['name']}")
        if got != brand["name"]:                                        # Google fills in the owner's own name; it must not stay
            raise PageError("Kanal adı kutusu yazdığım adı almadı; hesabındaki ad kanala geçmesin diye durdum, kanal açılmadı")
        if await self._step("has", what="handle"):
            await self._step("write", what="handle", text=brand["handle"])
            await self._rest(2.5)
            if (await self._look()).get("refused"):                     # that @name is somebody's
                await self._step("write", what="handle", text=f"{brand['handle'][:24]}{time.strftime('%d%H%M')}")
                await self._rest(2.5)
        put = False
        await self._step("tick")                                        # "yeni bir Google hesabı oluşturduğumu anlıyorum": in the question the owner said yes to
        say("Kanal oluşturuluyor")
        await self._has("make", say, "Oluştur düğmesi açılmıyor; açtığım pencerede YouTube'un ne istediğine bak ve kendin bas.")
        await self._is(n, account)                                      # looked at once more, right before the only step that cannot be taken back
        before |= set((await self._look()).get("channels") or [])       # every channel that is there now is an old one
        self.pressed = True
        await self._press("make")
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
        return {"id": cid, "name": shown or brand["name"], "right": True, "account": account, "picture": put}

    async def _shown(self, cid: str) -> str:
        """The name everybody sees on the channel's page now."""
        return " ".join(str((await self._go(f"{self.switcher.rsplit('/', 1)[0]}/channel/{cid}")).get("title") or "").split())

    async def _face(self, cid: str) -> str:
        """The address of the round picture everybody sees now, "" when the page does not say."""
        return str((await self._go(f"{self.switcher.rsplit('/', 1)[0]}/channel/{cid}")).get("face") or "").split("=")[0]

    async def _put(self, picture: Path) -> bool:
        try:
            data = await asyncio.to_thread(picture.read_bytes)
        except OSError as exc:
            _swallowed(exc)
            return False
        end = time.monotonic() + max(1.0, 20 * self.pace)
        while not await self._step("put", name=picture.name, mime=mimetypes.guess_type(picture.name)[0] or "image/png", data=base64.b64encode(data).decode()):
            if time.monotonic() >= end:
                return False
            await asyncio.sleep(0.5)
        end = time.monotonic() + max(1.0, 15 * self.pace)              # the window in which it is cut round
        while not await self._press("done") and time.monotonic() < end:
            wrong = str((await self._look()).get("fault") or "")
            if wrong:                                                  # waiting for "Yayınla" would be waiting for nothing
                await self._press("cancel")
                raise PageError(f"Studio profil resmini almadı: {wrong}. Yayınlanan bir şey yok")
            await asyncio.sleep(0.4)
        await self._rest(2)
        return True

    async def _fresh(self, before: set[str]) -> str:
        """The id of the channel that was not there before: from the address, else from the page's own account data."""
        now = await self._look()
        if now.get("fault"):                                           # a limit of the day, too many channels: YouTube will not open it, waiting changes nothing
            raise PageError(f"YouTube kanalı açmadı: {now['fault']}")
        if not now.get("ready") or now.get("refused"):
            return ""
        m = _CHANNEL.search(now["url"])
        if m and m.group(1) not in before:
            return m.group(1)
        mine = str(now.get("channel") or "")
        return mine if _CID.fullmatch(mine) and mine not in before else ""

    # ── a channel that is there ─────────────────────────────────────────────
    async def dress(self, cid: str, *, name: str = "", picture: Path | None = None, account: str = "", say=lambda t: None) -> list[str]:
        """Name and round picture in YouTube Studio's own editor; what was saved."""
        if not _CID.fullmatch(cid):
            raise PageError("Kanalın numarası bilinmiyor")
        await self.ensure()
        if account:
            now = await self._shown(cid)
            await self._enter(account, say)
            if now and await self._step("channel", text=now):          # Studio opens only for the channel that is chosen
                await self._rest(4)
        return await self._dressed(cid, name, picture, say)

    async def _dressed(self, cid: str, name: str, picture: Path | None, say) -> list[str]:
        """_studio, and the round picture only counts once everybody sees another one."""
        old = await self._face(cid) if picture else ""
        took = await self._studio(cid, name, picture, say)
        if "profil resmi" in took:
            say("Profil resmi YouTube'da görünüyor mu bakılıyor")
            end = time.monotonic() + max(3.0, 60 * self.pace)
            while await self._face(cid) in ("", old):
                if time.monotonic() >= end:
                    took.remove("profil resmi")
                    break
                await self._rest(6)
        return took

    async def _studio(self, cid: str, name: str, picture: Path | None, say) -> list[str]:
        await self._go(f"{self.studio}/channel/{cid}/editing/profile")
        await self.show()

        async def right():                                             # Studio sends one who may not edit this channel to his own
            now = await self._look()
            url = now.get("url", "")
            return f"/channel/{cid}/" in url and "accounts.google." not in url and not now.get("denied")      # the address stays the same on "izniniz yok"
        await self._until(right, say, "Studio bu kanalı açmadı; açtığım pencerede 'Hesap değiştir'e basıp bu kanalı seç. Yanlış kanala dokunmuyorum, beklerim.")
        took = []
        if name:
            got = await self._write("name", name, say, "Studio'da kanal adı kutusunu bulamadım; açtığım pencerede bu kanalın 'Özelleştirme' sayfasını aç.")
            if got != name:
                raise PageError("Studio kanal adını almadı; hiçbir şey kaydetmedim")
            took.append("ad")
        if picture and await self._put(picture):
            took.append("profil resmi")
        if not took:
            raise PageError("Studio sayfasında değiştirilecek yeri bulamadım")
        await self._has("publish", say, "Yayınla düğmesi açılmadı; açtığım pencerede kontrol edip kendin bas.")
        await self._press("publish")

        async def quiet():
            return bool((await self._look()).get("ready")) and not await self._step("has", what="publish")
        await self._until(quiet, say, "YouTube değişikliği henüz kaydetmedi; açtığım pencerede bir uyarı varsa cevapla.")
        return took

    # ── the owner's leave for FRIDAY ────────────────────────────────────────
    async def leave(self, cid: str, name: str, account: str, say=lambda t: None) -> str:
        """Google's page that deletes exactly this channel, in front of the owner; its id. Nothing is pressed there: the password and the last click are his."""
        await self.ensure()
        await self._enter(account, say)
        inside = [str(x).casefold() for x in (await self._look()).get("inside") or []]
        if inside.count(name.casefold()) != 1:
            raise PageError(f"{account} hesabında '{name}' adında {'birden çok kanal var' if name.casefold() in inside else 'bir kanal göremedim'}; yanlış kanal silinmesin diye durdum")
        if not await self._step("channel", text=name):
            raise PageError(f"'{name}' kanalını seçemedim; hiçbir şey silinmedi")
        await self._rest(4)
        if not cid:
            cid = str((await self._go(self.switcher)).get("channel") or "")
        if not _CID.fullmatch(cid) or (await self._shown(cid)).casefold() != name.casefold():
            raise PageError(f"Seçilen kanalın '{name}' olduğundan emin olamadım; hiçbir şey silinmedi")
        await self._go(f"{self.studio}/channel/{cid}")

        async def right():
            now = await self._look()
            return f"/channel/{cid}" in str(now.get("url") or "") and not now.get("denied")

        async def link():
            to = str((await self._step("leaving") or {}).get("href") or "")
            return to if urlsplit(to).netloc in ("myaccount.google.com", urlsplit(self.studio).netloc) else ""
        await self._until(right, say, "Studio bu kanalı açmadı; açtığım pencerede 'Hesap değiştir'e basıp bu kanalı seç.")
        say("Kanalın silme sayfası açılıyor")
        await self._go(await self._until(link, say, "Silme bağlantısını bulamadım; açtığım pencerede YouTube Studio'nun sol altındaki dişliye bas, 'Kanal' bölümünün 'Gelişmiş ayarlar' sekmesini aç; gerisini ben yaparım."))
        await self.show()
        return cid

    async def consent(self, url: str) -> None:
        """Google's permission page, where the new channel's account is signed in; the owner presses."""
        await self.ensure()
        await self._go(url)
        await self.show()

    async def trouble(self) -> str:
        """What Google's page says went wrong, in words the owner can act on; "" while it is well."""
        if re.search(r"access_denied|erişim engellendi|access blocked", str((await self._look()).get("text") or ""), re.I):
            return ("Google bu hesaba izin vermedi, çünkü uygulaman 'deneme' durumunda. console.cloud.google.com → Google Auth Platform → Audience sayfasında 'Uygulamayı yayınla'ya bas ya da bu Gmail'i test kullanıcılarına ekle, sonra yeniden bağla")
        return ""


_one: ChannelOpener | None = None


def opener() -> ChannelOpener:
    global _one
    if _one is None:
        _one = ChannelOpener()
    return _one


def _do(make, seconds: float, what: str, say=lambda t: None, turns: int = 1, stay: bool = False):
    """One piece of work on the page, `make(o, told)`. When it stops halfway the owner hears at which step and why, never a bare error name;
    what is safe to do twice (turns=2) is tried once more in a new window first. stay: the page is still needed by the owner."""
    o, at = opener(), [what]

    def told(text: str) -> None:
        at[0] = text
        say(text)
    with o.busy:
        for turn in range(turns):
            o.pressed = False
            job, well = o.submit(make(o, told)), False
            try:
                got = job.result(seconds)
                well = True
                return got
            except PageError:
                raise
            except (TimeoutError, BridgeError) as exc:
                job.cancel()                                           # it must not go on under the next job's hands
                print(f"[YouTube] '{at[0]}' adımında {type(exc).__name__}: {str(exc)[:1500]}")
                if turn + 1 < turns:
                    continue
                why = "Chrome penceresi kapandı" if _gone(exc) else "sayfa zamanında cevap vermedi"
                more = ". 'Oluştur'a basılmıştı: yeniden denemeden önce YouTube'da kanalın açılıp açılmadığına bak" if o.pressed else ". Hiçbir şey değişmedi; yeniden deneyebilirsin" if turns > 1 or "kanal açma" in what else ". Yeniden deneyebilirsin"
                raise PageError(f"'{at[0]}' adımında durdum: {why}{more}") from exc
            finally:
                if not (stay and well):
                    _leave(o)


def _leave(o: ChannelOpener) -> None:
    """The window is put away and YouTube given back as it was, whatever came of the work."""
    try:
        o.call(o.end(), 90)
    except Exception as exc:                                           # noqa: BLE001 - Chrome was closed
        _swallowed(exc)


def accounts(say=lambda t: None) -> list[dict]:
    """[{"n", "email", "name"}] signed in to the owner's Chrome."""
    return _do(lambda o, told: o.accounts(told), 2 * WAIT, "Google hesaplarına bakma", say, turns=2)


def look_in(say=lambda t: None) -> list[dict]:
    """accounts, each with "inside": the names of its channels."""
    return _do(lambda o, told: o.look_in(told), 3 * WAIT, "Google hesaplarının kanallarına bakma", say, turns=2)


def find(account: str, name: str, say=lambda t: None) -> str:
    return _do(lambda o, told: o.find(account, name, told), 2 * WAIT, "Açılan kanalı arama", say)


def was_pressed() -> bool:
    """Did the last piece of work press "Kanal oluştur"? Then the channel may be there although its end was not seen."""
    return opener().pressed


def another(known: list[str], say=lambda t: None) -> list[dict]:
    """The owner signs in to one more Gmail in the window that comes forward; all accounts then."""
    why = "Açtığım pencerede kanal için kullanacağım öteki Gmail'e giriş yap, ben beklerim. Zaten açık olan hesaplarına dokunmuyorum."
    return _do(lambda o, told: o._more(known, told, why), 3 * WAIT, "Öteki Gmail'e giriş", say)


def open_channel(account: str, brand: dict, picture: Path | None, say=lambda t: None) -> dict:
    return _do(lambda o, told: o.open(account, brand, picture, told), 6 * WAIT, "kanal açma", say)


def dress(cid: str, *, name: str = "", picture: Path | None = None, account: str = "", say=lambda t: None) -> list[str]:
    return _do(lambda o, told: o.dress(cid, name=name, picture=picture, account=account, say=told), 5 * WAIT, "Studio'da görünümü değiştirme", say)


def leave(cid: str, name: str, account: str, say=lambda t: None) -> str:
    return _do(lambda o, told: o.leave(cid, name, account, told), 4 * WAIT, "Kanalın silme sayfasını açma", say)


def consent(url: str) -> None:
    _do(lambda o, _told: o.consent(url), 150, "Google izin sayfasını açma", turns=2, stay=True)


def trouble() -> str:
    try:
        return opener().call(opener().trouble(), 20)
    except Exception as exc:                                           # not knowing is no trouble: the owner's answer is still waited for
        _swallowed(exc)
        return ""


def put_away() -> None:
    try:
        opener().call(opener().close(), 20)
    except Exception as exc:
        _swallowed(exc)

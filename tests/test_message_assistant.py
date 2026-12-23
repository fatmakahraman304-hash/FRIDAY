"""Telegram, the way WhatsApp is done. The two pages below carry the class names, attributes and nesting of Telegram's own public
source (morethanwords/tweb = /k/, Ajaxy/telegram-tt = /a/), so the page code is tried on the structure the real site has."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import telegram_web as tg
from core import whatsapp_chat as wc
from core.voice_commands import other_message_command
from plugins import message_assistant as plug
from tests import test_whatsapp_assistant as base

Ui, op_source = base.Ui, base.op_source

COMMON = """
const chats = {'Ahmet': {id: '101', m: [['in', 'Merhaba, yarın müsait misin?']], un: 1}, 'Ayşe': {id: '102', m: [['out', 'selam']], un: 0},
  'Şantiye': {id: '-900', m: [['in', 'a', 'Ali'], ['in', 'b', 'Veli']], un: 3}};
let open = '', n = 10; const ids = {}; const id = (c, i) => { ids[c] = ids[c] || []; while (ids[c].length <= i) ids[c].push(n++); return ids[c][i]; };
function arrive(c, t) { chats[c].m.push(['in', t]); if (open !== c) chats[c].un++; draw(true); }
function sent() { const b = box(); chats[open].m.push(['out', b.innerText.trim()]); b.innerText = ''; draw(false); }
function draw(keep) { side(); if (open) { const b = box(), was = keep && b ? b.innerText : ''; middle(was); } }
"""
K = """<body><div id="column-left"><div class="input-search"><input class="input-field-input input-search-input"></div><div class="chatlist-container"><ul class="chatlist"></ul></div></div>
<div id="column-center"><div class="chats-container"><div class="chat"></div><div class="chat active"></div></div></div><script>""" + COMMON + """
const box = () => document.querySelector('.chat.active .input-message-input:not(.input-field-input-fake)');
const find = document.querySelector('.input-search-input');
function side() { const q = find.value.toLowerCase(); document.querySelector('.chatlist').innerHTML = Object.entries(chats).filter(([c]) => c.toLowerCase().includes(q)).map(([c, v]) =>
  `<a class="row no-wrap row-with-padding row-clickable hover-effect chatlist-chat chatlist-chat-bigger row-big" data-peer-id="${v.id}"><div class="row-row row-title-row dialog-title"><div class="row-title no-wrap user-title"><span class="peer-title" dir="auto">${c}</span></div><div class="dialog-title-details"><span class="message-status sending-status"></span><span class="message-time">18:0${v.m.length % 10}</span></div></div><div class="row-row row-subtitle-row dialog-subtitle"><div class="row-subtitle no-wrap"><span class="dialog-subtitle-flex">${v.m.at(-1)[1]}</span></div>${v.un ? `<div class="dialog-subtitle-badge badge badge-22 dialog-subtitle-badge-unread is-visible unread">${v.un}</div>` : ''}</div></a>`).join(''); }
document.querySelector('.chatlist').addEventListener('mousedown', e => { const r = e.target.closest('.chatlist-chat'); if (!r || e.button) return; open = Object.keys(chats).find(c => chats[c].id === r.dataset.peerId); chats[open].un = 0; draw(false); });
function middle(was) { const v = chats[open]; document.querySelector('.chat.active').innerHTML = `<div class="sidebar-header topbar"><div class="chat-info-container"><div class="chat-info"><div class="person"><div class="content"><div class="top"><div class="user-title"><span class="peer-title" dir="auto">${open}</span></div></div></div></div></div></div></div>
  <div class="bubbles"><div class="bubbles-inner"><section class="bubbles-date-group"><div class="bubble service is-date"><div class="bubble-content"><div class="service-msg">Today</div></div></div><div class="bubbles-group">` + v.m.map((m, i) =>
  `<div data-mid="${id(open, i)}" data-peer-id="${v.id}" class="bubble hide-name ${m[0] === 'in' ? 'is-in' : 'is-out'} can-have-tail"><div class="bubble-content-wrapper"><div class="bubble-content">${m[2] ? `<div class="colored-name name floating-part"><span class="peer-title">${m[2]}</span></div>` : ''}<div class="message spoilers-container"><span class="translatable-message">${m[1]}</span><span class="time"><span class="i18n">18:00</span><div class="time-inner"><span class="i18n">18:00</span></div></span></div></div></div></div>`).join('') +
  `</div></section></div></div><div class="chat-input chat-input-main"><div class="rows-wrapper"><div class="input-message-container"><div class="input-message-input is-empty i18n scrollable" contenteditable="true" data-placeholder="Message">${was}</div><div class="input-message-input input-field-input-fake"></div></div></div><div class="btn-send-container"><button class="btn-icon btn-circle btn-send animated-button-icon record"></button></div></div>`;
  const b = box(), s = document.querySelector('.btn-send'); b.addEventListener('input', () => { s.classList.toggle('send', !!b.innerText.trim()); s.classList.toggle('record', !b.innerText.trim()); }); s.onclick = () => s.classList.contains('send') ? sent() : (window.recorded = 1); }
find.addEventListener('input', side); side();</script></body>"""
A = """<body><div id="UiLoader"><div id="Main"><div id="LeftColumn"><div class="LeftMainHeader"><div class="SearchInput"><input id="telegram-search-input" class="form-control"></div></div><div class="chat-list custom-scroll"></div></div><div id="MiddleColumn"></div></div></div><script>""" + COMMON + """
const box = () => document.getElementById('editable-message-text');
const find = document.getElementById('telegram-search-input');
function side() { const q = find.value.toLowerCase(); document.querySelector('.chat-list').innerHTML = Object.entries(chats).filter(([c]) => c.toLowerCase().includes(q)).map(([c, v]) =>
  `<div class="ListItem Chat chat-item-clickable ${v.id[0] === '-' ? 'group' : 'private'} has-ripple" data-c="${c}"><a class="ListItem-button" role="button" tabindex="0" href="#${v.id}"><div class="status"></div><div class="info"><div class="info-row"><div class="title"><h3 dir="auto" role="button" class="fullName">${c}</h3></div><div class="separator"></div><div class="LastMessageMeta"><span class="time">18:00</span></div></div><div class="subtitle"><p class="last-message shared-canvas-container" dir="auto">${v.m.at(-1)[1]}</p>${v.un ? `<div class="x1"><div class="x2 x3" data-testid="chat-unread"><span>${v.un}</span></div></div>` : ''}</div></div></a></div>`).join('');
  document.querySelectorAll('.ListItem-button').forEach(b => b.addEventListener('click', e => { e.preventDefault(); open = b.parentElement.dataset.c; chats[open].un = 0; draw(false); })); }
function middle(was) { const v = chats[open]; document.getElementById('MiddleColumn').innerHTML = `<div class="messages-layout"><div class="MiddleHeader"><div class="chat-info-wrapper"><div class="ChatInfo"><div class="info"><div class="title"><h3 dir="auto" class="fullName">${open}</h3></div>${v.id[0] === '-' ? '<span class="status"><span class="group-status">5 members</span></span>' : '<span class="status"><span class="user-status">online</span></span>'}</div></div></div></div><div class="MessageList custom-scroll"><div class="messages-container">` + v.m.map((m, i) =>
  `<div id="message-${id(open, i)}" class="Message message-list-item allow-selection first-in-group ${m[0] === 'out' ? 'own' : ''} shown open" data-message-id="${id(open, i)}"><div class="message-content-wrapper"><div class="message-content text has-shadow"><div class="content-inner" dir="auto">${m[2] ? `<div class="message-title" dir="ltr"><span class="message-title-name-container"><span class="message-title-name"><span class="sender-title">${m[2]}</span></span></span></div>` : ''}<div class="text-content clearfix with-meta" dir="auto">${m[1]}<span class="MessageMeta" dir="ltr"><span class="message-time">18:00</span></span></div></div></div></div></div>`).join('') +
  `</div></div><div class="Composer"><div class="composer-wrapper"><div class="message-input-wrapper"><div id="message-input-text"><div class="custom-scroll input-scroller"><div class="input-scroller-content"><div id="editable-message-text" class="form-control allow-selection" contenteditable="true" role="textbox" dir="auto" tabindex="0" aria-label="Message">${was}</div></div></div></div></div></div><button class="Button record main-button default secondary round click-allowed" type="button"></button></div></div>`;
  const b = box(), s = document.querySelector('.main-button'); b.addEventListener('input', () => { s.classList.toggle('send', !!b.innerText.trim()); s.classList.toggle('record', !b.innerText.trim()); }); s.onclick = () => s.classList.contains('send') ? sent() : (window.recorded = 1); }
find.addEventListener('input', side); side();</script></body>"""


class TgBridge:
    version = "1.12.0"

    def __init__(self, page):
        self.page, self.fn = page, op_source("opTg")

    def call(self, op, timeout=20, **kw):
        if op != "tg":
            return {}
        return self.page.evaluate(f"([k, a]) => ({self.fn})(k, a)", [kw["kind"], {k: kw.get(k, "") for k in ("title", "text", "last")}])


class Telegram(unittest.TestCase):
    setUpClass, tearDownClass = classmethod(base.InChromium.setUpClass.__func__), classmethod(base.InChromium.tearDownClass.__func__)

    def each(self):
        for name, html in (("k", K), ("a", A)):
            with self.subTest(version=name), tempfile.TemporaryDirectory() as tmp:
                page = self.browser.new_page()
                page.set_content(html)
                self.now = 1000.0
                wa = tg.Telegram(TgBridge(page), sleep=lambda s, page=page: page.wait_for_timeout(min(s, 0.02) * 1000))
                yield page, wa, Path(tmp)
                self.assertIsNone(page.evaluate("window.recorded || null"), "ses kaydı düğmesine bastı")
                page.close()

    def assistant(self, wa, tmp, think):
        a = wc.Assistant(wa, think, tmp / "j.json", clock=lambda: self.now, tag="telegram", tool="message_assistant")
        a.ui, a.start = Ui(), lambda: None
        return a

    def ticks(self, a, n=4):
        for _ in range(n):
            a.tick()
            self.now += wc.GROUP_SETTLE + 1

    def test_reading_the_page(self):
        for page, wa, _tmp in self.each():
            self.assertEqual([(r["title"], r["unread"], r["preview"], r["group"]) for r in wa.chats()],
                             [("Ahmet", 1, "Merhaba, yarın müsait misin?", False), ("Ayşe", 0, "selam", False), ("Şantiye", 3, "b", True)])
            self.assertEqual(wa.open_chat("Ahmet"), "Ahmet")
            got = wa.read()
            self.assertEqual([(m["text"], m["out"]) for m in got["messages"]], [("Merhaba, yarın müsait misin?", False)])
            self.assertEqual(got["group"], "")
            wa.open_chat("Şantiye")
            got = wa.read()
            self.assertTrue(got["group"])
            self.assertEqual([m["author"] for m in got["messages"]], ["Ali", "Veli"])
            with self.assertRaises(tg.WhatsAppError):
                wa.open_chat("Kimse")

    def test_guards(self):
        for page, wa, _tmp in self.each():
            wa.open_chat("Ahmet")
            last = wa.read()["messages"][-1]["id"]
            page.evaluate("arrive('Ahmet', 'bir de fiyat?')")
            self.assertEqual(wa.send("Ahmet", "Tamam", last)[0], "changed")
            self.assertEqual(wa.read()["draft"], "")
            last = wa.read()["messages"][-1]["id"]
            self.assertEqual(wa.send("Ayşe", "yanlış", last)[0], "failed")
            self.assertEqual(wa.send("Ahmet", "Tamam 😊", last)[0], "sent")

    def test_a_conversation(self):
        for page, wa, tmp in self.each():
            said = iter(["Merhaba, ben FRIDAY, Murat'ın yapay zekâ asistanıyım. Kaçta?", "Harika, not aldım."])
            a = self.assistant(wa, tmp, lambda *_: {"reply": next(said)})
            job = a.take_over("Ahmet", "", "randevu")
            self.ticks(a)
            page.evaluate("arrive('Ahmet', '3 olur')")
            self.ticks(a)
            self.assertEqual(page.evaluate("chats['Ahmet'].m.map(m => m[0])"), ["in", "out", "in", "out"], a.ui.logs)
            self.assertEqual(job["app"], "Telegram")
            self.assertTrue(a.ui.logs[-1].startswith("[telegram] Ahmet"))

    def test_only_people_are_announced(self):
        for page, wa, tmp in self.each():
            a = self.assistant(wa, tmp, lambda *_: None)
            a.watch(True)
            a.tick()
            page.evaluate("arrive('Şantiye', 'x')")
            a.tick()
            self.assertEqual(a.ui.said, [])
            page.evaluate("arrive('Ayşe', 'nerdesin')")
            a.tick()
            self.assertEqual(len(a.ui.said), 1)
            self.assertIn("message_assistant action=take_over platform=telegram", a.ui.said[0])

    def test_the_skeleton_holds_nobodys_words(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.set_content("""<div role="main"><div aria-label="Messages in conversation with Ahmet Yılmaz"><a href="/direct/t/123456789/?x=1" role="link"><img alt="Ahmet Yılmaz'ın profil fotoğrafı"><span>Ahmet Yılmaz</span></a>
          <div role="row"><span>gizli mesaj 0533</span></div><div role="textbox" contenteditable="true" aria-label="Mesaj"></div><div role="button">Send</div></div></div>""")
        got = page.evaluate(f"() => ({op_source('opSkeleton')})()")
        for secret in ("Ahmet", "ılmaz", "gizli", "mesaj 0", "533", "123456789"):
            self.assertNotIn(secret, got["text"])
        for useful in ('role="textbox"', 'aria-label="Mesaj"', "Send", 'href="/direct/t/X/"'):
            self.assertIn(useful, got["text"])


class Tool(unittest.TestCase):
    def test_platforms(self):
        self.assertIn("yasak", plug.run({"platform": "discord", "action": "watch_on"}))
        self.assertIn("sayfasını öğren", plug.run({"platform": "instagram", "action": "take_over", "name": "Can"}))
        self.assertIn("Hangi uygulama", plug.run({"platform": "signal", "action": "status"}))
        with tempfile.TemporaryDirectory() as tmp:
            me = wc.Assistant(tg.Telegram(object()), file=Path(tmp) / "t.json", tag="telegram", tool="message_assistant")
            with patch.object(wc, "get", lambda ui=None, platform="whatsapp": me), patch("core.confirm.request", return_value="x") as asked:
                self.assertIn("Telegram takibi kapalı", plug.run({"platform": "Telegram", "action": "status"}))
                plug.run({"platform": "telegram", "action": "take_over", "name": "Ahmet", "goal": "selam ver"})
            self.assertIn("Telegram", asked.call_args.args[1])
            self.assertEqual(me.jobs, [])

    def test_words(self):
        for said, want in {"Telegram'ı takip et": ("telegram", "watch_on"), "Telegram takibini kapat": ("telegram", "watch_off"),
                           "Instagram sayfasını öğren": ("instagram", "learn"), "Messenger'ın sayfasını tanı": ("messenger", "learn"),
                           "Telegram'ı aç": ("", ""), "WhatsApp'ı takip et": ("", "")}.items():
            self.assertEqual(other_message_command(said), want, said)


if __name__ == "__main__":
    unittest.main()

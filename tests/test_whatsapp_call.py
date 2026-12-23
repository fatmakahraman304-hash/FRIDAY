"""FRIDAY on WhatsApp calls: the extension's two scripts in a real Chromium with real WebRTC sound both ways, and the call desk —
who is answered, when, what must be said, how the line is given back."""
import base64
import math
import struct
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from core import whatsapp_call as wc
from core.trials._call import FakeLine, voice
from core.voice_commands import whatsapp_call_command
from plugins import whatsapp_call as plug

ROOT = Path(__file__).resolve().parent.parent
HELLO = [("out", "Merhaba, ben FRIDAY, yapay zekâ asistanıyım."), ("turn", None)]
BYE = [("tool", ("1", "end_call", {})), ("turn", None)]


class Ui:
    def __init__(self):
        self.said, self.logs, self.shown = [], [], []

    def request_say(self, t):
        self.said.append(t)

    def write_log(self, t):
        self.logs.append(t)

    def show_content(self, title, text):
        self.shown.append((title, text))


# WhatsApp Web, as far as a call goes: the other side is a second peer in the same page that plays a 440 Hz tone and
# measures what it receives. `way` is how the page plays the other side: an <audio> element or its own sound graph.
PAGE = """<html><body><div id="pane-side"></div><div id="main"><header><span dir="auto" title="Ahmet Usta">Ahmet Usta</span>
<button aria-label="Video call"></button><button aria-label="Voice call" id="dial"></button></header></div><div id="call"></div><script>
window.level = 0; window.constraintsSeen = 0;
async function connectCall(way) {
  constraintsSeen++;
  const mic = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true}});
  const a = new RTCPeerConnection(), b = new RTCPeerConnection();
  a.onicecandidate = e => e.candidate && b.addIceCandidate(e.candidate); b.onicecandidate = e => e.candidate && a.addIceCandidate(e.candidate);
  mic.getTracks().forEach(t => a.addTrack(t, mic));
  const far = new AudioContext(), osc = far.createOscillator(), d = far.createMediaStreamDestination(); osc.connect(d); osc.start();
  d.stream.getTracks().forEach(t => b.addTrack(t, d.stream));
  b.ontrack = e => { const an = far.createAnalyser(), el = new Audio(); el.muted = true; el.srcObject = e.streams[0]; el.play();
    far.createMediaStreamSource(e.streams[0]).connect(an); const buf = new Float32Array(an.fftSize);
    setInterval(() => { an.getFloatTimeDomainData(buf); level = Math.max(level, ...buf.map(Math.abs)); }, 50); };
  a.ontrack = e => { if (way === 'audio') { const el = document.createElement('audio'); el.autoplay = true; el.srcObject = e.streams[0]; document.body.append(el); }
    else { const keep = new Audio(); keep.muted = true; keep.srcObject = e.streams[0]; const c = new AudioContext(); c.createMediaStreamSource(e.streams[0]).connect(c.destination); } };
  await a.setLocalDescription(await a.createOffer()); await b.setRemoteDescription(a.localDescription);
  await b.setLocalDescription(await b.createAnswer()); await a.setRemoteDescription(b.localDescription);
  document.getElementById('call').innerHTML = '<div role="dialog"><div><span>Ahmet Usta</span><span>0:01</span></div><button aria-label="End call" onclick="this.closest(`[role=dialog]`).remove()"></button></div>';
}
function ring(name, sub, way) { document.getElementById('call').innerHTML =
  `<div role="dialog"><div><span dir="auto">${name}</span><span>${sub}</span></div><div><button aria-label="Decline"></button><button aria-label="Accept" id="acc"></button></div></div>`;
  document.getElementById('acc').onclick = () => connectCall(way); }
document.getElementById('dial').onclick = () => connectCall('audio');
</script></body></html>"""

SHIM = """window.__got = []; window.__sound = [];
window.chrome = {runtime: {connect: () => ({onMessage: {addListener: f => window.__ask = f}, onDisconnect: {addListener() {}},
  postMessage: m => m.audio ? window.__sound.push(m.audio) : window.__got.push(m)})}};"""


class InChromium(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
            cls.pw = sync_playwright().start()
        except Exception as e:
            raise unittest.SkipTest(f"playwright yok: {e}")
        args = ["--autoplay-policy=no-user-gesture-required"]
        for kw in ({}, {"executable_path": "/usr/bin/google-chrome"}):
            try:
                cls.browser = cls.pw.chromium.launch(args=args, **kw)
                return
            except Exception:
                continue
        cls.pw.stop()
        raise unittest.SkipTest("Chromium yok")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)
        for text in (SHIM, *((ROOT / "browser_bridge" / f).read_text("utf-8") for f in ("wa_call_page.js", "wa_call.js"))):
            self.page.add_init_script(text)
        self.page.route("http://localhost/wa", lambda r: r.fulfill(body=PAGE, content_type="text/html; charset=utf-8"))
        self.page.goto("http://localhost/wa")
        self.n = 0

    def ask(self, cmd, **kw):
        self.n += 1
        self.page.evaluate("m => { window.__ask(m); }", {"cmd": cmd, "n": self.n, **kw})
        self.page.wait_for_function("n => window.__got.some(m => m.n === n)", arg=self.n)
        return self.page.evaluate("n => window.__got.find(m => m.n === n).r", self.n)

    def whole(self, way):
        self.page.evaluate("w => ring('Ahmet Usta', 'WhatsApp sesli arama', w)", way)
        st = self.ask("state")
        self.assertEqual((st["phase"], st["name"], st["video"], st["group"]), ("ringing", "Ahmet Usta", False, False))
        self.assertEqual(self.ask("arm")["armed"], True)
        self.assertTrue(self.ask("press", what="answer")["ok"])
        self.page.wait_for_timeout(1200)
        st = self.ask("state")
        self.assertEqual((st["phase"], st["name"], st["page"]["mic"], st["page"]["sound"]), ("talking", "Ahmet Usta", 1, "running"))
        heard = b"".join(base64.b64decode(x) for x in self.page.evaluate("window.__sound"))
        top = max(abs(v) for v in struct.unpack(f"<{len(heard) // 2}h", heard))
        self.assertGreater(top, 3000, "karşı tarafın sesi gelmedi")
        self.assertLess(self.page.evaluate("level"), 0.05)                         # FRIDAY has said nothing yet
        tone = b"".join(struct.pack("<h", int(12000 * math.sin(i * 0.15))) for i in range(24000))
        self.assertGreater(self.ask("audio", data=base64.b64encode(tone).decode())["left"], 0.7)
        self.page.wait_for_timeout(700)
        self.assertGreater(self.page.evaluate("level"), 0.1, "FRIDAY'in sesi karşıya gitmedi")
        self.assertEqual([self.ask("state")["page"]["listen"], self.ask("listen", data="on")["listen"], self.ask("listen", data="off")["listen"]],
                         [False, True, False])
        self.assertLess(self.ask("hush")["left"], 0.1)
        self.assertTrue(self.ask("press", what="hangup")["ok"])
        self.assertEqual(self.ask("state")["phase"], "")
        self.assertFalse(self.ask("disarm")["armed"])

    def test_sound_both_ways_through_an_audio_element(self):
        self.whole("audio")

    def test_sound_both_ways_through_whatsapps_own_sound_graph(self):
        self.whole("graph")

    def test_nothing_is_touched_when_friday_is_not_on_the_call(self):
        self.page.evaluate("ring('Ahmet Usta', 'Sesli arama', 'audio')")
        self.page.evaluate("navigator.mediaDevices.getUserMedia({audio: true}).then(() => window.real = 'ok', e => window.real = e.name)")
        self.page.wait_for_function("window.real")
        self.assertNotEqual(self.page.evaluate("window.real"), "ok")                # the real device was asked, and there is none here
        self.assertEqual(self.page.evaluate("window.__sound.length"), 0)

    def test_a_group_call_is_joined_without_the_camera(self):
        self.page.evaluate("ring('🦋🧿', 'Group video call', 'audio')")
        self.page.evaluate("""() => { document.querySelector('[aria-label=Decline]').setAttribute('aria-label', 'Ignore'); document.querySelector('#acc').setAttribute('aria-label', 'Join');
          document.body.insertAdjacentHTML('afterbegin', '<button aria-label="Open" onclick="window.wrong = 1">x</button>'); }""")
        st = self.ask("state")
        self.assertEqual((st["phase"], st["name"], st["group"]), ("ringing", "🦋🧿", True))
        self.ask("arm")
        self.assertEqual(self.page.evaluate("navigator.mediaDevices.getUserMedia({video: true}).then(() => 'camera', e => e.name)"), "NotFoundError")
        self.assertEqual(self.page.evaluate("navigator.mediaDevices.getUserMedia({video: true, audio: true}).then(s => s.getVideoTracks().length)"), 0)
        self.assertTrue(self.ask("press", what="answer")["ok"])
        self.assertEqual(self.page.evaluate("[constraintsSeen, window.wrong]"), [1, None])

    def test_joining_a_call_that_is_going_on(self):
        self.ask("arm")
        self.page.evaluate("""() => { const m = document.getElementById('main');
          m.insertAdjacentHTML('beforeend', '<div class="message-in"><div>Yaz kampı grubuna davet</div><button aria-label="Katıl" onclick="window.wrong = 1"></button></div>'); }""")
        self.assertFalse(self.ask("press", what="join", data="Ahmet Usta")["ok"])   # an invitation is not a call
        self.page.evaluate("""() => { document.getElementById('main').insertAdjacentHTML('beforeend', '<div class="message-in"><div><span>Görüntülü grup araması</span><span>3 kişi</span></div><button id="jn">Katıl</button></div>');
          document.getElementById('jn').onclick = () => connectCall('audio');
          document.getElementById('pane-side').innerHTML = '<div role="row"><span dir="auto" title="Aile">Aile</span><span>Devam eden görüntülü arama</span></div><div role="row"><span dir="auto" title="Can">Can</span><span>Cevapsız arama</span></div>'; }""")
        self.assertEqual(self.ask("state")["joins"], ["Aile"])
        self.assertFalse(self.ask("press", what="join", data="Başka Grup")["ok"])
        self.assertTrue(self.ask("press", what="join", data="Ahmet Usta")["ok"])
        self.assertEqual(self.page.evaluate("[constraintsSeen, window.wrong]"), [1, None])

    def test_the_join_button_of_the_real_page(self):
        """23.12.2026: in the chat's top bar beside the members, and on the row in the list; the word "call" is nowhere near."""
        self.ask("arm")
        bar = """() => { document.querySelector('#main header').innerHTML = '<div><span dir="auto"><img alt="🦋"><img alt="🧿"><img alt="🥀"><img alt="🙏🏻"></span><span title="Aso, Mom, Murat">Aso, Mom, Murat</span></div><div><button id="jn"><span data-icon="videocam"></span><span>Join</span></button><button aria-label="Search"></button></div>';
          document.getElementById('jn').onclick = () => connectCall('audio'); }"""
        self.page.evaluate(bar)
        self.assertTrue(self.ask("press", what="join", data="🦋🧿🥀🙏🏻")["ok"])
        self.assertEqual(self.page.evaluate("constraintsSeen"), 1)
        self.page.evaluate("""() => { document.getElementById('jn').remove(); document.getElementById('pane-side').innerHTML =
          '<div role="row"><span dir="auto" title="Aso">Aso</span><span>Voice call</span></div><div role="row"><span dir="auto" title="🦋🧿🥀🙏🏻">x</span><span>Video call • 4 joined</span><button id="rw">Join</button></div>';
          document.getElementById('rw').onclick = () => window.row = 1; }""")
        self.assertEqual(self.ask("press", what="join", data="🦋🧿🥀🙏🏻")["ok"], True)
        self.assertEqual(self.page.evaluate("window.row"), 1)

    def test_only_the_owners_own_click_on_join_makes_it_his(self):
        self.page.evaluate("""() => { document.querySelector('#main header').insertAdjacentHTML('beforeend', '<button id="jn">Join</button><button id="other">Search</button>');
          document.getElementById('jn').onclick = () => ring('Aile', 'Video call • From Mom', 'audio'); }""")
        self.page.click("#other")
        self.page.evaluate("ring('Ahmet Usta', 'Sesli arama', 'audio')")
        self.assertFalse(self.ask("state")["own"])                                  # he clicked something else; the call is a real one
        self.page.evaluate("document.getElementById('call').innerHTML = ''")
        self.page.evaluate("document.getElementById('jn').click()")
        self.assertFalse(self.ask("state")["own"])                                  # a click made by code
        self.page.evaluate("document.getElementById('call').innerHTML = ''")
        self.page.click("#jn")
        self.assertTrue(self.ask("state")["own"])

    def test_a_join_window_before_the_call(self):
        self.page.evaluate("""() => { document.getElementById('call').innerHTML = '<div><span>Aile</span><button id="lob">Join call</button></div>';
          document.getElementById('lob').onclick = () => window.lobby = 1; }""")
        self.assertTrue(self.ask("confirm")["ok"])
        self.assertEqual(self.page.evaluate("window.lobby"), 1)

    def test_the_window_before_a_group_call(self):
        """23.12.2026: "Join" opens a window with the camera, the microphone, "Ignore" and a second "Join"."""
        self.page.evaluate("""() => { document.getElementById('call').innerHTML = `<div><div><span dir="auto"><img alt="🦋"><img alt="🧿"></span><span>Video call • From Mom</span></div>
          <div><div><div>You</div><div>4 in this call</div></div><div><button aria-label="Turn on camera"></button><button aria-label="Turn off microphone"></button><button>Ignore</button><button id="j2"><span data-icon="videocam"></span>Join</button></div></div></div>`;
          document.getElementById('j2').onclick = () => connectCall('audio'); }""")
        st = self.ask("state")
        self.assertEqual((st["phase"], st["name"], st["group"], st["video"]), ("ringing", "🦋🧿", True, True))
        self.ask("arm")
        self.assertTrue(self.ask("press", what="answer")["ok"])
        self.page.wait_for_timeout(800)
        st = self.ask("state")
        self.assertEqual((st["phase"], st["page"]["mic"]), ("talking", 1))

    def test_dial_only_rings_the_chat_that_was_meant(self):
        self.ask("arm")
        self.assertFalse(self.ask("press", what="dial", data="Ayşe")["ok"])
        self.assertEqual(self.page.evaluate("constraintsSeen"), 0)
        self.assertTrue(self.ask("press", what="dial", data="Ahmet Usta")["ok"])
        self.assertEqual(self.page.evaluate("constraintsSeen"), 1)

    def test_group_video_and_turkish_words(self):
        self.page.evaluate("ring('Aile', 'Grup görüntülü arama', 'audio')")
        self.page.evaluate("() => { document.querySelector('[aria-label=Decline]').setAttribute('aria-label', 'Reddet'); document.querySelector('#acc').setAttribute('aria-label', 'Yanıtla'); }")
        st = self.ask("state")
        self.assertEqual((st["phase"], st["name"], st["video"], st["group"]), ("ringing", "Aile", True, True))


class Desk(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = 0.0
        for p in (patch("core.gemini.text", return_value="Özet."), patch("core.whatsapp_chat._names", lambda m=(): ("FRIDAY", "Murat"))):
            p.start()
            self.addCleanup(p.stop)

    def desk(self, line, script, **kw):
        v = voice(script)
        d = wc.CallDesk(line, v, Path(self.tmp.name) / "c.json", sleep=lambda s: time.sleep(0.005), poll=0.01, **kw)
        d.ui = Ui()
        return d, v

    def wait(self, cond, seconds=5):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if cond():
                return True
            time.sleep(0.01)
        return False

    def over(self, d):
        self.assertTrue(self.wait(lambda: d.ui.said and not d._busy.locked()), d.ui.logs)

    def test_the_owner_answers_first_then_friday(self):
        line = FakeLine("ringing", name="Ahmet Usta")
        d, v = self.desk(line, HELLO + BYE, clock=lambda: self.now)
        since = d.tick(0.0)
        self.now = 5
        since = d.tick(since)
        self.assertNotIn("answer", line.did)
        self.now = 50
        d.tick(since)
        self.over(d)
        self.assertLess(line.did.index("arm"), line.did.index("answer"))
        self.assertEqual(line.did[-2:], ["disarm", "mute False"])
        self.assertIn("hangup", line.did)
        self.assertIn("Merhaba, ben FRIDAY, Murat adına konuşan yapay zekâ asistanıyım", v.systems[0])
        self.assertIn("Özet.", d.ui.shown[0][1])

    def test_groups_need_their_own_yes(self):
        for yes in (False, True):
            line = FakeLine("ringing", name="Aile", group=True, video=True)
            d, v = self.desk(line, HELLO + BYE, clock=lambda: self.now)
            d.groups = yes
            self.now = 1
            since = d.tick(0.0)
            self.now = 100
            d.tick(since)
            self.assertTrue(any("Aile arıyor" in x for x in d.ui.logs))
            if yes:
                self.over(d)
                self.assertIn("GROUP call", v.systems[0])
            self.assertEqual("answer" in line.did, yes)

    def test_joining_late(self):
        line = FakeLine()
        d, v = self.desk(line, HELLO + BYE)
        d.join("Aile", "dinle")
        self.over(d)
        self.assertIn("already going on", v.systems[0])
        self.assertIn("GROUP call", v.systems[0])
        self.assertNotIn("müsait değil", v.systems[0])
        self.assertEqual(line.title, "Aile")
        line = FakeLine()
        d, v = self.desk(line, HELLO)
        line.press = lambda what, title="": {"ok": False}
        d.join("Aile", "dinle")
        self.over(d)
        self.assertTrue(any("süren bir arama göremedim" in x for x in d.ui.logs))
        self.assertEqual(v.systems, [])

    def test_the_second_join(self):
        for already_open in (False, True):
            line = FakeLine("ringing" if already_open else "", name="Aile")
            press = line.press

            def two_steps(what, title="", press=press, line=line):
                if what == "join":
                    line.did.append("join")
                    line.phase = "ringing"
                    return {"ok": not already_open}
                return press(what, title)
            line.press = two_steps
            now = [0.0]
            d, v = self.desk(line, HELLO + BYE, clock=lambda: now.__setitem__(0, now[0] + 0.2) or now[0])
            d.join("Aile", "dinle")
            self.over(d)
            self.assertIn("answer", line.did)
            self.assertEqual(len(v.systems), 1, d.ui.logs)

    def test_a_window_the_owner_opened_himself_is_left_alone(self):
        line = FakeLine("ringing", name="Aile", group=True, own=True)
        d, _ = self.desk(line, HELLO, clock=lambda: self.now)
        d.groups, self.now = True, 1
        since = d.tick(0.0)
        line.more["own"] = False                                                    # the click is over, the window still open
        self.now = 100
        d.tick(since)
        self.assertNotIn("answer", line.did)
        line.phase = ""
        d.tick(since)
        line.phase = "ringing"                                                      # a real call afterwards
        since = d.tick(0.0)
        self.now = 200
        d.tick(since)
        self.assertTrue(self.wait(lambda: "answer" in line.did))

    def test_never_left_in_a_call_whose_window_is_not_recognised(self):
        line = FakeLine("ringing", name="Aile", group=True)

        def press(what, title=""):
            line.did.append(what)
            line.phase, line.mic = "", 1
            return {"ok": True}
        line.press = press
        now = [0.0]
        d, v = self.desk(line, HELLO, clock=lambda: now.__setitem__(0, now[0] + 1) or now[0])
        d.answer()
        self.over(d)
        self.assertIn("leave", line.did)
        self.assertEqual(v.systems, [])

    def test_in_a_group_she_is_heard_only_when_addressed(self):
        line = FakeLine("ringing", name="Aile", group=True)
        now = [0.0]

        def later():
            now[0] += wc.FOLLOW_UP + 1
        script = [("audio", b"1"), *HELLO, later,
                  ("in", "Ali yemek hazır mı"), ("out", "Bilmiyorum."), ("audio", b"2"), ("turn", None),            # among themselves
                  ("out", "Buyurun Ali Bey."), ("audio", b"3"), ("in", "Friday, Murat nerede?"), ("audio", b"4"), ("turn", None),
                  ("in", "Peki ne zaman gelir"), ("out", "Sorayım."), ("audio", b"5"), ("turn", None)] + BYE
        d, _ = self.desk(line, script, clock=lambda: now[0])
        heard = []
        order = line.order
        line.order = lambda cmd, **k: (heard.append(base64.b64decode(k["data"])) if cmd == "audio" else None, order(cmd, **k))[1]
        d.answer()
        self.over(d)
        self.assertEqual(heard, [b"1", b"3", b"4", b"5"])
        self.assertNotIn("Bilmiyorum", d.ui.shown[0][1])
        self.assertIn("Buyurun Ali Bey", d.ui.shown[0][1])

    def test_calling_somebody_with_a_question_for_the_owner(self):
        line = FakeLine()
        holder = {}
        script = HELLO + [("in", "Üç dolu, beş olur mu?"), ("tool", ("1", "ask_owner", {"question": "Beş olur mu?"})),
                          lambda: holder["d"].tell("olur"), ("tool", ("2", "leave_note", {"text": "yarın 17:00"}))] + BYE
        d, v = self.desk(line, script)
        holder["d"] = d
        d.dial("Ahmet Usta", "", "yarın 3'e randevu al")
        self.assertTrue(self.wait(lambda: not d._busy.locked() and any("is over" in s for s in d.ui.said)), d.ui.logs)
        self.assertIn("dial", line.did)
        self.assertTrue(any("Beş olur mu?" in s for s in d.ui.said))
        self.assertIn(("text", "[OWNER] olur"), v.told)
        self.assertIn("yarın 17:00", d.ui.shown[0][1])
        self.assertIn("ahmet usta", d.approved)

    def test_it_is_made_to_say_that_it_is_an_ai(self):
        line = FakeLine("ringing", name="Can")
        d, v = self.desk(line, [("out", "Selam, buyurun."), ("turn", None)] + BYE)
        d.answer()
        self.over(d)
        self.assertTrue(any(k == "text" and "AI assistant" in t for k, t in v.told))

    def test_the_other_side_hangs_up_or_never_answers(self):
        line = FakeLine("ringing", name="Can")

        def gone():
            line.phase = ""
        d, _ = self.desk(line, HELLO + [gone])
        d.answer()
        self.over(d)
        self.assertTrue(any("karşı taraf kapattı" in x for x in d.ui.logs), d.ui.logs)
        line = FakeLine()
        line.after_dial = ["dialing", "dialing", ""]
        d, v = self.desk(line, HELLO)
        d.dial("Can", "", "x")
        self.over(d)
        self.assertTrue(any("açmadı" in x for x in d.ui.logs), d.ui.logs)
        self.assertEqual(v.systems, [])                                             # nobody to talk to: no voice session
        self.assertEqual(line.did[-2:], ["disarm", "mute False"])

    def test_the_owner_takes_the_call(self):
        line = FakeLine("ringing", name="Can")
        d, _ = self.desk(line, HELLO)
        d.answer()
        self.assertTrue(self.wait(lambda: d.talk is not None and d.talk.lines))
        self.assertTrue(d.hand_over())
        self.assertTrue(self.wait(lambda: d.talk is None))
        self.assertNotIn("hangup", line.did)
        self.assertNotIn("disarm", line.did)                                        # his voice still goes through the line
        line.phase = ""
        self.assertTrue(self.wait(lambda: "disarm" in line.did))

    def test_the_owner_listens_in(self):
        line = FakeLine("ringing", name="Can")
        d, _ = self.desk(line, HELLO)
        d.answer()
        self.assertTrue(self.wait(lambda: d.talk is not None and d.talk.lines))
        self.assertIn("mute True", line.did)                                        # silent in the room until he asks
        self.assertFalse(d.room_is_loud())
        d.set_listen("speaker")
        self.assertEqual(line.did[-2:] if line.did[-1].startswith("mute") else line.did[-3:-1], ["listen", "mute False"])
        self.assertTrue(d.room_is_loud())                                           # the main FRIDAY stops hearing the room
        d.set_listen("headset")
        self.assertFalse(d.room_is_loud())
        d.hang_up()
        self.over(d)
        d.set_listen("speaker")
        self.assertFalse(d.room_is_loud())                                          # no call, she hears again
        self.assertEqual(wc.CallDesk(line, file=d.file).listen, "speaker")          # and the next calls are heard too

    def test_a_dead_voice_session_does_not_leave_the_line_open(self):
        line = FakeLine("ringing", name="Can")

        def boom(system):
            raise RuntimeError("anahtar yok")
        d, _ = self.desk(line, HELLO)
        d.voice = boom
        d.answer()
        self.over(d)
        self.assertIn("hangup", line.did)
        self.assertEqual(line.did[-2:], ["disarm", "mute False"])
        self.assertTrue(any("anahtar yok" in x for x in d.ui.logs))

    def test_the_tool_asks_once_per_person(self):
        d, _ = self.desk(FakeLine(), HELLO)
        with patch.object(wc, "get", lambda ui=None: d), patch("core.confirm.request", return_value="[CONFIRMATION_PENDING]") as asked, \
                patch.object(plug, "_background"), patch("plugins.whatsapp._who", lambda n: ({"name": n, "phone": ""}, "")):
            plug.run({"action": "call", "name": "Ahmet Usta", "goal": "randevu"})
            self.assertEqual(asked.call_count, 1)
            self.assertNotIn("grup", asked.call_args.args[2].lower())
            d.approved = ["ahmet usta"]
            self.assertIn("status=started", plug.run({"action": "call", "name": "Ahmet Usta", "goal": "randevu"}))
            self.assertEqual(asked.call_count, 1)
            plug.run({"action": "calls_on"})
            self.assertEqual(asked.call_count, 2)
            self.assertFalse(d.on)                                                  # nothing before the yes

    def test_words(self):
        for said, action in {"WhatsApp aramalarına sen bak": "calls_on", "WhatsApp aramalarına cevap ver": "calls_on", "WhatsApp aramalarına bakma": "calls_off",
                             "Aramayı sen aç": "answer", "Aramayı bana ver": "take", "Aramayı kapat": "hangup", "Ahmet'i ara": "", "Aramayı aç": "",
                             "Aramayı dinleyeyim": "listen", "Aramaya katıl": "join", "Grup aramasına katıl": "join", "Bende aramaya gireyim": "listen", "Aramaya sen de gir": "join", "Ben de aramayı dinleyeyim": "listen", "Aramayı kulaklıkla dinleyeyim": "listen_headset",
                             "Aramayı dinlemeyi bırak": "listen_off", "Müzik dinle": ""}.items():
            self.assertEqual(whatsapp_call_command(said), action, said)

    def test_the_real_voice_settings_are_valid(self):
        try:
            from google.genai import types as t
        except ImportError:
            self.skipTest("google-genai yok")
        t.LiveConnectConfig(response_modalities=["AUDIO"], tools=wc.TOOLS, system_instruction="x")


if __name__ == "__main__":
    unittest.main()

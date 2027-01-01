"""The phone's remote: a command survives a moment without network, and a receiver that was put on anew is found again."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "needs node")
class PhoneRemote(unittest.TestCase):
    def js(self, code):
        r = subprocess.run([NODE, "-e", code], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        return r.stdout.split("\n")

    def relay(self, answers):
        """What the page is told when the message service answers like this, one after the other; and how often, with how many different messages, it was asked."""
        return self.js("""
globalThis.window = globalThis; window.EventSource = class { constructor() { setTimeout(() => this.onopen(), 1); } close() {} };
Object.defineProperty(globalThis, 'navigator', { value: { onLine: true }, configurable: true });
const real = setTimeout; globalThis.setTimeout = (f, ms, ...a) => real(f, ms / 50, ...a);
const answers = %s, sent = [];
globalThis.fetch = async (_u, o) => { sent.push(o.body); const a = answers[Math.min(sent.length, answers.length) - 1]; if (a === 0) throw new TypeError('Load failed'); return { ok: a === 200, status: a }; };
%s
FridayRelay.send('http://192.168.1.5:18765/' + 'a'.repeat(32), 'key', 'up').then(said => { console.log(said); console.log(sent.length, new Set(sent).size); process.exit(0); });
""" % (answers, (ROOT / "web/relay.js").read_text(encoding="utf-8")))

    def test_a_dropped_line_is_tried_again_with_the_same_message(self):
        said, times, *_ = self.relay([0, 0, 200])
        self.assertIn("yanıt vermedi", said)                             # it went out; nobody is at the other end here
        self.assertEqual(times, "3 1")
        said, times, *_ = self.relay([0])
        self.assertIn("interneti koptu", said)
        self.assertEqual(times, "3 1")

    def test_a_refusal_is_not_repeated(self):
        said, times, *_ = self.relay([429])
        self.assertIn("429", said)
        self.assertEqual(times, "1 1")

    def test_a_new_receivers_key_takes_the_old_ones_place(self):
        app = (ROOT / "web/app.js").read_text(encoding="utf-8")
        adopt = re.search(r"  function adoptReceiverLan\(\) \{.*?\n  \}\n", app, re.S)[0]
        out = self.js("""
const online = d => d.on, parseLanUrl = v => v || '', save = () => {}, toast = () => {}, warmRelay = () => {};
let devices = []; const S = {}; const receiver = () => devices.filter(d => d.kind === 'receiver').sort((a, b) => b.on - a.on)[0] || null;
%s
const see = (mine, list) => { S.lanRemote = mine; devices = list; adoptReceiverLan(); console.log(S.lanRemote); };
const R = (lan, on) => ({ kind: 'receiver', lan, on });
see('', [R('new', true)]); see('old', [R('new', true)]); see('old', [R('new', true), R('old', false)]);
see('old', [R('new', false)]); see('old', [R('old', true), R('other', true)]); see('old', []);
""" % adopt)
        self.assertEqual(out[:6], ["new", "new", "new", "old", "old", "old"])

    def test_a_silent_projector_is_repaired_by_the_computer_and_the_key_goes_out_again(self):
        app = (ROOT / "web/app.js").read_text(encoding="utf-8")
        part = app[app.index("  function adoptReceiverLan() {"):app.index("  let lanPopup = null;")] + app[app.index("  /** Has the receiver another key"):app.index("  async function sendToReceiver(")]
        out = self.js("""
const real = setTimeout; globalThis.setTimeout = (f, ms, ...a) => real(f, ms / 1000, ...a);
const boxes = {}; const $ = id => boxes[id] ||= {}; const toast = () => {}, save = () => {}, sys = () => {}, tellBrain = () => {}, warmRelay = () => {}, newId = () => '';
const parseLanUrl = v => v || '', online = d => d.on, location = { origin: '' }, lanAsked = [], pcAsked = [];
const S = {}; let devices = [], works = '', later = null, pcOn = true;
const receiver = () => devices.filter(d => d.kind === 'receiver').sort((a, b) => b.on - a.on)[0] || null;
const findPc = () => ({ name: 'PC', on: pcOn });
const syncNow = async () => { if (later) { devices = later; later = null; } };
const sendToPc = async (_n, t) => { pcAsked.push(t); works = 'http://new'; later = [{ kind: 'receiver', lan: 'http://new', on: true }]; return 'PC: Projeksiyon hazır; …'; };
globalThis.window = { FridayRelay: { send: async to => { lanAsked.push(to); return to === works ? 'Tamam.' : 'Projeksiyon HTTPS komutuna yanıt vermedi.'; } } };
%s
(async () => {
  S.lanRemote = 'http://old'; console.log(await sendLanCommand('key', 'up'), lanAsked.join(), pcAsked.join(), S.lanRemote);
  works = ''; console.log(await sendLanCommand('key', 'up'), pcAsked.length);                 // straight after a repair: not again at every key
  repairedAt = 0; pcOn = false; console.log(await sendLanCommand('key', 'up'));
  process.exit(0);
})();
""" % part)
        self.assertEqual(out[0], "Tamam. http://old,http://new adb:repair: http://new")
        self.assertEqual(out[1], "Projeksiyon yanıt vermedi. 1")
        self.assertIn("bilgisayarı da açarsan", out[2])


if __name__ == "__main__":
    unittest.main()

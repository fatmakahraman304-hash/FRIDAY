"""The phone's projector remote: which way a key goes, and a receiver that was put on anew is found again."""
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

    def test_nothing_is_sent_to_a_service_that_takes_nothing_from_web_pages(self):
        """ntfy.sh answers a page with 403 "blocked"; the phone said "Load failed" at every key (1.1.2027)."""
        self.assertNotIn("fetch(", (ROOT / "web/relay.js").read_text(encoding="utf-8"))
        for file in (ROOT / "web").glob("*.js"):
            self.assertIsNone(re.search(r"fetch\([^)]*ntfy", file.read_text(encoding="utf-8")), file.name)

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

    def test_a_key_takes_the_quickest_way_there_is(self):
        app = (ROOT / "web/app.js").read_text(encoding="utf-8")
        part = app[app.index("  /** The computer's FRIDAY puts the projector right"):app.index("  async function sendToReceiver(")]
        out = self.js("""
const toast = () => {}, online = d => d.on, syncNow = async () => {}, Cloud = { ok: () => true };
let pc, rx, line, mail, went; const findPc = () => pc, receiver = () => rx;
const sendToPc = async (_n, t) => { went.push(t); return mail; }, sendToReceiver = async (_d, c) => { went.push('alici:' + c.op); return 'Alıcı yaptı.'; };
globalThis.window = { get FridayLine() { return line; } };
%s
const L = (up, said, wrong) => ({ up, open() { went.push('ara'); }, ask: async (op, a) => { went.push(op + ':' + a.kind + ':' + a.arg); if (wrong) throw new Error(wrong); return { got: { said } }; } });
const go = async (name, kind, arg, extra) => { went = []; console.log(name + '|' + await carry(kind, arg, extra) + '|' + went.join(' ')); };
(async () => {
  pc = { name: 'PC', on: true }; rx = { on: true }; mail = 'PC: home gönderildi.';
  line = L(true, 'Tamam.'); await go('hat', 'key', 'up');
  await go('chrome', 'search', 'ev planı', { where: 'chrome' });
  line = L(false); await go('hafıza', 'key', 'up');
  line = L(true, '', 'Bilgisayardaki FRIDAY bunu bilmiyor; güncellenmesi gerekebilir.'); await go('eski', 'key', 'up');
  line = L(true, '', 'Projeksiyon bağlanamadı: kapalı'); await go('ulaşamadı', 'key', 'up');
  line = undefined; pc = { name: 'PC', on: false }; await go('kapalı', 'key', 'up');
  rx = null; await go('yok', 'key', 'up');
  pc = { name: 'PC', on: true }; mail = 'PC: Projeksiyon bağlanamadı: kapalı'; await go('olmadı', 'key', 'up');
  mail = 'PC: Projeksiyon hazır; …'; went = []; console.log('onarım|' + await repairProjector() + '|' + went.join(' '));
})();
""" % part)
        rows = {r.split("|")[0]: r.split("|")[1:] for r in out if r}
        self.assertEqual(rows["hat"], ["Tamam.", "tv.do:key:up"])
        self.assertEqual(rows["chrome"][1], "tv.do:url:https://www.google.com/search?q=ev%20plan%C4%B1")
        self.assertEqual(rows["hafıza"], ["home gönderildi.", "ara adb:key:up"])
        self.assertEqual(rows["eski"][1], "tv.do:key:up ara adb:key:up")                      # a computer not updated yet still does it
        self.assertEqual(rows["ulaşamadı"], ["Alıcı yaptı.", "tv.do:key:up alici:key"])       # away from home the projector does it itself
        self.assertEqual(rows["kapalı"], ["Alıcı yaptı.", "alici:key"])
        self.assertIn("bir yol yok", rows["yok"][0])
        self.assertIn("başarısız: Projeksiyon bağlanamadı", rows["olmadı"][0])
        self.assertEqual(rows["onarım"], ["", "adb:repair:"])

    def test_a_television_is_driven_by_the_computer_and_by_the_projector_while_that_is_off(self):
        app = (ROOT / "web/app.js").read_text(encoding="utf-8")
        part = app[app.index("  const awayHub = () =>"):app.index("  function renderLanSettings() {")]
        out = self.js("""
const online = d => d.on, Cloud = { ok: () => true }, syncNow = async () => {}, went = [], opened = [], bare = t => t.replace(/^PC: /, '');
let devices = [], answer = 'Salon TV: ses 20.', mail = 'PC: yapıldı', pcOn = false, line;
const findPc = () => ({ on: pcOn }), sendToPc = async (_n, t) => { went.push('pc ' + t); return mail; }, sendToReceiver = async (_d, c) => { went.push('alici ' + c.op + c.arg); return answer; }, openAway = u => opened.push(u);
globalThis.window = { get FridayLine() { return line; } };
%s
const go = async (name, a) => { went.length = 0; console.log(name + '|' + await homeDevices(a) + '|' + went.join(' ')); };
(async () => {
  const hub = { kind: 'receiver', on: true, caps: ['devices'], home: [{ name: 'Salon TV', type: 'tv' }] };
  devices = [hub];
  await go('kapalı', { action: 'volume', value: 20 });
  await go('video', { action: 'youtube', value: 'boğaz' });
  answer = 'Modem yönetim sayfası: http://192.168.1.1/'; await homeDevices({ action: 'page' }); console.log('sayfa|' + opened.join());
  pcOn = true; await go('posta', { action: 'off' });
  line = { up: true, ask: async (op, a) => { went.push(op + ' ' + a.action); return { got: { said: 'Tamam.' } }; } }; await go('hat', { action: 'off' });
  line = { up: true, ask: async () => ({ got: { said: 'TV izin vermedi' } }) }; answer = 'Alıcı yaptı'; await go('öteki', { action: 'off' });
  answer = 'KURULAMADI — cevap vermiyor'; await go('kur', { action: 'add', ip: '192.168.1.20' });
  line = undefined; pcOn = false; hub.caps = []; await go('eski', { action: 'off' });
  hub.on = false; await go('yok', { action: 'off' });
  // another house: the old phone that was taken along
  const bag = { kind: 'receiver', carried: true, on: true, caps: ['devices'], home: [] }; hub.caps = ['devices']; hub.on = true; devices = [hub, bag]; answer = 'yaptı';
  const to = []; const real = sendToReceiver; line = { up: true, ask: async () => { to.push('ev'); return { got: { said: 'evde' } }; } };
  await go('misafir kur', { action: 'add', ip: '192.168.1.20' });
  await go('misafir boş', { action: 'off' });
  bag.home = [{ name: 'Televizyon', type: 'tv' }];
  await go('misafir kapat', { action: 'off', device: 'televizyonu' });
  await go('evdeki', { action: 'off', device: 'salon tv' });
  await go('ev dendi', { action: 'off', place: 'ev' });
  answer = 'Taşınan telefon yanıt vermedi.'; await go('misafir sustu', { action: 'off' }); console.log('sızdı|' + to.length);
  bag.on = false; await go('misafir kapalı', { action: 'off', place: 'misafir' });
})();
""" % part)
        rows = {r.split("|")[0]: r.split("|")[1:] for r in out if r}
        self.assertEqual(rows["kapalı"], ["Salon TV: ses 20.", 'alici home{"action":"volume","value":20}'])
        self.assertIn("kullanıcıya sorma", rows["video"][0])
        self.assertEqual(rows["sayfa"], ["http://192.168.1.1/"])
        self.assertEqual(rows["posta"], ["yapıldı", 'pc home:{"action":"off"}'])
        self.assertEqual(rows["hat"], ["Tamam.", "home.do off"])
        self.assertEqual(rows["öteki"][0], "Alıcı yaptı")
        self.assertIn("marka ya da model sorma", rows["kur"][0])
        self.assertTrue(rows["kur"][1].startswith("alici home"))
        self.assertIn("kendiliğinden güncellenir", rows["eski"][0])
        self.assertIn("bilgisayar da projeksiyon da kapalı", rows["yok"][0])
        for asked in ("misafir kur", "misafir kapat"):
            self.assertEqual(rows[asked][0], "Misafir evinde (taşınan telefon): yaptı")
        for asked in ("misafir boş", "evdeki", "ev dendi"):
            self.assertEqual(rows[asked][0], "evde")
        self.assertIn("yanıt vermedi", rows["misafir sustu"][0])
        self.assertEqual(rows["sızdı"], ["3"])                                # a silent guest phone never turns into an order at home
        self.assertIn("Hiçbir cihaza komut göndermedim", rows["misafir kapalı"][0])


class OnTheComputer(unittest.TestCase):
    def test_the_line_presses_the_key(self):
        from unittest import mock
        from core import adb_control, phone_panel, sync_hub
        with mock.patch.object(adb_control, "press", return_value=(True, "up gönderildi.")) as press:
            self.assertEqual(phone_panel.handle("tv.do", {"kind": "key", "arg": "up"}), {"ok": True, "got": {"said": "up gönderildi."}})
        press.assert_called_once_with("up", "")
        with mock.patch.object(adb_control, "press", return_value=(False, "Projeksiyon bağlanamadı")):
            self.assertEqual(phone_panel.handle("tv.do", {"kind": "key", "arg": "up"}), {"ok": False, "why": "Projeksiyon bağlanamadı"})
        self.assertFalse(phone_panel.handle("tv.do", {"kind": "shell", "arg": "rm"})["ok"])
        with mock.patch("plugins.home_devices.run", return_value="Salon TV kapandı.") as run, mock.patch("core.hold.on", return_value=False):
            self.assertEqual(phone_panel.handle("home.do", {"action": "off", "device": "tv", "code": "1"}), {"ok": True, "got": {"said": "Salon TV kapandı."}})
            run.assert_called_once_with({"action": "off", "device": "tv"})
            self.assertFalse(phone_panel.handle("home.do", {"action": "add", "ip": "192.168.1.5"})["ok"])
        with mock.patch.object(sync_hub, "_presence_seen") as seen:
            phone_panel.handle("here", {"v": 1, "id": "tel"})
        seen.assert_called_once_with({"v": 1, "id": "tel"})


if __name__ == "__main__":
    unittest.main()

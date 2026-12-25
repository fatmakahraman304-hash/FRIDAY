"""web/steady.js: a request that is never answered ends, and what the phone kept is read in the form it is used in."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node") or "/opt/node22/bin/node"
JS = """
const fs = require('fs'), kept = {}, went = [];
let room = 1e9;
const size = () => Object.values(kept).reduce((n, v) => n + v.length, 0);
globalThis.self = globalThis;
globalThis.localStorage = new Proxy({ getItem: k => k in kept ? kept[k] : null, removeItem: k => { went.push(k); delete kept[k]; },
  setItem: (k, v) => { if (size() - (kept[k] || '').length + v.length > room) throw new Error('QuotaExceededError'); kept[k] = v; } }, {});
let mode = 'never';
globalThis.fetch = (url, init) => new Promise((ok, no) => {
  if (init && init.signal) init.signal.addEventListener('abort', () => no(init.signal.reason));
  if (mode === 'answer') ok('cevap'); if (mode === 'fail') no(new Error('koptu'));
});
eval(fs.readFileSync(process.argv[1], 'utf8'));
const K = globalThis.FridaySteady, told = [];
globalThis.FRIDAY = { toast: t => told.push(t) };
(async () => {
  const out = {}, tried = async (...a) => { try { return await fetch(...a); } catch (e) { return 'HATA ' + e.message; } };
  K.limit = 60;
  out.never = await tried('https://a.test');
  mode = 'fail'; out.fail = await tried('https://a.test');
  mode = 'answer'; out.answer = await tried('https://a.test', { method: 'POST' });
  const odd = ['null', '"x"', '5', 'true', '{', '', '[null]', '{"a":1}', '[{"id":1}]', '[{"id":"a","due":5}]', '["k",{},3]'];
  out.rows = odd.map(v => { kept.t = v; return K.list('t', ['id', 'due']); });
  out.ids = odd.map(v => { kept.t = v; return K.list('t'); });
  out.maps = odd.map(v => { kept.t = v; return K.map('t'); });
  out.fit = K.fit({ name: null, battery: 'x', cpu: 5, text: 7, own: [1] }, { name: 'Cihaz', battery: null, cpu: null, text: '' });
  for (const k of Object.keys(kept)) delete kept[k];
  Object.assign(kept, { friday_projects: 'p'.repeat(400), friday_mem_yedek_1: 'y'.repeat(300), friday_mem: '{}' });
  room = 800; out.put = K.put('friday_rem', 'r'.repeat(300)); out.kept = Object.keys(kept).sort(); out.went = went.slice();
  out.full = K.put('friday_rem', 'r'.repeat(5000)); out.still = kept.friday_rem.length; K.put('friday_rem', 'r'.repeat(5000)); out.told = told.length;
  console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(Path(NODE).exists(), "node yok")
class Steady(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run([NODE, "-e", JS, str(ROOT / "web/steady.js")], capture_output=True, text=True, encoding="utf-8", timeout=60)
        cls.got = json.loads(r.stdout or "{}") if r.returncode == 0 else {}
        cls.problem = r.stderr[-600:]

    def test_every_request_ends(self):
        self.assertRegex(self.got.get("never", self.problem), "saniyede yanıt gelmedi")
        self.assertEqual((self.got["fail"], self.got["answer"]), ("HATA koptu", "cevap"))

    def test_what_was_kept_has_its_form(self):
        self.assertEqual([r for r in self.got["rows"] if r], [[{"id": "a", "due": 5}]])
        self.assertEqual([r for r in self.got["ids"] if r], [["k", 3]])
        self.assertEqual([m for m in self.got["maps"] if m], [{"a": 1}])
        self.assertEqual(self.got["fit"], {"name": "Cihaz", "battery": None, "cpu": 5, "text": "7", "own": [1]})

    def test_a_full_phone_keeps_what_only_it_has(self):
        self.assertTrue(self.got["put"])
        self.assertEqual(self.got["kept"], ["friday_mem", "friday_mem_yedek_1", "friday_rem"])      # what can be read again went, the backup did not
        self.assertEqual((self.got["full"], self.got["still"], self.got["told"]), (False, 300, 1))

    def test_the_page_reads_and_writes_through_it(self):
        page, app = (ROOT / "web/index.html").read_text(encoding="utf-8"), (ROOT / "web/app.js").read_text(encoding="utf-8")
        self.assertLess(page.index("steady.js"), page.index('"vault.js"'))
        for name in ("sw.js", "denetim.html"):
            self.assertIn("'steady'", (ROOT / "web" / name).read_text(encoding="utf-8"))
        self.assertEqual(re.findall(r"localStorage\.setItem\('friday_(?:mem|rem|recent|web)'", app), [])


if __name__ == "__main__":
    unittest.main()

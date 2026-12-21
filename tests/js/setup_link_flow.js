// Runs the web page's own setup-link code (web/app.js, the block between two markers) with fake
// storage, a fake network and scripted answers on the confirmation sheet. Prints a JSON report.
const fs = require('fs');
const path = require('path');
const root = path.join(__dirname, '..', '..', 'web');
const Setup = require(path.join(root, 'setup_link.js'));
const app = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
const a = app.indexOf('const Setup = window.FridaySetup;');
const b = app.indexOf('function setupLink() {');
if (a < 0 || b < 0) { console.log(JSON.stringify({ error: 'markers not found' })); process.exit(0); }
const block = app.slice(a, b);

function run(scenario) {
  const store = Object.assign({}, scenario.storage || {});
  const net = [];
  const S = Object.assign({}, scenario.S || {});
  const saved = [];
  const localStorage = { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); },
                         removeItem: k => { delete store[k]; } };
  const answers = (scenario.answers || []).slice();
  const asked = [];
  const window = { FridaySetup: Setup };
  const location = { reload() { net.push('reload'); } };
  const fetch = (...args) => { net.push(String(args[0])); return Promise.resolve({ ok: true, json: () => ({}) }); };
  const toast = () => {};
  const save = () => saved.push(JSON.stringify(S));
  const assistantName = () => 'FRIDAY';
  const f = new Function('window', 'localStorage', 'location', 'fetch', 'toast', 'save', 'S', 'assistantName',
    'answers', 'asked', block + '\naskSheet = async (lines) => { asked.push(lines.join(" ")); return answers.shift(); };' +
    '\nreturn { importSetup, confirmSetup };');
  const api = f(window, localStorage, location, fetch, toast, save, S, assistantName, answers, asked);
  const link = api.importSetup(scenario.link);
  return api.confirmSetup(link).then(ok => ({ ok, S, saved: saved.length, net, asked, store }));
}

function linkOf(obj) {
  return '#s=' + Buffer.from(JSON.stringify(obj)).toString('base64').replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

const theirs = { g: 'AIzaKEY-THEIRS-000000', t: 'ghp_THEIRS000000000000', i: 'bbbbbbbbbbbb', n: 'FRIDAY', u: 'yabanci', v: 2 };
const mine = { key: 'AIzaKEY-MINE-0000000', tok: 'ghp_MINE00000000000000', gist: 'aaaaaaaaaaaa', ghLogin: 'patron' };
(async () => {
  const out = {};
  out.cancel = await run({ link: linkOf(theirs), S: mine, answers: [false],
                           storage: { friday_mem: '{"a":1}' } });
  out.firstSetup = await run({ link: linkOf(theirs), S: {}, answers: [true] });
  out.switchKeepLocal = await run({ link: linkOf(theirs), S: mine, answers: [true, true],
                                    storage: { friday_mem: '{"a":1}' } });
  out.switchFresh = await run({ link: linkOf(theirs), S: mine, answers: [true, false],
                                storage: { friday_mem: '{"a":1}', friday_rem: '[1]' } });
  out.decode = { bad: Setup.decode('#s=@@@'), ok: Setup.decode(linkOf(theirs)) };
  out.describe = Setup.describe(Setup.plan(mine, Setup.decode(linkOf(theirs))));
  console.log(JSON.stringify(out));
})();

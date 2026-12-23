// web/app.js postCommand() under node: its own cmd- file, the same id on retry, the old inbox kept.
const fs = require('fs'), path = require('path');
const app = fs.readFileSync(path.join(__dirname, '..', '..', 'web', 'app.js'), 'utf8');
const a = app.indexOf('  async function postCommand('), b = app.indexOf('  async function sendToDevice(');
const src = app.slice(a, b);
const store = { 'inbox-tel.json': JSON.stringify([{ id: 'eski', text: 'x' }]) };
let fails = 1, writes = 0;
const Cloud = {
  async read() { return { ...store }; },
  async write(files) { writes++; for (const [k, v] of Object.entries(files)) { if (v === null) delete store[k]; else store[k] = v; }
                       if (fails-- > 0) throw new Error('GitHub 502'); },  // written, but reported as failed
};
const J = (s, d) => { try { return JSON.parse(s) ?? d; } catch { return d; } };
global.setTimeout = (f) => f();
const Vault = require(path.join(__dirname, '..', '..', 'web', 'vault.js'));
const postCommand = new Function('Cloud', 'J', 'Vault', src + '\nreturn postCommand;')(Cloud, J, Vault);
postCommand('tel', { id: 'w1-abc', kind: 'say', text: 'merhaba' }).then(() => {
  const inbox = JSON.parse(store['inbox-tel.json']);
  console.log(JSON.stringify({ writes, cmd: store['cmd-tel-w1-abc.json'] ? JSON.parse(store['cmd-tel-w1-abc.json']).id : null,
                               inboxIds: inbox.map(x => x.id) }));
});

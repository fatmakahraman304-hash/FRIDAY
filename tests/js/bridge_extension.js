// Runs browser_bridge/background.js under node against a server the Python test starts.
// argv: port, secret ('' = no pairing file). Prints every op the extension carried out.
const fs = require('fs'), path = require('path');
const [port, secret] = [process.argv[2], process.argv[3] || ''];
let src = fs.readFileSync(path.join(__dirname, '..', '..', 'browser_bridge', 'background.js'), 'utf8');
src = src.replace("'ws://127.0.0.1:47115/bridge'", `'ws://127.0.0.1:${port}/bridge'`);
const carried = [];
const chrome = {
  runtime: { getManifest: () => ({ version: '1.14.0' }), getURL: p => 'ext://' + p, reload() {}, onConnect: { addListener() {} },
             onStartup: { addListener() {} }, onInstalled: { addListener() {} } },
  alarms: { create() {}, onAlarm: { addListener() {} } },
  storage: { local: { get: async () => ({}), set: async () => {} }, session: { get: async () => ({}), set: async () => {} } },
  tabs: { query: async () => [] },
};
const realFetch = globalThis.fetch;
globalThis.fetch = async (u, o) => {
  if (String(u) === 'ext://pairing.json') {
    if (!secret) return { ok: false, json: async () => ({}) };
    return { ok: true, json: async () => ({ secret }) };
  }
  return realFetch(u, o);
};
globalThis.chrome = chrome;
const origSend = WebSocket.prototype.send;
WebSocket.prototype.send = function (d) {
  try { const m = JSON.parse(d); if (m.id !== undefined) carried.push(m); } catch (e) {}
  return origSend.call(this, d);
};
globalThis.setInterval = () => 0;
new Function('chrome', src)(chrome);
setTimeout(() => { console.log(JSON.stringify(carried)); process.exit(0); }, Number(process.argv[4] || 2500));

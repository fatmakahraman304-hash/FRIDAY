// The web page's own Vault and Cloud code under node. argv: JSON {op, ...}; prints JSON.
const fs = require('fs'), path = require('path');
const web = path.join(__dirname, '..', '..', 'web');
const Vault = require(path.join(web, 'vault.js'));
const a = JSON.parse(process.argv[2]);
const J = (s, d) => { try { const v = JSON.parse(s); return v ?? d; } catch { return d; } };
(async () => {
  try {
    if (a.op === 'seal') return console.log(JSON.stringify({ r: await Vault.seal(a.key, a.name, a.text) }));
    if (a.op === 'open') return console.log(JSON.stringify({ r: await Vault.unseal(a.key, a.name, a.text) }));
    if (a.op === 'files') { try { Vault.filesOf(a.gist); return console.log('{"r":"ok"}'); } catch (e) { return console.log(JSON.stringify({ r: e.message })); } }
    if (a.op === 'shared') { const s = Vault.reader(a.files), got = Object.fromEntries(Object.entries(a.ask).map(([n, e]) => [n, s.get(n, e)]));
      return console.log(JSON.stringify({ got, keep: Object.keys(s.keep(a.writes)) })); }
    // op 'cloud': the page's Cloud object against a fake GitHub
    const app = fs.readFileSync(path.join(web, 'app.js'), 'utf8');
    const src = app.slice(app.indexOf('  async function gistContent('), app.indexOf("  const J = (s, d)"));
    const store = a.store, sent = [];
    const fetch = async (u, o = {}) => {
      if (o.method === 'PATCH' || o.method === 'POST') { const b = JSON.parse(o.body); sent.push(o.body);
        for (const [k, v] of Object.entries(b.files)) { if (v === null) delete store[k]; else store[k] = v.content; } }
      return { ok: true, status: 200, headers: { get: () => 'e' },
               json: async () => ({ id: 'yeni', files: Object.fromEntries(Object.entries(store).map(([k, v]) => [k, { content: v }])) }) };
    };
    const S = { tok: 't', gist: 'g', memKey: a.key };
    const Cloud = new Function('fetch', 'S', 'GH', 'window', src + '\nreturn Cloud;')(fetch, S, '', { FridayVault: Vault });
    const out = {};
    try { out.read = await Cloud.read(); } catch (e) { out.readError = e.message; }
    if (a.write && !out.readError) { await Cloud.write(a.write); }
    if (a.create) { out.created = await Cloud.create(); out.memKey = S.memKey; }
    console.log(JSON.stringify({ ...out, sent: sent.join(''), store }));
  } catch (e) { console.log(JSON.stringify({ error: e.message })); }
})();

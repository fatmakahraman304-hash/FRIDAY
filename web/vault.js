/* Encryption of the shared memory on this device (core/memory_vault.py has the same format and the why):
 *   FRIDAY1.<kid>.<nonce>.<ciphertext+tag>     AES-256-GCM, base64url; the file name is authenticated.
 * The key arrives in the setup link and stays on the device; it is never written to GitHub. */
(function (root) {
  'use strict';
  const PREFIX = 'FRIDAY1.', PLAIN_OK = ['README.md', 'moved.json'];
  const C = () => (root.crypto || globalThis.crypto);
  const enc = new TextEncoder(), dec = new TextDecoder('utf-8', { fatal: true });
  const valid = k => typeof k === 'string' && /^[0-9a-f]{64}$/.test(k);
  const bytes = h => new Uint8Array(h.match(/../g).map(x => parseInt(x, 16)));
  const hex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
  function b64(buf) {
    const b = new Uint8Array(buf); let s = '';
    for (let i = 0; i < b.length; i += 8192) s += String.fromCharCode.apply(null, b.subarray(i, i + 8192));
    return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }
  function unb64(t) {
    const s = atob(t.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - t.length % 4) % 4));
    const out = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i); return out;
  }
  const cache = new Map();
  function load(k) {
    if (!cache.has(k)) cache.set(k, (async () => {
      const tag = enc.encode('friday-memory-kid|'), raw = bytes(k), both = new Uint8Array(tag.length + 32);
      both.set(tag); both.set(raw, tag.length);
      return { kid: hex(await C().subtle.digest('SHA-256', both)).slice(0, 8),
               key: await C().subtle.importKey('raw', raw, 'AES-GCM', false, ['encrypt', 'decrypt']) };
    })());
    return cache.get(k);
  }
  const newKey = () => hex(C().getRandomValues(new Uint8Array(32)));
  const isSealed = t => typeof t === 'string' && t.startsWith(PREFIX);
  async function seal(k, name, text) {
    if (!valid(k)) throw new Error('Ortak hafıza anahtarı geçersiz.');
    const { kid, key } = await load(k), iv = C().getRandomValues(new Uint8Array(12));
    const box = await C().subtle.encrypt({ name: 'AES-GCM', iv, additionalData: enc.encode(PREFIX + kid + '|' + name) }, key, enc.encode(text));
    return PREFIX + kid + '.' + b64(iv) + '.' + b64(box);
  }
  async function unseal(k, name, text) {
    if (!valid(k)) throw new Error('Ortak hafıza şifreli; bu cihazda anahtarı yok. Kurulum karekodunu yeniden okut.');
    const p = text.split('.');
    if (p.length !== 4) throw new Error('Ortak hafızadaki ' + name + ' bozuk.');
    const { kid, key } = await load(k);
    if (p[1] !== kid) throw new Error('Ortak hafıza başka bir anahtarla şifrelenmiş. Kurulum karekodunu yeniden okut.');
    try {
      return dec.decode(await C().subtle.decrypt({ name: 'AES-GCM', iv: unb64(p[2]), additionalData: enc.encode(PREFIX + kid + '|' + name) }, key, unb64(p[3])));
    } catch (e) { throw new Error('Ortak hafızadaki ' + name + ' açılamadı (bozuk ya da değiştirilmiş).'); }
  }
  // Throws if one sealed file does not open: the caller writes nothing after a failed read.
  async function openFiles(k, files) {
    if (files['moved.json'] !== undefined)
      throw new Error('Ortak hafıza şifreli yeni yerine taşındı. Bilgisayarda "kurulum linki" de ve karekodu bu cihazla okut.');
    const out = {};
    for (const [n, t] of Object.entries(files)) {
      if (isSealed(t)) out[n] = await unseal(k, n, t);
      else if (!k || PLAIN_OK.includes(n)) out[n] = t;
    }
    return out;
  }
  async function sealFiles(k, files) {
    const out = {};
    for (const [n, v] of Object.entries(files)) {
      const t = v === null || typeof v === 'string' ? v : JSON.stringify(v);
      out[n] = !k || t === null || PLAIN_OK.includes(n) ? t : await seal(k, n, t);
    }
    return out;
  }
  // The files of a gist as GitHub answered. An answer without them is not an empty memory: taken for one, the next write would
  // put this device's notes in place of everybody's. The same rule as _whole in core/sync_hub.py.
  function filesOf(gist) {
    const files = gist && gist.files;
    if (!files || typeof files !== 'object' || Array.isArray(files) || !Object.keys(files).length || gist.truncated ||
        !Object.values(files).every(f => f && typeof f === 'object' && (f.truncated || typeof f.content === 'string')))
      throw new Error('GitHub\'dan eksik yanıt geldi; eşitleme ertelendi');
    return files;
  }
  // Reads shared files and remembers the damaged ones, so that they are left as they are and not written over.
  function reader(files) {
    const broken = new Set();
    return {
      broken,
      get(name, empty) {
        if (files[name] === undefined) return empty;
        let v; try { v = JSON.parse(files[name]); } catch {}
        if (v && typeof v === 'object' && Array.isArray(v) === Array.isArray(empty)) return Array.isArray(v) ? v.filter(x => x && typeof x === 'object') : v;
        broken.add(name);
        return empty;
      },
      keep(writes) { for (const n of broken) if (typeof writes[n] === 'string') delete writes[n]; return writes; },
    };
  }
  const api = { filesOf, reader, newKey, valid, isSealed, seal, unseal, openFiles, sealFiles };
  if (typeof module === 'object' && module.exports) module.exports = api; else root.FridayVault = api;
})(typeof self !== 'undefined' ? self : globalThis);

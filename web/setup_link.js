/* FRIDAY setup link (…#s=<code>): read it, show what it would change, save nothing until the owner says yes.
 *
 * A link carries a Gemini key, a GitHub token and the shared-memory gist. Before 2026-12-22 the page saved
 * them the moment the link opened — so a link from someone else could tie this device to their memory.
 * Now: decode() only reads; plan() compares with what this device has; nothing is stored, synced or sent
 * until apply() runs after the owner confirms. The address bar is cleared at once either way.
 * The key and token themselves are never shown.
 */
(function (root) {
  'use strict';
  function b64(text) {
    const b = text.replace(/-/g, '+').replace(/_/g, '/');
    const pad = b + '==='.slice((b.length + 3) % 4);
    if (typeof atob === 'function') return decodeURIComponent(escape(atob(pad)));
    return Buffer.from(pad, 'base64').toString('utf8');          // node (tests)
  }

  // The link's data, or null. No side effects.
  function decode(text) {
    const m = String(text || '').match(/(?:[#&?]s=|^)([A-Za-z0-9_-]{20,})\s*$/);
    if (!m) return null;
    try {
      const j = JSON.parse(b64(m[1]));
      if (!j || typeof j !== 'object' || (!j.g && !j.t)) return null;
      const str = v => (typeof v === 'string' ? v : '');
      return { key: str(j.g), token: str(j.t), gist: str(j.i).replace(/[^0-9a-f]/gi, '').slice(0, 64),
               name: str(j.n).slice(0, 40), device: str(j.d).slice(0, 40),
               memKey: /^[0-9a-f]{64}$/.test(str(j.m)) ? j.m : '',
               login: str(j.u).replace(/[^A-Za-z0-9-]/g, '').slice(0, 39), version: +j.v || 1 };
    } catch (e) { return null; }
  }

  // What saying yes would change on this device (S: the saved settings).
  function plan(S, link) {
    S = S || {};
    const had = !!(S.tok || S.gist);
    const gistChanges = !!(link.gist && S.gist && link.gist !== S.gist);
    const tokenChanges = !!(link.token && S.tok && link.token !== S.tok);
    const accountChanges = had && (gistChanges || tokenChanges ||
                                   (!!link.login && !!S.ghLogin && link.login !== S.ghLogin));
    return {
      login: link.login || '',                  // shown; empty: an older FRIDAY made the link
      gistShort: link.gist ? link.gist.slice(0, 6) + '…' : '',
      first: !had,
      accountChanges,
      keyChanges: !!(link.key && S.key && link.key !== S.key),
      hasLocalMemory: false,                    // filled in by the page (it knows its stores)
    };
  }

  // The settings after yes. Pure: the page saves the result.
  function apply(S, link) {
    const out = Object.assign({}, S || {});
    if (link.key) out.key = link.key;
    if (link.token) out.tok = link.token;
    if (link.gist) { out.gist = link.gist; out.memKey = link.memKey || ''; }   // the key belongs to that gist
    if (link.login) out.ghLogin = link.login;
    if (link.device && !out.devName) out.devName = link.device;
    return out;
  }

  // The words on the confirmation sheet.
  function describe(p) {
    const lines = [];
    lines.push(p.login ? `Bu bağlantı FRIDAY'ı GitHub hesabı «${p.login}» ile eşleştirecek.`
                       : 'Bu bağlantı hangi GitHub hesabına ait olduğunu söylemiyor (eski bir FRIDAY yapmış).');
    if (p.gistShort) lines.push(`Ortak hafıza: ${p.gistShort}`);
    if (p.accountChanges) lines.push('⚠️ Bu cihaz şu an BAŞKA bir hafızaya bağlı; onaylarsan bağlantı değişir.');
    else if (!p.first) lines.push('Bu cihazın mevcut bağlantısı güncellenecek.');
    lines.push('Anahtarların kendisi gösterilmez. Onaylamadan hiçbir şey kaydedilmez ve gönderilmez.');
    return lines;
  }

  const api = { decode, plan, apply, describe };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.FridaySetup = api;
})(typeof self !== 'undefined' ? self : this);

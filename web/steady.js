/* The two things of a phone that give way: the network and the storage.
 *
 * Requests: a phone that goes from Wi-Fi to mobile leaves a request open that is never answered and never fails. The
 * page then waited for it: the shared memory stood still, or FRIDAY was silent in the middle of a sentence because a
 * tool had not come back. Every request ends now, and says so.
 *
 * Storage: read in the form it is used in (an older version, a half-written value must not keep the page from opening),
 * and a full storage gives up what can be fetched again before the user's own reminders and memory. */
(function (root) {
  'use strict';
  const LONG = /:generateContent|\/images?\//, PLAIN = 25000, SLOW = 90000;
  const ask = root.fetch && root.fetch.bind(root);
  function limited(input, init = {}) {
    if (init.signal || init.keepalive || !root.AbortController) return ask(input, init);
    const url = String(input && input.url || input), ms = root.FridaySteady.limit || (LONG.test(url) ? SLOW : PLAIN);
    const stop = new AbortController(), late = new Error(`${Math.round(ms / 1000)} saniyede yanıt gelmedi`);
    const timer = setTimeout(() => stop.abort(late), ms);          // runs on while the answer is being read: that can stop half-way too
    return ask(input, { ...init, signal: stop.signal }).catch(e => { clearTimeout(timer); throw stop.signal.aborted ? late : e; });
  }
  if (ask) root.fetch = limited;

  const store = () => root.localStorage;
  const plain = v => !!v && typeof v === 'object' && !Array.isArray(v);
  function get(key) { try { return JSON.parse(store().getItem(key)); } catch { return null; } }
  // rows: every row an object (with these fields); without `fields`, the simple values (ids)
  function list(key, fields) {
    const v = get(key); if (!Array.isArray(v)) return [];
    return fields ? v.filter(r => plain(r) && fields.every(f => r[f] !== undefined && r[f] !== null && r[f] !== '')) : v.filter(x => typeof x === 'string' || typeof x === 'number');
  }
  // One row in the form `like` shows: '' text, 0 number, null a number that may be missing. What another device, an older version or a hand edit
  // wrote differently is not read out as "undefined" and does not stop the rows after it. Same idea as fit() in core/statefile.py.
  function fit(row, like) {
    const out = plain(row) ? { ...row } : {};
    for (const [k, d] of Object.entries(like)) {
      const v = out[k];
      if (typeof d === 'string') out[k] = typeof v === 'string' || typeof v === 'number' ? String(v) : d;
      else out[k] = typeof v === 'number' && isFinite(v) ? v : d;
    }
    return out;
  }
  const map = key => { const v = get(key); return plain(v) ? v : {}; };
  const AGAIN = ['friday_projects', 'friday_text_models', 'friday_recent'];       // read from the shared memory or asked again; never a backup of the user's
  let told = false;
  function put(key, value) {
    const text = typeof value === 'string' ? value : JSON.stringify(value);
    const write = () => { try { store().setItem(key, text); return true; } catch { return false; } };
    if (write()) return true;
    for (const k of AGAIN) {
      if (k === key) continue;
      try { store().removeItem(k); } catch {}
      if (write()) return true;
    }
    if (!told) { told = true; try { root.FRIDAY && root.FRIDAY.toast('Bu cihazın deposu dolu; yeni şeyler sayfa kapanınca unutulabilir. Ortak hafızaya yazmaya devam ediyorum.'); } catch {} }
    return false;
  }
  root.FridaySteady = { list, map, put, fit, limit: 0 };
})(typeof self !== 'undefined' ? self : globalThis);

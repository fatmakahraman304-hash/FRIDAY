/* What the projector tells the phone by itself ("done"), the moment it says it.
 *
 * The Alıcı puts its words, encrypted, under an unguessable name on ntfy.sh, and this page listens there. It only listens: ntfy.sh takes no
 * messages from web pages (403 "blocked", measured 1.1.2027). The remote's keys go through the computer or the shared memory, web/app.js carry().
 */
(() => {
  'use strict';
  const ROOT = 'https://ntfy.sh/';
  const enc = new TextEncoder(), dec = new TextDecoder();
  const state = { secret: '', res: '', key: null, stream: null, ready: null,
    status: 'kapalı' };

  const hex = bytes => [...bytes].map(b => b.toString(16).padStart(2, '0')).join('');
  const hash = async text => new Uint8Array(await crypto.subtle.digest('SHA-256', enc.encode(text)));
  const fromBase64Url = text => {
    const raw = atob(text.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - text.length % 4) % 4));
    return Uint8Array.from(raw, c => c.charCodeAt(0));
  };

  async function open(packed) {
    const bytes = fromBase64Url(packed);
    if (bytes.length < 29 || bytes.length > 6000) throw new Error('bad ciphertext');
    const plain = await crypto.subtle.decrypt(
      { name: 'AES-GCM', iv: bytes.subarray(0, 12) }, state.key, bytes.subarray(12));
    return JSON.parse(dec.decode(plain));
  }
  function reset() {
    if (state.stream) { state.stream.close(); state.stream = null; }
    state.ready = null; state.secret = ''; state.status = 'kapalı'; state.key = null;
  }
  async function configure(url) {
    const u = new URL(url);
    const secret = u.pathname.replace(/^\//, '').replace(/\/$/, '');
    if (!/^[a-f0-9]{32,64}$/i.test(secret) || !crypto?.subtle || !window.EventSource)
      throw new Error('Bu cihaz şifreli haber yolunu desteklemiyor.');
    if (secret === state.secret && state.stream) return state.ready;
    reset();
    state.secret = secret;
    const [res, keyBytes] = await Promise.all([
      hash('friday-v1-res:' + secret), hash('friday-v1-key:' + secret)
    ]);
    state.res = 'friday-' + hex(res).slice(0, 40);
    state.key = await crypto.subtle.importKey('raw', keyBytes, { name: 'AES-GCM' }, false, ['decrypt']);
    state.status = 'bağlanıyor';
    let readyResolve, readyReject;
    state.ready = new Promise((resolve, reject) => {
      readyResolve = resolve; readyReject = reject;
    });
    // Capture replies sent during short Internet interruptions. IDs and
    // timestamps are checked after authenticated decryption.
    const stream = new EventSource(ROOT + state.res + '/sse?since=20s');
    state.stream = stream;
    let initialized = false;
    const startupTimeout = setTimeout(() => {
      if (!initialized) {
        initialized = true;
        state.status = 'bağlantı kurulamadı';
        stream.close();
        if (state.stream === stream) { state.stream = null; state.secret = ''; }
        readyReject(new Error('Projeksiyonun haber yolu açılmadı.'));
      }
    }, 9000);
    stream.onopen = () => {
      state.status = 'bağlı';
      if (!initialized) { initialized = true; clearTimeout(startupTimeout); readyResolve(); }
    };
    stream.onerror = () => { state.status = 'yeniden bağlanıyor'; };
    stream.onmessage = async e => {
      let event;
      try { event = JSON.parse(e.data); } catch { return; }
      if (event.event !== 'message' || !event.message) return;
      try {
        const message = await open(event.message);
        if (message.v !== 1 || typeof message.id !== 'string'
            || Math.abs(Date.now() - Number(message.ts)) > 120000) return;
        if (message.note && typeof api.onNote === 'function') api.onNote(String(message.reply || '').slice(0, 400));
      } catch { /* Ignore unauthenticated or unrelated topic messages. */ }
    };
    return state.ready;
  }

  const api = { configure, get status() { return state.status; }, reset, onNote: null };
  window.FridayRelay = api;
})();

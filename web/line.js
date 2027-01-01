/* FRIDAY — the phone's line to the computer (core/phone_line.py ↔ gui/line_page.py).
 *
 * Found through the private shared memory, spoken without it: one encrypted WebRTC data channel between the two devices, so a finger
 * on the laptop's screen answers at once. Where the mobile operator lets no such line through, the same questions go through the shared
 * memory (core/phone_panel.py by_mail): slower, but they go.
 *
 *   FridayLine.open()          true when the line is up (asks once; everybody waits for the same attempt)
 *   FridayLine.ask(op, args)   → { got, blob }   throws an Error whose words can be shown
 *   FridayLine.on(push, fn)    what the computer sends by itself: 'screen', 'pointer', 'state'
 */
(() => {
  'use strict';
  const F = window.FRIDAY; if (!F) return;
  const ICE = [{ urls: ['stun:stun.l.google.com:19302', 'stun:stun.cloudflare.com:3478'] }];
  const ears = {}, asked = new Map(), blobs = new Map(), mail = new Map();
  let pc = null, ch = null, trying = null, next = 1, failedAt = 0, usedAt = 0, heardAt = 0, missed = 0, again = 0, tries = 0;
  const SAFE = /^(hello|ping|hold|code\.(list|open|shot|file|page)|yt\.(state|film|cover|video)|job\.(list|pic|file|page)|file\.put)$/;      // asking twice does nothing twice
  const LOST = 'Laptopla hat koptu.', MUTE = 'Laptop cevap vermedi.';
  const up = () => !!ch && ch.readyState === 'open';
  const tell = (push, m, blob) => (ears[push] || []).forEach(fn => { try { fn(m, blob); } catch (e) { console.warn('line', e); } });

  function shut() {
    const was = up(), old = pc; pc = ch = null; blobs.clear();
    if (old) try { old.close(); } catch {}
    for (const a of asked.values()) a.no(new Error(LOST));
    asked.clear(); if (was) { tell('state', { up: false }); redial(); }
  }

  function deliver(m, blob) {
    if (m.push) return tell(m.push, m, blob);
    const a = asked.get(m.n); if (!a) return;
    asked.delete(m.n); clearTimeout(a.timer);
    if (m.ok) a.yes({ got: m.got || {}, blob }); else a.no(new Error(m.why || 'Bilgisayarda olmadı.'));
  }
  function heard(e) {
    heardAt = Date.now(); missed = 0;
    if (typeof e.data === 'string') {
      let m; try { m = JSON.parse(e.data); } catch { return; }
      if (!m.blob) return deliver(m, null);
      blobs.set(m.blob.n, { m, parts: [], left: m.blob.size });
      return;
    }
    const n = new DataView(e.data).getUint32(0), b = blobs.get(n); if (!b) return;
    b.parts.push(e.data.slice(4)); b.left -= e.data.byteLength - 4;
    const a = asked.get(b.m.n); if (a) { a.wait(); if (a.progress) a.progress(1 - b.left / b.m.blob.size); }
    if (b.left <= 0) { blobs.delete(n); deliver(b.m, new Blob(b.parts, { type: b.m.blob.mime })); }
  }

  async function dial() {
    shut();
    const mine = pc = new RTCPeerConnection({ iceServers: api.ice });
    const line = mine.createDataChannel('friday'); line.binaryType = 'arraybuffer'; line.onmessage = heard;
    const opened = new Promise((yes, no) => { line.onopen = yes; mine.addEventListener('connectionstatechange', () => { if (mine.connectionState === 'failed') no(new Error('failed')); }); });
    opened.catch(() => {});
    line.onclose = () => { if (mine === pc) shut(); };
    // gone without a goodbye (the laptop went to sleep): a few seconds' silence is only a bad moment, more is the end
    mine.addEventListener('connectionstatechange', () => { if (mine !== pc || !ch) return; if (['failed', 'closed'].includes(mine.connectionState)) shut();
      else if (mine.connectionState === 'disconnected') setTimeout(() => { if (mine === pc && mine.connectionState !== 'connected') shut(); }, 4000); });
    await mine.setLocalDescription(await mine.createOffer());
    if (mine.iceGatheringState !== 'complete') await new Promise(done => { setTimeout(done, 3000); mine.addEventListener('icegatheringstatechange', () => { if (mine.iceGatheringState === 'complete') done(); }); });
    const got = await F.askPc({ kind: 'line', offer: mine.localDescription.sdp }, 65);
    if (!got.ok) throw new Error(got.why || 'Hat açılamadı.');
    await mine.setRemoteDescription({ type: 'answer', sdp: got.answer }).catch(() => { throw new Error('failed'); });
    await Promise.race([opened, new Promise((_, no) => setTimeout(() => no(new Error('timeout')), 9000))]);
    if (mine !== pc) throw new Error('timeout');
    ch = line; heardAt = Date.now(); missed = tries = 0; tell('state', { up: true });
    return true;
  }

  async function once(op, args, { progress = null, seconds = 60, slow = true }) {
    if (up()) return new Promise((yes, no) => {
      const n = next++, a = { yes, no, progress, timer: 0, wait() { clearTimeout(a.timer); a.timer = setTimeout(() => { asked.delete(n); no(new Error(MUTE)); }, seconds * 1000); } };
      a.wait(); asked.set(n, a);
      try { ch.send(JSON.stringify({ op, n, args, own: F.noAsk })); } catch (e) { asked.delete(n); clearTimeout(a.timer); no(new Error('Gönderilemedi: ' + (e.message || e))); }
    });
    if (!slow) throw new Error('Doğrudan hat yok.');
    const got = await F.askPc({ kind: 'panel', op, args }, seconds);
    if (!got.ok) throw new Error(got.why || 'Bilgisayarda olmadı.');
    if (!/^(screen\.|code\.(shot|file|page)$|yt\.(cover|video)$|job\.(pic|file|page)$)/.test(op)) return { got: got.got || {}, blob: null };
    for (const end = Date.now() + 30000; Date.now() < end;) {                    // the picture comes by itself, in this device's box
      const c = mail.get(got.of);
      if (c) { mail.delete(got.of); const s = atob(c.data), u = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i); return { got: got.got || {}, blob: new Blob([u], { type: c.mime }) }; }
      await F.syncNow(); await new Promise(r => setTimeout(r, 700));
    }
    throw new Error('Görüntü gelmedi.');
  }

  /** The line is used and has fallen: looked for again, each time a little later, as long as somebody is looking at the page. */
  function redial() {
    clearTimeout(again); if (document.hidden || !navigator.onLine || Date.now() - usedAt > 600000 || tries >= 6) return;
    again = setTimeout(() => { if (!up() && !document.hidden) api.open(true).then(ok => { if (!ok) redial(); }); }, [600, 2000, 5000, 12000, 25000, 45000][tries++]);
  }
  // A dead line looks like a quiet one: every few seconds of silence are asked about, two without an answer are the end of it.
  setInterval(() => {
    if (!up() || document.hidden || Date.now() - heardAt < 4500 || asked.size > 3) return;
    once('ping', {}, { seconds: 4 }).catch(() => { if (up() && ++missed >= 2) shut(); });
  }, 5000);
  const back = () => { failedAt = 0; tries = 0; if (!up() && usedAt) redial(); };
  window.addEventListener('online', back);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) back(); });
  navigator.connection?.addEventListener?.('change', () => { if (up()) once('ping', {}, { seconds: 3 }).catch(() => shut()); else back(); });      // Wi-Fi ↔ mobile: the old way is gone
  // found before it is needed, so that the first touch does not wait
  if (!F.selftest) setTimeout(() => { const l = F.findPc?.(''); if (l && F.online(l) && (l.caps || []).includes('panel') && !document.hidden) api.open(); }, 5000);

  const api = {
    ice: ICE,
    get up() { return up(); },
    /** Why there is no line after the last attempt; '' when it was only the network between the two. */
    why: '',
    on(push, fn) { (ears[push] = ears[push] || []).push(fn); },
    async open(again = false) {
      if (up()) return true;
      if (!window.RTCPeerConnection) return false;
      if (!trying && !again && Date.now() - failedAt < 120000) return false;       // the operator will not change his mind this minute
      trying = trying || dial().then(() => { api.why = ''; return true; }, e => {
        const text = String(e.message || e); api.why = /^(failed|timeout)$/.test(text) ? '' : text;
        failedAt = Date.now(); const old = pc; pc = null; if (old) try { old.close(); } catch {} return false;
      }).finally(() => { trying = null; });
      return trying;
    },
    /** progress(0…1) while a file comes. slow: false = only over the direct line. */
    async ask(op, args = {}, how = {}) {
      usedAt = Date.now();
      try { return await once(op, args, how); } catch (e) {
        if (!SAFE.test(op) || ![LOST, MUTE].includes(e.message) || how.last) throw e;
        await api.open(true);                                  // the line fell while it was asked: found again, and asked once more
        if (!up() && op === 'file.put') throw e;               // piece by piece through the shared memory would take the evening
        return once(op, args, how);
      }
    },
    /** Said without waiting for an answer: a moving finger. */
    send(op, args = {}) { usedAt = Date.now(); if (up()) try { ch.send(JSON.stringify({ op, args })); } catch {} },
    /** Like send, for what this page says by itself: it does not count as somebody using the line. */
    say(op, args = {}) { if (up()) try { ch.send(JSON.stringify({ op, args })); } catch {} },
    /** A picture from the camera; false when the last ones are still on their way, so nothing piles up. */
    picture(buf) { if (!up() || ch.bufferedAmount > 90000 || buf.byteLength > 230000) return false; try { ch.send(buf); return true; } catch { return false; } },
    shut,
  };
  F.on('inbox', c => { if (c.kind !== 'panel') return false; mail.set(c.of, c); while (mail.size > 8) mail.delete(mail.keys().next().value); return true; });
  window.FridayLine = api;
})();

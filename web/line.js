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
  let pc = null, ch = null, trying = null, next = 1, failedAt = 0;
  const up = () => !!ch && ch.readyState === 'open';
  const tell = (push, m, blob) => (ears[push] || []).forEach(fn => { try { fn(m, blob); } catch (e) { console.warn('line', e); } });

  function shut() {
    const was = up(), old = pc; pc = ch = null; blobs.clear();
    if (old) try { old.close(); } catch {}
    for (const a of asked.values()) a.no(new Error('Laptopla hat koptu.'));
    asked.clear(); if (was) tell('state', { up: false });
  }

  function deliver(m, blob) {
    if (m.push) return tell(m.push, m, blob);
    const a = asked.get(m.n); if (!a) return;
    asked.delete(m.n); clearTimeout(a.timer);
    if (m.ok) a.yes({ got: m.got || {}, blob }); else a.no(new Error(m.why || 'Bilgisayarda olmadı.'));
  }
  function heard(e) {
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
    const got = await F.askPc({ kind: 'line', offer: mine.localDescription.sdp }, 45);
    if (!got.ok) throw new Error(got.why || 'Hat açılamadı.');
    await mine.setRemoteDescription({ type: 'answer', sdp: got.answer }).catch(() => { throw new Error('failed'); });
    await Promise.race([opened, new Promise((_, no) => setTimeout(() => no(new Error('timeout')), 9000))]);
    if (mine !== pc) throw new Error('timeout');
    ch = line; tell('state', { up: true });
    return true;
  }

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
    async ask(op, args = {}, { progress = null, seconds = 60, slow = true } = {}) {
      if (up()) return new Promise((yes, no) => {
        const n = next++, a = { yes, no, progress, timer: 0, wait() { clearTimeout(a.timer); a.timer = setTimeout(() => { asked.delete(n); no(new Error('Laptop cevap vermedi.')); }, seconds * 1000); } };
        a.wait(); asked.set(n, a);
        try { ch.send(JSON.stringify({ op, n, args, own: F.noAsk })); } catch (e) { asked.delete(n); clearTimeout(a.timer); no(new Error('Gönderilemedi: ' + (e.message || e))); }
      });
      if (!slow) throw new Error('Doğrudan hat yok.');
      const got = await F.askPc({ kind: 'panel', op, args }, seconds);
      if (!got.ok) throw new Error(got.why || 'Bilgisayarda olmadı.');
      if (!/^(screen\.|code\.(shot|file|page)$|yt\.(cover|video)$)/.test(op)) return { got: got.got || {}, blob: null };
      for (const end = Date.now() + 30000; Date.now() < end;) {                    // the picture comes by itself, in this device's box
        const c = mail.get(got.of);
        if (c) { mail.delete(got.of); const s = atob(c.data), u = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i); return { got: got.got || {}, blob: new Blob([u], { type: c.mime }) }; }
        await F.syncNow(); await new Promise(r => setTimeout(r, 700));
      }
      throw new Error('Görüntü gelmedi.');
    },
    /** Said without waiting for an answer: a moving finger. */
    send(op, args = {}) { if (up()) try { ch.send(JSON.stringify({ op, args })); } catch {} },
    shut,
  };
  F.on('inbox', c => { if (c.kind !== 'panel') return false; mail.set(c.of, c); while (mail.size > 8) mail.delete(mail.keys().next().value); return true; });
  window.FridayLine = api;
})();

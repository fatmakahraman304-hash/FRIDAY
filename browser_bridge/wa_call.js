// FRIDAY Köprüsü — WhatsApp Web's call window: is it ringing, who is it, and the four buttons FRIDAY may press
// (answer, decline, hang up, start a voice call). Sound passes through wa_call_page.js; this file only carries it.
(() => {
  const clean = s => (s || '').replace(/[\u200b\u200e\u200f\u2066-\u2069]/g, '').replace(/\s+/g, ' ').trim();
  const label = b => clean(b.getAttribute('aria-label') || b.getAttribute('title') || b.innerText);
  const icon = b => [...b.querySelectorAll('[data-icon]')].map(e => e.getAttribute('data-icon')).join(' ');
  const RX = {
    answer: /^(answer|accept|yanıtla|cevapla|kabul et|aç)( (voice |video )?call| the call)?$|^aramayı (yanıtla|cevapla|kabul et|aç)$/i,
    decline: /^(decline|reject|ignore|reddet|yok say)( (voice |video )?call| the call)?$|^aramayı (reddet|yok say)$/i,
    hangup: /^(end|leave|hang ?up|cancel)( the)? call$|^hang ?up$|^aramayı (bitir|sonlandır|kapat|iptal et)$|^aramadan (ayrıl|çık)$|^(çağrıyı|görüşmeyi) (bitir|sonlandır|kapat)$/i,
    dial: /^((start )?(a )?voice call|(sesli )?ara|sesli arama( başlat)?|sesli arama yap|call|start call|aramayı başlat)$/i,
  };
  const JOIN = /^(join|open)( (voice |video )?call)?$|^(aramaya )?katıl$/i;       // group calls; only beside "decline" or in the call window
  const ICON = {answer: /call-?accept|accept-?call|answer/i, decline: /call-?(decline|reject)/i, hangup: /call-?end|end-?call|hang-?up/i,
                dial: /^(?!.*video).*(voice-?call|audio-?call|ic-call|^call$)/i};
  const NOT_NAME = /call|arama|arıyor|aranıyor|çalıyor|ringing|calling|whatsapp|görüntülü|sesli|encrypted|şifreli|^\d{1,2}:\d{2}(:\d{2})?$|mute|^from |^kimden|participant|katılımcı|mikrofon|sessiz|minimi|küçült/i;
  const shown = e => { const c = getComputedStyle(e); return c.display !== 'none' && c.visibility !== 'hidden' && !e.closest('[hidden]'); };
  const buttons = (root = document) => [...root.querySelectorAll('button, [role="button"], [role="menuitem"]')].filter(shown);
  const find = (what, root) => { const all = buttons(root);
    return all.find(b => RX[what].test(label(b))) || all.find(b => !label(b) && ICON[what].test(icon(b))) || null; };
  function around(a, b) {                            // the smallest box that holds both buttons and some words
    let box = a;
    for (let i = 0; box && box !== document.body && i < 14; i++) {
      if ((!b || box.contains(b)) && lines(box).some(t => !NOT_NAME.test(t))) return box;
      box = box.parentElement;
    }
    return box || document.body;
  }
  const lines = box => { const c = box.cloneNode(true);
    c.querySelectorAll('button, [role="button"], svg, style, script').forEach(e => e.remove());
    c.querySelectorAll('img[alt]').forEach(i => i.replaceWith(i.getAttribute('alt')));
    const out = []; const walk = n => { if (n.nodeType === 3) return; const kids = [...n.children];
      if (!kids.length || !kids.some(k => clean(k.textContent) && /^(DIV|P|H\d|SPAN|LI|SECTION|HEADER)$/.test(k.tagName))) { const t = clean(n.textContent); if (t) out.push(t); }
      else kids.forEach(walk); };
    walk(c); return out; };
  function ringer() {                                // "decline" and the button that takes the call, in the same box
    const decline = find('decline');
    for (let box = decline && decline.parentElement, i = 0; box && i < 14; box = box.parentElement, i++) {
      const yes = find('answer', box) || buttons(box).find(b => JOIN.test(label(b)));
      if (yes) return {answer: yes, decline};
    }
    return {answer: null, decline};
  }
  function state() {
    const {answer, decline} = ringer(), hang = find('hangup');
    if (answer && decline) {
      const t = lines(around(answer, decline)), all = t.join(' ');
      return {phase: 'ringing', name: t.find(x => !NOT_NAME.test(x)) || '', video: /video|görüntülü/i.test(all), group: /group|grup/i.test(all)};
    }
    if (hang) {
      const t = lines(around(hang)), all = t.join(' ');
      return {phase: /ringing|calling|connecting|çalıyor|aranıyor|bağlanıyor/i.test(all) ? 'dialing' : /\b\d{1,2}:\d{2}\b/.test(all) ? 'talking' : 'open',
              name: t.find(x => !NOT_NAME.test(x)) || ''};
    }
    return {phase: '', labels: buttons().map(b => label(b) || icon(b)).filter(x => /call|ara|yanıt|cevap|redd|answer|accept|decline/i.test(x)).slice(0, 12)};
  }
  function press(what, title) {
    if (what === 'dial') {                           // the chat may have changed since FRIDAY opened it: never ring somebody else
      const h = document.querySelector('#main header');
      const t = h && h.querySelector('[data-testid="conversation-info-header-chat-title"], span[dir="auto"][title], span[dir="auto"]');
      const now = t ? clean(t.getAttribute('title') || t.textContent) : '';
      if (!title || now.toLocaleLowerCase('tr') !== clean(title).toLocaleLowerCase('tr')) return {ok: false, why: 'başka sohbet açık', labels: []};
    }
    const root = what === 'dial' ? document.querySelector('#main header') : document;
    let b = what === 'answer' ? ringer().answer : root && find(what, root);
    if (what === 'dial' && !b) b = [...document.querySelectorAll('[role="dialog"], [role="menu"], [role="application"]')].map(r => find('dial', r)).find(Boolean);
    if (!b) return {ok: false, why: 'düğme yok', labels: (root ? buttons(root) : []).map(x => label(x) || icon(x)).filter(Boolean).slice(0, 12)};
    ['pointerdown', 'mousedown', 'pointerup', 'mouseup'].forEach(n => b.dispatchEvent(
        new (n.startsWith('p') ? PointerEvent : MouseEvent)(n, {bubbles: true, cancelable: true, view: window, button: 0})));
    b.click();
    return {ok: true};
  }
  function confirmDial() {                           // a small menu or question after the call button
    const b = [...document.querySelectorAll('[role="dialog"], [role="menu"], [role="application"]')].map(r => find('dial', r) || buttons(r).find(x => JOIN.test(label(x)))).find(Boolean);
    if (b) b.click();
    return {ok: !!b};
  }
  let port = null, n = 0; const waiting = new Map();
  document.addEventListener('friday-call-out', ev => {
    const m = JSON.parse(ev.detail);
    if (m.audio) { try { port && port.postMessage({audio: m.audio}); } catch (e) {} return; }
    const f = waiting.get(m.n); waiting.delete(m.n); if (f) f(m.page);
  });
  const page = m => new Promise(res => { const k = ++n; waiting.set(k, res);
    setTimeout(() => { if (waiting.delete(k)) res({error: 'sayfa cevap vermedi'}); }, 4000);
    document.dispatchEvent(new CustomEvent('friday-call-in', {detail: JSON.stringify({...m, n: k})})); });
  async function handle(m) {
    if (m.cmd === 'state') return {...state(), page: await page({cmd: 'state'}), main: !!document.querySelector('#pane-side')};
    if (m.cmd === 'press') return /^(answer|decline|hangup|dial)$/.test(m.what) ? press(m.what, m.data) : {ok: false};
    if (m.cmd === 'confirm') return confirmDial();
    if (/^(arm|disarm|audio|hush|handover|listen)$/.test(m.cmd)) return page({cmd: m.cmd, data: m.data});
    return {ok: false};
  }
  function connect() {
    try { port = chrome.runtime.connect({name: 'wa-call'}); } catch (e) { return; }     // the extension was reloaded
    port.onMessage.addListener(async m => { let r; try { r = await handle(m); } catch (e) { r = {error: String(e)}; }
      try { port.postMessage({n: m.n, r}); } catch (e) {} });
    port.onDisconnect.addListener(() => { port = null; page({cmd: 'disarm'}); setTimeout(connect, 1500); });
  }
  connect();
})();

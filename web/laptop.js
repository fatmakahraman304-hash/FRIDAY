/* FRIDAY — the laptop's screen under the finger.
 *
 *   touch = click · hold = right click · two fingers = scroll · pinch = closer · drag with "Sürükle" on = drag · "Fare" = the phone is a touchpad
 * Over the direct line (web/line.js) the picture is alive; without one a new picture comes after every touch.
 */
(() => {
  'use strict';
  const F = window.FRIDAY, L = window.FridayLine; if (!F || !L || !F.is('phone', 'tablet')) return;
  const $ = F.$;
  F.css(`
    #lap{position:fixed;inset:0;z-index:60;background:#000;color:var(--text);display:grid;grid-template-rows:auto minmax(0,1fr) auto;font-family:var(--hud-font);touch-action:none;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}
    #lap[hidden]{display:none}
    #lap header{display:flex;align-items:center;gap:8px;padding:max(8px,env(safe-area-inset-top)) 12px 8px;font-size:13px;color:var(--med)}
    #lap header b{color:var(--hot);font-weight:600}
    #lap-say{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    #lap-view{position:relative;overflow:hidden}
    #lap-pic{position:absolute;left:0;top:0;transform-origin:0 0;display:block;max-width:none}
    #lap-dot{position:absolute;width:14px;height:14px;margin:-7px 0 0 -7px;border:2px solid var(--acc);border-radius:50%;pointer-events:none;box-shadow:0 0 0 1px #000}
    #lap-wait{position:absolute;inset:0;display:grid;place-content:center;gap:14px;text-align:center;padding:24px;font-size:15px;line-height:1.5;color:var(--med);justify-items:center}
    #lap-wait[hidden]{display:none}
    #lap footer{padding:8px 10px max(10px,env(safe-area-inset-bottom));display:grid;grid-template-columns:minmax(0,1fr);gap:8px;touch-action:auto}
    #lap .keys{display:flex;gap:6px;overflow-x:auto;scrollbar-width:none;touch-action:pan-x}
    #lap .keys::-webkit-scrollbar{display:none}
    #lap .keys .btn{flex:0 0 auto;min-height:44px;min-width:46px;padding:8px 12px}
    #lap form{display:flex;gap:6px}
    #lap input{flex:1;min-width:0;background:#0b0b0b;border:1px solid var(--line);border-radius:4px;color:var(--text);font-size:16px;padding:10px 12px;min-height:46px;font-family:inherit}
    #lap .ib{min-width:44px;min-height:44px}
    @media (orientation:landscape) and (max-height:520px){#lap{grid-template-rows:minmax(0,1fr) auto}#lap header{position:absolute;z-index:2;right:0;top:0;padding:6px 10px;background:none}#lap-say{display:none}#lap footer{grid-template-columns:minmax(0,1fr) minmax(200px,34vw);padding-top:6px}}
  `);
  const box = document.createElement('section');
  box.id = 'lap'; box.hidden = true; box.setAttribute('aria-label', 'Laptop ekranı');
  box.innerHTML = `<header><b>LAPTOP</b><span id="lap-say" role="status"></span><button class="ib" id="lap-turn" type="button" aria-label="Öbür ekran" hidden>⇄</button><button class="ib" id="lap-x" type="button" aria-label="Kapat">✕</button></header>
    <div id="lap-view"><img id="lap-pic" alt="Laptopun ekranı" draggable="false" hidden><i id="lap-dot" hidden></i><div id="lap-wait"></div></div>
    <footer><div class="keys">
      <button class="btn" type="button" id="lap-pad" aria-pressed="false">Fare</button><button class="btn" type="button" id="lap-drag" aria-pressed="false">Sürükle</button>
      ${[['enter', '⏎'], ['backspace', '⌫'], ['esc', 'Esc'], ['tab', 'Tab'], ['win', 'Win'], ['alt+tab', 'Alt+Tab'], ['ctrl+c', 'Kopyala'], ['ctrl+v', 'Yapıştır'], ['ctrl+z', 'Geri al'], ['ctrl+s', 'Kaydet'], ['left', '←'], ['up', '↑'], ['down', '↓'], ['right', '→'], ['f5', 'F5'], ['win+d', 'Masaüstü'], ['alt+f4', 'Alt+F4']]
        .map(([k, n]) => `<button class="btn" type="button" data-key="${k}">${n}</button>`).join('')}</div>
      <form autocomplete="off"><input id="lap-inp" placeholder="Laptopa yaz…" enterkeyhint="send" autocapitalize="off" aria-label="Laptopa yazılacak"><button class="btn pri" type="submit">Yaz</button></form></footer>`;
  document.body.appendChild(box);
  const view = $('lap-view'), pic = $('lap-pic'), dot = $('lap-dot'), waitBox = $('lap-wait'), sayBox = $('lap-say');
  let open = false, live = false, screen = 0, busy = false, url = '', at = [], size = { w: 0, h: 0 }, cam = { x: 0, y: 0, z: 1 }, fit = 1, mode = '', turn = 0;

  const say = t => { sayBox.textContent = t; };
  const wait = (html) => { waitBox.innerHTML = html; waitBox.hidden = !html; };
  function place() {
    if (!size.w) return;
    const w = view.clientWidth, h = view.clientHeight;
    fit = Math.min(w / size.w, h / size.h);
    const z = fit * cam.z, W = size.w * z, H = size.h * z;
    cam.x = W <= w ? (w - W) / 2 : Math.min(0, Math.max(w - W, cam.x)); cam.y = H <= h ? (h - H) / 2 : Math.min(0, Math.max(h - H, cam.y));
    pic.style.width = size.w + 'px'; pic.style.height = size.h + 'px'; pic.style.transform = `translate(${cam.x}px,${cam.y}px) scale(${z})`;
    dot.hidden = !at.length; if (at.length) { dot.style.left = cam.x + at[0] * W + 'px'; dot.style.top = cam.y + at[1] * H + 'px'; }
  }
  addEventListener('resize', place);
  function show(about, blob) {
    if (about.w) size = { w: about.w, h: about.h };
    at = about.at || [];
    if (blob) { const old = url; url = URL.createObjectURL(blob); pic.onload = () => { if (old) URL.revokeObjectURL(old); }; pic.src = url; pic.hidden = false; wait(''); }
    place();
  }
  L.on('screen', (m, blob) => {
    if (!open) return;
    if (m.error) { say(m.error); return; }
    show(m, blob); L.send('screen.got');
  });
  L.on('pointer', m => { if (open) { at = m.at || []; place(); } });
  L.on('state', m => { if (open && !m.up && live) { live = false; say('Hat koptu, yeniden bağlanıyorum…'); start(true); } });

  async function start(again = false) {
    const mine = ++turn;
    if (pic.hidden) wait('Laptopa bağlanıyorum…<br><small>İlk bağlantı birkaç saniye sürer.</small>');
    const up = await L.open(again);
    if (mine !== turn || !open) return;
    if (up) {
      try {
        const { got } = await L.ask('screen.watch', { screen, width: Math.min(1600, Math.round(Math.max(innerWidth, innerHeight) * Math.min(2, devicePixelRatio || 1))) }, { seconds: 15 });
        live = true; $('lap-turn').hidden = !(got.screens > 1); say('Canlı');
      } catch (e) { say(e.message); }
      return;
    }
    if (L.why) { fail(L.why); return; }
    say('Yavaş bağlantı: her dokunuştan sonra yeni görüntü gelir');
    await still('screen.still', {});
  }
  function fail(text) {
    say(''); if (!pic.hidden) { say(text); return; }
    wait(`<span></span><button class="btn pri" type="button">Yeniden dene</button>`); waitBox.firstChild.textContent = text; waitBox.lastChild.onclick = () => start(true);
  }
  // the slow way: one thing at a time, each brings its picture
  async function still(op, args) {
    if (busy) { F.toast('Önceki dokunuşun görüntüsü geliyor…'); return; }
    busy = true; const was = sayBox.textContent; say('Gönderdim, görüntü bekliyorum…');
    try { const { got, blob } = await L.ask(op, { screen, ...args }); if (open) { show(got, blob); say(was); } } catch (e) { if (open) fail(e.message); } finally { busy = false; }
  }
  function act(op, args = {}) {
    if (live) { L.send('screen.' + op, { screen, ...args }); return; }
    still('screen.touch.' + op, args);
  }

  // ── the fingers ──
  const fingers = new Map(); let began = null, holdT = 0, held = false, moveAt = 0;
  const where = (x, y) => { const r = view.getBoundingClientRect(), z = fit * cam.z; return { x: (x - r.left - cam.x) / (size.w * z), y: (y - r.top - cam.y) / (size.h * z) }; };
  const inside = p => p.x >= 0 && p.x <= 1 && p.y >= 0 && p.y <= 1;
  const two = () => { const [a, b] = [...fingers.values()]; return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) }; };
  view.addEventListener('pointerdown', e => {
    if (e.target.closest('button') || !size.w) return;
    e.preventDefault(); if (document.activeElement === $('lap-inp')) $('lap-inp').blur();
    try { view.setPointerCapture(e.pointerId); } catch {}
    fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    clearTimeout(holdT);
    if (fingers.size === 2) { if (began?.down) { L.send('screen.up', { screen, ...began.last }); } began = { kind: 'two', ...two(), z: cam.z, cx: cam.x, cy: cam.y, how: '' }; return; }
    if (fingers.size > 2) { began = null; return; }
    held = false; began = { kind: 'one', x: e.clientX, y: e.clientY, lx: e.clientX, ly: e.clientY, cx: cam.x, cy: cam.y, moved: false, t: Date.now() };
    if (mode === 'drag' && live) { const p = where(e.clientX, e.clientY); if (inside(p)) { began.down = true; began.last = p; act('down', p); } return; }
    holdT = setTimeout(() => { if (!began || began.moved) return; held = true; F.vibrate(25); if (mode === 'pad') act('press', { right: true }); else { const p = where(began.x, began.y); if (inside(p)) act('right', p); } }, 520);
  });
  view.addEventListener('pointermove', e => {
    if (!fingers.has(e.pointerId) || !began) return;
    fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (began.kind === 'two' && fingers.size === 2) {
      const n = two(), pinch = Math.abs(n.d - began.d), slide = Math.hypot(n.x - began.x, n.y - began.y);
      if (!began.how && (pinch > 24 || slide > 14)) { began.how = pinch > slide ? 'zoom' : 'scroll'; began.y0 = n.y; }
      if (began.how === 'zoom') {
        const r = view.getBoundingClientRect(), z = Math.max(1, Math.min(6, began.z * n.d / began.d)), k = z / began.z;
        cam = { z, x: n.x - r.left - (began.x - r.left - began.cx) * k, y: n.y - r.top - (began.y - r.top - began.cy) * k }; place();
      } else if (began.how === 'scroll' && live && Date.now() - moveAt > 40) { const by = Math.round((n.y - began.y0) * 4); if (by) { moveAt = Date.now(); began.y0 = n.y; began.slid = true; act('scroll', { by }); } }
      return;
    }
    if (began.kind !== 'one') return;
    const dx = e.clientX - began.x, dy = e.clientY - began.y;
    if (!began.moved && Math.hypot(dx, dy) < 9) return;
    began.moved = true; clearTimeout(holdT);
    if (mode === 'pad') {
      if (live && Date.now() - moveAt > 25) { const mx = e.clientX - began.lx, my = e.clientY - began.ly, k = 1.6 + Math.min(2.4, Math.hypot(mx, my) / 12); began.lx = e.clientX; began.ly = e.clientY; moveAt = Date.now(); act('by', { x: mx * k, y: my * k }); }
    } else if (began.down) { const p = where(e.clientX, e.clientY); p.x = Math.max(0, Math.min(1, p.x)); p.y = Math.max(0, Math.min(1, p.y)); began.last = p; if (Date.now() - moveAt > 25) { moveAt = Date.now(); act('move', p); } }
    else { cam.x = began.cx + dx; cam.y = began.cy + dy; place(); }
  });
  function lift(e) {
    if (!fingers.delete(e.pointerId)) return;
    clearTimeout(holdT);
    const b = began; if (fingers.size) { if (b?.kind === 'two' && b.how === 'scroll' && !live) { const by = Math.round((e.clientY - b.y0) * 4); if (by) act('scroll', { by }); } began = null; return; }
    began = null; if (!b || b.kind !== 'one' || e.type === 'pointercancel' && !b.down) return;
    if (b.down) { act('up', b.last); return; }
    if (b.moved || held) return;
    if (mode === 'pad') { act('press'); return; }
    const p = where(b.x, b.y); if (!inside(p)) return;
    act('tap', p); at = [p.x, p.y]; place(); F.vibrate(8);
  }
  view.addEventListener('pointerup', lift); view.addEventListener('pointercancel', lift);
  view.addEventListener('contextmenu', e => e.preventDefault());

  // ── keys and words ──
  const pick = (id, what) => { $(id).onclick = () => { if (!live && what) { F.toast('Bu, yalnız canlı bağlantıda çalışır.'); return; } mode = mode === what ? '' : what; for (const [b, m] of [['lap-pad', 'pad'], ['lap-drag', 'drag']]) { $(b).classList.toggle('pri', mode === m); $(b).setAttribute('aria-pressed', String(mode === m)); }
    if (mode) F.toast(mode === 'pad' ? 'Parmağın fareyi götürür; dokun: tıkla, basılı tut: sağ tık' : 'Bas ve sürükle'); }; };
  pick('lap-pad', 'pad'); pick('lap-drag', 'drag');
  box.querySelectorAll('[data-key]').forEach(b => b.onclick = () => act('key', { name: b.dataset.key }));
  box.querySelector('form').addEventListener('submit', e => { e.preventDefault(); const t = $('lap-inp').value; if (!t) { act('key', { name: 'enter' }); return; } $('lap-inp').value = ''; act('type', { text: t }); });
  $('lap-turn').onclick = () => { screen = screen ? 0 : 1; cam = { x: 0, y: 0, z: 1 }; start(); };

  async function enter() {
    F.closeSheets(); if (open) return; open = true; box.hidden = false; cam = { x: 0, y: 0, z: 1 }; mode = '';
    history.pushState({ lap: 1 }, '');                    // the phone's own back closes it
    await start();
  }
  function leave(back = true) {
    if (!open) return; open = live = false; turn++; box.hidden = true; pic.hidden = true; size = { w: 0, h: 0 }; at = []; L.send('screen.stop');
    if (url) { URL.revokeObjectURL(url); url = ''; }
    if (back && history.state?.lap) history.back();
  }
  addEventListener('popstate', () => leave(false));
  $('lap-x').onclick = () => leave();
  document.addEventListener('visibilitychange', () => { if (!open) return; if (document.hidden) { L.send('screen.stop'); live = false; } else start(); });
  F.panel = F.panel || {}; F.panel.laptop = enter;
})();

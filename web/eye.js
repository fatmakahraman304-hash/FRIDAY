/* FRIDAY — the phone as the laptop's camera, and the plan of what it is shown.
 *
 *   Göster      the laptop sees what the phone sees, live (core/phone_camera.py): every part of FRIDAY that uses a camera uses this one
 *   Fotoğraf    pictures of a room; "Tara" takes the sharp ones by itself while the phone is turned slowly
 *   Planını çiz the laptop, or with it off the phone itself (web/workshop.js), draws the room as it stands (core/room_plan.py); from pictures the lengths are estimates and the drawing says so
 *   Köşeleri ölç on a phone that can (ARCore), the corners are measured by pointing at them; nothing is estimated then
 *   Yeniden tasarla the same room, redesigned
 */
(() => {
  'use strict';
  // ── the arithmetic of measuring, apart so that it can be tried without a phone (tests/js/measure_cli.js) ──
  const rotate = (q, v) => { const { x, y, z, w } = q, [a, b, c] = v, tx = 2 * (y * c - z * b), ty = 2 * (z * a - x * c), tz = 2 * (x * b - y * a); return [a + w * tx + y * tz - z * ty, b + w * ty + z * tx - x * tz, c + w * tz + x * ty - y * tx]; };
  const Measure = {
    /** Where the middle of the picture meets the floor; null when it points at or above the horizon, or further than 25 m. */
    floor(pose, y) { const p = pose.position, d = rotate(pose.orientation, [0, 0, -1]); if (d[1] > -0.05) return null; const t = (y - p.y) / d[1]; return t > 0 && t < 25 ? { x: p.x + d[0] * t, y, z: p.z + d[2] * t } : null; },
    /** How high on the upright line over a floor point the middle of the picture looks. */
    height(pose, at) { const p = pose.position, d = rotate(pose.orientation, [0, 0, -1]), ax = p.x - at.x, az = p.z - at.z, h = d[0] * d[0] + d[2] * d[2]; if (h < 1e-4) return null; const t = -(ax * d[0] + az * d[2]) / h; const y = p.y + d[1] * t - at.y; return t > 0 && y > 0.2 && y < 12 ? y : null; },
    /** Seen from above, x to the right and y up on the paper: the room is not drawn as its mirror. */
    plan: p => [Math.round(p.x * 1000) / 1000, Math.round(-p.z * 1000) / 1000],
    far: (a, b) => Math.hypot(a.x - b.x, a.z - b.z),
    /** A point of the world on the screen, by the camera's own numbers; null when it is behind. */
    screen(p, view, w, h) { const m = view.transform.inverse.matrix, q = view.projectionMatrix, at = (M, v) => [0, 1, 2, 3].map(r => M[r] * v[0] + M[4 + r] * v[1] + M[8 + r] * v[2] + M[12 + r] * v[3]); const c = at(q, at(m, [p.x, p.y, p.z, 1])); return c[3] <= 0 ? null : [(c[0] / c[3] + 1) / 2 * w, (1 - c[1] / c[3]) / 2 * h]; },
    /** How much there is to see in a small grey picture: a blurred one has little. */
    sharp(px, w, h) { let sum = 0, sq = 0, n = 0; for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) { const i = y * w + x, v = 4 * px[i] - px[i - 1] - px[i + 1] - px[i - w] - px[i + w]; sum += v; sq += v * v; n++; } return sq / n - (sum / n) ** 2; },
  };
  if (typeof module !== 'undefined' && module.exports) { module.exports = Measure; return; }

  const F = window.FRIDAY, L = window.FridayLine, W = window.FridayWorkshop; if (!F || !L || !F.is('phone', 'tablet')) return;
  const $ = F.$;
  F.css(`
    #eye{position:fixed;inset:0;z-index:60;background:#000;color:#fff;display:grid;grid-template-rows:auto minmax(0,1fr) auto;font-family:var(--hud-font)} #eye[hidden]{display:none}
    #eye video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover} #eye header{position:relative;z-index:1;display:flex;gap:8px;align-items:center;padding:max(8px,env(safe-area-inset-top)) 12px 8px;background:linear-gradient(#000b,#0000)}
    #eye .ib{min-width:44px;min-height:44px} #eye-say{flex:1;font-size:14px;line-height:1.35;text-shadow:0 1px 3px #000} #eye footer{position:relative;z-index:1;grid-row:3;display:grid;grid-template-columns:minmax(0,1fr);gap:10px;padding:12px 12px max(12px,env(safe-area-inset-bottom));background:linear-gradient(#0000,#000d 22%)}
    #eye .strip{display:flex;gap:6px;overflow-x:auto;scrollbar-width:none} #eye .strip button{position:relative;flex:0 0 auto;width:56px;height:56px;padding:0;border:1px solid #fff5;border-radius:4px;overflow:hidden;background:#111} #eye .strip img{width:100%;height:100%;object-fit:cover} #eye .strip button::after{content:"✕";position:absolute;right:2px;top:0;font-size:12px;color:#fff;text-shadow:0 0 3px #000}
    #eye .shoot{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:12px} #eye-shot{width:68px;height:68px;border-radius:50%;border:4px solid #fff;background:#fff3;padding:0} #eye-shot:active{background:#fff}
    #eye .btn{min-height:46px} #eye .acts{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px} #eye input{width:100%;background:#000a;color:#fff;border:1px solid #fff5;border-radius:4px;font:inherit;font-size:16px;padding:11px 12px;min-height:46px}
    #eye input::placeholder{color:#fffb}
    #ar{position:fixed;inset:0;z-index:80;color:#fff;font-family:var(--hud-font);touch-action:none} #ar[hidden]{display:none} #ar svg{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
    #ar .aim{position:absolute;left:50%;top:50%;width:30px;height:30px;margin:-15px;border:2px solid #fff;border-radius:50%;box-shadow:0 0 0 1px #000,inset 0 0 0 1px #000} #ar .aim.ok{border-color:var(--acc)}
    #ar .say{position:absolute;left:12px;right:12px;top:max(14px,env(safe-area-inset-top));text-align:center;font-size:16px;line-height:1.4;text-shadow:0 1px 4px #000,0 0 2px #000} #ar .say b{display:block;font-size:28px;font-variant-numeric:tabular-nums}
    #ar .bar{position:absolute;left:10px;right:10px;bottom:max(14px,env(safe-area-inset-bottom));display:grid;grid-template-columns:repeat(3,1fr);gap:8px} #ar .btn{min-height:50px;background:#000b} #ar .btn.pri{background:var(--grad)}
  `);
  const box = document.createElement('section'); box.id = 'eye'; box.hidden = true; box.setAttribute('aria-label', 'Göster, çizsin');
  box.innerHTML = `<video playsinline muted autoplay></video>
    <header><span id="eye-say" role="status"></span><button class="ib" id="eye-turn" type="button" aria-label="Öbür kamera">⟲</button><button class="ib" id="eye-x" type="button" aria-label="Kapat">✕</button></header>
    <footer><div class="strip" id="eye-strip"></div>
      <div class="shoot"><button class="btn" id="eye-live" type="button" aria-pressed="false">Laptopta göster</button><button id="eye-shot" type="button" aria-label="Fotoğraf çek"></button><button class="btn" id="eye-sweep" type="button">Tara</button></div>
      <input id="eye-words" placeholder="İsteğin ya da bildiğin bir ölçü: kapı duvarı 4,20" aria-label="İsteğin ya da bildiğin bir ölçü" autocomplete="off">
      <div class="acts"><button class="btn pri" id="eye-plan" type="button">Planını çiz</button><button class="btn" id="eye-furnish" type="button">Plan ve tefriş</button><button class="btn" id="eye-design" type="button">Yeniden tasarla</button><button class="btn" id="eye-measure" type="button" hidden>Köşeleri ölç</button></div></footer>`;
  const ar = document.createElement('section'); ar.id = 'ar'; ar.hidden = true;
  ar.innerHTML = `<svg></svg><i class="aim"></i><div class="say" role="status"></div><div class="bar"><button class="btn pri" data-a="corner" type="button">Köşe</button><button class="btn" data-a="door" type="button">Kapı</button><button class="btn" data-a="window" type="button">Pencere</button><button class="btn" data-a="top" type="button">Tavan</button><button class="btn" data-a="undo" type="button">Geri al</button><button class="btn" data-a="done" type="button">Bitir</button></div>`;
  document.body.append(box, ar);
  const video = box.querySelector('video'), strip = $('eye-strip'), say = t => { $('eye-say').textContent = t; };
  const canvas = document.createElement('canvas'), small = document.createElement('canvas'); small.width = 160; small.height = 120;
  let open = false, stream = null, facing = 'environment', shots = [], live = false, timer = 0, sweeping = 0, sending = false, awake = null, fed = 0, saw = 0;

  async function look() {
    stream?.getTracks().forEach(t => t.stop());
    try { stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: facing }, width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false }); }
    catch (e) { stream = null; say(e.name === 'NotAllowedError' ? 'Kamera izni kapalı. Adres çubuğundaki kilitten kameraya izin ver.' : 'Kamera açılamadı; başka bir uygulama kullanıyor olabilir.'); return false; }
    if (!open) { stream.getTracks().forEach(t => t.stop()); stream = null; return false; }
    video.srcObject = stream; return true;
  }
  function frame(most, quality) {
    if (!video.videoWidth) return Promise.resolve(null);
    const k = Math.min(1, most / Math.max(video.videoWidth, video.videoHeight)); canvas.width = Math.round(video.videoWidth * k); canvas.height = Math.round(video.videoHeight * k);
    canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height); return new Promise(done => canvas.toBlob(done, 'image/jpeg', quality));
  }
  function sharpness() { const c = small.getContext('2d', { willReadFrequently: true }); c.drawImage(video, 0, 0, 160, 120); const d = c.getImageData(0, 0, 160, 120).data, g = new Float32Array(160 * 120); for (let i = 0; i < g.length; i++) g[i] = d[i * 4] * .3 + d[i * 4 + 1] * .59 + d[i * 4 + 2] * .11; return Measure.sharp(g, 160, 120); }

  // ── live on the laptop ──
  async function show(on) {
    if (on && !await L.open(true)) { say(L.why || 'Laptopa canlı görüntü için telefonla laptop aynı Wi-Fi\'de olmalı. Fotoğraf çekip planını yine çizdirebilirsin.'); return; }
    try { await L.ask('eye', { on }, { seconds: 10 }); } catch (e) { say(e.message); on = false; }
    live = on && open; $('eye-live').classList.toggle('pri', live); $('eye-live').setAttribute('aria-pressed', String(live)); $('eye-live').textContent = live ? 'Laptopta canlı' : 'Laptopta göster';
    if (live) say('Laptop şu an bunu görüyor');
  }
  $('eye-live').onclick = async () => { const b = $('eye-live'), on = !live; b.disabled = true; if (on) say('Laptopa bağlanıyorum…'); await show(on); if (!on) say('Laptoptaki görüntü kapandı'); b.disabled = false; };
  async function beat() {
    clearTimeout(timer); if (!open) return;
    const now = Date.now();
    if (stream && !document.hidden) {
      if (live && now - fed > 110) { const b = await frame(960, 0.62); if (b && live) { fed = now; L.picture(await b.arrayBuffer()); } }
      if (F.micOn && now - saw > 1000) { saw = now; const b = await frame(1024, 0.7); if (b) F.see(await F.b64(b)); }        // she sees it too while they talk
    }
    timer = setTimeout(beat, 40);
  }
  L.on('state', m => { if (!open) return; if (!m.up && live) { live = false; say('Hat koptu, yeniden bağlanıyorum…'); wantLive = true; } else if (m.up && wantLive) { wantLive = false; show(true); } });
  let wantLive = false;

  // ── pictures ──
  function draw() {
    strip.replaceChildren(...shots.map((s, i) => { const b = document.createElement('button'); b.type = 'button'; b.setAttribute('aria-label', `${i + 1}. fotoğrafı sil`); const im = new Image(); im.src = s.url; im.alt = ''; b.append(im); b.onclick = () => { URL.revokeObjectURL(s.url); shots.splice(i, 1); draw(); }; return b; }));
    strip.scrollLeft = 1e6;
  }
  async function shoot() { const blob = await frame(1600, 0.8); if (!blob) return false; shots.push({ blob, url: URL.createObjectURL(blob) }); if (shots.length > 12) URL.revokeObjectURL(shots.shift().url); draw(); F.vibrate(12); return true; }
  $('eye-shot').onclick = async () => { if (await shoot()) say(shots.length < 4 ? 'Odanın her köşesinden bir tane çek' : `${shots.length} fotoğraf`); };
  $('eye-sweep').onclick = async () => {
    if (sweeping) { sweeping = 0; return; }
    const mine = sweeping = Date.now(); $('eye-sweep').textContent = 'Durdur'; shots.forEach(s => URL.revokeObjectURL(s.url)); shots = []; draw();
    for (let n = 0; n < 10 && sweeping === mine && open; n++) {
      say(`Odanın ortasında dur, yavaşça kendi etrafında dön · ${n + 1}/10`);
      let best = -1, kept = null; const until = Date.now() + 1500;                 // of each second and a half the sharpest moment
      while (Date.now() < until && sweeping === mine) { if (video.videoWidth) { const s = sharpness(); if (s > best * 1.15) { best = s; kept = await frame(1600, 0.8); } } await new Promise(r => setTimeout(r, 160)); }
      if (kept && sweeping === mine) { shots.push({ blob: kept, url: URL.createObjectURL(kept) }); draw(); F.vibrate(8); }
    }
    if (sweeping === mine) { sweeping = 0; say('Tamam. "Planını çiz" de, istersen eksik köşeyi ekle.'); }
    $('eye-sweep').textContent = 'Tara';
  };

  // ── work for the laptop ──
  async function send(kind, options = {}) {
    if (sending) return false; const words = $('eye-words').value.trim();
    if (!shots.length && !options.corners && !await shoot()) { say('Kamera henüz görüntü vermedi.'); return false; }
    sending = true; box.querySelectorAll('.acts .btn').forEach(b => b.disabled = true); F.source.userSaid(words || 'planını çiz');
    try {
      const photos = [], list = kind === 'design' ? shots.slice(-1) : shots;
      for (const s of list) {
        photos.push(s.blob);
      }
      say(W.laptop() ? 'Laptopa gönderiyorum…' : 'Fotoğrafları hazırlıyorum…');
      const job = await window.FridayJobs.start(kind, words, { photos, options });
      say(''); leave(); F.toast(`${job.name}: ${job.here ? 'telefonda çizilecek, FRIDAY açık kalsın' : 'laptop çalışıyor'}. Bitince önüne gelecek.`); return true;
    } catch (e) { say(e.message || String(e)); return false; }
    finally { sending = false; box.querySelectorAll('.acts .btn').forEach(b => b.disabled = false); }
  }
  $('eye-plan').onclick = () => send('room'); $('eye-furnish').onclick = () => send('room', { propose: true }); $('eye-design').onclick = () => send('design');

  // ── measuring by pointing ──
  const NS = 'http://www.w3.org/2000/svg';
  async function measure() {
    let session; ar.hidden = false;
    const kept = $('eye-words').value.trim(); stream?.getTracks().forEach(t => t.stop()); stream = null;                       // the measuring takes the camera for itself
    try { session = await navigator.xr.requestSession('immersive-ar', { requiredFeatures: ['hit-test', 'dom-overlay'], domOverlay: { root: ar } }); }
    catch (e) { ar.hidden = true; await look(); say('Ölçüm açılamadı. Telefonda "AR için Google Play Hizmetleri" kurulu olmalı.'); return; }
    let gl, space, hits;
    try {
      gl = document.createElement('canvas').getContext('webgl', { xrCompatible: true }); await gl.makeXRCompatible().catch(() => {});      // made compatible above already
      session.updateRenderState({ baseLayer: new XRWebGLLayer(session, gl) });
      space = await session.requestReferenceSpace('local'); hits = await session.requestHitTestSource({ space: await session.requestReferenceSpace('viewer') });
    } catch (e) { session.end(); ar.hidden = true; await look(); say('Bu telefonda ölçüm başlatılamadı. Fotoğraf çekip planını çizdirebilirsin.'); return; }
    const svg = ar.querySelector('svg'), aim = ar.querySelector('.aim'), line = ar.querySelector('.say'); let corners = [], opens = [], half = null, floor = null, now = null, pose = null, height = 0, order = [], result = null;
    const metres = n => n.toFixed(2).replace('.', ',') + ' m', hint = (big, text) => { line.innerHTML = big ? '<b></b><span></span>' : '<span></span>'; if (big) line.firstChild.textContent = big; line.lastChild.textContent = text; };
    ar.querySelectorAll('[data-a]').forEach(b => b.onclick = () => {
      const what = b.dataset.a;
      if (what === 'done') { if (corners.length < 3) { hint('', 'En az üç köşe gerekiyor.'); return; } result = { corners: corners.map(Measure.plan), openings: opens.map(o => ({ kind: o.kind, a: Measure.plan(o.a), b: Measure.plan(o.b) })), ...(height ? { height: Math.round(height * 100) / 100 } : {}) }; session.end(); return; }
      if (what === 'undo') { if (half) half = null; else { const last = order.pop(); if (last === 'corner') corners.pop(); else if (last === 'open') opens.pop(); else if (last === 'top') height = 0; } if (!corners.length) floor = null; return; }
      if (what === 'top') { const at = corners.at(-1); if (!at) return; const h = pose && Measure.height(pose, at); if (h) { height = h; order.push('top'); F.vibrate(20); } return; }
      if (!now) return;
      if (floor === null) floor = now.y;
      if (what === 'corner') { corners.push(now); order.push('corner'); half = null; }
      else if (!half || half.kind !== what) half = { kind: what, a: now }; else { opens.push({ kind: what, a: half.a, b: now }); order.push('open'); half = null; }
      F.vibrate(20);
    });
    const paint = view => {
      const w = innerWidth, h = innerHeight, at = p => Measure.screen(p, view, w, h), parts = [];
      const stroke = (a, b, colour, label) => { const p = at(a), q = at(b); if (!p || !q) return; const l = document.createElementNS(NS, 'line'); for (const [k, v] of [['x1', p[0]], ['y1', p[1]], ['x2', q[0]], ['y2', q[1]], ['stroke', colour], ['stroke-width', 3]]) l.setAttribute(k, v); parts.push(l); if (label) { const t = document.createElementNS(NS, 'text'); t.setAttribute('x', (p[0] + q[0]) / 2); t.setAttribute('y', (p[1] + q[1]) / 2 - 8); t.setAttribute('fill', '#fff'); t.setAttribute('stroke', '#000'); t.setAttribute('stroke-width', 3); t.setAttribute('paint-order', 'stroke'); t.setAttribute('text-anchor', 'middle'); t.setAttribute('font-size', 15); t.textContent = label; parts.push(t); } };
      corners.forEach((c, i) => { if (i) stroke(corners[i - 1], c, '#ffb24d', metres(Measure.far(corners[i - 1], c))); }); if (corners.length > 2) stroke(corners.at(-1), corners[0], '#ffb24d88', '');
      opens.forEach(o => stroke(o.a, o.b, o.kind === 'door' ? '#6fd08c' : '#6fb7ff', metres(Measure.far(o.a, o.b)))); const from = half ? half.a : corners.at(-1); if (from && now) stroke(from, now, '#fff', '');
      svg.replaceChildren(...parts);
    };
    session.requestAnimationFrame(function each(_t, f) {
      session.requestAnimationFrame(each); const v = f.getViewerPose(space); if (!v) return; pose = v.transform; gl.bindFramebuffer(gl.FRAMEBUFFER, session.renderState.baseLayer.framebuffer); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
      if (floor === null) { const h = f.getHitTestResults(hits)[0]?.getPose(space)?.transform.position; now = h ? { x: h.x, y: h.y, z: h.z } : null; } else now = Measure.floor(pose, floor);
      const up = corners.length && !now ? Measure.height(pose, corners.at(-1)) : null; aim.classList.toggle('ok', !!now || !!up); const from = half ? half.a : corners.at(-1);
      if (!corners.length) hint('', now ? 'Duvarların yerde birleştiği bir köşeye nişan al, "Köşe"ye dokun' : 'Telefonu yere doğru yavaşça gezdir');
      else if (up) hint(metres(up), 'Tavanla birleştiği yere nişan al, "Tavan"a dokun'); else hint(now && from ? metres(Measure.far(from, now)) : '', half ? `${half.kind === 'door' ? 'Kapının' : 'Pencerenin'} öbür ucuna nişan al` : corners.length < 3 ? 'Sırayla sonraki köşeye geç' : `${corners.length} köşe${height ? ' · tavan ' + metres(height) : ''}. Kapı ve pencerenin iki ucunu yerde göster, sonra "Bitir"`);
      if (v.views[0]) paint(v.views[0]);
    });
    await new Promise(done => session.addEventListener('end', done, { once: true })); ar.hidden = true; svg.replaceChildren(); await look(); $('eye-words').value = kept;
    if (result) { say('Ölçüler alındı.'); await send('room', result); } else say('Ölçüm bırakıldı.');
  }
  $('eye-measure').onclick = measure;

  async function enter(then) {
    F.closeSheets(); if (open) return; open = true; box.hidden = false; history.pushState({ eye: 1 }, ''); say('Odayı ya da bir şeyi göster');
    navigator.xr?.isSessionSupported?.('immersive-ar').then(ok => { $('eye-measure').hidden = !ok; }).catch(() => {});
    try { awake = await navigator.wakeLock?.request('screen'); } catch {}
    await look(); beat(); if (then === 'live') show(true); else if (then === 'sweep') $('eye-sweep').click(); else L.open();
  }
  function leave(back = true) {
    if (!open) return; const was = live; open = live = wantLive = false; sweeping = 0; clearTimeout(timer); box.hidden = true; stream?.getTracks().forEach(t => t.stop()); stream = null; video.srcObject = null; awake?.release?.().catch(() => {}); awake = null;
    if (was) L.ask('eye', { on: false }).catch(() => {}); shots.forEach(s => URL.revokeObjectURL(s.url)); shots = []; draw(); $('eye-live').classList.remove('pri'); $('eye-live').textContent = 'Laptopta göster';
    if (back && history.state?.eye) history.back();
  }
  addEventListener('popstate', () => leave(false)); $('eye-x').onclick = () => leave(); $('eye-turn').onclick = () => { facing = facing === 'environment' ? 'user' : 'environment'; look(); };
  document.addEventListener('visibilitychange', () => { if (open && !document.hidden && ar.hidden && !stream?.active) look(); });
  F.panel = F.panel || {}; F.panel.goster = enter; $('t-eye').hidden = false; $('t-eye').onclick = () => enter();
  F.tool({ name: 'phone_camera', description: 'Telefonun kamerasını laptop için kullan: open ("telefonu kamera olarak kullan", "odayı göstereceğim") | live (laptopta canlı göster) | plan ("bunun planını çiz", "odanın planını çıkar") | furnish (plan ve yeni tefriş) | design ("bu odayı yeniden tasarla") | sweep (odayı tarat) | close. Kamera ekranı kapalıysa önce open. Yalnız "bu ne" gibi sorular için camera kullan.',
    parameters: { type: 'OBJECT', properties: { action: { type: 'STRING', description: 'open | live | plan | furnish | design | sweep | close' }, words: { type: 'STRING', description: 'isteği ya da söylediği ölçü, onun sözleriyle' } }, required: ['action'] } },
    async a => {
      const act = String(a.action || 'open').toLowerCase(); if (a.words) $('eye-words').value = String(a.words);
      if (act === 'close') { leave(); return 'Kamera kapandı.'; }
      const was = open; if (!open) await enter(act === 'live' ? 'live' : act === 'sweep' ? 'sweep' : '');
      if (!was || act === 'open') return 'Kamera açıldı. Göstermesini söyle; hazır olunca planı çizdirebilirsin.';
      if (act === 'live') { await show(true); return live ? 'Laptop şu an telefonun gördüğünü görüyor.' : $('eye-say').textContent; }
      if (act === 'sweep') { $('eye-sweep').click(); return 'Tarama başladı; yavaşça dönmesini söyle.'; }
      const kind = { plan: ['room', {}], furnish: ['room', { propose: true }], design: ['design', {}] }[act]; if (!kind) return 'Hangisi: plan, tefriş, tasarım ya da canlı görüntü?';
      return await send(...kind) ? 'Çizim başladı; bitince telefonda açılacak.' : $('eye-say').textContent;
    });
})();

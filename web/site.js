/* FRIDAY — the architect's pocket tools on the phone and tablet, with no computer and no internet:
 *   terazi   a spirit level: lay the phone down or stand it on its edge; degrees and percent
 *   güneş    which facade has sun, when, and how long the shadow is (place from the device or typed)
 *   merdiven risers, treads and length from the floor height
 * The sums are the same as plugins/site_tools.py; tests/test_site_tools.py compares the two.
 */
(function (root) {
  'use strict';
  const rad = d => d * Math.PI / 180, deg = r => r * 180 / Math.PI, mod = (a, n) => ((a % n) + n) % n;
  const SIDES = ['kuzey', 'kuzeydoğu', 'doğu', 'güneydoğu', 'güney', 'güneybatı', 'batı', 'kuzeybatı'];
  const sideOf = az => SIDES[Math.floor((mod(az, 360) + 22.5) / 45) % 8];
  function stairs(height, tread = 0, maxRiser = 17.5) {
    const n = Math.max(2, Math.ceil(height * 100 / maxRiser - 1e-9)), riser = height * 100 / n;
    const t = tread || Math.min(32, Math.max(25, Math.round((63 - 2 * riser) * 2) / 2)), step = 2 * riser + t;
    return { risers: n, riser, tread: t, run: (n - 1) * t / 100, step, easy: step >= 60 && step <= 65, angle: deg(Math.atan2(riser, t)), landing: n > 18 };
  }
  // TS 9111: the higher the climb, the gentler the ramp; over 10 m a landing (core/site_more.py)
  function ramp(rise, landing = 1.5) {
    const n = rise <= 0.15 + 1e-9 ? 12 : rise <= 0.5 + 1e-9 ? 14 : rise <= 1 + 1e-9 ? 16 : 20, run = rise * n, flights = Math.max(1, Math.ceil(run / 10 - 1e-9));
    return { n, percent: 100 / n, run, flights, each: run / flights, total: run + (flights - 1) * landing };
  }
  const slope = (rise, run) => ({ percent: rise / run * 100, degrees: deg(Math.atan2(rise, run)), length: Math.hypot(rise, run) });
  function sunAt(lat, lon, ms) {
    const days = (ms - Date.UTC(2000, 0, 1, 12)) / 864e5, c = days / 36525;
    const mean = rad(mod(280.46646 + c * (36000.76983 + c * 0.0003032), 360)), m = rad(357.52911 + c * (35999.05029 - 0.0001537 * c));
    const centre = Math.sin(m) * (1.914602 - c * (0.004817 + 0.000014 * c)) + Math.sin(2 * m) * (0.019993 - 0.000101 * c) + Math.sin(3 * m) * 0.000289;
    const node = rad(125.04 - 1934.136 * c), lam = mean + rad(centre - 0.00569 - 0.00478 * Math.sin(node));
    const tilt = rad(23.439291 - 0.0130042 * c + 0.00256 * Math.cos(node)), decl = Math.asin(Math.sin(tilt) * Math.sin(lam));
    const right = Math.atan2(Math.cos(tilt) * Math.sin(lam), Math.cos(lam)), hour = rad(mod(280.46061837 + 360.98564736629 * days + lon, 360)) - right, phi = rad(lat);
    const alt = Math.asin(Math.sin(phi) * Math.sin(decl) + Math.cos(phi) * Math.cos(decl) * Math.cos(hour));
    const az = Math.atan2(-Math.sin(hour), Math.tan(decl) * Math.cos(phi) - Math.sin(phi) * Math.cos(hour));
    return [deg(alt), mod(deg(az), 360)];
  }
  function sunDay(lat, lon, startMs, facade = 180) {
    const walls = [['Ön', 0], ['Sağ', -90], ['Arka', 180], ['Sol', 90]].map(([name, turn]) => ({ name, az: mod(facade + turn, 360), minutes: 0, spans: [] }));
    let rise = null, set = null, top = [-90, 0, 0]; const hours = [];
    for (let i = 0; i < 288; i++) {
      const t = startMs + i * 3e5, [alt, az] = sunAt(lat, lon, t);
      if (alt > top[0]) top = [alt, t, az];
      if (alt <= -0.833) continue;
      rise = rise ?? t; set = t;
      for (const w of walls) if (alt > 0 && Math.cos(rad(az - w.az)) > 0.02) {
        w.minutes += 5; const last = w.spans[w.spans.length - 1];
        if (last && t - last[1] === 3e5) last[1] = t; else w.spans.push([t, t]);
      }
      if (i % 12 === 0 && alt > 3) hours.push([t, alt, az]);
    }
    const edge = (t, way) => { for (let k = 5; k > 0; k--) if (sunAt(lat, lon, t + way * k * 6e4)[0] > -0.833) return t + way * k * 6e4; return t; };
    if (rise !== null) { rise = edge(rise, -1); set = edge(set, 1); }    // to the minute
    return { rise, set, top, walls, hours };
  }
  /** Tilt of a surface from the phone's angles: lying flat → a bubble in two directions; on its edge → one angle. */
  function level(beta, gamma) {
    const flat = Math.abs(beta) < 45 && Math.abs(gamma) < 45;
    if (flat) return { flat, x: gamma, y: beta, angle: deg(Math.acos(Math.min(1, Math.cos(rad(beta)) * Math.cos(rad(gamma))))) };
    // standing: where gravity points inside the screen's own plane, measured from its nearest edge
    const gx = Math.cos(rad(beta)) * Math.sin(rad(gamma)), gy = -Math.sin(rad(beta)), a = deg(Math.atan2(gx, -gy)), off = a - Math.round(a / 90) * 90;
    return { flat, x: off, y: 0, angle: Math.abs(off) };
  }
  const api = { stairs, slope, ramp, sunAt, sunDay, sideOf, level };
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; return; }

  const F = root.FRIDAY; if (!F || F.selftest || F.kind === 'watch') return;
  const tr = (x, n = 1) => Number(x).toLocaleString('tr-TR', { maximumFractionDigits: n });
  const hm = t => new Date(t).toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' });
  F.css(`
    #s-site .tabs{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:6px;margin-bottom:14px}
    #lv{position:relative;width:min(70vw,38vh,300px);aspect-ratio:1;margin:6px auto 0;border-radius:50%;border:1px solid var(--line2);
        background:radial-gradient(circle,rgba(var(--pri-c),.10),transparent 70%)}
    #lv::before,#lv::after{content:"";position:absolute;background:var(--line2)}
    #lv::before{left:50%;top:4%;bottom:4%;width:1px}#lv::after{top:50%;left:4%;right:4%;height:1px}
    #lv i{position:absolute;left:50%;top:50%;width:24%;height:24%;margin:-12%;border-radius:50%;border:1px solid var(--line2)}
    #lv b{position:absolute;left:50%;top:50%;width:20%;height:20%;margin:-10%;border-radius:50%;background:var(--grad);box-shadow:0 0 22px var(--glow);will-change:transform}
    #lv.ok{border-color:var(--green)}#lv.ok b{background:var(--green);box-shadow:0 0 26px var(--green)}
    #lv-n{font-size:44px;font-weight:650;text-align:center;font-variant-numeric:tabular-nums;margin-top:12px}
    #lv-s{text-align:center;color:var(--dim);font-size:14px}
    #s-site .two{display:grid;grid-template-columns:1fr 1fr;gap:0 10px}
    #s-site .res{margin-top:14px;font-size:15px;line-height:1.6}#s-site .res b{color:var(--hot)}
    #s-site .wall{display:grid;grid-template-columns:7.5em 1fr;gap:10px;align-items:center;padding:7px 0;border-bottom:1px solid var(--line)}
    #s-site .bar{position:relative;height:10px;border-radius:5px;background:rgba(var(--pri-c),.10);overflow:hidden}
    #s-site .bar i{position:absolute;top:0;bottom:0;background:var(--amber);border-radius:5px}
    #s-site .wall small{grid-column:2;color:var(--dim)}`);
  const sheet = document.createElement('section'); sheet.className = 'sheet'; sheet.id = 's-site'; sheet.hidden = true;
  sheet.innerHTML = `<h2>ŞANTİYE <button class="ib" type="button" data-x aria-label="Kapat">✕</button></h2>
    <div class="tabs"><button class="btn" type="button" data-tab="level">Terazi</button><button class="btn" type="button" data-tab="sun">Güneş</button><button class="btn" type="button" data-tab="stairs">Merdiven</button></div>
    <div data-pane="level"><div id="lv"><i></i><b></b></div><div id="lv-n">—</div><div id="lv-s">Telefonu yüzeye yatır ya da kenarını duvara daya.</div>
      <div class="row" style="justify-content:center"><button class="btn" id="lv-zero" type="button">Burayı sıfır say</button></div></div>
    <div data-pane="sun"><div class="two"><div><label for="sn-day">Gün</label><input id="sn-day" type="date"></div><div><label for="sn-face">Ön cephe</label><select id="sn-face"></select></div>
      <div><label for="sn-lat">Enlem</label><input id="sn-lat" inputmode="decimal"></div><div><label for="sn-lon">Boylam</label><input id="sn-lon" inputmode="decimal"></div>
      <div><label for="sn-h">Kütle yüksekliği (m)</label><input id="sn-h" inputmode="decimal" value="7"></div><div style="align-self:end"><button class="btn" id="sn-here" type="button" style="width:100%;min-height:46px">Konumumu al</button></div></div>
      <div class="res" id="sn-out"></div></div>
    <div data-pane="stairs"><div class="two"><div><label for="st-h">Kat yüksekliği (m)</label><input id="st-h" inputmode="decimal" value="3"></div><div><label for="st-t">Basamak (cm, boş = önerilen)</label><input id="st-t" inputmode="decimal"></div></div>
      <div class="res" id="st-out"></div></div>`;
  document.body.appendChild(sheet);
  const $ = id => document.getElementById(id), num = id => parseFloat(String($(id).value).replace(',', '.'));
  sheet.querySelector('[data-x]').onclick = () => F.closeSheets();

  // ── spirit level ──
  let zero = { x: 0, y: 0 }, now = null, listening = false, ticked = false, seen = 0;
  function onTilt(e) {
    if (e.beta == null || sheet.hidden) return;
    seen = Date.now(); now = level(e.beta, e.gamma);
    const x = now.x - zero.x, y = now.flat ? now.y - zero.y : 0, a = now.flat ? Math.hypot(x, y) : Math.abs(x), ok = a < 0.3;
    const k = v => Math.max(-1, Math.min(1, v / 12)) * 200;
    $('lv').querySelector('b').style.transform = `translate(${k(x)}%,${k(y)}%)`; $('lv').classList.toggle('ok', ok);
    $('lv-n').textContent = tr(a) + '°'; $('lv-s').textContent = ok ? 'Terazide.' : `%${tr(Math.tan(rad(a)) * 100)} eğim · ${now.flat ? 'yüzey' : 'kenar'}`;
    if (ok && !ticked) F.vibrate?.(25);
    ticked = ok;
  }
  async function startLevel() {
    if (listening) return;
    try {
      if (root.DeviceOrientationEvent?.requestPermission && await root.DeviceOrientationEvent.requestPermission() !== 'granted') { $('lv-s').textContent = 'Hareket izni kapalı. Tarayıcının site ayarlarından hareket algılayıcılarına izin ver, sonra Terazi düğmesine dokun.'; return; }
    } catch { $('lv-s').textContent = 'Terazi düğmesine bir kez dokun; izin isteyeceğim.'; return; }
    root.addEventListener('deviceorientation', onTilt); listening = true;
    setTimeout(() => { if (!seen) $('lv-s').textContent = 'Bu cihazda eğim algılayıcı yok.'; }, 1500);
  }
  $('lv-zero').onclick = () => { if (now) { zero = { x: now.x, y: now.y }; F.toast('Sıfır burası.'); } };

  // ── sun ──
  const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
  $('sn-day').value = today();
  $('sn-face').innerHTML = SIDES.map((s, i) => `<option value="${i * 45}"${i === 4 ? ' selected' : ''}>${s}</option>`).join('');
  $('sn-lat').value = F.S.siteLat ?? 35.185; $('sn-lon').value = F.S.siteLon ?? 33.382;
  function sunText(q = {}) {
    const lat = q.lat ?? num('sn-lat'), lon = q.lon ?? num('sn-lon'), h = q.height ?? num('sn-h'), [y, m, d] = String(q.day || $('sn-day').value || today()).split('-').map(Number);
    if (![lat, lon, y, m, d].every(Number.isFinite) || Math.abs(lat) > 66 || Math.abs(lon) > 180) return null;
    const r = sunDay(lat, lon, new Date(y, m - 1, d).getTime(), Number(q.facade ?? $('sn-face').value));
    if (r.rise == null) return null;
    const shade = h > 0 ? r.hours.filter((_, i) => i % 2 === 0).map(([t, alt, az]) => `${hm(t)} ${tr(h / Math.tan(rad(alt)))} m ${sideOf(az + 180)}`) : [];
    return { r, shade, day0: new Date(y, m - 1, d).getTime(), text: [`Doğuş ${hm(r.rise)}, batış ${hm(r.set)}; en yüksek ${hm(r.top[1])}'de ${tr(r.top[0])}°.`,
      ...r.walls.map(w => `${w.name} cephe (${sideOf(w.az)}): ` + (w.minutes ? `${tr(w.minutes / 60)} saat güneş, ${w.spans.map(s => hm(s[0]) + '–' + hm(s[1])).join(' ve ')}.` : 'güneş almıyor.')),
      ...(shade.length ? [`${tr(h)} m kütlenin gölgesi: ${shade.join(', ')}.`] : [])].join('\n') };
  }
  function drawSun() {
    const got = sunText(), out = $('sn-out'); if (!got) { out.textContent = 'Gün, enlem ve boylamı kontrol et.'; return; }
    F.S.siteLat = num('sn-lat'); F.S.siteLon = num('sn-lon'); F.save();
    const { r, shade, day0 } = got, pos = t => ((t - day0) / 864e5 * 100).toFixed(2);
    out.innerHTML = `<b>${hm(r.rise)}</b> doğuş · <b>${hm(r.set)}</b> batış · en yüksek <b>${tr(r.top[0])}°</b> (${hm(r.top[1])})` +
      r.walls.map(w => `<div class="wall"><span>${w.name} · ${sideOf(w.az)}</span><div class="bar">${w.spans.map(s => `<i style="left:${pos(s[0])}%;width:${(pos(s[1]) - pos(s[0])).toFixed(2)}%"></i>`).join('')}</div>
        <small>${w.minutes ? tr(w.minutes / 60) + ' saat · ' + w.spans.map(s => hm(s[0]) + '–' + hm(s[1])).join(', ') : 'güneş almıyor'}</small></div>`).join('') +
      (shade.length ? `<p style="margin-top:12px">Gölge boyu</p>${shade.map(s => `<span class="chip" style="display:inline-block;margin:4px 4px 0 0">${s}</span>`).join('')}` : '') +
      '<p style="margin-top:10px;color:var(--dim);font-size:12.5px">Komşu bina, ağaç ve arazi gölgesi yok. Saatler bu cihazın saatine göre.</p>';
  }
  $('sn-here').onclick = () => navigator.geolocation ? navigator.geolocation.getCurrentPosition(p => { $('sn-lat').value = p.coords.latitude.toFixed(3); $('sn-lon').value = p.coords.longitude.toFixed(3); drawSun(); },
    () => F.toast('Konum alınamadı; enlem ve boylamı yaz.'), { timeout: 8000 }) : F.toast('Bu cihaz konum vermiyor.');
  for (const id of ['sn-day', 'sn-face', 'sn-lat', 'sn-lon', 'sn-h']) $(id).addEventListener('input', drawSun);

  // ── stairs ──
  function stairText(h, t) {
    const r = stairs(h, t || 0);
    return `${r.risers} rıht × ${tr(r.riser, 2)} cm, basamak ${tr(r.tread)} cm. Tek kolda yatay boy ${tr(r.run, 2)} m, eğim ${tr(r.angle)}°.` +
      ` 2 rıht + 1 basamak ${tr(r.step)} cm${r.easy ? ', rahat çıkılır.' : ', rahatsız olur.'}${r.landing ? ' 18 rıhtı geçiyor; araya sahanlık koy.' : ''}`;
  }
  const drawStairs = () => { const h = num('st-h'); $('st-out').textContent = h >= 0.3 && h <= 20 ? stairText(h, num('st-t')) : 'Kat yüksekliğini metre olarak yaz.'; };
  for (const id of ['st-h', 'st-t']) $(id).addEventListener('input', drawStairs);

  function tab(name) {
    sheet.querySelectorAll('[data-tab]').forEach(b => b.classList.toggle('pri', b.dataset.tab === name));
    sheet.querySelectorAll('[data-pane]').forEach(p => { p.hidden = p.dataset.pane !== name; });
    if (name === 'level') startLevel(); if (name === 'sun') drawSun(); if (name === 'stairs') drawStairs();
  }
  sheet.querySelectorAll('[data-tab]').forEach(b => { b.onclick = () => tab(b.dataset.tab); });
  const open = name => { F.openSheet('s-site'); tab(name); };
  const chip = document.getElementById('t-site'); if (chip) chip.onclick = () => open(F.kind === 'phone' || F.kind === 'tablet' ? 'level' : 'sun');

  F.tool({ name: 'site_tools', description: "Mimarın hızlı hesapları, internetsiz: sun = güneş/gölge analizi ('güney cephe ne zaman güneş alır'), stairs = merdiven hesabı (kat yüksekliğinden rıht ve basamak), slope = eğim yüzdesi, ramp = engelli rampası (rise: kot farkı m), level = su terazisini aç. Kafadan hesaplama, bunu kullan.",
    parameters: { type: 'OBJECT', properties: { action: { type: 'STRING', description: 'sun | stairs | slope | ramp | level' }, height: { type: 'NUMBER', description: 'stairs: kat yüksekliği m; sun: gölgesi istenen kütle m' },
      day: { type: 'STRING', description: 'sun: YYYY-AA-GG' }, facade: { type: 'NUMBER', description: 'sun: ön cephenin yönü, derece (0 kuzey, 90 doğu, 180 güney)' }, rise: { type: 'NUMBER', description: 'slope / ramp: kot farkı m' }, run: { type: 'NUMBER', description: 'slope: yatay mesafe m' } }, required: ['action'] } },
  async a => {
    const act = String(a.action || '');
    if (act === 'level') { open('level'); return 'Su terazisi ekranda.'; }
    if (act === 'stairs') { if (!(a.height >= 0.3 && a.height <= 20)) return 'Kat yüksekliği kaç metre?'; $('st-h').value = a.height; open('stairs'); return stairText(a.height, 0); }
    if (act === 'slope') { if (!(a.run > 0) || a.rise == null) return 'Kot farkı ve yatay mesafe gerekli.'; const s = slope(a.rise, a.run); return `Eğim %${tr(s.percent)}, ${tr(s.degrees)}°.`; }
    if (act === 'ramp') { if (!(a.rise > 0 && a.rise <= 20)) return 'Kot farkı kaç metre?'; const r = ramp(a.rise);
      return `${tr(a.rise * 100)} cm kot farkı için en fazla 1/${r.n} (%${tr(r.percent)}): ${tr(r.run, 2)} m rampa${r.flights > 1 ? `, ${r.flights} kol ve 1,5 m ara sahanlıkla toplam ${tr(r.total, 2)} m` : ''}. TS 9111; temiz genişlik en az 90 cm, başta ve sonda 1,5 m düzlük. Yürürlükteki metni kontrol et.`; }
    if (act === 'sun') { if (a.day) $('sn-day').value = a.day; if (a.facade != null) $('sn-face').value = String(mod(Math.round(a.facade / 45) * 45, 360)); if (a.height) $('sn-h').value = a.height;
      const got = sunText(a); open('sun'); return got ? got.text : 'Gün ya da konum anlaşılmadı.'; }
    return 'sun, stairs, slope, ramp ya da level.';
  });
})(typeof window !== 'undefined' ? window : globalThis);

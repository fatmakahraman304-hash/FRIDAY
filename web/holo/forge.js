/* The workshop of the Holo Masa: what stands on the table is put together by robot arms, loaded, dropped and tilted before anyone
   builds it for real, kept as Mark 1, 2, 3… and handed over as files to make it from. web/holo/strength.js does the sums.
   holo.js gives its own things in H and calls tick() before every picture. */
(function () {
  'use strict';
  const T = THREE, S = holoStrength, $ = id => document.getElementById(id), G = 9.81, clamp = (v, a, b) => Math.min(b, Math.max(a, v)), smooth = t => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); };
  const WHAT = { steel: 'çelik', dark_steel: 'çelik', chrome: 'krom kaplı çelik', paint_red: 'boyalı çelik', paint_blue: 'boyalı çelik', iron: 'dökme demir', aluminium: 'alüminyum', copper: 'bakır', brass: 'pirinç', gold: 'altın', titanium: 'titanyum', rubber: 'lastik', glass: 'cam', dark_glass: 'cam', water: 'su', wood: 'ahşap', light_wood: 'ahşap', concrete: 'beton', plaster: 'alçı', stone: 'taş', brick: 'tuğla', tile: 'seramik', grass: 'toprak', earth: 'toprak', leather: 'deri', fabric: 'kumaş', bone: 'kemik', muscle: 'kas', skin: 'deri', leaf: 'yaprak' };
  const what = m => WHAT[m] || 'plastik', NEEDS = 'Denemeler parça parça çizilmiş modellerde olur; bu modelin yalnız dış kabuğu var. “Bunu parça parça çiz” dersen çizer, sonra denerim.';
  window.holoForge = function (H) {
    const say = H.say, long = H.long, tr = H.tr, num = v => tr(Number(v.toPrecision(2)), 2), kg = v => v >= 1000 ? num(v / 1000) + ' ton' : v >= 1 ? num(v) + ' kg' : num(v * 1000) + ' gram';
    let busy = '', job = null, show = null, arms = null, sparks = null, weight = null, loose = [], marks = [], now = 0, kept = { kg: 10, m: 1 };

    // ── what it weighs, how it holds ─────────────────────────────────────────
    const names = it => it.parts.filter(p => !p.hidden).map(p => p.n).join();
    function solids(it) {
      const l = []; for (const p of it.parts) if (!p.hidden) for (const m of p.meshes) { const g = m.userData.coarse || m.geometry; l.push({ pos: g.attributes.position.array, idx: g.index?.array || null, runs: m.userData.runs, part: p.n, mat: m.userData.look }); } return l;
    }
    function usable(it) { if (!it) throw new Error(H.EMPTY); if (!it.solid) throw new Error(NEEDS); if (!it.meters) throw new Error('Önce gerçek boyunu söyle: “bu 1,2 metre” gibi. Ölçüsüz ağırlık ve dayanım olmaz.'); if (!it.parts.some(p => !p.hidden)) throw new Error('Bütün parçalar gizli; denenecek bir şey yok.'); }
    function weigh(it) {
      usable(it); const key = names(it); if (it.weigh?.key === key) return it.weigh; const g = S.grid(solids(it)), k = it.meters ** 3, rows = [];
      for (const p of it.parts) { const v = g.vol[p.n]; if (!v) continue; const by = {}; let w = 0; for (const [s, m] of v) { const x = s * k * S.matter(m).d; w += x; by[m] = (by[m] || 0) + x; } rows.push({ name: p.name, n: p.n, kg: w, mat: Object.keys(by).sort((a, b) => by[b] - by[a])[0] }); }
      return it.weigh = { key, g, rows, kg: rows.reduce((a, r) => a + r.kg, 0) };
    }
    const rest = () => new Promise(r => setTimeout(r, 0));
    async function forces(it, spot) {                                         // the two sums everything else is added up from: its own weight, and one newton on top
      const w = weigh(it), g = w.g, mu = it.meters, side = g.h * mu, told = i => t => H.work(`Kuvvetler hesaplanıyor… %${Math.round((i + t) * 50)}`), still = () => { if (!H.items().includes(it) || names(it) !== w.key) throw new Error('Model hesap sürerken değişti; yeniden dene.'); };
      let f = it.force; if (f?.key !== w.key || f.mu !== mu) {
        const b = S.body(g), F = new Float64Array(b.n * 3); b.cells.forEach((c, e) => { const q = g.mass[c] * side ** 3 * G / 8; for (let i = 0; i < 8; i++) F[b.ends[e * 8 + i] * 3 + 1] -= q; });
        const u = await S.solve(g, b, F, side, rest, told(0)); still(); f = it.force = { key: w.key, mu, b, u, s: S.stress(g, b, u, side), top: {} }; const on = new Set(b.cells.map(c => g.part[c])), seen = new Set(g.part); f.loose = w.rows.filter(r => !on.has(r.n) && seen.has(r.n)).map(r => r.name);
      }
      const at = spot ? spot.n : 0; if (!f.top[at]) {
        const b = f.b, F = new Float64Array(b.n * 3), yOf = c => Math.floor(c / g.nz) % g.ny, mine = b.cells.map((c, e) => [c, e]).filter(([c]) => (!spot || g.part[c] === at) && !(yOf(c) + 1 < g.ny && b.on[c + g.nz])); if (!mine.length) throw new Error(spot ? `“${spot.name}” parçasının üstüne bir şey koyulamıyor: üstü kapalı ya da parça boşta duruyor.` : 'Üstüne yük koyacak yer bulamadım.');
        const high = mine.reduce((a, [c]) => Math.max(a, yOf(c)), 0), put = mine.filter(([c]) => yOf(c) === high); for (const [, e] of put) for (const i of [2, 3, 6, 7]) F[b.ends[e * 8 + i] * 3 + 1] -= 1 / put.length / 4;
        const u = await S.solve(g, b, F, side, rest, told(1)), s = (still(), S.stress(g, b, u, side)), mid = [0, 0]; for (const [c] of put) { mid[0] += g.o[0] + (Math.floor(c / g.nz / g.ny) + .5) * g.h; mid[1] += g.o[2] + (c % g.nz + .5) * g.h; }
        f.top[at] = { u, s, max: S.bears(g, b, f.s, s) / G, at: new T.Vector3(mid[0] / put.length, g.o[1] + (high + 1) * g.h, mid[1] / put.length) };
      } return f;
    }
    function standing(it) {
      const w = weigh(it), g = w.g, c = [0, 0, 0]; let m = 0; for (let i = 0; i < g.mass.length; i++) if (g.full[i]) { const z = i % g.nz, y = Math.floor(i / g.nz) % g.ny, x = Math.floor(i / g.nz / g.ny), q = g.mass[i]; m += q; c[0] += q * (x + .5); c[1] += q * (y + .5); c[2] += q * (z + .5); }
      for (let k = 0; k < 3; k++) c[k] = g.o[k] + c[k] / m * g.h; const lo = g.o[1], lim = lo + g.ny * g.h * .012, feet = new Map(); for (const s of solids(it)) for (let i = 0; i < s.pos.length; i += 3) if (s.pos[i + 1] <= lim) feet.set(Math.round(s.pos[i] / g.h * 8) + ',' + Math.round(s.pos[i + 2] / g.h * 8), [s.pos[i], s.pos[i + 2]]);
      const l = S.lean([...feet.values()], [c[0], c[1] - lo, c[2]]); return { ...l, lo, c, push: w.kg * Math.max(0, Math.tan(l.degrees * Math.PI / 180)) * (c[1] - lo) / (g.ny * g.h) };
    }

    // ── how it looks while it is tried ───────────────────────────────────────
    const RAMP = 'vec3 heat(float u){float t=sqrt(clamp(u,0.,1.));vec3 a=vec3(.02,.09,.42),b=vec3(0.,.55,.75),c=vec3(.1,.68,.16),d=vec3(.95,.72,.03),e=vec3(.95,.05,.02);return t<.35?mix(a,b,t/.35):t<.6?mix(b,c,(t-.35)/.25):t<.82?mix(c,d,(t-.6)/.22):mix(d,e,(t-.82)/.18);}';
    function fine(g, most, room) {                                            // long triangles are divided, so that a plate can be seen bending
      const src = g.index ? g.toNonIndexed() : g, P = src.attributes.position.array, N = src.attributes.normal.array; if (P.length / 9 > room) { if (src !== g) src.dispose(); return null; } const todo = [], pos = [], nor = []; let many = P.length / 9;
      for (let i = 0; i < P.length; i += 9) todo.push([0, 3, 6].map(j => [P[i + j], P[i + j + 1], P[i + j + 2], N[i + j], N[i + j + 1], N[i + j + 2]]));
      while (todo.length) {
        const t = todo.pop(), l = [0, 1, 2].map(i => { const a = t[i], b = t[(i + 1) % 3]; return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2; }), i = l.indexOf(Math.max(...l)); if (l[i] > most * most && many < room) { const a = t[i], b = t[(i + 1) % 3], c = t[(i + 2) % 3], m = a.map((v, k) => (v + b[k]) / 2); many++; todo.push([a, m, c], [m, b, c]); } else for (const v of t) { pos.push(v[0], v[1], v[2]); nor.push(v[3], v[4], v[5]); }
      }
      if (src !== g) src.dispose(); const o = new T.BufferGeometry(); o.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); o.setAttribute('normal', new T.Float32BufferAttribute(nor, 3)); return o;
    }
    function warm(it, times, top, load) {                                     // colours and bends the model by what was worked out; returns what the sums say
      const { g } = it.weigh, f = it.force, b = f.b, r = S.use(g, b, f.s, times, top?.s, load), n = g.nx * g.ny * g.nz, D = new Float32Array(n * 4), has = new Uint8Array(n); let far = 0;
      b.cells.forEach((c, e) => { const d = [0, 0, 0]; for (let i = 0; i < 8; i++) for (let k = 0; k < 3; k++) { const q = b.ends[e * 8 + i] * 3 + k; d[k] += (times * f.u[q] + (top ? load * top.u[q] : 0)) / 8 / it.meters; } far = Math.max(far, Math.hypot(...d)); const z = c % g.nz, y = Math.floor(c / g.nz) % g.ny, x = Math.floor(c / g.nz / g.ny), i = (z * g.ny + y) * g.nx + x; D.set([...d, r.use[e]], i * 4); has[i] = 1; });
      for (let turn = 0; turn < 2; turn++) { const old = has.slice(); for (let i = 0; i < n; i++) if (!old[i]) { const x = i % g.nx, y = Math.floor(i / g.nx) % g.ny, z = Math.floor(i / g.nx / g.ny), q = [0, 0, 0, 0]; let m = 0; for (const [j, ok] of [[i - 1, x], [i + 1, x < g.nx - 1], [i - g.nx, y], [i + g.nx, y < g.ny - 1], [i - g.nx * g.ny, z], [i + g.nx * g.ny, z < g.nz - 1]]) if (ok && old[j]) { m++; for (let k = 0; k < 4; k++) q[k] += D[j * 4 + k]; } if (m) { D.set(q.map(v => v / m), i * 4); has[i] = 1; } } }
      const size = Math.max(it.size.x, it.size.y, it.size.z), amp = far > 0 ? Math.max(1, size * .045 / far) : 1, H16 = new Uint16Array(n * 4), most = far * amp > size * .08 ? size * .08 / (far * amp) : 1; for (let i = 0; i < n; i++) { for (let k = 0; k < 3; k++) H16[i * 4 + k] = T.DataUtils.toHalfFloat(D[i * 4 + k] * amp * most); H16[i * 4 + 3] = T.DataUtils.toHalfFloat(Math.min(50, D[i * 4 + 3])); }
      const t = new T.Data3DTexture(H16, g.nx, g.ny, g.nz); Object.assign(t, { format: T.RGBAFormat, type: T.HalfFloatType, minFilter: T.LinearFilter, magFilter: T.LinearFilter, needsUpdate: true });
      if (!it.heat) {
        let room = 160000; for (const p of it.parts) for (const m of p.meshes) { const q = fine(m.geometry, g.h * 2, Math.max(0, Math.min(40000, room))); if (q) { room -= q.attributes.position.count / 3; m.userData.coarse = m.geometry; m.geometry = q; } }
        const u = { vol: { value: t }, lo: { value: new T.Vector3(...g.o) }, span: { value: new T.Vector3(g.nx, g.ny, g.nz).multiplyScalar(g.h) }, bend: { value: 0 } }, mat = new T.MeshStandardMaterial({ roughness: .9, metalness: 0, envMapIntensity: .35, side: T.DoubleSide });
        mat.onBeforeCompile = s => { Object.assign(s.uniforms, u); const head = '#include <common>\nprecision highp sampler3D;uniform sampler3D vol;uniform vec3 lo,span;varying vec3 vHeat;'; s.vertexShader = s.vertexShader.replace('#include <common>', head + 'uniform float bend;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvHeat=(position-lo)/span;transformed+=texture(vol,vHeat).xyz*bend;'); s.fragmentShader = s.fragmentShader.replace('#include <common>', head + RAMP).replace('#include <color_fragment>', '#include <color_fragment>\nvec3 hot=heat(texture(vol,vHeat).w);diffuseColor.rgb=hot;').replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\ntotalEmissiveRadiance+=hot*.22;'); };
        mat.customProgramCacheKey = () => 'holo-heat'; it.heat = { mat, u }; it.pick = null; it.dress();
      } else { it.heat.u.vol.value.dispose(); it.heat.u.vol.value = t; }
      return { ...r, far: far * it.meters, amp: amp * most };
    }
    function cool(it) {                                                       // back to its own look and its own place
      if (!it) return; if (it === job?.it) stop(); if (show?.it === it) { show = null; if (weight) { weight.removeFromParent(); weight = null; } } it.spin.position.set(0, 0, 0); it.fit.quaternion.identity(); it.fit.position.copy(it.mid).multiplyScalar(-it.unit); it.tag = null;
      if (!it.heat) return; for (const p of it.parts) for (const m of p.meshes) if (m.userData.coarse) { m.geometry.dispose(); m.geometry = m.userData.coarse; m.userData.coarse = null; } it.heat.u.vol.value.dispose(); it.heat.mat.dispose(); it.heat = null; it.dress(); $('legend').hidden = true;
    }
    function begin(it) { if (busy) throw new Error(`Şu an ${busy}; bitince yenisini denerim.`); usable(it); stop(); cool(it); if (it.running) it.run(false); it.parts.forEach(p => { p.pull.set(0, 0, 0); p.faint = false; }); if (it.apartTo) H.apart(0); it.apart = it.apartTo = 0; it.spin.quaternion.copy(it.base); }

    // ── the trials ───────────────────────────────────────────────────────────
    const ROUGH = ' Kaba bir hesap; gerçekte en az 2-3 kat pay bırak.';
    function told(it, kind, text, bad, hot) { it.tested = { ...it.tested, [kind]: text }; result(text, bad, hot); H.state(); return text; }
    function result(text, bad, hot) { const e = $('shopsay'); e.textContent = text; e.hidden = !text; e.classList.toggle('bad', !!bad); $('legend').hidden = !hot; }
    const float = f => f.loose.length ? ` Hiçbir yere bağlı değil, hesaba katılmadı: ${f.loose.slice(0, 4).join(', ')}.` : '', by = (it, n) => it.parts.find(p => p.n === n);
    function pressed(it, spot, load, fresh) {
      const f = it.force, top = f.top[spot ? spot.n : 0], r = warm(it, 1, top, load * G), where = by(it, r.part)?.name, on = spot ? `“${spot.name}” parçasının üstünde` : 'Tepesinde'; it.tag = r.worst > .25 ? by(it, r.part) : null;
      if (!weight) { weight = new T.Mesh(new T.CylinderGeometry(1, 1, 1, 48), holoMaterial('dark_steel')); weight.castShadow = true; weight.raycast = () => { }; } it.fit.add(weight); const d = Math.cbrt(load / 7850 * 4 / Math.PI) / it.meters; weight.userData = { at: top.at, h: clamp(d, .05 * it.size.length(), .5 * it.size.length()) }; weight.scale.setScalar(weight.userData.h).multiply(new T.Vector3(.5, 1, .5)); weight.visible = load > 0;
      show = { it, kind: 'load', t: fresh ? 0 : 9 }; if (fresh) H.wide(1.3); const own = top.max <= 0;
      return told(it, 'load', own ? `Kendi ağırlığını bile taşıyamıyor: “${where}” kırılıyor.${float(f)}` : Math.abs(load / top.max - 1) < .001 ? `${on} en çok ≈ ${kg(top.max)} taşır; fazlasında ilk “${where}” kırılır ya da eğri kalır. O anda ${r.far < 1e-5 ? 'çökmesi görülmeyecek kadar azdır' : long(r.far) + ' çöker'}. Bu kaba bir hesap: güvenli sayılacak yük en çok bunun üçte biri, ≈ ${kg(top.max / 3)}.${float(f)}` : r.worst >= 1 ? `${on} ${kg(load)}: “${where}” kırılır ya da eğri kalır. En çok ≈ ${kg(top.max)} taşır.${ROUGH}${float(f)}` : `${on} ${kg(load)} taşıyor. En zorlanan yer “${where}”, gücünün %${Math.max(1, Math.round(r.worst * 100))} kadarı. En çok ≈ ${kg(top.max)} taşır, şu an ${r.far < 1e-5 ? 'çökmesi görülmeyecek kadar az' : long(r.far) + ' çöker'}.${ROUGH}${float(f)}`, r.worst >= 1, true);
    }
    async function guarded(text, f) { busy = text; draw(); try { return await f(); } finally { busy = ''; H.work(''); draw(); } }
    async function load(it, o) {
      const spot = o.part || null; begin(it); return guarded('yük deneniyor', async () => { H.work('Küçük küplere bölünüyor…'); await rest(); const f = await forces(it, spot), max = f.top[spot ? spot.n : 0].max; kept.spot = spot; kept.kg = o.kg || max || 1; $('kg').value = Math.log10(clamp(kept.kg, .1, 1e6)) * 100; return pressed(it, spot, kept.kg, true); });
    }
    async function drop(it, o) {
      begin(it); return guarded('düşme deneniyor', async () => {
        H.work('Küçük küplere bölünüyor…'); await rest(); const f = await forces(it, null), g = it.weigh.g, h = clamp(o.height || kept.m, .01, 1000); let e = 0, m = 0; f.b.cells.forEach((c, i) => { let d = 0; for (let k = 0; k < 8; k++) d -= f.u[f.b.ends[i * 8 + k] * 3 + 1] / 8; e += g.mass[c] * d; m += g.mass[c]; }); const sink = Math.max(e / m, 1e-12), times = 1 + Math.sqrt(1 + 2 * h / sink);     // the textbook's impact factor: all of the fall is taken up by its own bending
        const r = warm(it, times, null, 0); kept.m = h; $('drop').value = Math.log10(h) * 100; const broke = it.parts.filter(p => r.parts[p.n] >= 1); it.tag = by(it, r.part); show = { it, kind: 'drop', t: 0, high: clamp(h * it.unit / it.meters, .35, 1.5), broke, hit: false }; let lo = 0, hi = h; if (r.worst >= 1) { for (let i = 0; i < 16; i++) { const q = (lo + hi) / 2; if (S.use(g, f.b, f.s, 1 + Math.sqrt(1 + 2 * q / sink), null, 0).worst < 1) lo = q; else hi = q; } }
        return told(it, 'drop', r.worst >= 1 ? `${long(h)} yükseklikten sert zemine düşünce kırılır: ${broke.slice(0, 4).map(p => `“${p.name}”`).join(', ')}${broke.length > 4 ? ` ve ${broke.length - 4} parça daha` : ''}. ${lo > .002 ? `≈ ${long(Number(lo.toPrecision(1)))} yüksekliğe kadar dayanır.` : 'Yere bırakılınca bile kırılır.'} Hesap sert zemine göre; halı ya da lastik ayak darbeyi azaltır.${float(f)}` : `${long(h)} yükseklikten düşse dayanır. En zorlanan yer “${by(it, r.part)?.name}”, gücünün %${Math.max(1, Math.round(r.worst * 100))} kadarı.${ROUGH}${float(f)}`, r.worst >= 1, true);
      });
    }
    function tip(it) {
      begin(it); const s = standing(it), ok = s.degrees > .5; show = { it, kind: 'tip', t: 0, s };
      return told(it, 'tip', ok ? `${tr(s.degrees, 0)} derece eğilene kadar ayakta kalır. Tepesinden ≈ ${kg(s.push)} güçle itilince devrilir. ${s.degrees < 10 ? 'Bu az: tabanını genişlet ya da altına ağırlık koy.' : s.degrees < 20 ? 'İdare eder; tabanı biraz genişlese daha güvenli olur.' : 'Dengesi iyi.'}` : 'Kendi başına ayakta duramaz, devrilir: ağırlığı tabanının dışına düşüyor ya da tabanı çok dar.', !ok || s.degrees < 10);
    }
    async function test(o) {
      const it = H.cur(); usable(it); H.open('shop'); const k = o.kind || 'all';
      if (k === 'weight') { const w = weigh(it); return told(it, 'weight', `Ağırlığı ≈ ${kg(w.kg)}. En ağır parçaları: ${heavy(w)}.`); } if (k === 'load') return load(it, o); if (k === 'drop') return drop(it, o); if (k === 'tip') return tip(it);
      const a = tip(it), b = await drop(it, o); await new Promise(r => setTimeout(r, 2600)); const c = await load(it, o); return `Ağırlığı ≈ ${kg(weigh(it).kg)}. ${a} ${b} ${c}`;
    }
    const heavy = w => [...w.rows].sort((a, b) => b.kg - a.kg).slice(0, 3).map(r => `${r.name} (${what(r.mat)}, ${kg(r.kg)})`).join(', ');

    // ── robot arms ───────────────────────────────────────────────────────────
    const L = 2.1, UP = new T.Vector3(0, 1, 0), v = new T.Vector3(), w2 = new T.Vector3(), w3 = new T.Vector3();
    function crew() {
      if (arms) return; const dark = new T.MeshStandardMaterial({ color: '#2b3038', metalness: .75, roughness: .38 }), pale = new T.MeshStandardMaterial({ color: '#8b939d', metalness: .9, roughness: .3 }), glow = new T.MeshBasicMaterial({ color: H.col().pri, toneMapped: false });
      const group = new T.Group(), bar = (a, b) => { const g = new T.CylinderGeometry(b, a, 1, 20); g.translate(0, .5, 0); return new T.Mesh(g, dark); }, ball = r => { const o = new T.Group(), c = new T.Mesh(new T.CylinderGeometry(r, r, r * 2.1, 28), pale), t = new T.Mesh(new T.TorusGeometry(r * .78, r * .1, 10, 32), glow); c.rotation.x = t.rotation.y = Math.PI / 2; c.rotation.y = 0; t.rotation.set(0, 0, 0); t.position.z = r * 1.06; const t2 = t.clone(); t2.position.z *= -1; o.add(c, t, t2); return o; };
      arms = { group, glow, list: [-.5, .5, 1.5].map((q, i) => { const a = Math.PI * (q - .0) + .5, base = new T.Vector3(Math.cos(a) * 2.85, 0, Math.sin(a) * 2.85), o = { base, hub: base.clone().setY(.42), tip: base.clone().multiplyScalar(.9).setY(1.5), rest: base.clone().multiplyScalar(.86).setY(1.7), up: bar(.13, .09), fore: bar(.09, .055), ja: ball(.17), jb: ball(.125), hand: new T.Group(), foot: new T.Mesh(new T.CylinderGeometry(.24, .32, .34, 40), dark), supply: base.clone().applyAxisAngle(UP, .42).multiplyScalar(.8).setY(.55) };
        o.foot.position.copy(base).setY(.17); const wrist = new T.Mesh(new T.CylinderGeometry(.07, .05, .16, 20), pale); wrist.position.y = .1; for (let k = 0; k < 3; k++) { const f = new T.Mesh(new T.BoxGeometry(.02, .13, .035), dark), h = k * Math.PI * 2 / 3; f.position.set(Math.cos(h) * .05, -.02, Math.sin(h) * .05); f.rotation.y = -h; f.rotation.z = .2; o.hand.add(f); } o.hand.add(wrist); group.add(o.foot, o.up, o.fore, o.ja, o.jb, o.hand); o.i = i; return o; }) };
      group.traverse(m => { if (m.isMesh) { m.castShadow = m.material !== glow; m.raycast = () => { }; } }); H.scene().add(group);
      const n = 240, g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(new Float32Array(n * 3).fill(-99), 3)); sparks = { at: 0, v: Array.from({ length: n }, () => new T.Vector3()), life: new Float32Array(n), dot: new T.Points(g, new T.PointsMaterial({ color: '#ffd9a0', size: .035, transparent: true, blending: T.AdditiveBlending, depthWrite: false, toneMapped: false })) }; sparks.dot.frustumCulled = false; sparks.dot.raycast = () => { }; group.add(sparks.dot);
    }
    function reach(o) {                                                       // the elbow above the line from the shoulder to the hand
      const d = v.copy(o.tip).sub(o.hub), far = Math.min(d.length(), L * 1.98); d.setLength(far); const side = w2.set(-d.z, 0, d.x); if (side.lengthSq() < 1e-8) side.set(1, 0, 0); const bow = w3.copy(side).normalize().cross(d).normalize(); if (bow.y < 0) bow.negate();
      const elbow = o.hub.clone().addScaledVector(d, .5).addScaledVector(bow, Math.sqrt(Math.max(0, L * L - far * far / 4))), end = o.hub.clone().add(d), link = (m, a, b) => { m.position.copy(a); const e = b.clone().sub(a); m.scale.set(1, e.length(), 1); m.quaternion.setFromUnitVectors(UP, e.normalize()); }; link(o.up, o.hub, elbow); link(o.fore, elbow, end); o.ja.position.copy(o.hub); o.jb.position.copy(elbow); const turn = Math.atan2(-d.z, d.x); o.ja.rotation.y = o.jb.rotation.y = turn; o.hand.position.copy(end);
    }
    function burst(at, n) { for (let i = 0; i < n; i++) { const k = sparks.at = (sparks.at + 1) % sparks.life.length; sparks.life[k] = .35 + Math.random() * .4; sparks.v[k].set(Math.random() - .5, Math.random() * .9, Math.random() - .5).multiplyScalar(2.6); sparks.dot.geometry.attributes.position.setXYZ(k, at.x, at.y, at.z); } }
    function raise() {
      const it = H.cur(); if (!it) throw new Error(H.EMPTY); if (busy) throw new Error(`Şu an ${busy}; bitince kurarım.`); it.open(); const parts = it.parts.filter(p => !p.hidden && p.box && !p.box.isEmpty()); if (parts.length < 2) throw new Error('Bu model tek parça; kurulacak parçası yok. Önce ‘gerçek parçalarını bul’ de.');
      stop(); cool(it); H.closeGuide(); crew(); if (it.running) it.run(false); if (it.apartTo) H.apart(0); it.apart = it.apartTo = 0; $('explode').value = 0; it.pick = null; it.spin.quaternion.copy(it.base); it.parts.forEach(p => { p.pull.set(0, 0, 0); p.faint = true; }); it.dress();
      H.wide(1.3); parts.sort((a, b) => a.box.min.y - b.box.min.y + (Math.hypot(a.mid.x - it.mid.x, a.mid.z - it.mid.z) - Math.hypot(b.mid.x - it.mid.x, b.mid.z - it.mid.z)) * .2); const line = [], around = (a, b) => a !== b && ['x', 'y', 'z'].every(k => a.box.min[k] <= b.box.min[k] + it.size[k] * .01 && a.box.max[k] >= b.box.max[k] - it.size[k] * .01) && a.vol > b.vol * 1.02; while (parts.length) line.push(...parts.splice(Math.max(0, parts.findIndex(a => !parts.some(b => around(a, b)))), 1)); parts.push(...line);      // a shell goes on after what is in it
      const turn = clamp(66 / parts.length, 1.1, 2.8); job = { it, parts, t: 0, turn, n: 0, list: parts.map((p, i) => ({ p, arm: arms.list[i % 3], at: .6 + i * turn / 3, size: p.box.getSize(new T.Vector3()) })) }; job.end = .6 + (parts.length - 1) * turn / 3 + turn; H.dirty(); draw(); return { parts: parts.length, seconds: Math.round(job.end) };
    }
    function stop() { if (!job) return; const it = job.it; job = null; if (H.items().includes(it)) { it.parts.forEach(p => { p.faint = false; p.grow = undefined; p.pull.set(0, 0, 0); }); it.dress(); } if (arms) arms.list.forEach(o => o.want = null); H.dirty(); draw(); }
    function real(it, p) { p.faint = false; const l = it.look || H.look(); for (const m of p.meshes) { m.material = l === 'real' ? m.userData.real : it.mats[l]; m.castShadow = l === 'real' || l === 'clay'; } }
    function building(dt) {
      const { it } = job; if (!H.items().includes(it) || it !== H.cur()) { stop(); return; } job.t += dt; let n = 0; arms.list.forEach(o => o.want = null);
      for (const s of job.list) {
        const t = (job.t - s.at) / job.turn; if (t < 0) continue; const p = s.p, done = t >= 1; if (p.faint) real(it, p); if (t >= .86) n++; if (done && s.done) continue; const from = it.fit.worldToLocal(s.arm.supply.clone()).sub(p.mid), k = smooth((t - .28) / .46), arc = Math.sin(k * Math.PI) * .3 / it.unit; p.grow = clamp(t / .26, .02, 1);
        p.pull.copy(from).multiplyScalar(1 - k); p.pull.y += arc; if (done) { p.pull.set(0, 0, 0); p.grow = undefined; s.done = true; continue; }
        const top = it.fit.localToWorld(p.mid.clone().add(p.pull).add(v.set(0, s.size.y / 2 * p.grow, 0))); s.arm.want = t < .8 ? top.add(v.set(0, .07, 0)) : top.lerp(s.arm.rest, smooth((t - .88) / .12)); if (t > .1 && t < .26 && Math.random() < dt * 40) burst(s.arm.supply, 1);
        if (k >= 1 && t < .9 && Math.random() < dt * 60) { const c = p.box.getCenter(new T.Vector3()); c.y = p.box.min.y; c.x += (Math.random() - .5) * s.size.x * .8; c.z += (Math.random() - .5) * s.size.z * .8; burst(it.fit.localToWorld(c), 3); }
      }
      if (n !== job.n) { job.n = n; draw(); } if (job.t > job.end) { const all = job.parts.length; stop(); say(`Kuruldu: ${all} parça yerinde.`); }
    }
    function tried(dt) {                                                      // the weight comes down, the thing falls, or leans
      const s = show, it = s.it; if (!H.items().includes(it)) { show = null; return; } s.t += dt; const bend = it.heat?.u.bend;
      if (s.kind === 'load') { const k = smooth(s.t / .8), q = weight.userData, a = smooth((s.t - .7) / .9); weight.position.copy(q.at); weight.position.y += q.h / 2 + (1 - k) * 1.1 / it.unit; bend.value = a; weight.position.y -= a * it.size.y * .02; }
      else if (s.kind === 'drop') {
        const up = .9, fall = Math.sqrt(s.high / 4.2), t = s.t - up, z = it.root.scale.x || 1; if (t < 0) { it.spin.position.y = s.high * smooth(s.t / (up - .15)) / z; bend.value = 0; } else if (t < fall) it.spin.position.y = s.high * (1 - (t / fall) ** 2) / z;
        else { if (!s.hit) { s.hit = true; crew(); const b = it.box3(), c = b.getCenter(new T.Vector3()); c.y = .03; burst(c, 90); for (const p of s.broke) loose.push({ p, it, v: p.out.clone().setY(0).normalize().multiplyScalar(it.size.length() * (.3 + Math.random() * .25)), t: 0 }); } const a = t - fall, j = s.broke.length ? 0 : Math.max(0, Math.sin(a * 9)) * .13 * Math.exp(-a * 3.2); it.spin.position.y = j / z; bend.value = .3 + .7 * Math.exp(-a * 2.5) * Math.abs(Math.cos(a * 22)); }
      } else if (s.kind === 'tip') {
        const q = s.s, max = Math.max(0, q.degrees), t = s.t, falls = max <= .5, lim = Math.min(max, 60), a = (falls ? smooth(t / 1.6) * 55 : t < 2.4 ? smooth(t / 2.4) * lim : lim * Math.exp(-(t - 2.4) * 2.2) * Math.abs(Math.cos((t - 2.4) * 5))) * Math.PI / 180, P = v.set(q.edge[0][0], q.lo, q.edge[0][1]).multiplyScalar(it.unit); it.fit.quaternion.setFromAxisAngle(w2.set(q.out[1], 0, -q.out[0]).normalize(), a); it.fit.position.copy(it.mid).multiplyScalar(-it.unit).add(P); it.fit.position.sub(w3.copy(P).applyQuaternion(it.fit.quaternion)); if (!falls && t > 5) { cool(it); }
      }
    }
    function tick(t, dt) {
      now = t; if (job) building(dt); if (show) tried(dt);
      loose = loose.filter(o => { if (!H.items().includes(o.it)) return false; o.t += dt; o.p.pull.addScaledVector(o.v, dt * Math.exp(-o.t * 1.8)); if (o.away && o.t > .7) { o.p.hidden = true; o.p.pull.set(0, 0, 0); o.it.dress(); H.dirty(); H.state(); return false; } return o.t < 2.2; });
      if (!arms) return; const on = !!job, k = arms.show = clamp((arms.show || 0) + (on ? dt * 2 : -dt * 1.4), 0, 1); arms.group.visible = k > 0 || sparks.life.some(x => x > 0); if (!arms.group.visible) return;
      arms.glow.color.set(H.col().pri); for (const o of arms.list) { o.tip.lerp(o.want || o.rest, 1 - Math.exp(-dt * (o.want ? 16 : 4))); reach(o); for (const m of [o.foot, o.up, o.fore, o.ja, o.jb, o.hand]) m.visible = k > 0; } arms.list.forEach(o => { const y = (1 - smooth(k)) * -3.4; for (const m of [o.foot, o.up, o.fore, o.ja, o.jb, o.hand]) m.position.y += m === o.foot ? .17 + y - m.position.y : y; });
      const a = sparks.dot.geometry.attributes.position; for (let i = 0; i < sparks.life.length; i++) if (sparks.life[i] > 0) { sparks.life[i] -= dt; sparks.v[i].y -= 5 * dt; if (sparks.life[i] <= 0) a.setXYZ(i, 0, -99, 0); else a.setXYZ(i, a.getX(i) + sparks.v[i].x * dt, Math.max(.01, a.getY(i) + sparks.v[i].y * dt), a.getZ(i) + sparks.v[i].z * dt); } a.needsUpdate = true;
    }
    function thrown(g) {                                                      // a part let go of in a fast move flies off the table
      const s = g.speed || 0; if (s < 2.2 || H.cur() !== g.it || g.it.parts.length < 2) return false; loose.push({ p: g.p, it: g.it, v: g.way.clone().setLength(g.it.size.length() * 3), t: 0, away: true }); if (g.it.pick === g.p) g.it.pick = null; say(`“${g.p.name}” atıldı. Geri istersen listeden Göster de.`); return true;
    }

    // ── files to make it from ────────────────────────────────────────────────
    function files() {                                                        // every part that is seen: its own STL in millimetres, standing on z, and what it is
      const it = H.cur(); if (!it) throw new Error(H.EMPTY); if (!it.meters) throw new Error('Önce gerçek boyunu söyle: “bu 1,2 metre” gibi. Ölçüsüz üretim dosyası işe yaramaz.'); it.open(); stop(); cool(it); const rows = it.solid ? weigh(it).rows : [], out = [], bin = []; let at = 0;
      for (const p of it.parts) { if (p.hidden || !p.meshes.length) continue; const g = new T.Group(); for (const m of p.meshes) { const c = new T.Mesh(m.geometry, m.userData.real); c.matrixAutoUpdate = false; c.matrix.copy(m.matrixAutoUpdate ? new T.Matrix4().compose(m.position, m.quaternion, m.scale) : m.matrix); g.add(c); } const top = new T.Group(); top.add(g); top.scale.setScalar(it.meters * 1000); top.rotation.x = Math.PI / 2; g.position.copy(p.mid).multiplyScalar(-1); top.updateMatrixWorld(true); const data = new Uint8Array(new T.STLExporter().parse(top, { binary: true }).buffer), s = p.box.getSize(new T.Vector3()).multiplyScalar(it.meters * 1000), r = rows.find(x => x.n === p.n); bin.push(data); out.push({ name: p.name, info: p.info, mm: [s.x, s.z, s.y].map(x => Math.round(x * 10) / 10), kg: r ? r.kg : 0, mat: r ? what(r.mat) : '', look: r ? r.mat : '', at, size: data.length }); at += data.length; }
      const head = new TextEncoder().encode(JSON.stringify({ title: it.title, kg: it.solid ? weigh(it).kg : 0, tests: Object.values(it.tested || {}), parts: out })), all = new Uint8Array(4 + head.length + at); new DataView(all.buffer).setUint32(0, head.length, true); all.set(head, 4); let k = 4 + head.length; for (const b of bin) { all.set(b, k); k += b.length; } return all;
    }

    // ── the sheet ────────────────────────────────────────────────────────────
    const el = H.el; function draw() {
      if ($('shop').hidden) return; const it = H.cur(), ok = it?.solid && it.meters; $('shopwhat').textContent = ''; $('tests').hidden = !ok; $('shopsize').hidden = !it || !!it.meters; $('raise').textContent = job ? `Durdur (${job.n}/${job.parts.length})` : 'Robotlar kursun'; $('raise').disabled = !it || !!busy; document.querySelectorAll('#tests button,#made button').forEach(b => b.disabled = !!busy || !it);
      const words = !it ? 'Masaya bir şey getir ya da tarif et; burada kurulur, denenir, sonra gerçeği yapılır.' : !it.solid ? NEEDS : !it.meters ? '' : it.weigh?.key === names(it) ? `Ağırlığı ≈ ${kg(it.weigh.kg)}. En ağırları: ${heavy(it.weigh)}.` : 'Ağırlığı hesaplanıyor…'; $('shopwhat').textContent = words; if (ok && it.weigh?.key !== names(it) && !draw.soon) draw.soon = setTimeout(() => { draw.soon = 0; try { if (H.cur() === it) weigh(it); } catch (e) { say(e.message); return; } draw(); }, 60);
      const box = $('marks'); box.textContent = ''; for (const m of marks) { const b = el('button', 'gs' + (m.now ? ' on' : '')), t = el('span'); t.append(el('b', '', 'Mark ' + m.n), el('small', '', m.note || '')); b.append(t); b.onclick = () => H.tell('to_mark', { n: m.n }); box.append(b); } $('nomark').hidden = marks.length > 0; $('keep').hidden = !it?.ref; if (draw.it !== it) { draw.it = it; result(Object.values(it?.tested || {}).pop() || ''); } $('kgl').textContent = kg(kept.kg); $('dropl').textContent = long(kept.m); $('onwhat').textContent = it?.pick ? `“${it.pick.name}” üstüne koy` : 'Üstüne koy';
    }
    const go = f => { Promise.resolve().then(f).catch(e => { H.work(''); say(e.message); result(e.message, true); }); };
    $('raise').onclick = () => job ? stop() : go(raise); $('kg').oninput = () => { kept.kg = 10 ** ($('kg').value / 100); $('kgl').textContent = kg(kept.kg); const it = H.cur(); if (show?.kind === 'load' && show.it === it && !busy) pressed(it, kept.spot, kept.kg); }; $('drop').oninput = () => { kept.m = 10 ** ($('drop').value / 100); $('dropl').textContent = long(kept.m); };
    $('onwhat').onclick = () => go(() => load(H.cur(), { kg: kept.kg, part: H.cur()?.pick })); $('most').onclick = () => go(() => load(H.cur(), { part: H.cur()?.pick })); $('fall').onclick = () => go(() => drop(H.cur(), { height: kept.m })); $('tip').onclick = () => go(() => tip(H.cur())); $('keep').onclick = () => H.tell('mark', {}); $('make').onclick = () => H.tell('produce', {});
    $('shopsize').onsubmit = e => { e.preventDefault(); const m = parseFloat($('meters').value.replace(',', '.')) / 100; if (m > 0) { H.size(m); draw(); } };
    return { get moving() { return !!job || loose.length > 0 || !!show && show.t < (show.kind === 'load' ? 1.8 : 5.5) || !!arms && (arms.show > 0 || sparks.life.some(x => x > 0)); }, tick, cool, draw, thrown, raise, stop, files, test(o) { return test(o); }, marks(l) { marks = l || []; draw(); }, get busy() { return busy || job && 'parçalar kuruluyor'; } };
  };
})();

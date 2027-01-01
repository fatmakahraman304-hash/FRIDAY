/* FRIDAY's holo table: whatever is put on it is a real 3D model that can be turned, taken apart, cut open and measured.

   gui/holo_stage.py talks to this page: it calls window.holo.cmd({...}) and hears back through console lines that begin
   with "HOLO:". The page itself reaches nothing but its own files and the model file it was just given. */
(function () {
  'use strict';
  const T = THREE, $ = id => document.getElementById(id), tell = (ev, d) => console.log('HOLO:' + JSON.stringify({ ev, ...d }));
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), ease = t => t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  T.BufferGeometry.prototype.computeBoundsTree = T.computeBoundsTree;
  T.BufferGeometry.prototype.disposeBoundsTree = T.disposeBoundsTree;
  T.Mesh.prototype.raycast = T.acceleratedRaycast;
  T.ColorManagement.enabled = true;

  const FIT = 2.45, MOST_ITEMS = 8, MOST_PARTS = 90;
  let col = { bg: '#07050a', pri: '#ffb254', ok: '#8fd8ff', acc: '#ff7a4a' };
  let R, scene, cam, orbit, composer, bloom, sun, table, beam, ring, feed, feedTex;
  let forge = null, items = [], cur = null, tool = 'don', look = 'real', active = true, slow = 0, quality = 2, last = 0, dirtyList = true, turning = false;
  let cut = { on: false, axis: 'x', at: .5 }, mark = [], hands = [], grips = {}, two = null, drag = null, flight = null, seq = 0;
  const cutPlane = new T.Plane(new T.Vector3(1, 0, 0), 0);
  const v1 = new T.Vector3(), v2 = new T.Vector3(), v3 = new T.Vector3(), q1 = new T.Quaternion(), m1 = new T.Matrix4(), ray = new T.Raycaster();
  ray.firstHitOnly = true;

  // ── the room ──────────────────────────────────────────────────────────────
  let lost;
  function room() {
    R = new T.WebGLRenderer({ canvas: $('stage'), antialias: false, stencil: true, powerPreference: 'high-performance', preserveDrawingBuffer: false });
    R.toneMapping = T.ACESFilmicToneMapping; R.toneMappingExposure = .95;
    R.shadowMap.enabled = true; R.shadowMap.autoUpdate = false; R.shadowMap.type = T.PCFShadowMap; R.localClippingEnabled = true;
    scene = new T.Scene();
    const pm = new T.PMREMGenerator(R); scene.environment = pm.fromScene(new T.RoomEnvironment(), .035).texture; scene.environmentIntensity = .42; pm.dispose();
    cam = new T.PerspectiveCamera(36, 1, .05, 200); cam.position.set(4.4, 3.3, 6.6);
    orbit = new T.OrbitControls(cam, R.domElement);
    Object.assign(orbit, { enableDamping: true, dampingFactor: .08, minDistance: .35, maxDistance: 26, maxPolarAngle: Math.PI * .94 });
    orbit.target.set(0, 1.15, 0);
    sun = new T.DirectionalLight('#fff3e2', 1.9); sun.position.set(4.5, 8, 5.5); sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048); sun.shadow.bias = -.0004; sun.shadow.normalBias = .02; sun.shadow.radius = 4;
    Object.assign(sun.shadow.camera, { left: -5, right: 5, top: 5, bottom: -5, near: .5, far: 24 });
    const rim = new T.DirectionalLight('#d5deec', .8); rim.position.set(-6, 4, -6);
    scene.add(sun, rim);
    // the table: dark glass, engraved rings, a light that rises from it
    table = new T.Group();
    const top = new T.Mesh(new T.CylinderGeometry(3.5, 3.6, .16, 128), new T.MeshStandardMaterial({ color: '#050507', metalness: 0, roughness: .62, envMapIntensity: .5 }));
    top.position.y = -.083; top.receiveShadow = true;
    ring = new T.Mesh(new T.CircleGeometry(3.5, 128), new T.MeshBasicMaterial({ transparent: true, depthWrite: false, toneMapped: false }));
    ring.rotation.x = -Math.PI / 2; ring.position.y = .002;
    beam = new T.Mesh(new T.CylinderGeometry(2.5, 1.9, 3.4, 96, 1, true), new T.ShaderMaterial({
      transparent: true, depthWrite: false, side: T.DoubleSide, blending: T.AdditiveBlending, uniforms: { c: { value: new T.Color() }, k: { value: .1 } },
      vertexShader: 'varying vec2 u;varying vec3 n,e;void main(){u=uv;n=normalMatrix*normal;e=-(modelViewMatrix*vec4(position,1.)).xyz;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
      fragmentShader: 'varying vec2 u;varying vec3 n,e;uniform vec3 c;uniform float k;void main(){float s=abs(dot(normalize(n),normalize(e)));gl_FragColor=vec4(c,pow(1.-u.y,2.6)*k*smoothstep(0.,.9,s));}'
    }));
    beam.position.y = 1.7; beam.raycast = () => { };
    table.add(top, ring, beam); scene.add(table);
    const rt = new T.WebGLRenderTarget(4, 4, { type: T.HalfFloatType, samples: 4, stencilBuffer: true });
    composer = new T.EffectComposer(R, rt);
    composer.addPass(new T.RenderPass(scene, cam));
    bloom = new T.UnrealBloomPass(new T.Vector2(4, 4), .17, .4, 3); composer.addPass(bloom);
    composer.addPass(new T.OutputPass());
    paint(col); size(); addEventListener('resize', size);
    R.domElement.addEventListener('webglcontextlost', e => { e.preventDefault(); tell('error', { text: 'Ekran kartı 3D görüntüyü bıraktı; masa birazdan geri gelir.' }); lost = setTimeout(() => tell('broken', { text: 'ekran kartı görüntüyü geri vermedi' }), 6000); });
    R.domElement.addEventListener('webglcontextrestored', () => { clearTimeout(lost); say('Görüntü geri geldi.'); });
  }
  function engrave() {
    const c = document.createElement('canvas'); c.width = c.height = 2048;
    const g = c.getContext('2d'); g.translate(1024, 1024); g.strokeStyle = g.fillStyle = col.pri;
    const arc = (r, w, a, from = 0, to = Math.PI * 2) => { g.globalAlpha = a; g.lineWidth = w; g.beginPath(); g.arc(0, 0, r, from, to); g.stroke(); };
    arc(1000, 5, .75); arc(960, 1.5, .4); arc(700, 1.5, .28); arc(430, 1.5, .2);
    for (let i = 0; i < 4; i++) arc(980, 14, .8, i * Math.PI / 2 + .62, i * Math.PI / 2 + .95);
    for (let i = 0; i < 180; i++) {
      const big = i % 15 === 0; g.save(); g.rotate(i * Math.PI / 90); g.globalAlpha = big ? .7 : .28; g.fillRect(big ? 905 : 930, -1, big ? 42 : 18, big ? 3 : 2); g.restore();
    }
    const old = ring.material.map; ring.material.map = new T.CanvasTexture(c); ring.material.map.colorSpace = T.SRGBColorSpace; ring.material.map.anisotropy = 8;
    ring.material.needsUpdate = true; old?.dispose();
  }
  function paint(c) {
    col = { ...col, ...c };
    const set = (n, v) => v && document.documentElement.style.setProperty(n, v);
    set('--bg', c.bg); set('--panel', c.panel); set('--panel2', c.panel2); set('--line', c.line); set('--pri', c.pri); set('--dim', c.dim); set('--text', c.text); set('--ok', c.ok); set('--red', c.red);
    if (!scene) return;
    const n = document.createElement('canvas'); n.width = 4; n.height = 512;
    const g = n.getContext('2d'), a = g.createLinearGradient(0, 0, 0, 512), b = new T.Color(col.bg), l = b.clone().lerp(new T.Color(col.panel2 || '#21131a'), .85);
    a.addColorStop(0, col.bg); a.addColorStop(.62, '#' + l.getHexString()); a.addColorStop(1, col.bg); g.fillStyle = a; g.fillRect(0, 0, 4, 512);
    room.back?.dispose(); room.back = new T.CanvasTexture(n); room.back.colorSpace = T.SRGBColorSpace;
    if (!feed) scene.background = room.back;
    beam.material.uniforms.c.value.set(col.pri); engrave();
    for (const it of items) it.dress();
  }
  let coarse = .6, moving = false;
  function points() { const w = innerWidth || 2, h = innerHeight || 2, pr = Math.min(devicePixelRatio || 1, [1, 1.25, 2][quality]) * (moving && !quality ? coarse : 1); R.setPixelRatio(pr); R.setSize(w, h, false); if (!moving || quality) { composer.setPixelRatio(pr); composer.setSize(w, h); } }
  function whole() { if (moving) { moving = false; if (!quality) points(); } R.shadowMap.needsUpdate = true; composer.render(); }          // one good picture, now
  function size() {
    const w = innerWidth || 2, h = innerHeight || 2; points(); wake();
    cam.aspect = w / h; cam.updateProjectionMatrix(); aside();
    $('handview').width = w; $('handview').height = h; fitFeed();
  }

  // ── how a model may look ──────────────────────────────────────────────────
  const GHOST_V = `#include <common>
#include <clipping_planes_pars_vertex>
varying vec3 vN;varying vec3 vV;varying vec3 vW;void main(){
#include <begin_vertex>
#include <project_vertex>
#include <clipping_planes_vertex>
vN=normalize(normalMatrix*normal);vV=-mvPosition.xyz;vW=(modelMatrix*vec4(position,1.)).xyz;}`;
  const GHOST_F = `#include <common>
#include <clipping_planes_pars_fragment>
uniform vec3 c;uniform float k,base,line,time;varying vec3 vN;varying vec3 vV;varying vec3 vW;void main(){
#include <clipping_planes_fragment>
float f=pow(1.-abs(dot(normalize(vN),normalize(vV))),2.2);
float s=line>0.?.72+.28*sin(vW.y*150.-time*3.):1.;
gl_FragColor=vec4(c*(.35+f*1.25)*s,(base+f)*k*s);
#include <colorspace_fragment>
}`;
  const ghosts = [];
  function ghost(color, k, base, line, front) {
    const m = new T.ShaderMaterial({
      vertexShader: GHOST_V, fragmentShader: GHOST_F, clipping: true, transparent: true, depthWrite: false, blending: T.AdditiveBlending, side: front ? T.FrontSide : T.DoubleSide,
      uniforms: { c: { value: new T.Color(color) }, k: { value: k }, base: { value: base }, line: { value: line }, time: { value: 0 } }
    });
    if (front) { m.polygonOffset = true; m.polygonOffsetFactor = -2; m.polygonOffsetUnits = -2; }
    ghosts.push(m); return m;
  }

  // ── something on the table ────────────────────────────────────────────────
  class Item {
    constructor(meta, model, clips) {
      Object.assign(this, { id: ++seq, title: meta.title || 'Model', info: meta.info || '', credit: meta.credit || '', key: meta.key || '', ref: meta.ref || '', undo: !!meta.undo, again: !!meta.again, picture: meta.picture || '', known: meta.names || null, bare: !!meta.bare, of: meta.of || null, lit: null, apart: 0, apartTo: 0, scale: 1, shrink: 1, born: performance.now(), running: false, look: null, spot: new T.Vector3(), solid: !!meta.solid });
      this.root = new T.Group(); this.spin = new T.Group(); this.fit = new T.Group(); this.root.add(this.spin); this.spin.add(this.fit);
      this.reveal = new T.Plane(new T.Vector3(0, -1, 0), 0); this.clips = [this.reveal];
      this.parts = []; this.live = null; this.names = false;
      if (Array.isArray(model)) this.fromPlan(model); else this.fromScene(model, clips || []);
      this.call(); this.measure(meta.size_m); this.base = new T.Quaternion().setFromAxisAngle(new T.Vector3(0, 1, 0), (meta.turn || 0) * Math.PI / 180); this.spin.quaternion.copy(this.base);
      this.dress();
    }
    fromPlan(list) {
      this.names = true;
      for (const p of list) this.addPart(p.meshes, p);
      this.moves = this.parts.some(p => p.spin || p.move || p.link);
    }
    addPart(meshes, d) {
      const holder = new T.Group(); this.fit.add(holder);
      for (const m of meshes) { m.castShadow = m.receiveShadow = true; m.userData.real = m.material; holder.add(m); }
      const p = { n: this.parts.length + 1, name: d.name, info: d.info || '', group: d.group || '', given: d.explode || null, spin: d.spin || null, move: d.move || null, link: d.link || null, fix: d.fix || null, mat: d.mat || '', color: d.color || '', tune: null, holder, meshes, pull: new T.Vector3(), hidden: false, faint: false };
      meshes.forEach(m => m.userData.part = p); this.parts.push(p); return p;
    }
    fromScene(model, clips) {
      model.updateMatrixWorld(true);
      let skinned = false; model.traverse(o => { if (o.isSkinnedMesh) skinned = true; });
      if (clips.length || skinned) {                                          // it moves by itself: kept whole until someone takes it apart
        this.live = model; this.films = clips; this.fit.add(model); this.moves = clips.length > 0;
        model.traverse(o => { if (o.isMesh) { o.castShadow = o.receiveShadow = true; o.frustumCulled = false; o.userData.real = o.material; } });
        if (clips.length) { this.mixer = new T.AnimationMixer(model); this.acts = clips.map(c => this.mixer.clipAction(c)); }
      } else this.flatten(model);
    }
    flatten(model) {                                                          // every mesh becomes a part that can be lifted on its own
      model.updateMatrixWorld(true);
      const back = this.live ? new T.Matrix4().copy(this.fit.matrixWorld).invert() : new T.Matrix4(), found = [], lines = [];
      model.traverse(o => { if (o.isMesh && o.geometry?.attributes.position?.count) found.push(o); else if (o.isLine || o.isPoints) lines.push(o); });
      const flat = [];
      for (const o of found) {
        const world = m1.multiplyMatrices(back, o.matrixWorld).clone();
        if (o.isInstancedMesh) { for (let i = 0; i < Math.min(o.count, 400); i++) { const m = new T.Matrix4(); o.getMatrixAt(i, m); flat.push([o, o.geometry, world.clone().multiply(m)]); } continue; }
        let g = o.geometry;
        if (o.isSkinnedMesh) {
          g = o.geometry.clone(); const pos = g.attributes.position, out = new Float32Array(pos.count * 3);
          for (let i = 0; i < pos.count; i++) { o.getVertexPosition(i, v1); v1.toArray(out, i * 3); }
          g.setAttribute('position', new T.BufferAttribute(out, 3)); for (const n of ['skinIndex', 'skinWeight']) g.deleteAttribute(n); g.morphAttributes = {}; g.computeVertexNormals();
        }
        flat.push([o, g, world]);
      }
      const mark = o => o.userData.part || o.parent?.userData.part;
      if (flat.length && flat.every(([o]) => mark(o))) {                      // divided by core/holo_parts.py: the pieces of one part stay together
        const by = new Map(); for (const x of flat) { const k = mark(x[0]); by.has(k) ? by.get(k).push(x) : by.set(k, [x]); }
        for (const [k, l] of by) this.addPart(l.map(([o, g, w]) => { const m = new T.Mesh(g, this.bare ? holoMaterial('aluminium') : o.material); m.matrixAutoUpdate = false; m.matrix.copy(w); if (!g.attributes.normal) g.computeVertexNormals(); return m; }), { name: 'Parça ' + k });
        this.wise = true; return;
      }
      const nice = (o, i) => { const pick = [o.name, o.parent?.name, Array.isArray(o.material) ? '' : o.material?.name].map(tidy).find(Boolean); return pick || 'Parça ' + (i + 1); };
      const wrap = (o, g, w) => { const m = new T.Mesh(g, o.material); m.matrixAutoUpdate = false; m.matrix.copy(w); if (!g.attributes.normal) g.computeVertexNormals(); return m; };
      if (flat.length > MOST_PARTS) {                                         // thousands of screws: kept together by the branch they hang on
        let level = o => { let a = o, up = []; while (a && a !== model) { up.unshift(a); a = a.parent; } return up; }, best = null;
        for (let d = 1; d < 9; d++) { const s = new Map(); flat.forEach(([o, g, w]) => { const k = level(o)[Math.min(d, level(o).length) - 1] || o; s.has(k) ? s.get(k).push([o, g, w]) : s.set(k, [[o, g, w]]); }); if (s.size > MOST_PARTS * 2.2) break; best = s; if (s.size > 12) break; }
        if (best && best.size > 1) { [...best].forEach(([k, l], i) => this.addPart(l.map(x => wrap(...x)), { name: tidy(k.name) || 'Parça ' + (i + 1) })); }
        else { const near = [...flat].sort((a, b) => centre(a).x - centre(b).x), n = Math.ceil(near.length / 40); for (let i = 0; i < near.length; i += n) this.addPart(near.slice(i, i + n).map(x => wrap(...x)), { name: 'Bölüm ' + (i / n + 1) }); }
      } else flat.forEach(([o, g, w], i) => this.addPart([wrap(o, g, w)], { name: nice(o, i) }));
      const seen = {}; for (const p of this.parts) { seen[p.name] = (seen[p.name] || 0) + 1; if (seen[p.name] > 1) p.name += ' ' + seen[p.name]; }
      for (const l of lines) { const w = l.matrixWorld.clone(); l.removeFromParent(); l.matrixAutoUpdate = false; l.matrix.copy(w); this.fit.add(l); const p = this.addPart([], { name: tidy(l.name) || 'Çizgi' }); p.holder.add(l); }
    }
    call() {                                                                  // the names that were found for these very parts
      const k = this.known; if (!k || k.count !== this.parts.length) return;
      const seen = {}; for (const d of k.list) { const p = this.parts[d.n - 1]; if (!p) continue; seen[d.name] = (seen[d.name] || 0) + 1; p.name = seen[d.name] > 1 ? d.name + ' ' + seen[d.name] : d.name; p.info = d.info || ''; if (d.mat && this.bare) for (const m of p.meshes) m.userData.real = holoMaterial(d.mat); }
      this.names = true;
    }
    measure(real) {
      this.fit.position.set(0, 0, 0); this.fit.scale.setScalar(1); this.root.updateMatrixWorld(true);
      const b = new T.Box3();
      if (this.live) b.setFromObject(this.live, true); else for (const p of this.parts) { p.box = new T.Box3().setFromObject(p.holder, false); if (!p.box.isEmpty()) b.union(p.box); }
      if (b.isEmpty()) throw new Error('Bu dosyada gösterilecek bir şekil yok.');
      this.size = b.getSize(new T.Vector3()); this.mid = b.getCenter(new T.Vector3()); this.box = b;
      const big = Math.max(this.size.x, this.size.y, this.size.z) || 1; this.unit = Math.min(FIT / (this.size.y || 1e-9), FIT * 1.55 / (Math.hypot(this.size.x, this.size.z) || 1e-9), FIT * 1.4 / big);
      this.meters = real > 0 ? real / big : this.meters || 0;                 // metres for one unit of the model; 0: nobody said how big it is
      this.fit.scale.setScalar(this.unit); this.fit.position.set(-this.mid.x * this.unit, -this.mid.y * this.unit, -this.mid.z * this.unit);
      this.high = this.size.y * this.unit; this.plan();
    }
    plan() {                                                                  // where every part goes when the model comes apart
      const r = Math.max(this.size.x, this.size.y, this.size.z) || 1, axis = this.size.x >= this.size.y && this.size.x >= this.size.z ? 'x' : this.size.y >= this.size.z ? 'y' : 'z', core = [];
      for (const p of this.parts) {
        p.mid = p.box && !p.box.isEmpty() ? p.box.getCenter(new T.Vector3()) : this.mid.clone(); p.vol = p.box && !p.box.isEmpty() ? p.box.getSize(v2).length() : 0;
        if (p.given) { p.out = new T.Vector3(...p.given); continue; }
        p.out = p.mid.clone().sub(this.mid);
        if (p.out.length() < r * .06) core.push(p); else p.out.multiplyScalar(1.15).addScaledVector(p.out.clone().normalize(), r * .12);
      }
      core.sort((a, b) => b.vol - a.vol).forEach((p, i) => { p.out.set(0, 0, 0); if (i) p.out[axis] = r * (.55 + .32 * Math.floor((i - 1) / 2)) * (i % 2 ? 1 : -1); });
      const order = [...this.parts].sort((a, b) => b.out.length() - a.out.length()); order.forEach((p, i) => p.turn = order.length > 1 ? i / (order.length - 1) : 0);
      const b = new T.Box3(); for (const p of this.parts) if (p.box && !p.box.isEmpty()) b.union(p.box.clone().translate(p.out));
      this.spread = 1; this.wide = 1; this.lift = 0; if (b.isEmpty()) return;
      const e = b.getSize(new T.Vector3()).multiplyScalar(this.unit), c = b.getCenter(new T.Vector3()); this.spread = Math.max(1, b.getSize(v2).length() / this.size.length());
      this.wide = Math.min(1, 3.3 / e.y, 5 / Math.hypot(e.x, e.z)); this.lift = (c.y - this.mid.y) * this.unit; this.tall = e.y;      // so that all of it stays on the screen
    }
    open() { if (this.live) { this.stop(); const m = this.live; this.fit.updateMatrixWorld(true); this.flatten(m); this.live = null; m.removeFromParent(); this.mixer = null; this.moves = false; this.measure(); this.dress(); dirtyList = true; } }
    pieces() {                                                                // a model made of one mesh is divided into its loose pieces
      this.open();
      const real = this.parts.filter(p => p.meshes.length);
      if (real.length > 2 || this.split) return '';
      this.split = true; let made = [], how = '';
      for (const p of real) for (const m of p.meshes) made.push(...loose(m).map(g => [m, g, p]));
      if (made.length < 2 && real.length < 2) { made = real.flatMap(p => p.meshes.flatMap(m => slabs(m, 12).map(g => [m, g, p]))); how = 'cut'; }
      if (made.length < 2 || made.length <= real.length) return 'one';
      const base = real.length === 1 ? '' : null;
      real.forEach(p => { this.fit.remove(p.holder); });
      this.parts = this.parts.filter(p => !real.includes(p));
      made.forEach(([m, g, p], i) => { const x = new T.Mesh(g, m.userData.real); x.matrixAutoUpdate = false; x.matrix.copy(m.matrix); this.addPart([x], { name: (base === '' ? 'Parça ' : p.name + ' ') + (i + 1) }); });
      this.parts.forEach((p, i) => p.n = i + 1); this.call(); this.measure(); this.dress(); dirtyList = true; return how;
    }
    meshes(f) { this.live ? this.live.traverse(o => o.isMesh && f(o, null)) : this.parts.forEach(p => p.meshes.forEach(m => f(m, p))); }
    dress() { wake();                                                         // puts the chosen look, the cut and the selection on every mesh
      const L = this.look || look;
      this.mats ||= {}; for (const m of Object.values(this.mats)) { m.dispose(); const i = ghosts.indexOf(m); if (i >= 0) ghosts.splice(i, 1); }
      this.mats = { holo: ghost(col.pri, .55, .1, 1), xray: ghost('#bfe3ff', .32, .05, 0), faint: ghost(col.pri, .1, .02, 0), pick: Object.assign(ghost(col.ok, .7, .2, 0, true), { depthTest: false }), lit: ghost(col.ok, .75, .05, 0, true), wire: new T.MeshBasicMaterial({ color: col.pri, wireframe: true, transparent: true, opacity: .32, toneMapped: false }), clay: new T.MeshStandardMaterial({ color: '#dcd8d1', roughness: .92, side: T.DoubleSide }) };
      this.clips = cut.on && this === cur ? [this.reveal, cutPlane] : [this.reveal];
      for (const m of Object.values(this.mats)) m.clippingPlanes = this.clips; if (this.heat) this.heat.mat.clippingPlanes = this.clips;
      this.meshes((m, p) => {
        m.userData.over?.removeFromParent(); m.userData.over = null;
        m.visible = !(p && p.hidden);
        const want = p?.faint ? 'faint' : this.heat ? 'heat' : L; m.material = want === 'real' ? m.userData.real : want === 'heat' ? this.heat.mat : this.mats[want];
        m.castShadow = want === 'clay' || want === 'heat' || want === 'real' && !(m.material.transparent && m.material.opacity < .6);
        for (const x of [m.userData.real].flat()) { x.clippingPlanes = this.clips; x.clipShadows = true; if (cut.on && this === cur) x.side = T.DoubleSide; }
        if (p && (p === this.pick || this.lit?.has(p)) && m.visible) { const o = new T.Mesh(m.geometry, p === this.pick ? this.mats.pick : this.mats.lit); o.raycast = () => { }; o.renderOrder = 4; m.add(o); m.userData.over = o; }
      });
      for (const p of this.parts) p.holder.visible = !p.hidden;
      this.caps();
    }
    caps() {                                                                  // the cut face of a solid part is filled, as in a section drawing
      (this.capped || []).forEach(o => { o.removeFromParent(); o.geometry !== undefined && o.userData.own && o.geometry.dispose(); o.material.dispose(); }); this.capped = [];
      if (!(this.solid && cut.on && this === cur && (this.look || look) === 'real')) return;
      let n = 0;
      for (const p of this.parts) for (const m of p.meshes) {
        const real = m.userData.real; if (p.hidden || p.faint || real.transparent || real.emissiveIntensity > 1.5 || ++n > 70) continue;
        const st = (side, op) => { const x = new T.MeshBasicMaterial({ depthWrite: false, depthTest: false, colorWrite: false, stencilWrite: true, stencilFunc: T.AlwaysStencilFunc, side, stencilFail: op, stencilZFail: op, stencilZPass: op, clippingPlanes: this.clips }); const o = new T.Mesh(m.geometry, x); o.raycast = () => { }; o.renderOrder = 10 + n; m.add(o); this.capped.push(o); };
        st(T.BackSide, T.IncrementWrapStencilOp); st(T.FrontSide, T.DecrementWrapStencilOp);
        const c = new T.Mesh(new T.PlaneGeometry(14, 14), new T.MeshStandardMaterial({ color: real.color.clone().lerp(new T.Color(col.pri), .16), metalness: .1, roughness: .8, side: T.DoubleSide, stencilWrite: true, stencilRef: 0, stencilFunc: T.NotEqualStencilFunc, stencilFail: T.ReplaceStencilOp, stencilZFail: T.ReplaceStencilOp, stencilZPass: T.ReplaceStencilOp, clippingPlanes: [this.reveal] }));
        c.userData.own = c.userData.plane = true; c.raycast = () => { }; c.renderOrder = 10 + n + .5; c.onAfterRender = r => r.clearStencil(); scene.add(c); this.capped.push(c);
      }
    }
    run(on) { this.running = on; if (this.mixer) { if (on) this.acts.forEach(a => a.reset().play()); else this.mixer.stopAllAction(); } if (!on) this.parts.forEach(p => { p.holder.quaternion.identity(); p.slid = 0; }); }
    stop() { this.run(false); }
    step(now, dt) {
      const k = 1 - Math.exp(-dt * 9);
      if (this.apart !== this.apartTo) { const d = this.apartTo - this.apart, s = dt / 1.5; this.apart = Math.abs(d) <= s ? this.apartTo : this.apart + Math.sign(d) * s; if (this === cur) $('explode').value = Math.round(this.apart * 100); }
      const open = ease(this.apart), full = 1 + ((this.wide || 1) - 1) * open, z = this.scale * (this.small || 1); this.shrink += (full - this.shrink) * k;
      this.root.scale.setScalar(this.scale * this.shrink * (this.small || 1)); this.root.position.lerp(v1.set(this.spot.x, this.spot.y + (this.high / 2 * z + .12) * (1 - open) + open * z * (Math.max(1.62, (this.tall || 0) * full / 2 + .15) - (this.lift || 0) * full), this.spot.z), k);
      for (const p of this.parts) {
        const t = ease(clamp(this.apart * 1.6 - p.turn * .6, 0, 1));
        v1.copy(p.out).multiplyScalar(t).add(p.pull);
        if (this.running && p.move) { const a = Math.sin(now / 1000 * (p.move.speed || 1) * Math.PI * 2 + (p.move.phase || 0) * Math.PI / 180) * p.move.amount; v1.x += p.move.axis[0] * a; v1.y += p.move.axis[1] * a; v1.z += p.move.axis[2] * a; }
        p.holder.position.copy(v1); p.holder.scale.set(1, 1, 1);
        if (p.tune) { p.holder.scale.set(...p.tune); p.holder.position.add(v2.set(p.mid.x * (1 - p.tune[0]), p.mid.y * (1 - p.tune[1]), p.mid.z * (1 - p.tune[2]))); }
        if (p.grow !== undefined) { p.holder.scale.setScalar(p.grow); p.holder.position.addScaledVector(p.mid, 1 - p.grow); }
        if (p.link) {                                                         // a piston and its rod follow the crank, as in a real engine
          const l = p.link, a = (l.phase || 0) * Math.PI / 180 + (this.running ? now / 1000 * (l.speed || 1) : 0), z = l.throw * Math.sin(a), dy = l.throw * Math.cos(a) + Math.sqrt(l.len * l.len - z * z) - l.throw - l.len;
          p.holder.position.y += dy;
          if (l.role === 'rod') { const c = v2.set(l.at[0], l.at[1] + l.throw + l.len, l.at[2]); p.holder.quaternion.setFromAxisAngle(v3.set(1, 0, 0), -Math.asin(z / l.len)); p.holder.position.add(c).sub(c.clone().applyQuaternion(p.holder.quaternion)); }
        }
        if (p.spin && this.running) {
          const c = p.spin.at ? v2.set(...p.spin.at) : v2.set(0, 0, 0), ax = v3.set(p.spin.axis === 'x' ? 1 : 0, p.spin.axis === 'y' ? 1 : 0, p.spin.axis === 'z' ? 1 : 0);
          p.holder.quaternion.setFromAxisAngle(ax, now / 1000 * (p.spin.speed || 1)); p.holder.position.add(c).sub(c.clone().applyQuaternion(p.holder.quaternion));
        }
      }
      if (this.mixer && this.running) this.mixer.update(dt);
      const age = (now - this.born) / 1500; this.root.updateMatrixWorld();
      this.reveal.constant = age < 1 ? ease(clamp(age, 0, 1)) * (this.high * this.scale * (this.small || 1) + 1.2) : 1e4;
      return age < 1 ? this.reveal.constant : 0;
    }
    box3() { return new T.Box3().setFromObject(this.root); }
    dispose() { this.meshes(m => { m.geometry.disposeBoundsTree?.(); m.geometry.dispose(); for (const x of [m.userData.real].flat()) { for (const v of Object.values(x)) if (v?.isTexture) v.dispose(); x.dispose(); } }); cut.on && this.caps.call({ ...this, solid: false }); (this.capped || []).forEach(o => o.removeFromParent()); this.root.removeFromParent(); }
  }
  const JUNK = new Set('object mesh node root scene group geometry geo material mat default defaultmaterial sketchfab model rootnode gltf untitled none null initialshadinggroup shadinggroup lambert phong blinn standardsurface polysurface pcube pcylinder psphere cube cylinder sphere plane circle body instance part solid obj fbx cleaner materialmerger gles sg lp hp low high poly uv id aistandardsurface surface shape m o'.split(' '));
  function tidy(s) {                                                          // a name a person gave, or nothing: "Object_12.003" says nothing
    s = String(s || '').replace(/\.(fbx|obj|gltf|glb|cleaner|materialmerger|gles).*$/i, '').replace(/([a-zığüşöç])([A-ZİĞÜŞÖÇ])/g, '$1 $2').replace(/[_.\-|:\s]+/g, ' ').trim();
    if (/[0-9a-f]{16,}/i.test(s)) return ''; const w = s.split(' ').filter(x => x && !/^\d+$/.test(x) && !JUNK.has(x.toLowerCase().replace(/\d+$/, ''))); return w.join(' ').length > 1 ? w.join(' ').slice(0, 48) : '';
  }
  function centre([, g, w]) { g.boundingBox || g.computeBoundingBox(); return g.boundingBox.getCenter(new T.Vector3()).applyMatrix4(w); }
  function pickFaces(g, faces) {                                              // a geometry of only these triangles, with everything they carried
    const src = g.index, map = new Map(), idx = new Uint32Array(faces.length * 3), from = [];
    faces.forEach((f, i) => { for (let j = 0; j < 3; j++) { const v = src ? src.getX(f * 3 + j) : f * 3 + j; let n = map.get(v); if (n === undefined) { n = from.length; map.set(v, n); from.push(v); } idx[i * 3 + j] = n; } });
    const out = new T.BufferGeometry();
    for (const [name, a] of Object.entries(g.attributes)) {
      const S = a.itemSize, arr = new Float32Array(from.length * S); from.forEach((v, i) => { for (let j = 0; j < S; j++) arr[i * S + j] = a.getComponent(v, j); });
      out.setAttribute(name, new T.BufferAttribute(arr, S));
    }
    out.setIndex(new T.BufferAttribute(idx, 1)); return out;
  }
  function loose(m) {
    const g = m.geometry, pos = g.attributes.position, n = g.index ? g.index.count / 3 : pos.count / 3;
    if (n > 1.6e6 || Array.isArray(m.userData.real)) return [g];
    g.computeBoundingBox(); const step = (g.boundingBox.getSize(v1).length() || 1) * 1e-5, at = new Map(), same = new Uint32Array(pos.count);
    for (let i = 0; i < pos.count; i++) { const k = Math.round(pos.getX(i) / step) + ',' + Math.round(pos.getY(i) / step) + ',' + Math.round(pos.getZ(i) / step); const h = at.get(k); if (h === undefined) { at.set(k, i); same[i] = i; } else same[i] = h; }
    const up = Uint32Array.from(same), root = i => { while (up[i] !== i) { up[i] = up[up[i]]; i = up[i]; } return i; }, V = (f, j) => g.index ? g.index.getX(f * 3 + j) : f * 3 + j;
    for (let f = 0; f < n; f++) { const a = root(same[V(f, 0)]), b = root(same[V(f, 1)]); up[b] = a; const c = root(same[V(f, 2)]); up[c] = a; }
    const by = new Map(); for (let f = 0; f < n; f++) { const r = root(same[V(f, 0)]); by.has(r) ? by.get(r).push(f) : by.set(r, [f]); }
    let sets = [...by.values()]; if (sets.length < 2) return [g];
    const boxOf = l => { const b = new T.Box3(); for (const f of l) for (let j = 0; j < 3; j++) b.expandByPoint(v1.fromBufferAttribute(pos, V(f, j))); return b; };
    sets = sets.map(l => { const b = boxOf(l); return { l, b, c: b.getCenter(new T.Vector3()), s: b.getSize(new T.Vector3()).length() }; }).sort((a, b) => b.s - a.s);
    const keep = sets.slice(0, 48).filter((x, i) => i < 2 || x.s > sets[0].s * .02), rest = sets.slice(keep.length);   // crumbs stay with their nearest big piece
    for (const r of rest) { let best = keep[0], d = 1e99; for (const k of keep) { const e = k.b.distanceToPoint(r.c) * 1e3 + k.s; if (e < d) { d = e; best = k; } } for (const f of r.l) best.l.push(f); }
    return keep.map(k => pickFaces(g, k.l));
  }
  function slabs(m, want) {                                                   // one closed skin has no pieces of its own: it is divided by place (k-means)
    const g = m.geometry, pos = g.attributes.position, n = g.index ? g.index.count / 3 : pos.count / 3, V = (f, j) => g.index ? g.index.getX(f * 3 + j) : f * 3 + j, C = new Float32Array(n * 3);
    for (let f = 0; f < n; f++) { v1.set(0, 0, 0); for (let j = 0; j < 3; j++) v1.add(v2.fromBufferAttribute(pos, V(f, j))); v1.multiplyScalar(1 / 3).toArray(C, f * 3); }
    const K = Math.min(want, Math.floor(n / 4)), cs = [], own = new Uint8Array(n); if (K < 2) return [g];
    cs.push([C[0], C[1], C[2]]); const st = Math.max(1, Math.floor(n / 4000));
    while (cs.length < K) { let far = 0, d = -1; for (let f = 0; f < n; f += st) { let e = 1e99; for (const c of cs) e = Math.min(e, (C[f * 3] - c[0]) ** 2 + (C[f * 3 + 1] - c[1]) ** 2 + (C[f * 3 + 2] - c[2]) ** 2); if (e > d) { d = e; far = f; } } cs.push([C[far * 3], C[far * 3 + 1], C[far * 3 + 2]]); }
    for (let r = 0; r < 8; r++) { const sum = cs.map(() => [0, 0, 0, 0]); for (let f = 0; f < n; f++) { let b = 0, d = 1e99; for (let i = 0; i < K; i++) { const c = cs[i], e = (C[f * 3] - c[0]) ** 2 + (C[f * 3 + 1] - c[1]) ** 2 + (C[f * 3 + 2] - c[2]) ** 2; if (e < d) { d = e; b = i; } } own[f] = b; const s = sum[b]; s[0] += C[f * 3]; s[1] += C[f * 3 + 1]; s[2] += C[f * 3 + 2]; s[3]++; } sum.forEach((s, i) => { if (s[3]) cs[i] = [s[0] / s[3], s[1] / s[3], s[2] / s[3]]; }); }
    const sets = cs.map(() => []); for (let f = 0; f < n; f++) sets[own[f]].push(f); return sets.filter(l => l.length).map(l => pickFaces(g, l));
  }

  // ── bringing a file ───────────────────────────────────────────────────────
  function get(url, kind) { return new Promise((ok, no) => { const x = new XMLHttpRequest(); x.open('GET', url); x.responseType = kind || 'arraybuffer'; x.onload = () => x.response && (kind === 'text' ? x.response.length : x.response.byteLength) ? ok(x.response) : no(new Error('Dosya boş geldi.')); x.onerror = () => no(new Error('Model dosyası okunamadı.')); x.send(); }); }
  const plainMat = () => new T.MeshPhysicalMaterial({ color: '#c3c7cb', metalness: .15, roughness: .45, side: T.DoubleSide });
  async function read(d) {
    const kind = d.kind, one = g => { if (!g.attributes.normal) g.computeVertexNormals(); const m = plainMat(); if (g.attributes.color) { m.vertexColors = true; m.color.set('#fff'); } const o = new T.Group(); o.add(new T.Mesh(g, m)); return o; };
    if (kind === 'plan') return { model: holoBuild(d.plan) };
    if (kind === 'lines') return { model: drawing(d.lines) };
    if (kind === 'image') return { model: await picture(d.url) };
    if (kind === 'glb' || kind === 'gltf') { const l = new T.GLTFLoader(); l.setMeshoptDecoder(T.MeshoptDecoder); const g = await l.parseAsync(await get(d.url), ''); return { model: g.scene || g.scenes[0], clips: g.animations }; }
    if (kind === 'obj') { const l = new T.OBJLoader(); if (d.mtl) { const m = new T.MTLLoader().parse(d.mtl, ''); for (const x of Object.values(m.materialsInfo)) for (const k of Object.keys(x)) if (k.startsWith('map') || k === 'bump') delete x[k]; m.preload(); l.setMaterials(m); } const o = l.parse(await get(d.url, 'text')); o.traverse(m => { if (m.isMesh) { const f = x => { const n = plainMat(); if (d.mtl && x?.color) { n.color.copy(x.color); n.name = x.name; if (x.opacity < 1) { n.transparent = true; n.opacity = x.opacity; } } return n; }; m.material = Array.isArray(m.material) ? m.material.map(f) : f(m.material); } }); return { model: o }; }
    if (kind === 'stl') { const o = one(T.mergeVertices(new T.STLLoader().parse(await get(d.url)).deleteAttribute('normal'))); o.rotation.x = -Math.PI / 2; return { model: o }; }
    if (kind === 'ply') return { model: one(new T.PLYLoader().parse(await get(d.url))) };
    if (kind === 'fbx') { const o = new T.FBXLoader().parse(await get(d.url), ''); return { model: o, clips: o.animations }; }
    if (kind === 'dae') { const c = new T.ColladaLoader().parse(await get(d.url, 'text'), ''); return { model: c.scene }; }
    if (kind === '3mf') { const o = new T.ThreeMFLoader().parse(await get(d.url)); o.rotation.x = -Math.PI / 2; return { model: o }; }
    throw new Error('Bu dosya türünü masaya koyamıyorum.');
  }
  async function picture(url) {
    const img = await new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => no(new Error('Resim açılamadı.')); i.src = url; });
    const s = Math.min(1, 4096 / Math.max(img.width, img.height)), c = document.createElement('canvas'); c.width = Math.max(1, img.width * s); c.height = Math.max(1, img.height * s); c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
    const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 8;
    const w = c.width / c.height, o = new T.Group(), f = new T.Mesh(new T.BoxGeometry(w + .05, 1.05, .03), new T.MeshStandardMaterial({ color: '#15161a', metalness: .8, roughness: .35 })), p = new T.Mesh(new T.PlaneGeometry(w, 1), new T.MeshBasicMaterial({ map: t, side: T.DoubleSide, toneMapped: false }));
    f.name = 'Çerçeve'; p.name = 'Resim'; p.position.z = .017; o.add(f, p); return o;
  }
  function drawing(layers) {                                                  // a plan lies on the table; every layer is a part that can be lifted
    const o = new T.Group();
    layers.forEach((l, i) => { const g = new T.BufferGeometry(), a = new Float32Array(l.points.length / 2 * 3); for (let j = 0; j < l.points.length / 2; j++) { a[j * 3] = l.points[j * 2]; a[j * 3 + 1] = i * 1e-4; a[j * 3 + 2] = -l.points[j * 2 + 1]; } g.setAttribute('position', new T.BufferAttribute(a, 3)); const s = new T.LineSegments(g, new T.LineBasicMaterial({ color: l.color || col.pri, toneMapped: false })); s.name = l.name; o.add(s); });
    return o;
  }
  async function add(d) {
    const { model, clips } = await read(d), it = new Item({ ...d, solid: d.kind === 'plan' }, model, clips);
    if (d.kind === 'lines') it.flat = true;
    if (d.kind === 'lines') it.parts.forEach((p, i) => { p.given = [0, Math.max(it.size.x, it.size.z) * .09 * i, 0]; }), it.plan();
    for (const old of items.filter(i => i.intro)) remove(old, true);              // the first picture makes room for what was asked for
    it.intro = !!d.intro; const was = d.replaces && items.find(i => i.ref === d.replaces || i.key && i.key === d.replaces), sliced = cut.on && was === cur ? { ...cut } : null, front = !was || was === cur;
    if (d.replace && cur) remove(cur, true);
    if (was) {                                                                // the same thing, changed: it stays as it stood
      it.spin.quaternion.copy(was.spin.quaternion); it.root.position.copy(was.root.position); it.spot.copy(was.spot); for (const k of ['scale', 'shrink', 'small', 'moved', 'apart', 'apartTo', 'look']) it[k] = was[k];
      it.born -= 1e5; if (it.moves && was.running) it.run(true); const hid = new Set(was.parts.filter(p => p.hidden).map(p => p.name)); it.parts.forEach(p => p.hidden = hid.has(p.name) && !(d.changed || []).includes(p.name)); remove(was, true);
    }
    let gone = ''; if (items.length >= MOST_ITEMS) { gone = items[0].title; remove(items[0], true); }
    scene.add(it.root); it.meshes(m => { const g = m.geometry; if ((g.index ? g.index.count : g.attributes.position.count) > 30000) g.computeBoundsTree(); });
    items.push(it);
    if (was) { if (front || !cur) { cur = null; choose(it); if (sliced) setCut(true, sliced.axis, sliced.at); } it.pick = it.parts.find(p => (d.changed || []).includes(p.name)) || null; it.dress(); arrange(); dirtyList = true; const lit = it.pick; if (lit && !d.keep) setTimeout(() => { if (items.includes(it) && it.pick === lit) { it.pick = null; it.dress(); dirtyList = true; state(); } }, 2200); }     // shown for a moment, then its own colour is seen
    else { it.root.position.set(0, .4, 0); choose(it); arrange(); home(); }
    let tris = 0; it.meshes(m => { const g = m.geometry; tris += (g.index ? g.index.count : g.attributes.position.count) / 3; });
    if (mine()) build(false);
    if (d.thumb) setTimeout(() => shoot(it, d.key), 1900);
    return { title: it.title, parts: it.parts.length, triangles: Math.round(tris), moves: !!it.moves, removed: gone };
  }
  function shoot(it, key) {                                                   // a small picture for the library
    if (!items.includes(it) || !active) return;
    const c = document.createElement('canvas'); c.width = 320; c.height = 200; whole(); const s = R.domElement, k = Math.min(s.width / 320, s.height / 200) * .8;
    c.getContext('2d').drawImage(s, (s.width - 320 * k) / 2, (s.height - 200 * k) / 2, 320 * k, 200 * k, 0, 0, 320, 200); tell('thumb', { key, data: c.toDataURL('image/jpeg', .82) });
  }
  function arrange() { wake();                                                        // the chosen one in the middle, the others around it
    const rest = items.filter(i => i !== cur); if (cur) { cur.small = 1; if (!cur.moved) cur.spot.set(0, 0, 0); }
    rest.forEach((it, i) => { if (it.moved) return; const a = Math.PI * (1.12 + (rest.length === 1 ? 0 : i / (rest.length - 1)) * .76); it.small = .42; it.spot.set(Math.cos(a) * 2.75, 0, Math.sin(a) * 2.75 * .82); });
  }
  function choose(it) { if (cur === it) return; const old = cur; cur = it; mark = []; if (cut.on) { cut.on = false; cutUI(); } old?.dress(); it?.dress(); arrange(); dirtyList = true; if (it) { $('explode').value = it.apartTo * 100; } state(); }
  function remove(it, quiet) { if (!it) return; forge?.cool(it); items = items.filter(x => x !== it); if (cut.on && it === cur) { cut.on = false; cutUI(); } it.dispose(); mark = []; if (cur === it) { cur = null; if (items.length) choose(items[items.length - 1]); } arrange(); dirtyList = true; quiet || state(); }
  function home() { if (!cur) return; const y = cur.apartTo > .3 ? 1.72 : clamp(cur.high * .5, .3, 1.25), low = cur.high < 1.1; flight = { from: cam.position.clone(), to: new T.Vector3(3.5, y + (cur.flat ? 5.4 : low ? 3.3 : 1.9), cur.flat ? 4 : 5.5), a: orbit.target.clone(), b: new T.Vector3(0, y, 0), t: 0 }; }
  function rise(open) { if (!cur) return; const b = orbit.target.clone(); b.y = open ? 1.72 : clamp(cur.high * .5, .3, 1.25); const d = cam.position.clone().sub(orbit.target); if (open && d.length() < 7) d.setLength(7); flight = { from: cam.position.clone(), to: b.clone().add(d), a: orbit.target.clone(), b, t: 0 }; }

  // ── parts ─────────────────────────────────────────────────────────────────
  const fold = s => String(s || '').toLocaleLowerCase('tr').replace(/[ıİ]/g, 'i').replace(/ş/g, 's').replace(/ğ/g, 'g').replace(/ü/g, 'u').replace(/ö/g, 'o').replace(/ç/g, 'c').replace(/[^a-z0-9 ]/g, ' ').replace(/\s+/g, ' ').trim();
  function findPart(said) {
    if (!cur) return null; const w = fold(said); if (!w) return cur.pick || null;
    const num = w.match(/^(?:parca |numara )?(\d+)(?: numara| parca)?$/); if (num) return cur.parts[num[1] - 1] || null;
    let best = null, top = 0;
    for (const p of cur.parts) { const n = fold(p.name), g = fold(p.group); let s = n === w ? 10 : n.includes(w) || w.includes(n) && n.length > 2 ? 6 : 0; if (!s) { const a = w.split(' '), b = n.split(' '); s = a.filter(x => x.length > 2 && b.some(y => y.length > 2 && (y.startsWith(x.slice(0, 5)) || x.startsWith(y.slice(0, 5))))).length / a.length * 5; } if (!s && g && g === w) s = 2; if (s > top) { top = s; best = p; } }
    return top >= 2 ? best : null;
  }
  const like = p => { const n = fold(p.name).replace(/\s*\d+$/, ''); return cur.parts.filter(x => x === p || fold(x.name).replace(/\s*\d+$/, '') === n); };
  function pick(p) { if (!cur) return; cur.pick = p; cur.dress(); dirtyList = true; state(); }
  function apart(t) { if (!cur) return ''; forge?.stop(); forge?.cool(cur); let how = ''; if (t > 0) how = cur.pieces(); const was = cur.apartTo; cur.apartTo = clamp(t, 0, 1); if ((was > .3) !== (t > .3)) rise(t > .3); if (t === 0) cur.parts.forEach(p => tween(p.pull)); $('explode').value = t * 100; state(); if (how === 'cut') say('Bu model tek parça; yerine göre 12 bölüme ayırdım, bunlar gerçek parçaları değil.'); else if (how === 'one') say('Bu model tek parça, ayrılacak yeri yok. Kesit ile içine bakabilirsin.'); return how; }
  const tweens = new Set(); function tween(v) { if (v.lengthSq() > 0) tweens.add(v); }
  function only(p) { if (!cur) return; cur.lit = null; const keep = p ? like(p) : []; cur.parts.forEach(x => { x.faint = !!p && !keep.includes(x); if (!p) x.hidden = false; else if (keep.includes(x)) x.hidden = false; }); cur.pick = p || null; cur.dress(); dirtyList = true; state(); }
  function setCut(on, axis, at) { if (!cur) return; if (on !== undefined) cut.on = on; if (axis) cut.axis = axis; if (at !== undefined) cut.at = clamp(at, 0, 1); cur.dress(); cutUI(); state(); }
  function cutUI() { $('cutbox').hidden = !cut.on; $('cutb').setAttribute('aria-pressed', cut.on); $('cut').value = cut.at * 100; document.querySelectorAll('[data-axis]').forEach(b => b.setAttribute('aria-pressed', b.dataset.axis === cut.axis)); }
  function placeCut() {
    if (!(cut.on && cur)) return; const n = v1.set(cut.axis === 'x' ? -1 : 0, cut.axis === 'y' ? -1 : 0, cut.axis === 'z' ? -1 : 0), b = cur.box, s = (cur.spread - 1) * ease(cur.apart) * .7 + 1.002;
    const at = v2.copy(cur.mid); at[cut.axis] += (cut.at - .5) * cur.size[cut.axis] * s; cur.fit.localToWorld(at); n.transformDirection(cur.fit.matrixWorld); cutPlane.setFromNormalAndCoplanarPoint(n, at);
    for (const o of cur.capped || []) if (o.userData.plane) { o.position.copy(at); o.lookAt(v3.copy(at).sub(n)); }
  }
  const tr = (v, d) => v.toLocaleString('tr-TR', { maximumFractionDigits: d });
  function long(m) { return m >= 1000 ? tr(m / 1000, 2) + ' km' : m >= 1 ? tr(m, 2) + ' m' : m >= .01 ? tr(m * 100, 1) + ' cm' : tr(m * 1000, 2) + ' mm'; }
  function distance() { if (mark.length < 2) return null; const d = mark[0].p.localToWorld(v1.copy(mark[0].at)).distanceTo(mark[1].p.localToWorld(v2.copy(mark[1].at))) / (cur.unit * cur.root.scale.x); return { d, text: cur.meters ? '≈ ' + long(d * cur.meters) : tr(d, 3) + ' birim' }; }

  // ── mouse and hands ───────────────────────────────────────────────────────
  function hit(x, y) {
    ray.setFromCamera(v1.set(x / innerWidth * 2 - 1, 1 - y / innerHeight * 2, 0), cam); const l = []; for (const it of items) it.meshes((m, p) => { if (m.visible && !p?.faint) l.push(m); }); let best = null;
    ray.firstHitOnly = !cut.on;
    for (const h of ray.intersectObjects(l, false)) if (!(cut.on && cutPlane.distanceToPoint(h.point) < 0 && cur.parts.includes(h.object.userData.part))) { best = h; break; }
    if (!best) return null; const it = items.find(i => { let o = best.object; while (o) { if (o === i.root) return true; o = o.parent; } }); return { it, part: best.object.userData.part || null, point: best.point.clone(), mesh: best.object };
  }
  const onPlane = (x, y, at) => { ray.setFromCamera(v1.set(x / innerWidth * 2 - 1, 1 - y / innerHeight * 2, 0), cam); return ray.ray.intersectPlane(new T.Plane().setFromNormalAndCoplanarPoint(cam.getWorldDirection(v2).clone(), at), new T.Vector3()); };
  function hold(x, y, t) {                                                    // → what a grip at this place holds
    const h = hit(x, y), it = h?.it || (t === 'don' || t === 'tasi' ? cur : null); if (!it) return null; if (it !== cur) choose(it);
    if (t === 'parca') { if (!h) return null; it.open(); let p = h.part; if (!p || !it.parts.includes(p)) { p = hit(x, y)?.part; if (!p) return null; } if (it.parts.length < 2) apart(0), it.pieces(), p = hit(x, y)?.part || p; pick(p); return { t, it, p, at: h.point, start: p.pull.clone() }; }
    if (t === 'tasi') return { t, it, at: it.root.position.clone(), grab: onPlane(x, y, it.root.position), spot: it.spot.clone() };
    return { t, it, x, y, q: it.spin.quaternion.clone() };
  }
  function pull(g, x, y) {
    if (!g || !items.includes(g.it)) return;
    if (g.t === 'parca') { const w = onPlane(x, y, g.at); if (!w) return; const a = g.it.fit.worldToLocal(w), b = g.it.fit.worldToLocal(g.at.clone()); g.p.pull.copy(g.start).add(a.sub(b)); const t = performance.now(), d = (t - (g.at0 || 0)) / 1000; if (g.at0 && d > .004) { const s = Math.hypot(x - g.x0, y - g.y0) / innerHeight / d; g.speed = s > (g.speed || 0) ? s : (g.speed || 0) * .6 + s * .4; if (s > .3) g.way = g.p.pull.clone().sub(g.was); } if (!g.at0 || d > .004) { g.at0 = t; g.x0 = x; g.y0 = y; g.was = g.p.pull.clone(); } }
    else if (g.t === 'tasi') { const w = onPlane(x, y, g.at); if (!w || !g.grab) return; const d = w.sub(g.grab); g.it.spot.set(clamp(g.spot.x + d.x, -4, 4), clamp(g.spot.y + d.y, -.1, 3), clamp(g.spot.z + d.z, -4, 4)); g.it.moved = true; }
    else { const s = 5.2 / Math.min(innerWidth, innerHeight); q1.setFromAxisAngle(v1.set(0, 1, 0), (x - g.x) * s); g.it.spin.quaternion.copy(g.q).premultiply(q1); q1.setFromAxisAngle(v1.set(1, 0, 0).applyQuaternion(cam.quaternion).setY(0).normalize(), (y - g.y) * s); g.it.spin.quaternion.premultiply(q1); }
  }
  function click(x, y) {
    const h = hit(x, y);
    if (tool === 'olc') { if (!h) return; if (h.it !== cur) choose(h.it); if (mark.length > 1) mark = []; const p = h.part ? h.part.holder : cur.fit; mark.push({ p, at: p.worldToLocal(h.point.clone()) }); const d = distance(); if (d) { say(cur.meters ? 'Uzaklık ' + d.text : 'Uzaklık ' + d.text + '. Gerçek ölçü için modelin boyunu söyle: “bu araba 4,5 metre”.'); state(); } else say('Şimdi ikinci noktaya tıkla.'); return; }
    if (!h) { if (cur?.pick) pick(null); return; } if (h.it !== cur) return choose(h.it); if (h.part) pick(h.part === cur.pick ? null : h.part);
  }
  function mouse() {
    const c = R.domElement; let down = null;
    c.addEventListener('pointerdown', e => {
      c.focus?.(); down = { x: e.clientX, y: e.clientY, far: false }; if (e.button !== 0 || tool === 'olc') return; const h = hit(e.clientX, e.clientY);
      if (h) { drag = hold(e.clientX, e.clientY, tool); if (drag) { orbit.enabled = false; c.setPointerCapture(e.pointerId); } }
    }, true);
    c.addEventListener('pointermove', e => { if (down && Math.hypot(e.clientX - down.x, e.clientY - down.y) > 4) down.far = true; if (drag && down?.far) pull(drag, e.clientX, e.clientY); });
    const up = e => { if (down && !down.far && e.button === 0 && e.type === 'pointerup') { if (drag?.t === 'parca') drag = null; else click(e.clientX, e.clientY); } else if (drag) { if (drag.t === 'parca') forge.thrown(drag); state(); } drag = down = null; orbit.enabled = true; };
    c.addEventListener('pointerup', up); c.addEventListener('pointercancel', up);
    c.addEventListener('dblclick', e => { const h = hit(e.clientX, e.clientY); if (h?.part && cur.parts.length > 1) only(cur.parts.some(p => p.faint) ? null : h.part); });
    c.addEventListener('wheel', () => { flight = null; }, { passive: true });
    addEventListener('keydown', e => { if (/INPUT|TEXTAREA/.test(document.activeElement?.tagName)) return; const k = e.key.toLowerCase(); if (k === 'delete') remove(cur); else if (k === 'escape') { only(null); mark = []; } else if (k === ' ') { e.preventDefault(); apart(cur?.apartTo > 0 ? 0 : 1); } });
  }
  function handBox() { const w = innerWidth, h = innerHeight, k = Math.max(w / 16, h / 9); return [(w - k * 16) / 2, (h - k * 9) / 2, k * 16, k * 9]; }
  function setHands(list) {
    const [bx, by, bw, bh] = handBox(), at = p => [bx + p[0] * bw, by + p[1] * bh]; hands = (list || []).map(h => ({ ...h, xy: at(h.pointer), pts: h.points.map(at) }));
    const held = hands.filter(h => h.pinch); for (const id of Object.keys(grips)) if (!held.some(h => h.id === id)) { if (grips[id]) { if (grips[id].t === 'parca') forge.thrown(grips[id]); state(); } delete grips[id]; }
    if (held.length < 2) two = null;
    document.querySelectorAll('.hot').forEach(e => e.classList.remove('hot'));
    for (const h of hands) { const e = document.elementFromPoint(...h.xy)?.closest('button,input,textarea'); if (e) e.classList.add('hot'); h.over = e || null; }
    if (held.length === 2 && !held.some(h => grips[h.id]?.ui)) {
      const [a, b] = held, d = Math.hypot(a.xy[0] - b.xy[0], a.xy[1] - b.xy[1]), ang = Math.atan2(b.xy[1] - a.xy[1], b.xy[0] - a.xy[0]);
      if (d < 30 || !cur) return;
      if (!two) { two = { d, ang, s: cur.scale, q: cur.spin.quaternion.clone(), a: cur.apartTo }; grips[a.id] = grips[b.id] = null; }
      if (tool === 'parca') { if (two.a === 0 && !two.ready) { two.ready = true; cur.pieces(); } cur.apart = cur.apartTo = clamp(two.a + (d / two.d - 1) * .8, 0, 1); $('explode').value = cur.apart * 100; }
      else { cur.scale = clamp(two.s * d / two.d, .15, 6); q1.setFromAxisAngle(cam.getWorldDirection(v1), ang - two.ang); cur.spin.quaternion.copy(two.q).premultiply(q1); }
      return;
    }
    for (const h of held) {
      if (h.down) { if (h.over) { grips[h.id] = { ui: h.over }; if (h.over.type !== 'range') h.over.click(); } else grips[h.id] = tool === 'olc' ? (click(...h.xy), null) : hold(...h.xy, tool); }
      const g = grips[h.id]; if (!g) continue;
      if (g.ui) { if (g.ui.type === 'range') { const r = g.ui.getBoundingClientRect(); g.ui.value = clamp((h.xy[0] - r.left) / r.width, 0, 1) * 100; g.ui.dispatchEvent(new Event('input', { bubbles: true })); } } else pull(g, ...h.xy);
    }
  }
  const BONES = [[0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10], [10, 11], [11, 12], [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [0, 17], [17, 18], [18, 19], [19, 20]];
  let drew = false; function drawHands() {
    const c = $('handview'), g = c.getContext('2d'); if (!hands.length && !drew) return; g.clearRect(0, 0, c.width, c.height); drew = hands.length > 0;
    for (const h of hands) { g.strokeStyle = col.ok; g.globalAlpha = .7; g.lineWidth = 2; g.beginPath(); for (const [a, b] of BONES) { g.moveTo(...h.pts[a]); g.lineTo(...h.pts[b]); } g.stroke(); g.globalAlpha = 1; g.fillStyle = h.pinch ? col.pri : col.ok; g.beginPath(); g.arc(...h.xy, h.pinch ? 9 : 6, 0, 7); g.fill(); if (h.pinch) { g.strokeStyle = col.pri; g.beginPath(); g.arc(...h.xy, 18, 0, 7); g.stroke(); } }
  }
  function fitFeed() { if (!feedTex) return; const s = innerWidth / innerHeight / (16 / 9); feedTex.repeat.set(Math.min(1, s), Math.min(1, 1 / s)); feedTex.offset.set((1 - feedTex.repeat.x) / 2, (1 - feedTex.repeat.y) / 2); }
  function frame(data) {                                                      // the camera picture behind the model; it never leaves this page
    if (!data) { feed = null; scene.background = room.back; scene.backgroundIntensity = 1; return; }
    const i = new Image(); i.onload = () => { if (!feedTex) { feedTex = new T.Texture(i); feedTex.colorSpace = T.SRGBColorSpace; } feedTex.image = i; feedTex.needsUpdate = true; wake(); if (!feed) { feed = true; scene.background = feedTex; scene.backgroundIntensity = .42; fitFeed(); } }; i.src = data;
  }

  // ── labels ────────────────────────────────────────────────────────────────
  const labs = []; function label(i) { return labs[i] ||= $('labels').appendChild(Object.assign(document.createElement('div'), { className: 'lab' })); }
  function drawLabels() {
    const w = innerWidth, h = innerHeight, svg = []; let n = 0;
    const flat = v => { v.project(cam); return v.z > 1 ? null : [(v.x + 1) / 2 * w, (1 - v.y) / 2 * h]; };
    if (cur && !cur.live) {
      const mid = p => { v1.copy(p.mid); return flat(p.holder.localToWorld(v1)); };
      let show = cur.names && cur.apart > .55 ? cur.parts.filter(p => !p.hidden && !p.faint && !/^Parça \d+$/.test(p.name)).sort((a, b) => b.vol - a.vol).slice(0, 14) : cur.lit ? [...cur.lit].slice(0, 9) : []; if (cur.pick && !cur.pick.hidden && !show.includes(cur.pick)) show = [...show, cur.pick]; if (cur.tag && !show.includes(cur.tag)) show = [...show, cur.tag];
      const c = flat(cur.root.getWorldPosition(v2)) || [w / 2, h / 2], L = [], Rr = []; for (const p of show) { const a = mid(p); if (a && a[0] > 0 && a[0] < w && a[1] > 0 && a[1] < h) (a[0] < c[0] ? L : Rr).push({ p, a }); }
      const wide = $('parts').hidden ? 20 : $('parts').offsetWidth + 34, left = w > 1100 ? (sheetW() ? sheetW() + 30 : 60) : 0;
      const lay = (list, right) => { list.sort((a, b) => a.a[1] - b.a[1]); const gap = 30, y0 = 110, y1 = h - 120; let y = y0; list.forEach((o, i) => { o.y = Math.max(y, Math.min(o.a[1], y1 - (list.length - 1 - i) * gap)); y = o.y + (o.p === cur.pick && o.p.info ? 62 : gap); }); const edge = right ? w - wide - 195 : left + 195;
        for (const o of list) { const e = label(n++), on = o.p === cur.pick; e.className = 'lab' + (right ? '' : ' r') + (on ? ' on' : ''); e.style.left = edge + 'px'; e.style.top = o.y - 12 + 'px'; const t = o.p.name + (on ? '|' + o.p.info : ''); if (e.dataset.t !== t) { e.dataset.t = t; e.textContent = o.p.name; if (on && o.p.info) e.appendChild(Object.assign(document.createElement('small'), { textContent: o.p.info })); } const k = right ? -5 : 5; svg.push(`<path d="M${o.a[0].toFixed(1)} ${o.a[1].toFixed(1)}L${(edge + k * 5).toFixed(1)} ${o.y.toFixed(1)}H${(edge + k * .2).toFixed(1)}"/><circle cx="${o.a[0].toFixed(1)}" cy="${o.a[1].toFixed(1)}" r="2.6"/>`); } };
      lay(L, false); lay(Rr, true);
    }
    if (mark.length && cur) { const p = mark.map(m => flat(m.p.localToWorld(v1.copy(m.at)))); if (p.every(Boolean)) { p.forEach(a => svg.push(`<circle cx="${a[0]}" cy="${a[1]}" r="4"/>`)); if (p[1]) { svg.push(`<path class="m" d="M${p[0]}L${p[1]}"/>`); const e = label(n++), d = distance(); e.className = 'lab m'; e.style.left = (p[0][0] + p[1][0]) / 2 + 'px'; e.style.top = (p[0][1] + p[1][1]) / 2 + 'px'; if (e.dataset.t !== d.text) { e.dataset.t = d.text; e.textContent = d.text; } } } }
    if (dims && cur && !cur.live && cur.apart < .02) {                         // width, height and depth, as on a drawing
      const b = cur.box, o = cur.size, off = Math.max(o.x, o.y, o.z) * .07, P = (x, y, z) => flat(cur.fit.localToWorld(new T.Vector3(x, y, z)));
      const say3 = k => cur.meters ? long(o[k] * cur.meters) : tr(o[k], 2) + ' birim', A = b.min, B = b.max;
      for (const [k, a, z] of [['x', [A.x, A.y, B.z + off], [B.x, A.y, B.z + off]], ['z', [B.x + off, A.y, A.z], [B.x + off, A.y, B.z]], ['y', [B.x + off, A.y, B.z + off], [B.x + off, B.y, B.z + off]]]) {
        const p = P(...a), q = P(...z); if (!p || !q) continue; const L = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1, u = [-(q[1] - p[1]) / L * 5, (q[0] - p[0]) / L * 5];
        svg.push(`<path class="d" d="M${p}L${q}M${p[0] - u[0]} ${p[1] - u[1]}L${p[0] + u[0]} ${p[1] + u[1]}M${q[0] - u[0]} ${q[1] - u[1]}L${q[0] + u[0]} ${q[1] + u[1]}"/>`);
        const e = label(n++), t = say3(k); e.className = 'lab d'; e.style.left = (p[0] + q[0]) / 2 + 'px'; e.style.top = (p[1] + q[1]) / 2 + 'px'; if (e.dataset.t !== t) { e.dataset.t = t; e.textContent = t; }
      }
    }
    for (let i = n; i < labs.length; i++) labs[i].className = 'lab gone'; for (let i = 0; i < labs.length; i++) labs[i].style.display = i < n ? '' : 'none';
    const s = svg.join(''); if (s !== drawLabels.s) $('wires').innerHTML = drawLabels.s = s;
  }

  // ── lists and buttons ─────────────────────────────────────────────────────
  const TR = { steel: 'Çelik', dark_steel: 'Koyu çelik', iron: 'Demir', aluminium: 'Alüminyum', chrome: 'Krom', copper: 'Bakır', brass: 'Pirinç', gold: 'Altın', titanium: 'Titanyum', black: 'Siyah', white: 'Beyaz', plastic: 'Plastik', rubber: 'Lastik', paint_red: 'Kırmızı boya', paint_blue: 'Mavi boya', glass: 'Cam', dark_glass: 'Koyu cam', water: 'Su', wood: 'Ahşap', light_wood: 'Açık ahşap', concrete: 'Beton', plaster: 'Sıva', stone: 'Taş', brick: 'Tuğla', tile: 'Karo', grass: 'Çim', earth: 'Toprak', leather: 'Deri', fabric: 'Kumaş', bone: 'Kemik', muscle: 'Kas', skin: 'Ten', leaf: 'Yaprak', glow_blue: 'Mavi ışık', glow_orange: 'Turuncu ışık', glow_white: 'Beyaz ışık', glow_red: 'Kırmızı ışık', glow_green: 'Yeşil ışık' };
  function tuneUI() {                                                         // the part that is chosen, set by hand; only a drawing can be
    const p = cur?.ref ? cur.pick : null; $('tune').hidden = !p; if (!p) return;
    $('tname').textContent = p.name; ['tx', 'ty', 'tz'].forEach((id, i) => { if (document.activeElement !== $(id) || !p.tune) $(id).value = Math.round((p.fix?.scale[i] || 1) * (p.tune?.[i] || 1) * 100); });
    $('tcol').value = p.color || '#888888'; $('tmat').value = TR[p.mat] ? p.mat : ''; $('pin').hidden = !(p.pull.lengthSq() > 1e-6 && cur.apartTo === 0);
  }
  function tuneOn() {
    $('tmat').append(...[['', 'Özel'], ...Object.entries(TR)].map(([v, t]) => Object.assign(document.createElement('option'), { value: v, textContent: t })));
    const send = d => { if (cur?.ref && cur.pick) tell('adjust', { ref: cur.ref, part: cur.pick.name, ...d }); };
    ['tx', 'ty', 'tz'].forEach((id, i) => { let t; const go = () => { clearTimeout(t); const p = cur?.pick; if (!p?.tune) return; const s = [0, 1, 2].map(k => (p.fix?.scale[k] || 1) * p.tune[k]); send({ scale: s }); };
      $(id).addEventListener('input', () => { const p = cur?.pick; if (!p) return; p.tune ||= [1, 1, 1]; p.tune[i] = $(id).value / 100 / (p.fix?.scale[i] || 1); clearTimeout(t); t = setTimeout(go, 700); }); $(id).addEventListener('change', go); });
    $('tcol').addEventListener('change', () => send({ color: $('tcol').value })); $('tmat').addEventListener('change', () => $('tmat').value && send({ mat: $('tmat').value }));
  }
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const sheetW = () => ['guide', 'shop'].reduce((a, id) => a + ($(id).hidden ? 0 : $(id).offsetWidth), 0);
  function aside() { const w = innerWidth, off = cur && w > 900 ? ($('parts').offsetWidth - sheetW()) / 2 : 0; if (off) cam.setViewOffset(w, innerHeight, off * .8, 0, w, innerHeight); else cam.clearViewOffset(); }     // the model stands in the middle of the free part of the screen
  function lists() {
    dirtyList = false; forge.draw(); const ul = $('items'); ul.textContent = ''; if (items.length > 1) for (const it of items) { const li = el('li', it === cur ? 'on' : ''), b = el('button', 'n', it.title), x = el('button', 'x', '×'); b.onclick = () => choose(it); x.onclick = () => remove(it); x.setAttribute('aria-label', it.title + ' kalksın'); li.append(b, x); ul.append(li); }
    const box = $('parts'); box.hidden = !cur; aside(); if (!cur) { $('chg').hidden = $('undob').hidden = true; return; } $('ptitle').textContent = cur.title; $('pinfo').textContent = [cur.info, cur.parts.length > 1 ? cur.parts.length + ' parça' : ''].filter(Boolean).join(' · '); $('credit').textContent = cur.credit;
    const ol = $('plist'), top = ol.scrollTop; ol.textContent = ''; if (cur.parts.length > 1) for (const p of cur.parts) { const li = el('li', (p === cur.pick ? 'on ' : '') + (p.hidden ? 'off' : '')), b = el('button', 'n', p.name), e = el('button', 'e', p.hidden ? 'Göster' : 'Gizle'); b.onclick = () => pick(cur.pick === p ? null : p); b.ondblclick = () => only(p); e.onclick = () => { p.hidden = !p.hidden; cur.dress(); dirtyList = true; state(); }; li.append(b, e); ol.append(li); if (p === cur.pick) requestAnimationFrame(() => li.scrollIntoView({ block: 'nearest' })); } ol.scrollTop = top;
    tuneUI(); $('wise').hidden = !!cur.ref || !!cur.flat || !!cur.picture; $('findb').hidden = !!cur.wise || cur.parts.length > 12 && !cur.split; $('nameb').hidden = cur.parts.length < 2; $('againb').hidden = !cur.again; $('chg').hidden = !cur.ref; $('howb').hidden = !!cur.flat; $('outb').hidden = !cur.of; if (cur.of) $('outb').textContent = '‹ Bütününe dön: ' + cur.of.title; $('inb').hidden = !(cur.pick && (cur.ref || cur.key)) || !!cur.picture; if (cur.pick) $('inb').textContent = 'İçini aç: ' + cur.pick.name; $('undob').hidden = !(cur.ref && cur.undo); $('q').placeholder = cur.ref ? 'Ne getireyim ya da neyi değiştireyim?' : 'Masaya ne getireyim?'; $('runb').hidden = !cur.moves; $('runb').textContent = cur.running ? 'Durdur' : 'Çalıştır'; $('runb').setAttribute('aria-pressed', cur.running);
    const L = cur.look || look; document.querySelectorAll('[data-look]').forEach(b => b.setAttribute('aria-pressed', b.dataset.look === L));
  }
  function setTool(t) { tool = t; document.querySelectorAll('[data-tool]').forEach(b => b.setAttribute('aria-pressed', b.dataset.tool === t)); if (t !== 'olc') mark = []; else say('Ölçmek için modelin üstünde iki noktaya tıkla.'); if (t === 'parca') say('Bir parçayı tut ve çek. İki elinle çekersen model açılır.'); }
  function setLook(l) { look = l; items.forEach(i => { forge.cool(i); i.look = null; i.dress(); }); dirtyList = true; state(); }
  let sayT; function say(t) { $('say').textContent = t; $('say').style.opacity = 1; clearTimeout(sayT); sayT = setTimeout(() => $('say').style.opacity = 0, 2200 + t.length * 65); }
  function work(t) { $('work').hidden = !t; $('work').querySelector('span').textContent = t || ''; }
  function cards(id, list, act) { const b = $(id); b.textContent = ''; for (const d of list) { const x = el('button'); if (d.img) { const i = el('img'); i.src = d.img; i.alt = ''; x.append(i); } x.append(el('span', '', d.title)); x.title = d.title; if (d.on) x.setAttribute('aria-pressed', 'true'); x.onclick = () => act(d); b.append(x); } if (!list.length && id === 'own') b.append(el('p', 'empty', 'Henüz bir şey yok. Yukarıya ne istediğini yaz ya da FRIDAY’e söyle.')); }
  const OPEN = { on: 'Açık', sleep: 'Uyuyor, istekle uyanır', off: 'Şu an kapalı' };
  function engines(d) {                                                       // the free makers: what each is good at, and which one the user wants first
    const q = $('quality'), box = $('makers'), top = $('engines').scrollTop, press = (b, on) => b.setAttribute('aria-pressed', on); q.textContent = box.textContent = '';
    q.append(el('span', 'hint', 'Kalite')); for (const k of d.qualities) { const b = el('button', '', k.title); press(b, k.id === d.quality); b.onclick = () => { d.quality = k.id; tell('engine', { quality: k.id }); engines(d); }; q.append(b); }
    const use = id => { d.chosen = id; tell('engine', { id }); engines(d); };
    d.groups.forEach((g, i) => {
      box.append(el('h3', '', g.title)); if (!i) { const b = el('button', '', 'Sırayı FRIDAY seçsin'); press(b, !d.chosen); b.onclick = () => use(''); box.append(b); }
      for (const e of g.list) {
        const m = el('div', 'maker'), row = el('div'); if (OPEN[e.state]) m.append(el('span', 'st ' + e.state, OPEN[e.state])); m.append(el('b', '', e.title), el('p', '', e.good)); if (e.small) m.append(el('small', '', e.small));
        if (e.pick) { const b = el('button', '', d.chosen === e.id ? 'Önce bu' : 'Önce bunu kullan'); press(b, d.chosen === e.id); b.onclick = () => use(e.id); row.append(b); } if (e.page) { const b = el('button', '', 'Sayfasını aç'); b.onclick = () => tell('page', { id: e.id }); row.append(b); }
        m.append(row); box.append(m);
      }
    }); $('engines').scrollTop = top;
  }

  // ── how it is made ────────────────────────────────────────────────────────
  let G = null, saved = [], gtab = 'steps', gshown = null; const gsteps = () => G ? G.stages.flatMap(s => s.steps) : [], mine = () => G && cur && (cur.ref === G.key || cur.key === G.key);
  function build(fresh) {                                                     // the model as far as it is built at this step: what comes now is lit and moves into place, what comes later is a ghost
    if (!cur) return; const on = mine() && !$('guide').hidden && gtab === 'steps' && !cur.live, all = gsteps();
    if (!on) { for (const it of items) if (it.lit) { it.lit = null; it.parts.forEach(p => p.faint = false); it.dress(); dirtyList = true; } return; }
    const first = new Map(); all.forEach((s, i) => s.parts.forEach(n => first.has(n) || first.set(n, i + 1))); const now = new Set(all[G.now - 1]?.parts || []);
    cur.lit = new Set(); cur.pick = null;
    for (const p of cur.parts) { const at = first.get(p.name) || all.length, here = now.has(p.name); p.hidden = false; p.faint = !here && at > G.now; if (here) { cur.lit.add(p); if (fresh && at === G.now) { p.pull.copy(p.out).multiplyScalar(.9); tween(p.pull); } } }
    if (cur.apartTo) apart(0); cur.dress(); dirtyList = true;
  }
  function guide(d, others, show) {
    G = d; saved = others || []; if (show) { document.querySelectorAll('.sheet').forEach(x => x.hidden = x.id !== 'guide'); gtab = 'steps'; }
    const id = d ? d.key + '/' + d.now : ''; const fresh = id !== gshown; gshown = id; if ($('guide').hidden) return; drawGuide(fresh); build(fresh); aside();
  }
  function drawGuide(fresh) {
    const box = $('gbody'), top = box.scrollTop, all = gsteps(), send = (o, d) => tell('guide', { do: o, ...d }), button = (t, f, c) => { const b = el('button', c || '', t); b.onclick = f; return b; }; box.textContent = '';
    $('gtitle').textContent = G ? G.title + ' nasıl yapılır' : 'Yol haritası'; $('gq').placeholder = G ? '3D yazıcım yok, daha ucuz olsun…' : 'Neyi yapmak istiyorsun? Örnek: masa lambası'; $('ggo').textContent = G ? 'Yeniden planla' : 'Çıkar';
    if (!G) {
      box.append(el('p', 'hint', cur ? `Masada “${cur.title}” var. Parçalarını, malzemelerini ve adım adım yapılışını çıkarabilirim.` : 'Yapmak istediğin şeyi yaz. Önce masaya çizilir, sonra malzemeleri ve adımları çıkar.')); if (cur && !cur.flat) box.append(button('Bunu nasıl yaparım?', () => send('howto'), 'go'));
      if (saved.length) box.append(el('h3', '', 'Daha önce çıkarılanlar')); for (const g of saved) { const b = button('', () => send('open', { key: g.key }), 'gs'), t = el('span', '', g.title + ' '); t.append(el('small', '', `${g.done}/${g.steps} adım bitti`)); b.append(t); box.append(b); } return;
    }
    const bar = el('div'); bar.id = 'gbar'; bar.append(el('i')); bar.firstChild.style.width = 100 * G.done.length / (all.length || 1) + '%'; box.append(bar, el('p', 'hint', `${all.length} adımdan ${G.done.length} tanesi bitti` + (G.time ? ` · toplam süre: ${G.time}` : '')));
    const tabs = el('div'), miss = l => l.filter(x => !G.have.includes(x.name)).length; tabs.id = 'gtabs'; for (const [k, t] of [['steps', 'Adımlar'], ['stuff', `Malzeme (${miss(G.materials)})`], ['tools', `Alet (${miss(G.tools)})`], ['about', 'Genel']]) { const b = button(t, () => { gtab = k; drawGuide(); $('gbody').scrollTop = 0; build(false); }); b.setAttribute('aria-pressed', k === gtab); tabs.append(b); } box.append(tabs);
    if (gtab === 'stuff' || gtab === 'tools') {
      box.append(el('p', 'hint', gtab === 'stuff' ? 'Elinde olanı işaretle. Fiyat yazmaz, çünkü doğrulanmış değildir.' : 'Elinde olanı işaretle.'));
      for (const m of gtab === 'stuff' ? G.materials : G.tools) { const have = G.have.includes(m.name), r = el('label', 'gi' + (have ? ' have' : '')), c = el('input'); c.type = 'checkbox'; c.checked = have; c.onchange = () => send('have', { item: m.name, on: c.checked }); r.append(c, el('b', '', m.name + (m.qty ? ' · ' + m.qty : '')), m.search ? button('Ara', e => { e.preventDefault(); send('search', { item: m.name }); }) : el('span')); const t = [m.spec, m.for, m.instead ? 'Yoksa: ' + m.instead : ''].filter(Boolean).join(' · '); if (t) r.append(el('p', '', t)); box.append(r); }
    } else if (gtab === 'about') {
      for (const [t, v] of [['Sonunda ne olacak', G.result], ['Gerçekçi olalım', G.truth], ['Yapım yolu', G.way], ['Düzey', G.skill]]) if (v) box.append(el('h3', '', t), el('p', '', v)); if (G.care.length) { box.append(el('h3', '', 'Dikkat')); for (const c of G.care) box.append(el('p', '', c)); }
      box.append(button('Yazdırılacak sayfa yap', () => send('print'))); box.append(el('p', 'hint', 'Bu yol haritasını yapay zekâ yazdı. Kesmeden, bağlamadan ve satın almadan önce ölçü ve değerleri kontrol et.'));
    } else {
      const n = G.now, s = all[n - 1], card = el('div'); card.id = 'gnow'; let i = 0;
      if (s) {
        const st = G.stages.find(x => x.steps.includes(s)); card.append(el('small', '', `${st.title} · adım ${n}/${all.length}` + (s.time ? ' · ' + s.time : '')), el('h3', '', s.title)); const ol = el('ol'); for (const t of s.more.length ? s.more : s.do) ol.append(el('li', '', t)); card.append(ol);
        const dl = el('dl'); for (const [t, v, c] of [['Malzeme', s.uses.join(', ')], ['Alet', s.tools.join(', ')], ['Dikkat', s.care, 'w'], ['Kontrol', s.check]]) if (v) dl.append(el('dt', c || '', t), el('dd', c || '', v)); card.append(dl);
        const row = el('div'); row.append(G.done.includes(n) ? button('Bitmedi olarak işaretle', () => send('undo', { n })) : button('Bitti, sonraki', () => send('done', { n }), 'go')); if (n > 1) row.append(button('Önceki', () => send('go', { n: n - 1 }))); if (n < all.length) row.append(button('Atla', () => send('go', { n: n + 1 }))); if (!s.more.length) row.append(button('Daha ayrıntılı anlat', () => send('detail', { n }))); if (s.watch) row.append(button('Videosunu ara', () => send('watch', { n }))); card.append(row); box.append(card);
      }
      for (const st of G.stages) {
        box.append(el('h3', '', st.title + (st.time ? ' · ' + st.time : ''))); if (!st.steps.length) { box.append(el('p', 'hint', 'Bu aşamanın adımları gelmedi.'), button('Yeniden yaz', () => send('fill'))); }
        for (const x of st.steps) { const k = ++i, done = G.done.includes(k), b = button('', () => { send('go', { n: k }); $('gbody').scrollTop = 0; }, 'gs' + (done ? ' done' : '') + (k === n ? ' on' : '')); b.append(el('i', '', done ? '✓' : k), el('span', '', x.title)); if (k === n) b.setAttribute('aria-current', 'step'); box.append(b); }
      }
    }
    box.scrollTop = fresh ? 0 : top;
  }
  let st = 0; function state() { wake(); clearTimeout(st); st = setTimeout(() => tell('state', { state: report() }), 60); }
  function report() { return { ref: cur?.ref || '', key: cur?.key || '', drawn: !!cur?.ref, tested: Object.entries(cur?.tested || {}).filter(([k]) => k !== 'weight').map(x => x[1]).join(' '), weight: cur?.weigh?.kg || 0, picture: cur?.picture || '', items: items.map(i => i.title), current: cur?.title || '', info: cur?.info || '', parts: cur ? cur.parts.slice(0, MOST_PARTS * 2).map(p => p.name) : [], hidden: cur ? cur.parts.filter(p => p.hidden).map(p => p.name) : [], picked: cur?.pick?.name || '', picked_info: cur?.pick?.info || '', of: cur?.of || null, size_m: cur?.meters ? cur.meters * Math.max(cur.size.x, cur.size.y, cur.size.z) : 0, apart: cur ? Math.round(cur.apartTo * 100) : 0, look: cur?.look || look, cut: cut.on ? cut.axis : '', running: !!cur?.running, moves: !!cur?.moves, measured: distance()?.text || '', size: cur && cur.meters ? ['x', 'y', 'z'].map(a => long(cur.size[a] * cur.meters)).join(' × ') : '' }; }
  let dims = false; function setDims(on) { dims = on; $('dimb').setAttribute('aria-pressed', on); if (on && cur && !cur.meters) say('Gerçek ölçüsü bilinmiyor. “Bu 4,5 metre” dersen metre olarak yazarım.'); }
  function buttons() {
    tuneOn();
    document.addEventListener('click', e => {
      const b = e.target.closest('button'); if (!b) return; const d = b.dataset;
      if (d.tool) setTool(d.tool); else if (d.look) setLook(d.look); else if (d.axis) setCut(true, d.axis);
      else if (d.open) { const s = $(d.open), was = s.hidden; document.querySelectorAll('.sheet').forEach(x => x.hidden = true); s.hidden = !was; if (d.open === 'guide' && was) drawGuide(); if (d.open === 'shop' && was) forge.draw(); build(false); aside(); if ((d.open === 'shelf' || d.open === 'engines') && was) tell(d.open, {}); } else if (d.close) { $(d.close).hidden = true; build(false); aside(); }
      else if (d.act === 'howto') { tell('guide', { do: 'howto' }); } else if (d.act === 'inside') { if (cur?.pick) tell('inside', { part: cur.pick.name }); } else if (d.act === 'outside') tell('outside', {});
      else if (d.act === 'apart') apart(1); else if (d.act === 'together') apart(0); else if (d.act === 'cut') setCut(!cut.on); else if (d.act === 'run') { cur?.run(!cur.running); dirtyList = true; state(); }
      else if (d.act === 'turn') { turning = !turning; b.setAttribute('aria-pressed', turning); } else if (d.act === 'reset') run({ do: 'reset' }); else if (d.act === 'shot') tell('shot', { data: photo() }); else if (d.act === 'file') tell('file', {}); else if (d.act === 'save') tell('save', {}); else if (d.act === 'find') tell('find_parts', {}); else if (d.act === 'nameb') tell('name_parts', {}); else if (d.act === 'again') tell('again', {}); else if (d.act === 'dress') { tell('dress', { q: $('q').value.trim() }); if ($('q').value.trim()) $('q').value = ''; else $('q').focus(); } else if (d.act === 'dims') setDims(!dims); else if (d.act === 'pin') { const p = cur?.pick; if (p) tell('adjust', { ref: cur.ref, part: p.name, shift: p.pull.toArray() }); } else if (d.act === 'undo') tell('undo', {}); else if (d.act === 'change') { const t = $('q').value.trim(); if (t) { tell('change', { q: t }); $('q').value = ''; } else { $('q').focus(); say('Neyi değiştireceğimi yaz: “kanatları daha büyük olsun” gibi.'); } }
    });
    $('explode').addEventListener('input', e => { if (!cur) return; const t = e.target.value / 100; if (t > 0) cur.pieces(); cur.apart = cur.apartTo = t; if (!t) cur.parts.forEach(p => tween(p.pull)); });
    $('explode').addEventListener('change', state); $('cut').addEventListener('input', e => { cut.at = e.target.value / 100; });
    $('ask').addEventListener('submit', e => { e.preventDefault(); const t = $('q').value.trim(); if (t) { tell('ask', { q: t }); $('q').value = ''; $('q').blur(); } });
    $('gask').addEventListener('submit', e => { e.preventDefault(); const t = $('gq').value.trim(); if (!t) { $('gq').focus(); return; } tell('guide', { do: G ? 'change' : 'make', q: t }); $('gq').value = ''; $('gq').blur(); });
    let nt; $('note').addEventListener('input', () => { clearTimeout(nt); nt = setTimeout(() => tell('note', { text: $('note').value }), 500); });
  }
  /* The same thing from four sides in one picture, and the parts that touch nothing: what FRIDAY checks its own drawing by. */
  function views() {
    forge.cool(cur);
    const it = cur, W = 640, H = 480, sheet = document.createElement('canvas'); sheet.width = W * 2; sheet.height = H * 2; const g = sheet.getContext('2d');
    const keep = { p: cam.position.clone(), q: cam.quaternion.clone(), v: cam.view && { ...cam.view }, L: it.look, k: it.pick, b: it.born }, others = items.filter(i => i !== it), wasCut = cut.on;
    it.look = 'real'; it.pick = null; cut.on = false; it.dress(); others.forEach(i => i.root.visible = false); table.visible = false; const back = scene.background, dim = scene.backgroundIntensity; bloom.enabled = false; scene.background = new T.Color('#5b6068'); scene.backgroundIntensity = 1; it.reveal.constant = 1e4; cam.clearViewOffset(); scene.updateMatrixWorld();
    const box = it.box3(), c = box.getCenter(new T.Vector3()), d = box.getSize(v1).length() / 2 / Math.sin(cam.fov * Math.PI / 360) * .86;
    [[.8, .55, 1], [1, .12, 0], [-.8, .45, -1], [.001, 1, .02]].forEach((a, i) => { cam.position.copy(c).addScaledVector(new T.Vector3(...a).normalize(), d); cam.lookAt(c); cam.updateMatrixWorld(); whole(); const s = R.domElement, k = Math.min(s.width / W, s.height / H); g.drawImage(s, (s.width - W * k) / 2, (s.height - H * k) / 2, W * k, H * k, i % 2 * W, (i >> 1) * H, W, H); });
    cam.position.copy(keep.p); cam.quaternion.copy(keep.q); table.visible = true; bloom.enabled = quality > 0; scene.background = back; scene.backgroundIntensity = dim; others.forEach(i => i.root.visible = true); it.look = keep.L; it.pick = keep.k; cut.on = wasCut; it.dress(); aside(); return sheet.toDataURL('image/jpeg', .88);
  }
  /* The parts pulled apart, each with its number, from the front and from behind: what they are named by. */
  function numbers() {
    forge.cool(cur);
    const it = cur, W = 900, H = 720, sheet = document.createElement('canvas'); sheet.width = W * 2; sheet.height = H; const g = sheet.getContext('2d'), now = performance.now();
    const keep = { p: cam.position.clone(), q: cam.quaternion.clone(), a: it.apart, t: it.apartTo, k: it.pick, L: it.look, b: it.born }, others = items.filter(i => i !== it), wasCut = cut.on, back = scene.background, dim = scene.backgroundIntensity;
    it.apart = it.apartTo = 1; it.born = -1e6; it.pick = null; it.look = it.bare ? 'clay' : 'real'; cut.on = false; it.dress(); for (let i = 0; i < 40; i++) it.step(now, .2);
    others.forEach(i => i.root.visible = false); table.visible = false; bloom.enabled = false; scene.background = new T.Color('#5b6068'); scene.backgroundIntensity = 1; cam.clearViewOffset(); scene.updateMatrixWorld(true);
    const box = it.box3(), c = box.getCenter(new T.Vector3()), d = box.getSize(v1).length() / 2 / Math.sin(cam.fov * Math.PI / 360) * .9;
    [[.8, .5, 1], [-.8, .5, -1]].forEach((a, i) => {
      cam.position.copy(c).addScaledVector(new T.Vector3(...a).normalize(), d); cam.lookAt(c); cam.updateMatrixWorld(); whole(); const s = R.domElement, k = Math.min(s.width / W, s.height / H), ox = (s.width - W * k) / 2, oy = (s.height - H * k) / 2; g.drawImage(s, ox, oy, W * k, H * k, i * W, 0, W, H);
      g.save(); g.beginPath(); g.rect(i * W, 0, W, H); g.clip(); g.font = '600 17px sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
      for (const p of [...it.parts].sort((a, b) => b.vol - a.vol).slice(0, 48)) { p.holder.localToWorld(v2.copy(p.mid)).project(cam); if (v2.z > 1) continue; const x = i * W + ((v2.x + 1) / 2 * s.width - ox) / k, y = ((1 - v2.y) / 2 * s.height - oy) / k; g.fillStyle = '#000'; g.beginPath(); g.arc(x, y, 13, 0, 7); g.fill(); g.fillStyle = '#ffe08a'; g.fillText(p.n, x, y + 1); }
      g.restore();
    });
    cam.position.copy(keep.p); cam.quaternion.copy(keep.q); table.visible = true; bloom.enabled = quality > 0; scene.background = back; scene.backgroundIntensity = dim; others.forEach(i => i.root.visible = true);
    it.apart = keep.a; it.apartTo = keep.t; it.pick = keep.k; it.look = keep.L; it.born = keep.b; cut.on = wasCut; it.dress(); for (let i = 0; i < 40; i++) it.step(now, .2); aside(); return sheet.toDataURL('image/jpeg', .9);
  }
  function loners() {
    const l = cur.parts.filter(p => p.box && !p.box.isEmpty()), near = Math.max(cur.size.x, cur.size.y, cur.size.z) * .012, up = l.map((_, i) => i), root = i => up[i] === i ? i : up[i] = root(up[i]);
    l.forEach((p, i) => { const b = p.box.clone().expandByScalar(near); for (let j = i + 1; j < l.length; j++) if (b.intersectsBox(l[j].box)) up[root(j)] = root(i); });
    const n = {}; l.forEach((_, i) => { n[root(i)] = (n[root(i)] || 0) + 1; }); const main = +Object.keys(n).sort((a, b) => n[b] - n[a])[0]; return l.filter((_, i) => root(i) !== main).map(p => p.name);
  }
  /* The thing as a file other programs open: whole, without what is hidden, in metres (STL: millimetres, standing on z). */
  let parcel = ''; async function pack(kind) {
    if (!cur) throw new Error(EMPTY); forge.cool(cur); if (kind === 'parts') return parcelled(forge.files().buffer); const k = cur.meters || 1, o = new T.Group(); o.name = cur.title; let raw;
    const bare = m => { const n = m.clone(); n.clippingPlanes = null; return n; }, was = cur.live;
    if (was) { was.traverse(m => { if (m.isMesh) m.material = m.userData.real; }); o.add(was); } else for (const p of cur.parts) { if (p.hidden) continue; const h = new T.Group(); h.name = p.name; for (const m of p.meshes) { const c = new T.Mesh(m.geometry, [m.userData.real].flat().map(bare)[0]); if (Array.isArray(m.userData.real)) c.material = m.userData.real.map(bare); c.matrixAutoUpdate = false; c.matrix.copy(m.matrixAutoUpdate ? new T.Matrix4().compose(m.position, m.quaternion, m.scale) : m.matrix); h.add(c); } o.add(h); }
    try {
      const top = new T.Group(); top.add(o); top.scale.setScalar(kind === 'stl' && cur.meters ? k * 1000 : k); if (kind === 'stl') top.rotation.x = Math.PI / 2; top.updateMatrixWorld(true);
      raw = kind === 'stl' ? new T.STLExporter().parse(top, { binary: true }).buffer : await new T.GLTFExporter().parseAsync(top, { binary: true, animations: cur.films || [], onlyVisible: false });
    } finally { if (was) { cur.fit.add(was); cur.dress(); } }
    return parcelled(raw);
  }
  function parcelled(raw) {
    const b = new Uint8Array(raw); let s = ''; for (let i = 0; i < b.length; i += 32766) s += btoa(String.fromCharCode.apply(null, b.subarray(i, i + 32766))); parcel = s; return s.length;
  }
  function photo() { whole(); return R.domElement.toDataURL('image/png'); }

  // ── what FRIDAY asks ──────────────────────────────────────────────────────
  const no = t => ({ ok: false, error: t }), yes = d => ({ ok: true, ...d }), EMPTY = 'Masada bir şey yok; önce ne getireceğimi söyle.';
  function run(c) {
    const need = () => { if (!cur) throw new Error(EMPTY); }, part = () => { need(); if (cur.live) { cur.open(); } const p = findPart(c.part); if (!p) throw new Error(c.part ? `“${c.part}” adında bir parça bulamadım. Parçalar: ${cur.parts.slice(0, 25).map(x => x.name).join(', ')}` : 'Önce bir parça seç ya da adını söyle.'); return p; };
    switch (c.do) {
      case 'state': return yes({ state: report() });
      case 'explode': { need(); const how = apart(c.amount === undefined ? 1 : c.amount); return how === 'one' ? no('Bu model tek parça; ayrılacak parçası yok. Kesit alınabilir.') : yes({ parts: cur.parts.map(p => p.name).slice(0, 40), invented: how === 'cut' }); }
      case 'assemble': need(); apart(0); return yes();
      case 'part': { const p = part(); pick(p); return yes({ part: p.name, info: p.info }); }
      case 'isolate': { const p = part(); only(p); return yes({ part: p.name, info: p.info }); }
      case 'pull': { const p = part(); pick(p); const d = p.out.lengthSq() ? p.out.clone() : new T.Vector3(0, cur.size.y * .6, 0); p.pull.copy(d.setLength(Math.max(d.length(), cur.size.length() * .45))); return yes({ part: p.name, info: p.info }); }
      case 'hide': { const p = part(), l = like(p); l.forEach(x => x.hidden = true); if (l.includes(cur.pick)) cur.pick = null; cur.dress(); dirtyList = true; state(); return yes({ part: p.name, count: l.length }); }
      case 'show_all': need(); only(null); return yes();
      case 'section': need(); setCut(c.on !== false, c.axis, c.at); return yes();
      case 'look': need(); setLook(c.look); return yes();
      case 'run': need(); if (c.on !== false && !cur.moves) return no('Bu modelin hareketli bir parçası yok.'); cur.run(c.on !== false); dirtyList = true; state(); return yes();
      case 'rotate': need(); q1.setFromAxisAngle(v1.set(c.axis === 'x' ? 1 : 0, !c.axis || c.axis === 'y' ? 1 : 0, c.axis === 'z' ? 1 : 0), (c.degrees ?? 90) * Math.PI / 180); cur.spin.quaternion.premultiply(q1); return yes();
      case 'turn': turning = c.on !== false; $('turnb').setAttribute('aria-pressed', turning); return yes();
      case 'scale': need(); cur.scale = clamp(cur.scale * (c.factor || 1.4), .15, 6); return yes();
      case 'size': need(); cur.meters = c.meters / Math.max(cur.size.x, cur.size.y, cur.size.z); state(); return yes({ size: report().size || ['x', 'y', 'z'].map(a => long(cur.size[a] * cur.meters)).join(' × ') });
      case 'choose': { const w = fold(c.name), i = items.find(x => fold(x.title).includes(w)) || items[parseInt(w) - 1]; if (!i) return no(`Masada “${c.name}” yok. Masadakiler: ${items.map(x => x.title).join(', ') || 'boş'}`); choose(i); home(); return yes({ title: i.title }); }
      case 'remove': { need(); const i = c.name ? items.find(x => fold(x.title).includes(fold(c.name))) : cur; if (!i) return no(`Masada “${c.name}” yok.`); const t = i.title; remove(i); return yes({ title: t }); }
      case 'clear': [...items].forEach(i => remove(i, true)); state(); return yes();
      case 'reset': need(); only(null); apart(0); setCut(false); cur.stop(); cur.scale = 1; cur.spin.quaternion.copy(cur.base); cur.moved = false; mark = []; turning = false; $('turnb').setAttribute('aria-pressed', false); arrange(); home(); return yes();
      case 'photo': need(); return yes({ data: photo() });
      case 'views': need(); return yes({ data: views(), loose: cur.parts.length > 1 ? loners() : [] });
      case 'numbers': need(); cur.pieces(); if (cur.parts.length < 2) return no('Bu model tek parça; önce gerçek parçalarını bulmak gerekir.'); return yes({ data: numbers(), count: cur.parts.length, bare: cur.bare });
      case 'names': { const it = items.find(i => i.key === c.key) || cur; if (!it) return no(EMPTY); it.known = { count: c.count, list: c.list }; it.call(); it.dress(); dirtyList = true; state(); return yes({ parts: it.parts.map(p => p.name) }); }
      case 'engines': document.querySelectorAll('.sheet').forEach(x => x.hidden = x.id !== 'engines'); return yes();
      case 'fabricate': need(); if (c.on === false) { forge.stop(); return yes(); } sheet('shop'); return yes(forge.raise());
      case 'dims': need(); setDims(c.on !== false); return yes({ size: report().size });
    }
    return no('Bilinmeyen masa işlemi.');
  }
  const sheet = id => { document.querySelectorAll('.sheet').forEach(x => x.hidden = x.id !== id); forge.draw(); aside(); };
  const MSG = e => /[ğüşöçıİ]|masa|model/i.test(e?.message || '') ? e.message : 'Model açılamadı (' + (e?.message || e) + ')';
  window.holo = {
    cmd(c) { try { return run(c); } catch (e) { return no(MSG(e)); } },
    add(d, token) { work('Masaya konuyor…'); add(d).then(r => { work(''); tell('added', { token, ...r, state: report() }); if (r.removed) say(`Yer açmak için “${r.removed}” kaldırıldı.`); }).catch(e => { work(''); tell('added', { token, error: MSG(e) }); }); },
    test(o, token) { Promise.resolve().then(() => { if (!cur) throw new Error(EMPTY); let p = null; if (o.part) { p = findPart(o.part); if (!p) throw new Error(`“${o.part}” adında bir parça bulamadım.`); } return forge.test({ ...o, part: p }); }).then(text => tell('tested', { token, text })).catch(e => { work(''); tell('tested', { token, error: MSG(e) }); }); },
    marks(l) { forge.marks(l); }, hands: setHands, frame, paint, engines, guide, say, work, tool: setTool,
    shelf(d) { cards('ready', d.ready || [], x => tell('ready', { key: x.key })); cards('own', d.own || [], x => tell('own', { key: x.key })); },
    others(list) { $('others').hidden = !list?.length; $('others').textContent = ''; (list || []).forEach((d, i) => { const b = el('button'); if (d.img) { const m = el('img'); m.src = d.img; m.alt = ''; b.append(m); } else b.append(el('span', '', d.title)); b.title = d.title + (d.by ? ' · ' + d.by : ''); b.setAttribute('aria-label', d.title); b.setAttribute('aria-pressed', !!d.on); b.onclick = () => tell('other', { n: i }); $('others').append(b); }); },
    pack(kind, token) { work('Dosya hazırlanıyor…'); pack(kind).then(n => { work(''); tell('packed', { token, n }); }).catch(e => { work(''); tell('packed', { token, error: MSG(e) }); }); },
    piece(from, n) { const s = parcel.slice(from, from + n); if (from + n >= parcel.length) parcel = ''; return s; },
    note(t, locked) { $('note').value = t; $('note').readOnly = !!locked; },
    light() { if (quality) lighter(0); },                         // drawn without the graphics card
    active(on) { if (active === on) return; active = on; if (on) wake(); },
    still(t) { active = false; const now = performance.now() + (t || 0); for (const i of items) i.born -= 1e5; for (let k = 0; k < 160; k++) tick(now + k * 50, .05); whole(); drawLabels(); lists(); },   // the state a second later, drawn once (tests)
    get debug() { return { items, cur, cam, scene, R, orbit, quality, asleep: !going }; }
  };
  for (const [k, d] of Object.entries(Object.getOwnPropertyDescriptors(holo))) if (typeof d.value === 'function' && k !== 'still' && k !== 'piece') holo[k] = (...a) => { const r = d.value(...a); wake(); return r; };      // whatever FRIDAY asks is seen

  // ── time ──────────────────────────────────────────────────────────────────
  function tick(now, dt) {
    if (flight) { flight.t += dt / 1.1; const k = ease(Math.min(1, flight.t)); cam.position.lerpVectors(flight.from, flight.to, k); orbit.target.lerpVectors(flight.a, flight.b, k); if (flight.t >= 1) flight = null; }
    if (turning && cur && !drag) { q1.setFromAxisAngle(v1.set(0, 1, 0), dt * .5); cur.spin.quaternion.premultiply(q1); }
    for (const v of tweens) { v.multiplyScalar(Math.exp(-dt * 6)); if (v.lengthSq() < 1e-10) { v.set(0, 0, 0); tweens.delete(v); } }
    forge.tick(now, dt); let rise = 0; for (const it of items) rise = Math.max(rise, it.step(now, dt)); placeCut();
    beam.material.uniforms.k.value = .05 + (rise ? .1 : 0); for (const g of ghosts) g.uniforms.time.value = now / 1000 % 1000;
    if (orbit.update()) wake(true);
  }
  function lighter(q) { quality = q; slow = 0; bloom.enabled = q > 0; sun.shadow.mapSize.setScalar(q ? 1024 : 512); sun.shadow.map?.dispose(); sun.shadow.map = null; size(); }
  /* A picture is drawn only while something moves (28.12.2026's rule for FRIDAY's own window; the table broke it: without a graphics card
     it gave the whole computer to a table nobody touched, for one picture a second). wake(): something changed; wake(true): only the eye
     moves, so the shadows stay. Without the card what moves is coarse, and it is drawn once more, sharp, when it stands. */
  let awake = 0, stir = 0, going = false, cost = 0;
  function wake(eye) { const t = performance.now() + 900; awake = Math.max(awake, t); if (!eye) stir = Math.max(stir, t); if (!going && active && composer && forge) { going = true; last = 0; requestAnimationFrame(loop); } }
  const lively = now => !!(flight || turning || tweens.size || drag || forge.moving || items.some(i => i.running || i.apart !== i.apartTo || now - i.born < 1700));
  function loop(now) {
    if (!active) { going = false; return; } if (last && now - last < 13) { requestAnimationFrame(loop); return; }                       // a 144 Hz screen does not need 144 pictures
    const raw = last ? (now - last) / 1000 : .016, dt = Math.min(raw, quality ? .05 : .12); last = now; tick(now, dt); if (lively(now)) { stir = Math.max(stir, now + 250); awake = Math.max(awake, now + 250); }
    const on = now < awake; if (on !== moving) { moving = on; if (!quality) points(); }
    if (on && !quality) { R.setRenderTarget(null); R.render(scene, cam); } else if (on) { R.shadowMap.needsUpdate = now < stir; composer.render(); } else whole();
    drawLabels(); drawHands(); if (dirtyList) lists();
    if (raw < 1) slow = slow * .96 + (raw > (quality > 1 ? .026 : .042) ? 1 : 0) * .04; if (slow > .75 && quality > 0) lighter(quality - 1);     // a weak graphics card gets a lighter picture instead of a slow one
    else if (!quality && on && raw !== .016) { cost = cost ? cost * .7 + raw * .3 : raw; const want = clamp(coarse * Math.sqrt(.045 / cost), .4, .85); if (Math.abs(want - coarse) > .08) { coarse = want; cost = 0; points(); } }
    if (on) requestAnimationFrame(loop); else going = false;
  }
  function card() {                                                           // is there a graphics card behind this page at all?
    const g = R.getContext(), x = g.getExtension('WEBGL_debug_renderer_info'), name = String(x ? g.getParameter(x.UNMASKED_RENDERER_WEBGL) : ''); return { card: name, none: /swiftshader|llvmpipe|softpipe|warp|basic render/i.test(name) };
  }
  const shop = () => holoForge({ cur: () => cur, items: () => items, look: () => look, col: () => col, scene: () => scene, EMPTY, say, work, tell, el, long, tr, apart, state, dirty() { dirtyList = true; wake(); }, open(id) { if ($(id).hidden) sheet(id); }, wide(k) { home(); if (flight) { const d = flight.to.clone().sub(flight.b).multiplyScalar(k); flight.to.copy(flight.b).add(d); } }, closeGuide() { if (!$('guide').hidden) { $('guide').hidden = true; build(false); aside(); } }, size(m) { run({ do: 'size', meters: m }); } });
  try { room(); forge = shop(); mouse(); buttons(); const has = card(); if (has.none) lighter(0);
    for (const n of ['pointerdown', 'pointermove', 'wheel', 'keydown', 'input', 'click']) addEventListener(n, e => { if (n !== 'pointermove' || e.buttons) wake(n === 'wheel' || !drag && e.target === R.domElement); }, { capture: true, passive: true });
    wake(); tell('ready', { looks: window.HOLO_LOOKS, ...has }); }
  catch (e) { tell('broken', { text: String(e?.message || e) }); }
})();

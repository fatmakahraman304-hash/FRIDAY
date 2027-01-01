/* How strong is the thing on the table? Its solids are cut into small cubes and the forces are really worked out (finite elements,
   eight-node cubes with incompatible modes, so that thin plates bend as they should). No drawing and no page in here:
   tests/holo_strength.test.js checks the answers against the formulas of a textbook.

     holoStrength.fill(meshes, n)        solids → a grid of cubes: how full each is, of which part, of what
     holoStrength.solve(grid, ...)       forces → how far every corner moves
     holoStrength.stress(...)            → how near every cube is to breaking                                            */
(function (root) {
  'use strict';
  // density kg/m³, stiffness Pa, what it bears Pa (pulled, pressed); brit: breaks without bending first. Ordinary sorts of each.
  const metal = (d, E, y) => ({ d, E, t: y, c: y }), brit = (d, E, t, c) => ({ d, E, t, c, brit: true });
  const STEEL = metal(7850, 200e9, 250e6), ABS = metal(1050, 2.2e9, 40e6);
  const MATTER = {
    steel: STEEL, dark_steel: STEEL, chrome: STEEL, paint_red: STEEL, paint_blue: STEEL, iron: brit(7200, 110e9, 150e6, 570e6), aluminium: metal(2700, 69e9, 240e6), copper: metal(8960, 117e9, 70e6),
    brass: metal(8500, 100e9, 150e6), gold: metal(19300, 78e9, 120e6), titanium: metal(4430, 114e9, 830e6), black: ABS, white: ABS, plastic: ABS, rubber: metal(1100, 1e7, 10e6), glass: brit(2500, 70e9, 40e6, 800e6), dark_glass: brit(2500, 70e9, 40e6, 800e6),
    water: metal(1000, 1e6, 1e12), wood: metal(650, 11e9, 40e6), light_wood: metal(480, 9e9, 30e6), concrete: brit(2400, 30e9, 2.5e6, 25e6), plaster: brit(1200, 3e9, 2e6, 8e6), stone: brit(2650, 50e9, 8e6, 100e6), brick: brit(1900, 15e9, 2e6, 15e6), tile: brit(2200, 50e9, 25e6, 200e6),
    grass: brit(1500, 5e7, 2e4, 2e5), earth: brit(1700, 5e7, 2e4, 2e5), leather: metal(900, 1e8, 20e6), fabric: metal(300, 1e8, 20e6), bone: brit(1900, 17e9, 120e6, 170e6), muscle: metal(1060, 1e6, 3e5), skin: metal(1060, 1e6, 3e6), leaf: metal(700, 1e8, 5e6)
  };
  const matter = name => MATTER[name] || ABS;                                  // what glows is a lamp: its housing is plastic

  // ── solids → cubes ────────────────────────────────────────────────────────
  /* meshes: [{pos: Float32Array, idx: array or null, runs: [[triangles, sign], ...], part: number, mat: name}] in the model's own units.
     Lines are sent up through every cube and the surfaces they cross are counted: between going in and coming out it is solid. */
  const SUB = 4;
  function fill(meshes, n) {
    const lo = [1e99, 1e99, 1e99], hi = [-1e99, -1e99, -1e99];
    for (const m of meshes) for (let i = 0; i < m.pos.length; i++) { const k = i % 3, v = m.pos[i]; if (v < lo[k]) lo[k] = v; if (v > hi[k]) hi[k] = v; }
    const big = Math.max(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]), h = big / n, N = [0, 1, 2].map(k => Math.max(1, Math.ceil((hi[k] - lo[k]) / h - 1e-6)));
    const org = [0, 2].map(k => (lo[k] + hi[k]) / 2 - N[k] * h / 2), o = [org[0], lo[1], org[1]], [nx, ny, nz] = N, cells = nx * ny * nz, s = h / SUB, one = 1 / (SUB * SUB * h);
    const g = { nx, ny, nz, h, o, full: new Float32Array(cells), stiff: new Float64Array(cells), mass: new Float64Array(cells), part: new Int16Array(cells).fill(-1), mat: [], most: new Float32Array(cells), vol: {} };
    g.names = []; g.of = new Int16Array(cells).fill(-1); const W = nx * SUB, D = nz * SUB;
    for (const m of meshes) {
      const lines = new Map(), P = m.pos, tris = (m.idx ? m.idx.length : P.length / 3) / 3, V = (t, j) => (m.idx ? m.idx[t * 3 + j] : t * 3 + j) * 3; let run = 0, left = m.runs ? m.runs[0][0] : 1e99, sign = m.runs ? m.runs[0][1] : 1;
      for (let t = 0; t < tris; t++) {
        while (left <= 0 && m.runs[run + 1]) { run++; left = m.runs[run][0]; sign = m.runs[run][1]; } left--;
        const a = V(t, 0), b = V(t, 1), c = V(t, 2), ax = (P[a] - o[0]) / s - .5137, az = (P[a + 2] - o[2]) / s - .4871, bx = (P[b] - o[0]) / s - .5137, bz = (P[b + 2] - o[2]) / s - .4871, cx = (P[c] - o[0]) / s - .5137, cz = (P[c + 2] - o[2]) / s - .4871;
        const det = (bx - ax) * (cz - az) - (cx - ax) * (bz - az); if (Math.abs(det) < 1e-12) continue;
        const x0 = Math.max(0, Math.ceil(Math.min(ax, bx, cx))), x1 = Math.min(W - 1, Math.floor(Math.max(ax, bx, cx))), z0 = Math.max(0, Math.ceil(Math.min(az, bz, cz))), z1 = Math.min(D - 1, Math.floor(Math.max(az, bz, cz)));
        for (let x = x0; x <= x1; x++) for (let z = z0; z <= z1; z++) {
          const u = ((x - ax) * (cz - az) - (cx - ax) * (z - az)) / det, v = ((bx - ax) * (z - az) - (x - ax) * (bz - az)) / det; if (u < 0 || v < 0 || u + v > 1) continue;
          const y = P[a + 1] + u * (P[b + 1] - P[a + 1]) + v * (P[c + 1] - P[a + 1]), k = x * D + z; lines.has(k) || lines.set(k, []); lines.get(k).push([y, (det > 0 ? 1 : -1) * sign]);     // det > 0: the face looks down, so a line going up goes in
        }
      }
      const q = matter(m.mat), own = new Map(); let solid = 0;
      for (const [k, l] of lines) {
        l.sort((a, b) => a[0] - b[0]); let w = 0, from = 0; const cx = Math.floor(Math.floor(k / D) / SUB), cz = Math.floor(k % D / SUB); if (l.reduce((t, x) => t + x[1], 0)) continue;    // not closed here
        for (const [y, d] of l) {
          const was = w; w += d; if (was === 0) { from = y; continue; } if (w !== 0) continue;
          solid += y - from; for (let j = Math.max(0, Math.floor((from - o[1]) / h)); j < ny; j++) { const a = Math.max(from, o[1] + j * h), b = Math.min(y, o[1] + (j + 1) * h); if (b <= a) { if (a >= y) break; continue; } const c = (cx * ny + j) * nz + cz; own.set(c, (own.get(c) || 0) + (b - a) * one); }
        }
      }
      solid *= s * s; const part = g.vol[m.part] ||= []; part.push([solid, m.mat]); let name = g.names.indexOf(m.mat); if (name < 0) name = g.names.push(m.mat) - 1;
      for (const [c, f] of own) { g.full[c] += f; g.stiff[c] += f * q.E; g.mass[c] += f * q.d; if (f > g.most[c]) { g.most[c] = f; g.part[c] = m.part; g.of[c] = name; } }
    }
    g.solid = 0; for (let c = 0; c < cells; c++) { if (g.full[c] > 1) { g.stiff[c] /= g.full[c]; g.mass[c] /= g.full[c]; g.full[c] = 1; } if (g.full[c] >= .04) g.solid++; else g.full[c] = g.stiff[c] = 0; }
    return g;
  }
  /* As fine as can be worked out in a few seconds. */
  function grid(meshes, want = 7000) {
    let n = 44, g = fill(meshes, n);
    for (let i = 0; i < 3 && (g.solid > want * 1.15 || g.solid < want * .6 && n < 96); i++) { n = Math.max(12, Math.min(96, Math.round(n * Math.pow(want / Math.max(g.solid, 1), g.solid > want ? .42 : .36)))); g = fill(meshes, n); }
    return g;
  }

  // ── one cube ──────────────────────────────────────────────────────────────
  const NU = .3, C = (() => { const k = 1 / ((1 + NU) * (1 - 2 * NU)), a = (1 - NU) * k, b = NU * k, s = .5 / (1 + NU); return [[a, b, b, 0, 0, 0], [b, a, b, 0, 0, 0], [b, b, a, 0, 0, 0], [0, 0, 0, s, 0, 0], [0, 0, 0, 0, s, 0], [0, 0, 0, 0, 0, s]]; })();
  const COR = [[0, 0, 0], [0, 0, 1], [0, 1, 0], [0, 1, 1], [1, 0, 0], [1, 0, 1], [1, 1, 0], [1, 1, 1]];
  function strains(r) {                                                       // at r (-1..1): strain from the 24 moves of the corners and the 9 inner ways of bending; side 1
    const B = Array.from({ length: 6 }, () => new Float64Array(33)), put = (c, g) => { B[0][c] = g[0]; B[1][c + 1] = g[1]; B[2][c + 2] = g[2]; B[3][c] = g[1]; B[3][c + 1] = g[0]; B[4][c + 1] = g[2]; B[4][c + 2] = g[1]; B[5][c] = g[2]; B[5][c + 2] = g[0]; };
    COR.forEach((p, i) => { const q = p.map(v => v * 2 - 1), f = k => 1 + q[k] * r[k]; put(i * 3, [q[0] * f(1) * f(2) / 4, q[1] * f(0) * f(2) / 4, q[2] * f(0) * f(1) / 4]); });
    for (let k = 0; k < 3; k++) { const g = [0, 0, 0]; g[k] = -4 * r[k]; put(24 + k * 3, g); } return B;
  }
  const { KE, AT } = (() => {
    const K = Array.from({ length: 33 }, () => new Float64Array(33)), p = 1 / Math.sqrt(3);
    for (const a of [-p, p]) for (const b of [-p, p]) for (const c of [-p, p]) { const B = strains([a, b, c]); for (let i = 0; i < 33; i++) for (let j = 0; j < 33; j++) { let v = 0; for (let x = 0; x < 6; x++) for (let y = 0; y < 6; y++) v += B[x][i] * C[x][y] * B[y][j]; K[i][j] += v / 8; } }
    for (let q = 32; q >= 24; q--) for (let i = 0; i < 33; i++) { if (i === q || i > q && i >= 24) continue; const f = K[i][q] / K[q][q]; if (f) for (let j = 0; j < 33; j++) K[i][j] -= f * K[q][j]; }   // the inner ones are worked out of it
    const inner = Array.from({ length: 9 }, () => new Float64Array(24)); for (let q = 24; q < 33; q++) for (let j = 0; j < 24; j++) { let v = -K[q][j]; for (let r = 24; r < q; r++) v -= K[q][r] * inner[r - 24][j]; inner[q - 24][j] = v / K[q][q]; }
    const KE = new Float64Array(576); for (let i = 0; i < 24; i++) for (let j = 0; j < 24; j++) KE[i * 24 + j] = K[i][j];
    const AT = COR.map(c => { const B = strains(c.map(v => v * 2 - 1)), S = new Float64Array(144); for (let x = 0; x < 6; x++) for (let j = 0; j < 24; j++) { let v = 0; for (let y = 0; y < 6; y++) { let b = B[y][j]; for (let q = 0; q < 9; q++) b += B[y][24 + q] * inner[q][j]; v += C[x][y] * b; } S[x * 24 + j] = v; } return S; });
    return { KE, AT };
  })();

  // ── all cubes ─────────────────────────────────────────────────────────────
  /* What stands on the ground and everything that holds on to it, face to face. */
  function body(g, ground) {
    const { nx, ny, nz } = g, on = new Uint8Array(nx * ny * nz), todo = [], put = c => { if (!on[c] && g.full[c] > 0) { on[c] = 1; todo.push(c); } };
    let low = ny; for (let x = 0; x < nx; x++) for (let y = 0; y < ny; y++) for (let z = 0; z < nz; z++) if (g.full[(x * ny + y) * nz + z] > 0 && y < low) low = y;
    const fixed = c => ground ? ground(Math.floor(c / nz / ny), Math.floor(c / nz) % ny, c % nz) : Math.floor(c / nz) % ny === low;
    for (let c = 0; c < on.length; c++) if (g.full[c] > 0 && fixed(c)) put(c);
    while (todo.length) { const c = todo.pop(), z = c % nz, y = Math.floor(c / nz) % ny, x = Math.floor(c / nz / ny); if (x) put(c - ny * nz); if (x < nx - 1) put(c + ny * nz); if (y) put(c - nz); if (y < ny - 1) put(c + nz); if (z) put(c - 1); if (z < nz - 1) put(c + 1); }
    const id = new Map(), cells = [], node = (x, y, z) => { const k = (x * (ny + 1) + y) * (nz + 1) + z; let i = id.get(k); if (i === undefined) id.set(k, i = id.size); return i; };
    for (let c = 0; c < on.length; c++) if (on[c]) cells.push(c);
    const ends = new Int32Array(cells.length * 8); cells.forEach((c, e) => { const z = c % nz, y = Math.floor(c / nz) % ny, x = Math.floor(c / nz / ny); COR.forEach((p, i) => ends[e * 8 + i] = node(x + p[0], y + p[1], z + p[2])); });
    const held = new Uint8Array(id.size); cells.forEach((c, e) => { if (ground ? ground(Math.floor(c / nz / ny), Math.floor(c / nz) % ny, c % nz) : Math.floor(c / nz) % ny === low) for (const i of ground ? [0, 1, 2, 3] : [0, 1, 4, 5]) held[ends[e * 8 + i]] = 1; });
    const spot = new Int32Array(id.size * 3); for (const [k, i] of id) { spot[i * 3] = Math.floor(k / (nz + 1) / (ny + 1)); spot[i * 3 + 1] = Math.floor(k / (nz + 1)) % (ny + 1); spot[i * 3 + 2] = k % (nz + 1); }
    return { cells, ends, held, n: id.size, on, spot };
  }
  /* The same thing seen from afar: lumps of corners that move and turn as one. Without it a long leg takes thousands of rounds. → r ↦ the lumps' own answer to r, added to z */
  function lumps(b, E, free) {
    const all = b.ends, up = new Int32Array(b.n), X = b.spot; let size = 4, of, N; const root = i => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; };
    for (; ; size++) {
      for (let i = 0; i < b.n; i++) up[i] = i; const box = i => Math.floor(X[i * 3] / size) * 1e6 + Math.floor(X[i * 3 + 1] / size) * 1e3 + Math.floor(X[i * 3 + 2] / size), at = Float64Array.from(up, box);
      for (let e = 0; e < E.length; e++) for (let i = 0; i < 8; i++) for (let j = i + 1; j < 8; j++) { const a = all[e * 8 + i], c = all[e * 8 + j]; if (at[a] === at[c]) up[root(a)] = root(c); }
      const id = new Map(); of = Int32Array.from(up, (_, i) => { const q = root(i); let k = id.get(q); if (k === undefined) id.set(q, k = id.size); return k; }); N = id.size; if (N * 6 <= 1100 || size > 40) break;
    }
    const mid = new Float64Array(N * 4); for (let i = 0; i < b.n; i++) { const o = of[i] * 4; for (let k = 0; k < 3; k++) mid[o + k] += X[i * 3 + k]; mid[o + 3]++; } const P = new Float64Array(b.n * 18), n = N * 6, A = new Float64Array(n * n);      // three moves, three turns
    for (let i = 0; i < b.n; i++) { const o = of[i] * 4, [x, y, z] = [0, 1, 2].map(k => (X[i * 3 + k] - mid[o + k] / mid[o + 3]) / size); [[1, 0, 0, 0, z, -y], [0, 1, 0, -z, 0, x], [0, 0, 1, y, -x, 0]].forEach((w, k) => { if (free[i * 3 + k]) P.set(w, i * 18 + k * 6); }); }
    const KP = new Float64Array(18); for (let e = 0; e < E.length; e++) for (let j = 0; j < 8; j++) { const c = all[e * 8 + j], J = of[c] * 6; for (let i = 0; i < 8; i++) { const a = all[e * 8 + i], I = of[a] * 6; if (I < J) continue; for (let k = 0; k < 3; k++) for (let m = 0; m < 6; m++) { let v = 0; for (let l = 0; l < 3; l++) v += KE[(i * 3 + k) * 24 + j * 3 + l] * P[c * 18 + l * 6 + m]; KP[k * 6 + m] = v * E[e]; } for (let q = 0; q < 6; q++) for (let m = 0; m < 6; m++) { let v = 0; for (let k = 0; k < 3; k++) v += P[a * 18 + k * 6 + q] * KP[k * 6 + m]; A[(I + q) * n + J + m] += v; } } }
    const on = new Uint8Array(n); for (let j = 0; j < n; j++) { const whole = A[j * n + j]; let d = whole; for (let k = 0; k < j; k++) d -= A[j * n + k] ** 2; if (!(d > whole * 1e-8)) { for (let i = j; i < n; i++) A[i * n + j] = 0; continue; } on[j] = 1; d = Math.sqrt(d); A[j * n + j] = d; for (let i = j + 1; i < n; i++) { let v = A[i * n + j]; const a = i * n, c = j * n; for (let k = 0; k < j; k++) v -= A[a + k] * A[c + k]; A[a + j] = v / d; } }
    const y = new Float64Array(n); return (r, z) => {
      y.fill(0); for (let i = 0; i < b.n; i++) { const o = of[i] * 6; for (let k = 0; k < 3; k++) { const v = r[i * 3 + k]; if (v) for (let m = 0; m < 6; m++) y[o + m] += P[i * 18 + k * 6 + m] * v; } }
      for (let i = 0; i < n; i++) { if (!on[i]) { y[i] = 0; continue; } let v = y[i]; for (let k = 0; k < i; k++) v -= A[i * n + k] * y[k]; y[i] = v / A[i * n + i]; } for (let i = n - 1; i >= 0; i--) { if (!on[i]) continue; const v = y[i] /= A[i * n + i]; for (let k = 0; k < i; k++) y[k] -= A[i * n + k] * v; }
      for (let i = 0; i < b.n; i++) { const o = of[i] * 6; for (let k = 0; k < 3; k++) { let v = 0; for (let m = 0; m < 6; m++) v += P[i * 18 + k * 6 + m] * y[o + m]; z[i * 3 + k] += v; } }
    };
  }
  /* Moves of all corners under the forces f (N); metres. rest(): lets the page draw; told(0..1): how far it is. */
  async function solve(g, b, f, side, rest, told) {
    const n = b.n * 3, u = new Float64Array(n), r = new Float64Array(n), p = new Float64Array(n), q = new Float64Array(n), d = new Float64Array(n), E = Float64Array.from(b.cells, c => g.stiff[c]), most = E.reduce((a, v) => Math.max(a, v), 0);
    for (let e = 0; e < E.length; e++) E[e] = Math.max(E[e], most * 2e-5) * side;                     // rubber beside steel: still soft, but it can be worked out
    const all = b.ends; for (let e = 0; e < E.length; e++) for (let i = 0; i < 8; i++) for (let k = 0; k < 3; k++) d[all[e * 8 + i] * 3 + k] += E[e] * KE[(i * 3 + k) * 25];
    const free = Uint8Array.from(d, (_, i) => b.held[Math.floor(i / 3)] ? 0 : 1), far = lumps(b, E, free), z = new Float64Array(n), ready = () => { for (let i = 0; i < n; i++) z[i] = free[i] ? r[i] / d[i] : 0; far(r, z); let v = 0; for (let i = 0; i < n; i++) v += r[i] * z[i]; return v; };
    for (let i = 0; i < n; i++) r[i] = free[i] ? f[i] : 0; let rz = ready(); const r0 = rz; p.set(z); if (!r0) return u;
    const x = new Float64Array(24); let at = Date.now(), slice = 24;
    for (let turn = 0; turn < 6000; turn++) {
      q.fill(0);
      for (let e = 0; e < E.length; e++) {
        const o = e * 8, k = E[e]; for (let i = 0; i < 8; i++) { const a = all[o + i] * 3; x[i * 3] = p[a]; x[i * 3 + 1] = p[a + 1]; x[i * 3 + 2] = p[a + 2]; }
        for (let i = 0; i < 8; i++) { const a = all[o + i] * 3; for (let c = 0; c < 3; c++) { let v = 0; const row = (i * 3 + c) * 24; for (let j = 0; j < 24; j++) v += KE[row + j] * x[j]; q[a + c] += v * k; } }
      }
      let pq = 0; for (let i = 0; i < n; i++) if (free[i]) pq += p[i] * q[i]; else q[i] = 0; const a = rz / pq;
      for (let i = 0; i < n; i++) if (free[i]) { u[i] += a * p[i]; r[i] -= a * q[i]; } const was = rz; rz = ready(); u.rounds = turn + 1;
      if (!isFinite(rz)) throw new Error('Bu modelin dayanımı hesaplanamadı.'); if (rz < r0 * 1e-11) return u; const beta = rz / was; for (let i = 0; i < n; i++) p[i] = z[i] + beta * p[i];
      if (rest && Date.now() - at > slice) { told?.(Math.min(.99, Math.max(0, Math.log(rz / r0) / Math.log(1e-11)))); at = Date.now(); await rest(); slice = Math.max(24, Math.min(600, (Date.now() - at) * 3)); at = Date.now(); }      // a slow picture must not eat the sums
    }
    if (rz > r0 * 1e-5) throw new Error('Bu model bu haliyle hesaplanamadı; parçaları birbirine çok zayıf bağlı.'); return u;
  }
  /* The six stresses at the eight corners of every cube, in what it is made of (not in the air beside it). */
  function stress(g, b, u, side) {
    const S = new Float32Array(b.cells.length * 48), x = new Float64Array(24);
    b.cells.forEach((c, e) => { const E = matter(g.names[g.of[c]]).E / side; for (let i = 0; i < 8; i++) for (let k = 0; k < 3; k++) x[i * 3 + k] = u[b.ends[e * 8 + i] * 3 + k]; for (let p = 0; p < 8; p++) for (let s = 0; s < 6; s++) { let v = 0; for (let j = 0; j < 24; j++) v += AT[p][s * 24 + j] * x[j]; S[e * 48 + p * 6 + s] = v * E; } });
    return S;
  }
  function near(m, a, b, c, d, e, f) {                                        // 1: it breaks (or stays bent) here
    if (!m.brit) return Math.sqrt(.5 * ((a - b) ** 2 + (b - c) ** 2 + (c - a) ** 2) + 3 * (d * d + e * e + f * f)) / m.t;
    const q = (a + b + c) / 3, p = Math.sqrt(((a - q) ** 2 + (b - q) ** 2 + (c - q) ** 2 + 2 * (d * d + e * e + f * f)) / 6); if (p < 1e-9) return Math.max(q / m.t, -q / m.c, 0);
    const A = (a - q) / p, B = (b - q) / p, G = (c - q) / p, D = d / p, F = e / p, H = f / p, r = Math.max(-1, Math.min(1, (A * (B * G - F * F) - D * (D * G - F * H) + H * (D * F - B * H)) / 2)), t = Math.acos(r) / 3; return Math.max((q + 2 * p * Math.cos(t)) / m.t, -(q + 2 * p * Math.cos(t + 2.0943951)) / m.c, 0);
  }
  /* own × its weight + times × the load → {use: of every cube, parts: {part: its worst}, worst, part}. One sharp corner does not decide: the worst fiftieth of a part does. */
  function use(g, b, own, times, load, k) {
    const use = new Float32Array(b.cells.length), by = {};
    b.cells.forEach((c, e) => { const m = matter(g.names[g.of[c]]); let w = 0; for (let p = 0; p < 8; p++) { const i = e * 48 + p * 6, v = s => times * own[i + s] + (load ? k * load[i + s] : 0); w = Math.max(w, near(m, v(0), v(1), v(2), v(3), v(4), v(5))); } use[e] = w; (by[g.part[c]] ||= []).push(w); });
    const parts = {}; let worst = 0, part = -1; for (const [p, l] of Object.entries(by)) { l.sort((x, y) => y - x); const n = Math.max(Math.min(3, l.length), Math.ceil(l.length / 50)), v = l.slice(0, n).reduce((x, y) => x + y, 0) / n; parts[p] = v; if (v > worst) { worst = v; part = +p; } }
    return { use, parts, worst, part };
  }
  /* The load (N) at which something gives way: 0 when it does not even bear itself. */
  function bears(g, b, own, load) {
    if (use(g, b, own, 1, null, 0).worst >= 1) return 0; let lo = 0, hi = 1; while (use(g, b, own, 1, load, hi).worst < 1) { lo = hi; hi *= 8; if (hi > 1e13) return hi; }
    for (let i = 0; i < 12; i++) { const m = lo ? Math.sqrt(lo * hi) : hi / 2; if (use(g, b, own, 1, load, m).worst < 1) lo = m; else hi = m; } return lo;
  }

  // ── standing ──────────────────────────────────────────────────────────────
  /* feet: [[x, z], ...] where it touches the ground; c: [x, y above the ground, z] of its weight → degrees it may lean before it falls over, and over which edge. */
  function lean(feet, c) {
    const P = [...feet].sort((a, b) => a[0] - b[0] || a[1] - b[1]), turn = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]), half = l => { const r = []; for (const p of l) { while (r.length > 1 && turn(r[r.length - 2], r[r.length - 1], p) <= 1e-12) r.pop(); r.push(p); } r.pop(); return r; }, H = [...half(P), ...half([...P].reverse())];
    if (H.length < 3) return { degrees: 0, edge: [P[0], P[P.length - 1]], out: [1, 0] }; let best = null;
    H.forEach((a, i) => { const b = H[(i + 1) % H.length], L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1e-9, out = [(b[1] - a[1]) / L, -(b[0] - a[0]) / L], d = (a[0] - c[0]) * out[0] + (a[1] - c[2]) * out[1]; if (!best || d < best.d) best = { d, edge: [a, b], out }; });
    return { degrees: Math.atan2(best.d, c[1]) * 180 / Math.PI, edge: best.edge, out: best.out };
  }
  const all = { MATTER, matter, fill, grid, body, solve, stress, use, bears, lean };
  if (typeof module !== 'undefined') module.exports = all; else root.holoStrength = all;
})(this);

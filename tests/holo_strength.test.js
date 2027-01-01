// node tests/holo_strength.test.js — the Holo Masa's strength sums against the formulas of a textbook (run by tests/test_holo_shop.py)
const S = require('../web/holo/strength.js'), assert = require('assert');
function box(x, y, z, at, part, mat, sign = 1) {
  const c = [0, 1, 2, 3, 4, 5, 6, 7].map(i => [at[0] + (i & 1 ? x : -x) / 2, at[1] + (i & 2 ? y : -y) / 2, at[2] + (i & 4 ? z : -z) / 2]), f = [[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4], [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6], [1, 3, 5], [3, 7, 5]];
  return { pos: new Float32Array(f.flatMap(t => (sign > 0 ? t : [...t].reverse()).flatMap(i => c[i]))), idx: null, runs: [[12, sign]], part, mat };
}
const close = (a, b, by, what) => assert(Math.abs(a / b - 1) < by, `${what}: ${a} instead of ${b}`), G = 9.81;
(async () => {
  // volume: outward and inward drawn, overlapping solids counted once in the grid
  for (const s of [1, -1]) { const g = S.fill([box(1, 2, .5, [0, 0, 0], 0, 'steel', s)], 20); close(g.vol[0][0][0], 1, .02, 'volume'); }
  const two = box(1, 1, 1, [0, 0, 0], 0, 'steel'), b2 = box(1, 1, 1, [.5, 0, 0], 0, 'steel'); const both = { pos: Float32Array.from([...two.pos, ...b2.pos]), idx: null, runs: [[12, 1], [12, 1]], part: 0, mat: 'steel' }; close(S.fill([both], 30).vol[0][0][0], 1.5, .02, 'overlap');

  // a steel column, 10 × 10 × 100 cm, pressed with 100 kN: F/A and FL/EA
  let g = S.fill([box(.1, 1, .1, [0, 0, 0], 0, 'steel')], 40), b = S.body(g), f = new Float64Array(b.n * 3), top = b.cells.map((c, e) => [c, e]).filter(([c]) => Math.floor(c / g.nz) % g.ny === g.ny - 1);
  for (const [, e] of top) for (const i of [2, 3, 6, 7]) f[b.ends[e * 8 + i] * 3 + 1] -= 1e5 / top.length / 4;
  let u = await S.solve(g, b, f, g.h), low = 0; for (let i = 0; i < b.n; i++) low = Math.min(low, u[i * 3 + 1]); close(-low, 1e5 / (200e9 * .01), .04, 'column shortens');
  const load = S.stress(g, b, u, g.h), none = new Float32Array(load.length); close(S.bears(g, b, none, load) * 1e5, 250e6 * .01, .15, 'column bears');

  // a cantilever, one cube thick and four: FL³/3EI and 6FL/bh²
  for (const thick of [1, 4]) {
    const n = 40, t = thick / n, w = 2 / n; g = S.fill([box(1, t, w, [0, 0, 0], 0, 'aluminium')], n); assert.deepStrictEqual([g.nx, g.ny, g.nz], [n, thick, 2]); b = S.body(g, x => x === 0); f = new Float64Array(b.n * 3);
    const end = b.cells.map((c, e) => [c, e]).filter(([c]) => Math.floor(c / g.nz / g.ny) === n - 1); for (const [, e] of end) for (const i of [4, 5, 6, 7]) f[b.ends[e * 8 + i] * 3 + 1] -= 10 / end.length / 4;
    u = await S.solve(g, b, f, g.h); low = 0; for (let i = 0; i < b.n; i++) low = Math.min(low, u[i * 3 + 1]); close(-low, 10 / (3 * 69e9 * w * t ** 3 / 12), .05, `beam of ${thick} bends`);
    const s = S.stress(g, b, u, g.h), mid = b.cells.findIndex(c => Math.floor(c / g.nz / g.ny) === n / 2 && Math.floor(c / g.nz) % g.ny === 0); close(Math.max(...[0, 1, 2, 3, 4, 5, 6, 7].map(p => Math.abs(s[mid * 48 + p * 6]))), 6 * 10 * .5 / (w * t * t), .06, `stress in a beam of ${thick}`);
  }

  // its own weight: a steel column 1 m high presses its foot with rho g L
  g = S.fill([box(.1, 1, .1, [0, 0, 0], 0, 'steel')], 40); b = S.body(g); f = new Float64Array(b.n * 3); b.cells.forEach((c, e) => { for (let i = 0; i < 8; i++) f[b.ends[e * 8 + i] * 3 + 1] -= g.mass[c] * g.h ** 3 * G / 8; }); close(-f.reduce((a, v) => a + v, 0), 7850 * .01 * G, .01, 'weight');
  // brittle things are weaker when pulled
  const k = S.use({ names: ['concrete'], of: [0], part: [0] }, { cells: [0] }, Float32Array.from({ length: 48 }, (_, i) => i % 6 === 1 ? 2.5e6 : 0), 1, null, 0), m = S.use({ names: ['concrete'], of: [0], part: [0] }, { cells: [0] }, Float32Array.from({ length: 48 }, (_, i) => i % 6 === 1 ? -2.5e6 : 0), 1, null, 0); close(k.worst, 1, .01, 'concrete pulled'); close(m.worst, .1, .01, 'concrete pressed');
  // what floats is not part of the body
  g = S.fill([box(1, .2, 1, [0, 0, 0], 0, 'steel'), box(.2, .2, .2, [0, 1, 0], 1, 'steel')], 20); assert(!S.body(g).cells.some(c => g.part[c] === 1));
  // a box 1 wide, 2 high leans atan(.5 / 1) before it falls; one whose weight is outside its feet falls at once
  close(S.lean([[-.5, -.5], [.5, -.5], [.5, .5], [-.5, .5]], [0, 1, 0]).degrees, 26.565, .001, 'lean'); assert(S.lean([[-.5, -.5], [.5, -.5], [.5, .5], [-.5, .5]], [.7, 1, 0]).degrees < 0); assert.strictEqual(S.lean([[0, 0]], [0, 1, 0]).degrees, 0);
  console.log('ok');
})().catch(e => { console.error(e.message); process.exit(1); });

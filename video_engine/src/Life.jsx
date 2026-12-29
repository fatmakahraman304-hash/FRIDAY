// What goes on behind the characters: the world does not wait for them. Birds, passers-by, cars, sails, a mill, dust in the light:
// every place has a life of its own, slower and paler than the ones who speak, so that it never takes the eye away from them.
import React from 'react';
import {random} from 'remotion';

const range = (n) => [...Array(n).keys()];
const pass = (t, speed, wide, start) => (((start * wide + t * speed) % wide) + wide) % wide;

const Bird = ({x, y, s, t, i}) => {
  const f = Math.sin(t * 9 + i * 2) * 16;
  return <path d={`M${-26 * s},${f * s} Q${-12 * s},${-8 * s} 0,0 Q${12 * s},${-8 * s} ${26 * s},${f * s}`} transform={`translate(${x},${y})`} fill="none" stroke="#3b4668" strokeWidth={5 * s} strokeLinecap="round" opacity={0.75} />;
};
const Birds = ({w, g, t, seed, n = 5}) => <g>{range(n).map((i) => <Bird key={i} x={pass(t, 58 + i * 6, w + 500, random(`${seed}b`) + i * 0.045) - 250} y={g * (0.2 + random(`${seed}by${i}`) * 0.16) + Math.sin(t * 1.1 + i) * 14} s={0.7 + random(`${seed}bs${i}`) * 0.5} t={t} i={i} />)}</g>;

const Butterfly = ({x, y, t, i, c}) => {
  const f = Math.abs(Math.sin(t * 8 + i)) * 0.9 + 0.1;
  return <g transform={`translate(${x},${y}) rotate(${Math.sin(t + i) * 25})`}><g transform={`scale(${f},1)`} fill={c}><ellipse cx={-13} cy={-7} rx={13} ry={11} /><ellipse cx={13} cy={-7} rx={13} ry={11} /><ellipse cx={-9} cy={9} rx={9} ry={8} /><ellipse cx={9} cy={9} rx={9} ry={8} /></g><rect x={-2} y={-12} width={4} height={24} rx={2} fill="#33263c" /></g>;
};

// Somebody walking by in the distance: round head, coat, swinging legs.
const Walker = ({x, y, s, t, i, back}) => {
  const a = Math.sin(t * 6.5 + i) * 24, c = ['#c8635a', '#4d7fb8', '#5d9a6c', '#b98a3e', '#8066ab'][i % 5];
  return <g transform={`translate(${x},${y - Math.abs(Math.sin(t * 6.5 + i)) * 4 * s}) scale(${back ? -s : s},${s})`} opacity={0.92}><g stroke="#3a3d57" strokeWidth={9} strokeLinecap="round"><path d="M0,-34 L0,0" transform={`rotate(${a} 0 -34)`} /><path d="M0,-34 L0,0" transform={`rotate(${-a} 0 -34)`} /></g>
    <path d="M-15,-30 L-11,-82 Q0,-92 11,-82 L15,-30Z" fill={c} /><path d="M0,-76 L0,-44" transform={`rotate(${-a} 0 -76)`} stroke={c} strokeWidth={9} strokeLinecap="round" /><circle cy={-102} r={16} fill={['#f1c9a5', '#c98f68', '#8d5b3e'][i % 3]} /><path d="M-17,-104 a17,17 0 0 1 34,0Z" fill={['#3a2a22', '#8a5a2c', '#22222c', '#c9a45a'][i % 4]} /></g>;
};
const Car = ({x, y, s, t, i, back, night}) => <g transform={`translate(${x},${y + Math.sin(t * 12 + i) * 1.5}) scale(${back ? -s : s},${s})`}>
  {night ? <path d="M88,-26 L330,-58 L330,16Z" fill="#fff2b0" opacity={0.22} /> : null}
  <path d="M-92,-8 V-36 Q-90,-46 -66,-48 L-40,-78 H30 L62,-48 Q92,-46 92,-30 V-8Z" fill={['#e4574d', '#3f8fd6', '#f1b53c', '#56ab72', '#f4f4f8'][i % 5]} /><path d="M-52,-50 L-34,-70 H-8 V-50Z M0,-50 V-70 H26 L46,-50Z" fill="#d8efff" />
  {[-50, 52].map((q) => <g key={q} transform={`translate(${q},-6) rotate(${t * 420})`}><circle r={17} fill="#2b2d3d" /><circle r={8} fill="#c8ccd8" /><path d="M-8,0 H8 M0,-8 V8" stroke="#2b2d3d" strokeWidth={3} /></g>)}</g>;
const Boat = ({x, y, s, t}) => <g transform={`translate(${x},${y + Math.sin(t * 1.3) * 5}) rotate(${Math.sin(t * 1.1) * 3}) scale(${s})`}><path d="M-60,0 H60 L42,26 H-42Z" fill="#b5533c" /><path d="M0,-4 V-104" stroke="#6b4a32" strokeWidth={6} /><path d="M6,-100 Q66,-60 58,-12 H6Z" fill="#fff" /><path d="M-6,-84 Q-46,-46 -42,-12 H-6Z" fill="#ffe2b0" /></g>;
const Plane = ({x, y, s}) => <g transform={`translate(${x},${y}) scale(${s})`}><path d="M-420,4 H-70" stroke="#fff" strokeWidth={9} opacity={0.45} strokeLinecap="round" /><path d="M-64,0 Q-58,-13 40,-12 Q66,-6 70,2 Q50,12 -44,11Z" fill="#f4f6fb" /><path d="M-8,2 L-34,34 H-16 L24,4Z M-54,-4 L-70,-32 H-56 L-36,-6Z" fill="#d85a5a" /></g>;
const Smoke = ({x, y, t, s = 1}) => <g>{range(6).map((i) => {const k = (t * 0.22 + i / 6) % 1; return <circle key={i} cx={x + Math.sin(k * 5 + i) * 16 * s + k * 46 * s} cy={y - k * 190 * s} r={(10 + k * 34) * s} fill="#fff" opacity={0.55 * (1 - k) * Math.min(1, k * 8)} />;})}</g>;
const Motes = ({w, h, t, seed, c = '#fff6d8', n = 26, up = 9}) => <g>{range(n).map((i) => <circle key={i} cx={random(`${seed}m${i}`) * w + Math.sin(t * 0.5 + i) * 46} cy={(((random(`${seed}n${i}`) * h - t * (up + i % 5)) % h) + h) % h} r={2 + random(`${seed}o${i}`) * 4} fill={c} opacity={0.3 + 0.3 * Math.sin(t * 1.4 + i)} />)}</g>;
const Fireflies = ({w, g, t, seed}) => <g>{range(16).map((i) => <circle key={i} cx={random(`${seed}f${i}`) * w + Math.sin(t * 0.8 + i * 2) * 60} cy={g * (0.55 + random(`${seed}g${i}`) * 0.5) + Math.cos(t * 0.7 + i) * 34} r={7} fill="#f7ff9a" opacity={Math.max(0, Math.sin(t * 2.2 + i * 1.7)) * 0.9} />)}</g>;
const Star = ({w, g, t, seed}) => {const k = (t * 0.16 + random(`${seed}ss`)) % 1, a = k * 6; return a > 1 ? null : <path d={`M${w * (0.15 + a * 0.5)},${g * (0.12 + a * 0.2)} l-150,-60`} stroke="#fff" strokeWidth={5} strokeLinecap="round" opacity={Math.sin(a * Math.PI)} />;};

// Behind the place's own ground: sky and distance.
export const Far = ({name, light, w, h, ground: g, t, seed}) => {
  const night = light === 'night', S = Math.max(0.75, h / 1500);
  if (name === 'room' || name === 'school' || name === 'space' || name === 'sea') return null;
  return <g>{night ? <Star w={w} g={g} t={t} seed={seed} /> : <Birds w={w} g={g} t={t} seed={seed} n={name === 'beach' ? 7 : 5} />}
    {name === 'city' || name === 'desert' || name === 'farm' ? <Plane x={pass(t, 72, w + 1200, random(`${seed}pl`)) - 300} y={g * 0.13} s={0.8 * S} /> : null}
    {name === 'snow' || name === 'castle' ? <g transform={`translate(${pass(t, 26, w + 500, random(`${seed}bal`)) - 200},${g * 0.24 + Math.sin(t * 0.7) * 14}) scale(${S})`}><path d="M0,-90 a66,70 0 0 1 66,70 q-4,38 -44,66 h-44 q-40,-28 -44,-66 a66,70 0 0 1 66,-70Z" fill="#e8607c" /><path d="M0,-90 q34,30 0,136 q-34,-106 0,-136Z" fill="#ffd44f" /><path d="M-20,46 L-15,76 M20,46 L15,76" stroke="#6b4a32" strokeWidth={4} /><rect x={-18} y={74} width={36} height={24} rx={5} fill="#a8764a" /></g> : null}</g>;
};

// On the place's ground, still behind the actors.
export const Near = ({name, light, w, h, ground: g, t, seed, pan = 0}) => {
  const mid = pan * w * 0.07;                                      // stands where the place's middle distance stands
  const night = light === 'night', S = Math.max(0.8, h / 1500), W = w + 400, at = (v, n) => pass(t, v, W, random(`${seed}${n}`)) - 200, dir = (n) => random(`${seed}d${n}`) > 0.5;
  const move = (v, n) => (dir(n) ? at(v, n) : w - at(v, n));
  switch (name) {
    case 'forest': return <g>{night ? <Fireflies w={w} g={g} t={t} seed={seed} /> : range(4).map((i) => <Butterfly key={i} x={move(38 + i * 8, `bf${i}`)} y={g - 150 - random(`${seed}y${i}`) * 220 + Math.sin(t * 2.1 + i * 2) * 46} t={t} i={i} c={['#ff9fb8', '#ffd44f', '#8fc4ff', '#fff'][i]} />)}
      {range(6).map((i) => <path key={i} d="M0,0 q9,-9 20,0 q-10,8 -20,0" fill={i % 2 ? '#8ecb6f' : '#d9b24a'} transform={`translate(${random(`${seed}lx${i}`) * w + Math.sin(t * 1.2 + i) * 70},${pass(t, 62 + i * 9, g, random(`${seed}ly${i}`))}) rotate(${t * 80 + i * 50}) scale(1.4)`} />)}</g>;
    case 'city': return <g>{range(3).map((i) => <Walker key={i} x={move(52 + i * 12, `wa${i}`)} y={g + 14} s={1.15 * S} t={t} i={i} back={!dir(`wa${i}`)} />)}{range(2).map((i) => <Car key={i} x={i ? at(230, `ca${i}`) : w - at(190, `ca${i}`)} y={g + (h - g) * (i ? 0.72 : 0.34)} s={(i ? 1.75 : 1.3) * S} t={t} i={i + Math.floor(random(seed) * 5)} back={!i} night={night} />)}</g>;
    case 'beach': return <g><Boat x={at(24, 'bo')} y={g - 128} s={0.85 * S} t={t} /><Boat x={w - at(15, 'bp')} y={g - 146} s={0.5 * S} t={t + 2} /><g transform={`translate(${move(20, 'cr')},${g + 44})`} fill="#e8604c"><ellipse rx={22} ry={13} /><circle cx={-9} cy={-18} r={5} /><circle cx={9} cy={-18} r={5} /><path d={`M-22,0 l-15,${Math.sin(t * 9) * 8 - 6} M22,0 l15,${-Math.sin(t * 9) * 8 - 6}`} stroke="#e8604c" strokeWidth={6} /></g></g>;
    case 'desert': return <g><g transform={`translate(${at(120, 'tw')},${g - 20 - Math.abs(Math.sin(t * 3)) * 42}) rotate(${t * 210})`} fill="none" stroke="#a8763e" strokeWidth={6}><circle r={30} /><path d="M-26,-12 Q0,20 26,-8 M-20,20 Q6,-26 20,22 M-30,4 H28" /></g><Motes w={w} h={h} t={t * 3} seed={seed} c="#ffe9bf" n={22} up={3} /></g>;
    case 'farm': return <g><g transform={`translate(${w * 0.2 - mid},${g - 20}) scale(${S})`}><path d="M-34,0 L-20,-230 H20 L34,0Z" fill="#f1e4c8" /><path d="M-28,-224 L0,-262 L28,-224Z" fill="#8c3a3a" /><g transform={`translate(0,-214) rotate(${t * 46})`}>{range(4).map((i) => <g key={i} transform={`rotate(${i * 90})`}><rect x={-4} y={-128} width={8} height={128} fill="#7b5236" /><rect x={4} y={-124} width={30} height={92} fill="#fff" opacity={0.92} /></g>)}<circle r={10} fill="#7b5236" /></g></g>
      {range(3).map((i) => {const x = move(15 + i * 4, `ch${i}`), peck = Math.max(0, Math.sin(t * 3 + i * 2)) * 40; return <g key={i} transform={`translate(${x},${g + 22 + i * 10}) scale(${dir(`ch${i}`) ? 1.2 : -1.2},1.2)`}><path d="M-30,-20 Q-34,-44 -46,-48 Q-34,-10 -10,-6 Q20,-6 20,-28 Q4,-22 -30,-20Z" fill="#fff" /><g transform={`rotate(${peck} 10 -20)`}><path d="M8,-14 Q10,-50 24,-50 Q36,-48 32,-34 Q28,-16 18,-10Z" fill="#fff" /><path d="M34,-42 l12,5 l-12,4Z" fill="#f2a93b" /><path d="M18,-52 q4,-12 8,-2 q6,-8 6,6Z" fill="#e4574d" /><circle cx={28} cy={-42} r={2.6} fill="#222" /></g><path d="M-6,-6 V6 M6,-6 V6" stroke="#f2a93b" strokeWidth={4} /></g>;})}</g>;
    case 'castle': return <g>{[-202, 5, 208].map((x, i) => <g key={i} transform={`translate(${w * 0.5 + x - mid},${g - (i === 1 ? 538 : 418)})`}><path d="M0,0 V-70" stroke="#6b4a32" strokeWidth={6} /><path d={`M0,-70 Q22,${-78 + Math.sin(t * 5 + i) * 9} 44,${-64 + Math.sin(t * 5 + i + 1) * 9} L44,${-36 + Math.sin(t * 5 + i + 1) * 9} Q22,${-46 + Math.sin(t * 5 + i) * 9} 0,-38Z`} fill="#ffd44f" /></g>)}<Walker x={w * 0.5 - mid + Math.sin(t * 0.35) * 130} y={g + 4} s={0.85 * S} t={t} i={1} back={Math.cos(t * 0.35) < 0} /></g>;
    case 'snow': return <g><Smoke x={w * 0.86 - mid} y={g - 116 * S} t={t} s={S} /><g transform={`translate(${w * 0.86 - 40 - mid},${g}) scale(${S})`}><rect x={-60} y={-80} width={120} height={84} fill="#8a5a3c" /><path d="M-78,-76 L0,-134 L78,-76Z" fill="#f4faff" /><rect x={26} y={-132} width={20} height={40} fill="#6d4a33" /><rect x={-24} y={-56} width={34} height={30} fill="#ffe08a" opacity={0.8 + 0.2 * Math.sin(t * 6)} /></g></g>;
    case 'room': return <g><g transform={`translate(${w * 0.5},0) rotate(${Math.sin(t * 1.4) * 4})`}><path d={`M0,0 V${g * 0.13}`} stroke="#8a5a3c" strokeWidth={6} /><path d={`M-54,${g * 0.13 + 44} Q0,${g * 0.13 - 24} 54,${g * 0.13 + 44}Z`} fill="#ffb545" /><circle cy={g * 0.13 + 46} r={13} fill="#fff3b0" /></g>
      <g transform={`translate(${w * 0.14},${g * 0.2})`} fill="#e8607c" opacity={0.92}>{[0, 1].map((k) => {const o = Math.sin(t * 1.3 + k) * 10, x = k ? w * 0.2 : 0, d = k ? -1 : 1, hh = g * 0.44; return <path key={k} d={`M${x - d * 12},-10 h${d * 52} Q${x + d * (54 + o)},${hh / 2} ${x + d * (34 + o)},${hh} L${x - d * 12},${hh}Z`} />;})}</g>
      <g transform={`translate(${w * 0.52},${g * 0.36})`}><circle r={44} fill="#fff" stroke="#8a5a3c" strokeWidth={9} /><path d="M0,0 V-26" stroke="#2b2440" strokeWidth={6} strokeLinecap="round" transform={`rotate(${t * 6})`} /><path d="M0,0 V-32" stroke="#e8607c" strokeWidth={3} strokeLinecap="round" transform={`rotate(${Math.floor(t) * 6 + Math.min(1, (t % 1) * 8) * 6})`} /></g><Motes w={w} h={g} t={t} seed={seed} /></g>;
    case 'school': return <g><g transform={`translate(${w * 0.9},${g * 0.24})`}><circle r={46} fill="#fff" stroke="#4d6b8a" strokeWidth={9} /><path d="M0,0 V-26" stroke="#2b2440" strokeWidth={6} strokeLinecap="round" transform={`rotate(${40 + t * 6})`} /><path d="M0,0 V-34" stroke="#e8607c" strokeWidth={3} strokeLinecap="round" transform={`rotate(${Math.floor(t) * 6})`} /></g>
      <g transform={`translate(${w * 0.09},${g * 0.7})`}><path d="M-26,0 h52 l-10,16 h-32Z" fill="#8a5a3c" /><rect x={-74} y={16} width={148} height={13} rx={4} fill="#a8764a" /><circle cy={-48} r={42} fill="#46a8ee" /><g opacity={0.95}>{[0, 1, 2].map((k) => {const q = ((t * 0.18 + k / 3) % 1) * 2 - 1; return <ellipse key={k} cx={q * 40} cy={-52 + (k - 1) * 18} rx={13 * Math.sqrt(Math.max(0, 1 - q * q))} ry={10} fill="#59b57a" />;})}</g></g><Motes w={w} h={g} t={t} seed={seed} n={18} /></g>;
    case 'space': return <g><g transform={`translate(${pass(t, 44, w + 600, random(`${seed}sa`)) - 200},${h * 0.4 + Math.sin(t * 0.6) * 24}) rotate(${t * 14})`}><rect x={-24} y={-18} width={48} height={36} rx={6} fill="#d9dcec" /><path d="M-94,-15 h62 v30 h-62Z M32,-15 h62 v30 h-62Z" fill="#4f7fd8" /></g><Star w={w} g={g} t={t * 1.6} seed={seed} />
      {range(3).map((i) => <g key={i} transform={`translate(${w - pass(t, 26 + i * 12, w + 300, random(`${seed}ro${i}`)) + 100},${h * (0.1 + 0.14 * i)}) rotate(${t * (20 + i * 9)}) scale(${0.6 + i * 0.25})`}><path d="M-40,-14 L-16,-38 L22,-32 L42,-4 L26,30 L-14,36 L-40,16Z" fill="#8c84a6" /><circle cx={-6} cy={-6} r={9} fill="#6d6588" /></g>)}</g>;
    case 'sea': return <g><g transform={`translate(${w - pass(t, 30, w + 900, random(`${seed}wh`)) + 300},${g * 0.36 + Math.sin(t * 0.8) * 22})`} opacity={0.55}><path d="M-190,10 Q-150,-86 0,-80 Q120,-74 176,-6 L236,-52 Q230,-4 250,40 L172,16 Q80,74 -70,64 Q-170,56 -190,10Z" fill="#1c5f96" /><circle cx={-128} cy={-8} r={7} fill="#0c2f52" /></g>
      <g transform={`translate(${w * 0.7 + Math.sin(t * 0.5) * 90},${g * 0.5 - Math.abs(Math.sin(t * 1.6)) * 46})`} fill="#ff9fc4" opacity={0.85}><path d="M-44,0 a44,44 0 0 1 88,0Z" />{range(5).map((i) => <path key={i} d={`M${-32 + i * 16},0 q${Math.sin(t * 3 + i) * 15},28 0,58`} stroke="#ff9fc4" strokeWidth={6} fill="none" strokeLinecap="round" />)}</g></g>;
    default: return <g>{night ? <Fireflies w={w} g={g} t={t} seed={seed} /> : <Birds w={w} g={g} t={t} seed={`${seed}x`} n={4} />}<Motes w={w} h={h} t={t} seed={seed} n={18} /></g>;       // a place drawn for this film alone
  }
};

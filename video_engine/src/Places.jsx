// The places a scene can happen in, drawn as SVG for any frame size, in four lights (day, sunset, night, dawn).
import React from 'react';
import {random} from 'remotion';
import {Far, Near} from './Life.jsx';

const SKY = {
  day: ['#6cc5f5', '#d9f3ff'], sunset: ['#5b4b9b', '#ffb07a'], night: ['#0d1238', '#39407f'], dawn: ['#8fa6e8', '#ffe0cf'],
};
const DIM = {day: 0, sunset: 0.14, night: 0.42, dawn: 0.05};
const rnd = (s, a, b) => a + random(s) * (b - a);
const range = (n) => [...Array(n).keys()];

const Cloud = ({x, y, s, o = 0.92}) => <g transform={`translate(${x},${y}) scale(${s})`} fill="#fff" opacity={o}>
  <ellipse rx={90} ry={34} /><circle cx={-34} cy={-22} r={36} /><circle cx={22} cy={-30} r={46} /></g>;
const Tree = ({x, y, s, t = 0, a = '#3f9a5c', b = '#2f7d4a'}) => <g transform={`translate(${x},${y}) scale(${s}) skewX(${t ? Math.sin(t * 1.3 + x) * 2.2 + Math.sin(t * 3.1 + x) * 0.6 : 0})`}>
  <rect x={-13} y={-92} width={26} height={96} rx={8} fill="#7b5236" /><circle cy={-152} r={76} fill={b} /><circle cx={-34} cy={-126} r={50} fill={a} /><circle cx={28} cy={-172} r={52} fill={a} /></g>;
const Pine = ({x, y, s, snow, t = 0}) => <g transform={`translate(${x},${y}) scale(${s}) skewX(${Math.sin(t * 1.1 + s * 9) * 1.8})`}><rect x={-10} y={-34} width={20} height={36} fill="#6d4a33" />
  {[0, 1, 2].map((i) => <path key={i} d={`M${-76 + i * 16},${-30 - i * 56} L0,${-134 - i * 52} L${76 - i * 16},${-30 - i * 56} Z`} fill={snow ? ['#cfe3ee', '#e2f0f7', '#f7fcff'][i] : ['#2c6e55', '#34805f', '#3f9470'][i]} />)}</g>;

export const Place = ({name = 'forest', light = 'day', w, h, ground, t = 0, seed = 'a', pan = 0}) => {
  const [a, b] = SKY[light] || SKY.day;
  const g = ground;
  const night = light === 'night';
  const id = `sky-${name}-${light}`;
  const slow = pan * w * 0.03, mid = pan * w * 0.07, near = pan * w * 0.12;
  const wide = range(Math.ceil(w / 230) + 2);
  const hills = (y, amp, color, off, key) => {
    let d = `M-200,${h}`;
    for (let x = -200; x <= w + 200; x += 40) d += ` L${x},${y + Math.sin((x + off) / 210 + random(seed + key) * 6) * amp + Math.sin((x + off) / 93) * amp * 0.3}`;
    return <path d={`${d} L${w + 200},${h} Z`} fill={color} />;
  };
  const sky = <g>
    <defs><linearGradient id={id} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={a} /><stop offset="1" stopColor={b} /></linearGradient></defs>
    <rect width={w} height={h} fill={`url(#${id})`} />
    {night && range(70).map((i) => <circle key={i} cx={rnd(`${seed}sx${i}`, 0, w)} cy={rnd(`${seed}sy${i}`, 0, g * 0.8)} r={rnd(`${seed}sr${i}`, 1.4, 4)} fill="#fff" opacity={0.45 + 0.5 * Math.abs(Math.sin(t * 1.2 + i))} />)}
    {night ? <g><circle cx={w * 0.8} cy={h * 0.17} r={62} fill="#fff6d6" /><circle cx={w * 0.8 + 24} cy={h * 0.17 - 12} r={52} fill={a} /></g>
      : <circle cx={w * 0.79} cy={light === 'sunset' ? g * 0.7 : h * 0.17} r={light === 'sunset' ? 96 : 66} fill={light === 'sunset' ? '#ffdf9b' : '#fff3b0'} opacity={0.96} />}
    {!night && range(5).map((i) => <Cloud key={i} x={((rnd(`${seed}c${i}`, 0, w + 300) + t * (9 + i * 3)) % (w + 400)) - 200} y={rnd(`${seed}cy${i}`, h * 0.06, h * 0.3)} s={rnd(`${seed}cs${i}`, 0.6, 1.25)} o={light === 'sunset' ? 0.5 : 0.9} />)}
  </g>;
  const dim = <rect width={w} height={h} fill="#141040" opacity={DIM[light] || 0} style={{mixBlendMode: 'multiply'}} />;

  if (name === 'space') return <g>
    <rect width={w} height={h} fill="#0b0a2b" />
    {range(130).map((i) => <circle key={i} cx={(rnd(`${seed}x${i}`, 0, w) + w - ((t * (6 + (i % 4) * 5)) % w)) % w} cy={rnd(`${seed}y${i}`, 0, h)} r={rnd(`${seed}r${i}`, 1.2, 4.4)} fill={i % 9 ? '#fff' : '#ffd9a0'} opacity={0.5 + 0.5 * Math.abs(Math.sin(t + i))} />)}
    <circle cx={w * 0.8} cy={h * 0.22} r={118} fill="#e88b5a" /><circle cx={w * 0.8 - 30} cy={h * 0.22 - 26} r={26} fill="#d47443" /><circle cx={w * 0.8 + 40} cy={h * 0.22 + 30} r={36} fill="#d47443" />
    <ellipse cx={w * 0.8} cy={h * 0.22} rx={196} ry={34} fill="none" stroke="#ffe0b0" strokeWidth={15} opacity={0.85} transform={`rotate(-16 ${w * 0.8} ${h * 0.22})`} />
    <circle cx={w * 0.17} cy={h * 0.32} r={54} fill="#6fa7e8" /><circle cx={w * 0.17 - 14} cy={h * 0.32 - 10} r={17} fill="#8fc7a0" />
    {hills(g + 14, 12, '#8d87ad', 0, 'm')}{range(8).map((i) => <ellipse key={i} cx={rnd(`${seed}k${i}`, 0, w)} cy={rnd(`${seed}ky${i}`, g + 50, h - 20)} rx={rnd(`${seed}kr${i}`, 30, 84)} ry={15} fill="#77709a" />)}
    <Near name="space" light={light} w={w} h={h} ground={g} t={t} seed={seed} />
  </g>;

  if (name === 'sea') return <g>
    <defs><linearGradient id="sea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={night ? '#143a6b' : '#38b6df'} /><stop offset="1" stopColor={night ? '#081a3c' : '#0f5c9c'} /></linearGradient></defs>
    <rect width={w} height={h} fill="url(#sea)" />
    {range(6).map((i) => <path key={i} d={`M${w * (0.05 + i * 0.18)},0 l${w * 0.07},0 l${w * 0.05},${h} l${-w * 0.16},0 Z`} fill="#fff" opacity={0.05 + 0.03 * Math.sin(t * 0.7 + i)} />)}
    {hills(g + 10, 14, '#e8cf94', 0, 's')}
    {range(9).map((i) => {const x = rnd(`${seed}w${i}`, 0, w), n = rnd(`${seed}wn${i}`, 80, 230);
      return <path key={i} d={`M${x},${g + 40} q${Math.sin(t * 1.4 + i) * 34},${-n / 2} 0,${-n}`} stroke={i % 2 ? '#3da35d' : '#e8607c'} strokeWidth={19} fill="none" strokeLinecap="round" opacity={0.9} />;})}
    {range(5).map((i) => {const x = (rnd(`${seed}f${i}`, 0, w) + t * (46 + i * 14)) % (w + 220) - 110, y = rnd(`${seed}fy${i}`, h * 0.1, g * 0.68) + Math.sin(t * 2 + i) * 9;
      return <g key={i} transform={`translate(${x},${y})`} fill={['#ffb545', '#ff7d7d', '#ffe66d'][i % 3]}><ellipse rx={34} ry={21} /><path d="M-28,0 l-28,-20 l0,40 Z" /><circle cx={16} cy={-5} r={5} fill="#23233a" /></g>;})}
    {range(22).map((i) => <circle key={i} cx={rnd(`${seed}b${i}`, 0, w) + Math.sin(t * 2 + i) * 10} cy={h - ((rnd(`${seed}by${i}`, 0, h) + t * (50 + i * 3)) % h)} r={rnd(`${seed}br${i}`, 4, 14)} fill="none" stroke="#fff" strokeWidth={3} opacity={0.5} />)}
    <Near name="sea" light={light} w={w} h={h} ground={g} t={t} seed={seed} />
  </g>;

  if (name === 'room' || name === 'school') {
    const wall = name === 'room' ? ['#ffd9b8', '#f7bfa0'] : ['#cfe8df', '#aed3c6'];
    return <g>
      <rect width={w} height={h} fill={wall[0]} />{wide.map((i) => <rect key={i} x={i * 230 - 40} width={70} height={g} fill={wall[1]} opacity={0.35} />)}
      <rect y={g - 18} width={w} height={18} fill="#fff" opacity={0.75} /><rect y={g} width={w} height={h - g} fill={name === 'room' ? '#b9774f' : '#c9a06b'} />
      {range(4).map((i) => <rect key={i} y={g + (i + 1) * ((h - g) / 4)} width={w} height={4} fill="#000" opacity={0.08} />)}
      {name === 'room' ? <g>
        <g transform={`translate(${w * 0.14},${g * 0.2})`}><rect width={w * 0.2} height={g * 0.42} rx={14} fill="#fff" /><rect x={14} y={14} width={w * 0.2 - 28} height={g * 0.42 - 28} fill={a} /><rect x={w * 0.1 - 6} y={14} width={12} height={g * 0.42 - 28} fill="#fff" /></g>
        <g transform={`translate(${w * 0.68},${g * 0.26})`}><rect width={w * 0.22} height={20} rx={6} fill="#8a5a3c" />{range(6).map((i) => <rect key={i} x={14 + i * w * 0.033} y={-86 + (i % 3) * 14} width={w * 0.027} height={86 - (i % 3) * 14} rx={4} fill={['#e8607c', '#4f9be8', '#ffd44f', '#59b57a', '#8d6bd6', '#ff9f5a'][i]} />)}</g>
        <ellipse cx={w / 2} cy={(g + h) / 2} rx={w * 0.36} ry={(h - g) * 0.36} fill="#7a86d6" opacity={0.85} /><ellipse cx={w / 2} cy={(g + h) / 2} rx={w * 0.28} ry={(h - g) * 0.25} fill="#a3adee" /></g>
        : <g><rect x={w * 0.2} y={g * 0.16} width={w * 0.6} height={g * 0.48} rx={14} fill="#8a5a3c" /><rect x={w * 0.2 + 16} y={g * 0.16 + 16} width={w * 0.6 - 32} height={g * 0.48 - 32} fill="#2e6b52" />
          {range(3).map((i) => <path key={i} d={`M${w * 0.26},${g * (0.28 + i * 0.1)} h${w * (0.2 + 0.08 * (i % 2))}`} stroke="#fff" strokeWidth={6} opacity={0.45} strokeLinecap="round" />)}
          <circle cx={w * 0.66} cy={g * 0.38} r={g * 0.09} fill="none" stroke="#fff" strokeWidth={6} opacity={0.5} /></g>}
      <Near name={name} light={light} w={w} h={h} ground={g} t={t} seed={seed} />{dim}</g>;
  }

  const front = {
    forest: <g>{hills(g - 150, 60, '#8ecbb0', slow, 'a')}{range(7).map((i) => <Pine key={i} t={t} x={i * (w / 6) - slow} y={g - 60} s={rnd(`${seed}p${i}`, 1, 1.7)} />)}{hills(g - 26, 18, '#6bbf6a', mid, 'b')}
      {range(5).map((i) => <Tree key={i} t={t} x={rnd(`${seed}t${i}`, i * w / 5, (i + 1) * w / 5) - mid} y={g - 6} s={rnd(`${seed}ts${i}`, 1.1, 1.9)} />)}{hills(g, 9, '#56ad58', near, 'c')}
      {range(18).map((i) => <circle key={i} cx={rnd(`${seed}fl${i}`, 0, w)} cy={rnd(`${seed}fy${i}`, g + 40, h - 10)} r={9} fill={['#fff', '#ffd44f', '#ff9fb8'][i % 3]} />)}</g>,
    city: <g>{range(12).map((i) => <rect key={i} x={i * (w / 11) - 40 - slow} y={g - rnd(`${seed}h${i}`, 260, 560)} width={w / 11 - 6} height={600} fill="#a9b7dc" />)}
      {range(8).map((i) => {const x = i * (w / 7) - 50 - mid, n = rnd(`${seed}n${i}`, 190, 430), bw = w / 7 - 20;
        return <g key={i}><rect x={x} y={g - n} width={bw} height={n + 10} rx={8} fill={['#ff9f7f', '#7fb8e8', '#ffd27a', '#9d8ce0', '#7ccba2'][i % 5]} />
          {range(Math.floor(n / 72)).map((r) => range(3).map((c) => <rect key={`${r}${c}`} x={x + bw * (0.14 + c * 0.28)} y={g - n + 26 + r * 70} width={bw * 0.17} height={38} rx={5} fill={night || light === 'sunset' ? (random(`${seed}${i}${r}${c}`) > 0.35 ? '#ffe9a0' : '#42507f') : '#eaf6ff'} />))}</g>;})}
      <rect y={g - 4} width={w} height={h - g + 4} fill="#6a6f8c" /><rect y={g - 4} width={w} height={26} fill="#c9cbd8" />{wide.map((i) => <rect key={i} x={i * 230 - near} y={(g + h) / 2 + 24} width={120} height={14} rx={5} fill="#fff" opacity={0.8} />)}</g>,
    beach: <g><rect y={g - 150} width={w} height={170} fill="#2fa9d6" />{range(4).map((i) => <path key={i} d={`M0,${g - 120 + i * 34} ${wide.map((j) => `q57,${-13 * Math.sin(t * 2 + i + j)} 115,0 t115,0`).join(' ')}`} stroke="#fff" strokeWidth={6} fill="none" opacity={0.5} />)}{hills(g - 8, 8, '#f6dca0', near, 'b')}
      <g transform={`translate(${w * 0.1},${g + 10})`}><path d="M0,0 Q30,-170 90,-300" stroke="#a8764a" strokeWidth={28} fill="none" />{[-70, -30, 10, 50, 100, 150].map((r) => <path key={r} transform={`translate(90,-300) rotate(${r + Math.sin(t + r) * 3})`} d="M0,0 Q70,-46 150,10 Q70,-8 0,0 Z" fill="#46a15c" />)}</g></g>,
    snow: <g><path d={`M-50,${g} L${w * 0.2},${g - 440} L${w * 0.44},${g} Z`} fill="#9db6d6" /><path d={`M${w * 0.3},${g} L${w * 0.62},${g - 520} L${w * 1.02},${g} Z`} fill="#8aa5c9" /><path d={`M${w * 0.54},${g - 390} L${w * 0.62},${g - 520} L${w * 0.72},${g - 390} l-40,-24 l-34,34 l-36,-34 Z`} fill="#fff" />
      {range(7).map((i) => <Pine key={i} snow t={t} x={i * (w / 6) - mid} y={g - 6} s={rnd(`${seed}p${i}`, 1, 1.7)} />)}{hills(g - 8, 12, '#f4faff', near, 'c')}
      {range(80).map((i) => <circle key={i} cx={(rnd(`${seed}q${i}`, 0, w) + Math.sin(t + i) * 26)} cy={(rnd(`${seed}qy${i}`, 0, h) + t * (60 + (i % 5) * 22)) % h} r={rnd(`${seed}qr${i}`, 3, 8)} fill="#fff" opacity={0.9} />)}</g>,
    desert: <g>{hills(g - 110, 60, '#eeb673', slow, 'a')}{hills(g - 40, 26, '#e5a35d', mid, 'b')}{range(4).map((i) => <g key={i} transform={`translate(${rnd(`${seed}c${i}`, 0, w)},${g + 4}) scale(${rnd(`${seed}cs${i}`, 0.8, 1.4)})`} stroke="#4d9a5d" strokeWidth={34} strokeLinecap="round" fill="none"><path d="M0,0 V-170" /><path d="M0,-70 h-50 v-50" /><path d="M0,-100 h46 v-44" /></g>)}{hills(g, 9, '#f0bf7d', near, 'c')}</g>,
    castle: <g>{hills(g - 90, 44, '#8ecbb0', slow, 'a')}<g transform={`translate(${w * 0.5 - mid},${g})`}>{[[-250, 300], [160, 300], [-70, 420]].map(([x, n], i) => <g key={i}><rect x={x} y={-n} width={i === 2 ? 150 : 95} height={n} fill="#c9c4dd" /><path d={`M${x - 16},${-n} h${i === 2 ? 182 : 127} l${i === 2 ? -91 : -63},${-120} Z`} fill="#e8607c" /><rect x={x + (i === 2 ? 60 : 34)} y={-n + 50} width={28} height={54} rx={14} fill="#4d4870" /></g>)}<rect x={-160} y={-190} width={330} height={190} fill="#dad5ea" /><path d="M-42,0 v-86 a42,42 0 0 1 84,0 v86 Z" fill="#7b5236" /></g>{hills(g - 8, 12, '#63b765', near, 'c')}</g>,
    farm: <g>{hills(g - 110, 42, '#a8d88c', slow, 'a')}<g transform={`translate(${w * 0.76 - mid},${g})`}><rect x={-130} y={-190} width={260} height={194} fill="#d9574f" /><path d="M-152,-184 L0,-310 L152,-184 Z" fill="#8c3a3a" /><path d="M-52,2 v-112 h104 v112 Z" fill="#fff" /><path d="M-44,2 L44,-104 M44,2 L-44,-104" stroke="#d9574f" strokeWidth={10} /></g>{hills(g - 14, 14, '#82c65f', near, 'b')}
      {wide.map((i) => <g key={i} fill="#fff"><rect x={i * 230 - 60 - near} y={g - 70} width={20} height={90} rx={6} /><rect x={i * 230 - 60 - near} y={g - 52} width={232} height={13} /><rect x={i * 230 - 60 - near} y={g - 22} width={232} height={13} /></g>)}</g>,
  }[name] || null;
  const life = {name, light, w, h, ground: g, t, seed, pan};
  return <g>{sky}<Far {...life} />{front || hills(g, 10, '#56ad58', near, 'c')}<Near {...life} />{dim}</g>;
};

export const PLACES = ['forest', 'city', 'space', 'sea', 'room', 'school', 'beach', 'snow', 'desert', 'castle', 'farm'];

// Things a scene can show: each is drawn around (0,0), about 160 units wide.
const P = (d, fill, k) => <path key={k || d} d={d} fill={fill} />;
export const THINGS = {
  star: P('M0,-80 L23,-26 L80,-24 L36,12 L50,68 L0,36 L-50,68 L-36,12 L-80,-24 L-23,-26 Z', '#ffd44f'),
  heart: P('M0,66 Q-86,6 -74,-36 Q-58,-78 -14,-58 Q0,-50 0,-34 Q0,-50 14,-58 Q58,-78 74,-36 Q86,6 0,66 Z', '#ff5f7e'),
  bulb: <g><path d="M-26,30 Q-62,-4 -56,-38 Q-44,-82 0,-82 Q44,-82 56,-38 Q62,-4 26,30 Z" fill="#ffe066" /><rect x={-26} y={34} width={52} height={34} rx={9} fill="#8f98b8" /><path d="M-14,28 L-18,-20 L0,-6 L18,-20 L14,28" stroke="#e89b2c" strokeWidth={6} fill="none" /></g>,
  book: <g><path d="M0,-44 Q-40,-66 -82,-50 V50 Q-40,36 0,58 Z" fill="#4f9be8" /><path d="M0,-44 Q40,-66 82,-50 V50 Q40,36 0,58 Z" fill="#3b7fc6" /><path d="M-66,-28 Q-36,-38 -14,-24 M-66,-4 Q-36,-14 -14,0 M66,-28 Q36,-38 14,-24 M66,-4 Q36,-14 14,0" stroke="#fff" strokeWidth={6} fill="none" /></g>,
  rocket: <g><path d="M0,-92 Q48,-46 34,42 H-34 Q-48,-46 0,-92 Z" fill="#f4f6ff" /><path d="M-34,2 L-70,58 L-32,42 Z M34,2 L70,58 L32,42 Z" fill="#e8607c" /><circle cy={-24} r={19} fill="#4f9be8" /><path d="M-18,46 Q0,104 18,46 Z" fill="#ffb545" /></g>,
  key: <g fill="#ffcf4a"><path d="M-36,-34 a34,34 0 1 0 1,0 Z M-36,-16 a16,16 0 1 1 -1,0 Z" fillRule="evenodd" /><rect x={-6} y={-9} width={86} height={18} rx={6} /><rect x={42} y={4} width={14} height={28} /><rect x={64} y={4} width={14} height={22} /></g>,
  gift: <g><rect x={-62} y={-26} width={124} height={90} rx={8} fill="#8d6bd6" /><rect x={-72} y={-48} width={144} height={34} rx={8} fill="#a486ea" /><rect x={-13} y={-48} width={26} height={112} fill="#ffd44f" /><path d="M0,-48 Q-60,-96 -44,-52 Z M0,-48 Q60,-96 44,-52 Z" fill="#ffd44f" /></g>,
  apple: <g><path d="M0,-34 Q-70,-62 -70,4 Q-58,76 0,58 Q58,76 70,4 Q70,-62 0,-34 Z" fill="#e8505b" /><path d="M0,-34 Q2,-62 18,-74" stroke="#7b5236" strokeWidth={9} fill="none" /><path d="M10,-56 Q44,-84 56,-54 Q34,-40 10,-56 Z" fill="#59b57a" /></g>,
  clock: <g><circle r={72} fill="#fff" stroke="#4f5b8c" strokeWidth={13} /><path d="M0,0 V-42 M0,0 L30,16" stroke="#2b2440" strokeWidth={10} strokeLinecap="round" /></g>,
  house: <g><rect x={-54} y={-20} width={108} height={86} fill="#ffe0b8" /><path d="M-78,-14 L0,-84 L78,-14 Z" fill="#e8607c" /><rect x={-17} y={12} width={34} height={54} rx={5} fill="#7b5236" /></g>,
  tree: <Tree x={0} y={72} s={0.72} />,
  drop: P('M0,-82 Q62,2 52,32 Q36,74 0,74 Q-36,74 -52,32 Q-62,2 0,-82 Z', '#46a8ee'),
  bolt: P('M16,-84 L-46,12 H-6 L-18,82 L48,-20 H8 Z', '#ffc83a'),
  flag: <g><rect x={-46} y={-78} width={11} height={156} rx={5} fill="#8f98b8" /><path d="M-35,-74 Q10,-94 58,-66 L48,-14 Q6,-38 -35,-18 Z" fill="#ff7d5a" /></g>,
  gear: <g fill="#8f98b8">{range(8).map((i) => <rect key={i} x={-13} y={-80} width={26} height={160} rx={6} transform={`rotate(${i * 22.5})`} opacity={i % 2 ? 0 : 1} />)}<circle r={56} /><circle r={22} fill="#fff" /></g>,
  chart: <g><rect x={-66} y={4} width={34} height={64} rx={6} fill="#59b57a" /><rect x={-17} y={-34} width={34} height={102} rx={6} fill="#4f9be8" /><rect x={32} y={-76} width={34} height={144} rx={6} fill="#ff7d5a" /></g>,
  globe: <g><circle r={72} fill="#46a8ee" /><path d="M-46,-40 Q-10,-66 6,-34 Q-2,-6 -34,-4 Q-62,-14 -46,-40 Z M12,10 Q56,-4 50,30 Q28,62 8,46 Z" fill="#59b57a" /></g>,
  check: <g><circle r={74} fill="#3fb578" /><path d="M-34,2 L-10,28 L36,-26" stroke="#fff" strokeWidth={17} fill="none" strokeLinecap="round" strokeLinejoin="round" /></g>,
  cross: <g><circle r={74} fill="#e8505b" /><path d="M-26,-26 L26,26 M26,-26 L-26,26" stroke="#fff" strokeWidth={17} strokeLinecap="round" /></g>,
  question: <g><circle r={74} fill="#8d6bd6" /><path d="M-24,-20 Q-22,-46 2,-46 Q28,-44 26,-18 Q24,0 2,8 V18" stroke="#fff" strokeWidth={14} fill="none" strokeLinecap="round" /><circle cx={2} cy={42} r={9} fill="#fff" /></g>,
};

// FRIDAY's own cartoon cast, drawn as SVG: every body, face and movement here is original.
// An actor stands with its feet at (0,0) and is about 400 units tall; the scene scales and places it.
import React from 'react';

const TAU = Math.PI * 2;
const INK = '#2b2440';

// ear, snout, tail and belly of each kind; the colour can be changed by the script
export const CAST = {
  fox: {body: '#f2803a', belly: '#fff1dd', ear: 'point', snout: 'long', tail: 'bushy'},
  cat: {body: '#8d9bb8', belly: '#eef2fb', ear: 'point', snout: 'small', tail: 'thin'},
  dog: {body: '#c98f55', belly: '#fbead2', ear: 'flop', snout: 'big', tail: 'short'},
  bear: {body: '#9a6a48', belly: '#e9c9a4', ear: 'round', snout: 'big', tail: ''},
  rabbit: {body: '#e9e2ef', belly: '#ffffff', ear: 'long', snout: 'small', tail: 'puff'},
  owl: {body: '#7f6bb0', belly: '#e8defa', ear: 'tuft', snout: 'beak', tail: '', wings: true},
  penguin: {body: '#34466e', belly: '#ffffff', ear: '', snout: 'beak', tail: '', wings: true},
  dragon: {body: '#4fb37a', belly: '#f7e7a1', ear: 'horn', snout: 'big', tail: 'spike'},
  robot: {body: '#7fb4c9', belly: '#dff4fb', ear: 'antenna', snout: '', tail: '', robot: true},
  alien: {body: '#8fd46a', belly: '#d9f7c4', ear: 'antenna', snout: '', tail: ''},
  girl: {body: '#f3c6a2', belly: '#ff7f9f', ear: 'hairlong', snout: 'human', tail: '', human: true, hair: '#5a3420'},
  boy: {body: '#f0bd94', belly: '#4f9be8', ear: 'hairshort', snout: 'human', tail: '', human: true, hair: '#2f2622'},
  person: {body: '#f0c39c', belly: '#3f8f7d', ear: 'none', snout: 'human', tail: '', human: true, hair: '#3a2820'},
  grandpa: {body: '#efc3a0', belly: '#6d8f6a', ear: 'bald', snout: 'human', tail: '', human: true, hair: '#eceaf2'},
};

const shade = (hex, k) => {
  const n = parseInt(hex.slice(1), 16);
  const f = (v) => Math.max(0, Math.min(255, Math.round(k < 0 ? v * (1 + k) : v + (255 - v) * k)));
  return `rgb(${f(n >> 16)},${f((n >> 8) & 255)},${f(n & 255)})`;
};

const Ear = ({kind, c, inner, hair}) => {
  if (kind === 'point') return [-1, 1].map((s) => (
    <g key={s} transform={`scale(${s},1)`}>
      <path d="M22,-62 Q58,-132 84,-116 Q100,-70 78,-28 Z" fill={c} />
      <path d="M44,-66 Q64,-104 76,-98 Q84,-72 70,-46 Z" fill={inner} />
    </g>));
  if (kind === 'round') return [-1, 1].map((s) => (
    <g key={s}><circle cx={s * 64} cy={-66} r={31} fill={c} /><circle cx={s * 64} cy={-64} r={16} fill={inner} /></g>));
  if (kind === 'flop') return [-1, 1].map((s) => (
    <path key={s} transform={`scale(${s},1)`} d="M58,-64 Q112,-74 112,-8 Q108,34 84,26 Q66,-6 58,-64 Z" fill={shade(c, -0.28)} />));
  if (kind === 'long') return [-1, 1].map((s) => (
    <g key={s} transform={`rotate(${s * 12}) translate(${s * 30},-78)`}>
      <ellipse rx={21} ry={74} cy={-48} fill={c} /><ellipse rx={10} ry={54} cy={-44} fill="#f6b9c8" />
    </g>));
  if (kind === 'tuft') return [-1, 1].map((s) => (
    <path key={s} transform={`scale(${s},1)`} d="M34,-72 L88,-122 L82,-38 Z" fill={shade(c, -0.2)} />));
  if (kind === 'horn') return [-1, 1].map((s) => (
    <path key={s} transform={`scale(${s},1)`} d="M28,-72 Q40,-124 70,-128 Q62,-92 64,-56 Z" fill="#f7e7a1" />));
  if (kind === 'antenna') return [-1, 1].map((s) => (
    <g key={s}><path d={`M${s * 30},-74 Q${s * 34},-108 ${s * 52},-124`} stroke={shade(c, -0.3)} strokeWidth={8} fill="none" strokeLinecap="round" />
      <circle cx={s * 52} cy={-128} r={13} fill="#ffd44f" /></g>));
  if (kind === 'hairlong') return (
    <path d="M-92,30 Q-112,-104 0,-108 Q112,-104 92,30 Q100,72 74,78 Q78,0 60,-34 Q0,-74 -60,-34 Q-78,0 -74,78 Q-100,72 -92,30 Z" fill={hair} />);
  if (kind === 'hairshort') return (
    <path d="M-88,-10 Q-98,-104 0,-110 Q98,-104 88,-10 Q74,-44 44,-54 Q-10,-40 -58,-56 Q-80,-40 -88,-10 Z" fill={hair} />);
  if (kind === 'curly') return <g fill={hair}>{[[-82, -26], [-74, -66], [-44, -96], [0, -108], [44, -96], [74, -66], [82, -26]].map(([x, y]) => <circle key={x} cx={x} cy={y} r={30} />)}<path d="M-78,-40 Q0,-92 78,-40 Q60,-110 0,-112 Q-60,-110 -78,-40 Z" /></g>;
  if (kind === 'bald') return [-1, 1].map((s) => <ellipse key={s} cx={s * 84} cy={-4} rx={20} ry={32} fill={hair} />);
  return null;
};

const Tail = ({kind, c, belly, t}) => {
  const a = Math.sin(t * TAU * 0.9) * 12;
  if (kind === 'bushy') return <g transform={`translate(52,-84) rotate(${a})`}>
    <path d="M0,0 Q86,14 104,-60 Q112,-112 84,-132 Q92,-76 44,-58 Q8,-46 0,0 Z" fill={c} /><path d="M104,-62 Q112,-112 84,-132 Q88,-92 76,-76 Z" fill={belly} /></g>;
  if (kind === 'thin') return <path transform={`translate(52,-76) rotate(${a})`} d="M0,0 Q74,6 66,-62 Q62,-98 84,-108" stroke={c} strokeWidth={20} fill="none" strokeLinecap="round" />;
  if (kind === 'short') return <path transform={`translate(56,-92) rotate(${a * 2})`} d="M0,0 Q34,-10 44,-46" stroke={c} strokeWidth={20} fill="none" strokeLinecap="round" />;
  if (kind === 'puff') return <circle cx={66} cy={-74} r={24} fill="#fff" />;
  if (kind === 'spike') return <g transform={`translate(48,-60) rotate(${a})`}><path d="M0,-18 Q80,0 118,-56 Q76,40 0,26 Z" fill={c} /><path d="M118,-56 l24,-20 l-4,34 Z" fill="#f7e7a1" /></g>;
  return null;
};

const Eyes = ({mood, blink, look, robot, owl}) => {
  const r = owl ? 27 : 19;
  return [-1, 1].map((s) => {
    const x = s * 36;
    if (mood === 'sleepy' || blink) return <path key={s} d={`M${x - 17},-14 q17,13 34,0`} stroke={INK} strokeWidth={7} fill="none" strokeLinecap="round" />;
    if (mood === 'happy') return <path key={s} d={`M${x - 17},-8 q17,-24 34,0`} stroke={INK} strokeWidth={8} fill="none" strokeLinecap="round" />;
    const big = mood === 'surprised' ? 1.28 : 1;
    return (
      <g key={s}>
        {robot ? <rect x={x - 22} y={-34} width={44} height={40} rx={10} fill="#12313d" /> : <ellipse cx={x} cy={-14} rx={r * big} ry={(r + 5) * big} fill="#fff" />}
        <circle cx={x + look * 6} cy={-12} r={(robot ? 11 : 12) * big} fill={robot ? '#7ef3ff' : INK} />
        <circle cx={x + look * 6 + 4} cy={-17} r={4} fill="#fff" />
        {mood === 'sad' && <path d={`M${x - s * 17},-55 L${x + s * 20},-39`} stroke={INK} strokeWidth={7} strokeLinecap="round" />}
        {mood === 'angry' && <path d={`M${x - s * 20},-34 L${x + s * 18},-52`} stroke={INK} strokeWidth={8} strokeLinecap="round" />}
      </g>);
  });
};

const Mouth = ({open, mood, snout, robot}) => {
  if (robot) return <g>{[-2, -1, 0, 1, 2].map((i) => {
    const h = 6 + open * 26 * (1 - Math.abs(i) * 0.24);
    return <rect key={i} x={i * 13 - 5} y={34 - h / 2} width={10} height={h} rx={4} fill="#12313d" />;
  })}</g>;
  if (snout === 'beak') return <g>
    <path d={`M-22,10 Q0,-8 22,10 L0,${30} Z`} fill="#ffb545" />
    <path d={`M-14,${17} Q0,${22 + open * 34} 14,${17} Z`} fill="#e88f22" /></g>;
  if (open > 0.06) return <g>
    <ellipse cx={0} cy={36} rx={17 + open * 8} ry={4 + open * 20} fill="#7a2338" />
    <ellipse cx={0} cy={40 + open * 12} rx={10 + open * 4} ry={open * 8} fill="#ff8fa3" /></g>;
  const d = mood === 'sad' || mood === 'angry' ? 'M-18,42 q18,-16 36,0' : mood === 'surprised' ? 'M-7,36 a7,9 0 1 0 14,0 a7,9 0 1 0 -14,0' : 'M-22,30 q22,20 44,0';
  return <path d={d} stroke={INK} strokeWidth={6} fill="none" strokeLinecap="round" />;
};

const HATS = {
  cap: <g><path d="M-84,-42 Q-80,-116 0,-118 Q80,-116 84,-42 Z" fill="#d9574f" /><path d="M20,-50 Q110,-56 122,-34 Q70,-30 20,-36 Z" fill="#b8433c" /></g>,
  crown: <path d="M-66,-62 L-74,-132 L-34,-100 L0,-142 L34,-100 L74,-132 L66,-62 Z" fill="#ffd44f" stroke="#d9a21f" strokeWidth={5} />,
  straw: <g><ellipse cx={0} cy={-58} rx={126} ry={20} fill="#e9c46a" /><path d="M-62,-60 Q-58,-124 0,-126 Q58,-124 62,-60 Z" fill="#f1d285" /><path d="M-62,-66 Q0,-54 62,-66 L61,-80 Q0,-68 -61,-80 Z" fill="#c8553d" /></g>,
  helmet: <g><path d="M-92,-34 Q-88,-120 0,-122 Q88,-120 92,-34 Z" fill="#ffb545" /><rect x={-100} y={-44} width={200} height={16} rx={8} fill="#e89b2c" /></g>,
};

// act: idle | walk | run | jump | wave | point | dance | sit | sleep | think | cheer
export const Actor = ({kind = 'fox', color, act = 'idle', mood = 'normal', t = 0, open = 0, flip = false, seed = 0, person, at = 0, gaze = null}) => {
  const me = kind === 'person' ? person || {} : null;
  const base = CAST[kind] || CAST.fox;
  const k = me ? {...base, body: me.skin || base.body, hair: me.hairColor || base.hair, ear: {long: 'hairlong', short: 'hairshort', curly: 'curly', bald: 'none', sides: 'bald'}[me.hair] || 'hairshort'} : base;
  const skin = k.body;
  const c = k.human ? skin : (color || k.body);
  const shirt = k.human ? (color || k.belly) : c;
  const line = shade(k.human ? k.belly : k.body, -0.35);
  const q = Math.max(0, t - at);                                // since this act began: a jump starts on the ground, not in the air
  const step = act === 'run' ? 2.6 : 1.5;
  const go = act === 'walk' || act === 'run' ? Math.sin(q * TAU * step) : 0;
  const hop = act === 'jump' || act === 'cheer' ? Math.abs(Math.sin(q * TAU * 0.625)) * 88
    : act === 'dance' ? Math.abs(Math.sin(q * TAU * 1.2)) * 24 : act === 'walk' || act === 'run' ? Math.abs(go) * 12 : 0;
  const breath = Math.sin((t + seed) * TAU * 0.32) * 0.012;
  const squash = act === 'jump' || act === 'cheer' ? Math.max(0, 1 - hop / 26) * 0.1 : at > 0 && q < 0.36 ? Math.sin((q / 0.36) * Math.PI) * 0.07 : 0;   // a new pose begins with a small crouch
  const lean = act === 'dance' ? Math.sin(q * TAU * 1.2) * 9 : act === 'run' ? 8 : 0;
  const asleep = act === 'sleep';
  const m = asleep ? 'sleepy' : mood;
  const blink = ((t + seed * 1.7) % 3.4) < 0.13;
  const nod = asleep ? 14 : open * 3 * Math.sin(t * 11) + Math.sin((t + seed) * 1.3) * 2;
  const wave = act === 'wave' ? -138 + Math.sin(q * TAU * 1.9) * 22 : act === 'cheer' ? -122 + Math.sin(q * TAU * 1.7) * 12
    : act === 'point' ? -88 : act === 'think' ? -128 : act === 'dance' ? -70 + Math.sin(q * TAU * 1.2) * 60 : 14 + go * 34 + open * 14 * Math.sin(t * 6);
  const other = act === 'cheer' ? 122 - Math.sin(q * TAU * 1.7) * 12 : act === 'dance' ? 70 + Math.sin(q * TAU * 1.2) * 60 : -14 + go * 34 - open * 9 * Math.sin(t * 5);
  const sit = act === 'sit' ? 44 : 0;
  const w = k.wings ? 34 : 28;
  const arm = (side, a) => (
    <g transform={`translate(${side * 56},-168) rotate(${side === 1 ? a : a})`}>
      <path d={`M0,0 Q${side * 8},40 ${side * 4},78`} stroke={k.human ? shirt : k.wings ? shade(c, -0.14) : c} strokeWidth={w} fill="none" strokeLinecap="round" />
      {!k.wings && <circle cx={side * 4} cy={82} r={17} fill={k.human ? skin : shade(c, k.robot ? -0.25 : 0.12)} />}
    </g>);
  return (
    <g transform={flip ? 'scale(-1,1)' : ''}>
      <ellipse cx={0} cy={4} rx={82 - hop * 0.35} ry={13 - hop * 0.05} fill="rgba(20,15,40,.24)" />
      <g transform={`translate(0,${-hop + sit}) rotate(${lean}) scale(${1 + squash - breath},${1 - squash + breath})`}>
        <Tail kind={k.tail} c={c} belly={k.belly} t={t + seed} />
        {[-1, 1].map((s) => (
          <g key={s} transform={`translate(${s * 28},-58) rotate(${s * go * 30 + (sit ? s * -72 : 0)})`}>
            <path d="M0,0 L0,44" stroke={k.human ? '#3c4a78' : shade(c, -0.12)} strokeWidth={30} strokeLinecap="round" />
            <ellipse cx={6} cy={52} rx={25} ry={14} fill={k.human ? '#3a2f3f' : k.snout === 'beak' ? '#ffb545' : shade(c, -0.25)} />
          </g>))}
        {arm(-1, other)}
        {k.robot ? <rect x={-66} y={-196} width={132} height={148} rx={26} fill={c} stroke={line} strokeWidth={5} />
          : <path d="M-62,-150 Q-62,-204 0,-204 Q62,-204 62,-150 L72,-82 Q70,-40 0,-40 Q-70,-40 -72,-82 Z" fill={shirt} />}
        {k.robot ? <g><rect x={-40} y={-168} width={80} height={62} rx={12} fill={k.belly} /><circle cx={-16} cy={-138} r={9} fill="#ff7272" /><circle cx={14} cy={-138} r={9} fill="#ffd44f" /></g>
          : k.human ? <path d="M-26,-203 Q0,-176 26,-203 Z" fill={skin} /> : <ellipse cx={0} cy={-104} rx={43} ry={56} fill={k.belly} />}
        {arm(1, -wave < 0 && act !== 'wave' && act !== 'cheer' && act !== 'point' && act !== 'think' && act !== 'dance' ? -wave : wave)}
        <g transform={`translate(0,-262) rotate(${nod})`}>
          {k.human && k.ear === 'hairlong' ? <path d="M-94,-10 Q-104,96 -60,92 L60,92 Q104,96 94,-10 Z" fill={k.hair} /> : null}
          {!k.human && <Ear kind={k.ear} c={c} inner={shade(k.belly, -0.12)} />}
          {k.robot ? <rect x={-88} y={-76} width={176} height={148} rx={36} fill={c} stroke={line} strokeWidth={5} />
            : <ellipse cx={0} cy={0} rx={kind === 'alien' ? 98 : 90} ry={kind === 'alien' ? 74 : 80} fill={c} />}
          {k.human && <Ear kind={k.ear} hair={k.hair} />}
          {k.snout === 'long' && <path d="M-88,8 Q-40,-6 0,14 Q40,-6 88,8 Q70,78 0,80 Q-70,78 -88,8 Z" fill={k.belly} />}
          {(k.snout === 'big' || k.snout === 'small') && <ellipse cx={0} cy={32} rx={k.snout === 'big' ? 52 : 36} ry={k.snout === 'big' ? 38 : 28} fill={k.belly} />}
          {kind === 'owl' && [-1, 1].map((s) => <circle key={s} cx={s * 37} cy={-12} r={40} fill={k.belly} />)}
          {kind === 'penguin' && <path d="M-70,10 Q-72,-46 -34,-42 Q0,-38 0,-18 Q0,-38 34,-42 Q72,-46 70,10 Q50,66 0,68 Q-50,66 -70,10 Z" fill="#fff" />}
          <Eyes mood={m} blink={blink} look={gaze === null ? Math.sin((t + seed) * 0.9) * 0.7 : gaze * (flip ? -1 : 1)} robot={k.robot} owl={kind === 'owl'} />
          {['long', 'big', 'small'].includes(k.snout) && <ellipse cx={0} cy={12} rx={k.snout === 'big' ? 17 : 12} ry={k.snout === 'big' ? 12 : 9} fill={INK} />}
          {k.snout === 'human' && <path d="M-5,8 q6,8 11,0" stroke={shade(skin, -0.3)} strokeWidth={5} fill="none" strokeLinecap="round" />}
          <Mouth open={open} mood={m} snout={k.snout} robot={k.robot} />
          {me && me.beard && <path d="M-66,16 Q-52,34 -26,24 Q0,14 26,24 Q52,34 66,16 Q70,86 0,96 Q-70,86 -66,16 Z M-17,38 Q0,56 17,38 Q0,32 -17,38 Z" fillRule="evenodd" fill={k.hair} />}
          {me && me.glasses && <g fill="none" stroke="#241a16" strokeWidth={6}><circle cx={-36} cy={-13} r={27} /><circle cx={36} cy={-13} r={27} /><path d="M-9,-15 Q0,-22 9,-15" /></g>}
          {me && HATS[me.hat]}
          {kind === 'grandpa' && <path d="M-40,26 Q0,8 40,26 Q24,38 0,30 Q-24,38 -40,26 Z" fill={k.hair} />}
          {!k.robot && k.snout !== 'beak' && [-1, 1].map((s) => <ellipse key={s} cx={s * 62} cy={22} rx={13} ry={9} fill="#ff8f8f" opacity={0.4} />)}
        </g>
      </g>
      {asleep && [0, 1, 2].map((i) => {
        const p = ((t * 0.5 + i / 3) % 1);
        return <text key={i} transform={flip ? 'scale(-1,1)' : ''} x={(flip ? -1 : 1) * (80 + p * 46)} y={-330 - p * 90} fontSize={26 + p * 26} fontWeight={800} fill="#fff" opacity={1 - p}>z</text>;
      })}
    </g>);
};

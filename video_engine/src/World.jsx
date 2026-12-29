// The world as a stage: a real map the camera flies over, countries that light up, pins and figures on them, and countries as round
// friends in their flags who talk to each other. core/youtube_world.py gives the borders, the boxes and the flags' files.
import React from 'react';
import {AbsoluteFill, Easing, Img, interpolate, spring, staticFile, useVideoConfig} from 'remotion';

const FONT = '"Segoe UI",Ubuntu,"DejaVu Sans",sans-serif', INK = '#0b1020';
const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'};
const pop = (s, at) => spring({frame: Math.max(0, (s - at) * 30), fps: 30, config: {damping: 11}});
// A long sentence comes a few words at a time.
const piece = (l, s, most) => {
  const all = l.text.split(' '), n = Math.ceil(all.length / most), per = Math.ceil(all.length / n);
  const i = Math.min(n - 1, Math.max(0, Math.floor(((s - l.from) / l.dur) * n)));
  return all.slice(i * per, (i + 1) * per).join(' ');
};
const speaking = (lines, s) => lines.find((l) => s >= l.from && s <= l.from + l.dur);
const open = (l, s) => (l ? (Number(l.env?.[Math.floor((s - l.from) * 15)]) || 0) / 9 : 0);

// Friendly traditional headwear, drawn on a circle of radius 100 whose top is at y = -100.
const HATS = {
  kalpak: <g><path d="M-52,-78 Q-30,-190 0,-212 Q30,-190 52,-78 Q0,-104 -52,-78Z" fill="#f7f4ea" /><path d="M0,-208 V-94" stroke="#cfc8b4" strokeWidth={4} /><path d="M-64,-70 Q0,-112 64,-70 L56,-94 Q0,-134 -56,-94Z" fill="#26211f" /></g>,
  fur: <g><path d="M-52,-92 Q-44,-158 0,-162 Q44,-158 52,-92Z" fill="#b3263a" /><path d="M-70,-64 Q0,-116 70,-64 Q82,-92 60,-106 Q0,-140 -60,-106 Q-82,-92 -70,-64Z" fill="#6b4630" /><circle cy={-164} r={9} fill="#f1c84c" /></g>,
  skullcap: <g><path d="M-66,-72 L-54,-134 Q0,-152 54,-134 L66,-72 Q0,-112 -66,-72Z" fill="#1d1d24" />{[-32, 0, 32].map((x) => <path key={x} d={`M${x},-128 q12,14 0,30 q-12,-14 0,-30`} fill="#fff" />)}</g>,
  wool: <g>{[...Array(17).keys()].map((i) => <circle key={i} cx={-72 + (i % 6) * 29} cy={-92 - Math.floor(i / 6) * 28 - (i % 2) * 8} r={23} fill={i % 3 ? '#f4efe3' : '#e6dfce'} stroke="#c9c1ac" strokeWidth={3} />)}</g>,
  beret: <g><ellipse cx={12} cy={-104} rx={76} ry={28} fill="#22355f" transform="rotate(-9 0 -100)" /><path d="M12,-130 v-14" stroke="#22355f" strokeWidth={9} strokeLinecap="round" /></g>,
  brim: <g><ellipse cy={-80} rx={104} ry={19} fill="#a9733f" /><path d="M-50,-84 Q-54,-152 0,-146 Q54,-152 50,-84Z" fill="#c08a51" /><path d="M-51,-98 h102 v14 h-102Z" fill="#5b3a20" /></g>,
  top: <g><ellipse cy={-86} rx={78} ry={13} fill="#17171d" /><path d="M-48,-88 L-52,-178 H52 L48,-88Z" fill="#23232c" /><path d="M-49,-110 h98 v18 h-98Z" fill="#b3263a" /></g>,
  turban: <g><path d="M-74,-66 Q-92,-128 -20,-146 Q70,-160 76,-90 Q78,-70 70,-62 Q0,-112 -74,-66Z" fill="#f4efe3" />{[-20, 4, 28].map((x, i) => <path key={i} d={`M-72,${-72 - i * 20} Q${x},${-140 - i * 6} 72,${-84 - i * 16}`} fill="none" stroke="#cfc6ae" strokeWidth={5} />)}<circle cy={-108} r={9} fill="#c33" /></g>,
  crown: <path d="M-56,-78 L-66,-146 L-32,-114 L0,-160 L32,-114 L66,-146 L56,-78 Q0,-108 -56,-78Z" fill="#f6c945" />,
};

const Eyes = ({mood, t, look, seed}) => {
  const blink = (t + seed) % 3.4 < 0.12, y = -22, ink = {stroke: INK, strokeWidth: 7, strokeLinecap: 'round', fill: 'none'};
  if (blink || mood === 'sleepy') return <g {...ink}><path d={`M-46,${y} h30`} /><path d={`M16,${y} h30`} /></g>;
  if (mood === 'happy' || mood === 'laughing' || mood === 'proud' || mood === 'excited') return <g {...ink} strokeWidth={9}><path d={`M-48,${y + 8} q16,-26 32,0`} /><path d={`M16,${y + 8} q16,-26 32,0`} /></g>;
  const big = mood === 'surprised' || mood === 'scared' ? 1.28 : 1, low = mood === 'sad' || mood === 'crying', cross = mood === 'angry';
  return <g>{[-31, 31].map((x) => <g key={x} transform={`translate(${x},${y}) scale(${big})`}>
    <ellipse rx={16} ry={20} fill="#fff" stroke={INK} strokeWidth={5} /><circle cx={look * 6} cy={3} r={6} fill={INK} />
    {low || cross ? <path d={(x < 0) === low ? 'M-22,-10 L20,-26' : 'M-20,-26 L22,-10'} stroke={INK} strokeWidth={8} strokeLinecap="round" /> : null}</g>)}
  {mood === 'crying' ? <path d={`M-31,${y + 24} q-10,18 0,26 q10,-8 0,-26`} fill="#8fd4ff" stroke={INK} strokeWidth={3} /> : null}</g>;
};

export const Ball = ({c, size, t, mood, mouth, talking, look = 0, seed = 0}) => {
  const hop = talking ? Math.abs(Math.sin(t * 5.2)) * 0.11 : Math.abs(Math.sin(t * 1.7 + seed)) * 0.015, squash = 1 + mouth * 0.06, r = size / 2;
  return <div style={{position: 'relative', width: size, height: size, transform: `translateY(${-hop * size}px) scale(${1 / squash},${squash}) rotate(${Math.sin(t * 2.1 + seed) * (talking ? 5 : 2)}deg)`, transformOrigin: '50% 100%'}}>
    <Img src={staticFile(c.flag)} style={{position: 'absolute', left: 0, top: 0, width: size, height: size, borderRadius: '50%', objectFit: 'cover'}} />
    <svg viewBox="-100 -100 200 200" width={size} height={size} style={{position: 'absolute', left: 0, top: 0, overflow: 'visible'}}>
      <defs><radialGradient id="shine" cx="34%" cy="26%" r="80%"><stop offset="0" stopColor="#fff" stopOpacity=".5" /><stop offset=".45" stopColor="#fff" stopOpacity="0" /><stop offset="1" stopColor="#000" stopOpacity=".42" /></radialGradient></defs>
      <circle r={98} fill="url(#shine)" stroke={INK} strokeWidth={6} />
      <Eyes mood={mood} t={t} look={look} seed={seed} />
      {talking ? <ellipse cy={24} rx={13 + mouth * 9} ry={4 + mouth * 17} fill="#4a1420" stroke={INK} strokeWidth={5} /> : null}
      {c.hat && HATS[c.hat] ? <g stroke={INK} strokeWidth={5} strokeLinejoin="round">{HATS[c.hat]}</g> : null}
    </svg></div>;
};

const Pin = ({x, y, k, text, colour, u}) => <g transform={`translate(${x},${y - (1 - k) * 60 * u}) scale(${u})`} opacity={Math.min(1, k * 1.5)}>
  <path d="M0,0 C-8,-20 -24,-30 -24,-50 A24,24 0 1 1 24,-50 C24,-30 8,-20 0,0Z" fill={colour} stroke="#fff" strokeWidth={5} /><circle cy={-50} r={9} fill="#fff" />
  {text ? <g transform="translate(0,-112)"><rect x={-text.length * 10.5 - 18} y={-26} width={text.length * 21 + 36} height={50} rx={12} fill={INK} stroke={colour} strokeWidth={4} /><text textAnchor="middle" y={10} fontSize={32} fontWeight={800} fontFamily={FONT} fill="#fff">{text}</text></g> : null}</g>;

export const World = ({sc, s, film}) => {
  const {width: w, height: h} = useVideoConfig(), tall = h > w;
  const mh = tall ? h * 0.64 : h, midY = tall ? 0.57 : 0.37;
  // the camera: from the last scene's view to this one's, then a little towards whoever speaks
  const keys = [{t: 0, v: sc.before || [sc.view[0], sc.view[1], sc.view[2] * 1.5]}, {t: 1.0, v: sc.view}];
  for (const l of sc.lines) {
    const b = film.world.boxes[l.iso];
    if (!b || !sc.show.includes(l.iso) || l.from < 1 || sc.show.length < 2) continue;
    keys.push({t: Math.max(l.from, keys[keys.length - 1].t + 0.01), v: null}, {t: l.from + 0.7, v: [sc.view[0] * 0.78 + b[0] * 0.22, sc.view[1] * 0.78 + b[1] * 0.22, sc.view[2] * 0.93]});
  }
  let v = keys[0].v, held = keys[0].v;
  for (let i = 0; i < keys.length; i++) {
    const k = keys[i], next = keys[i + 1];
    if (k.v) held = k.v;
    if (s < k.t) break;
    v = next && next.v ? held.map((q, j) => interpolate(s, [k.t, next.t], [q, next.v[j]], {...clamp, easing: Easing.inOut(Easing.cubic)})) : held;
  }
  const scale = w / v[2], put = (x, y) => [(x - v[0]) * scale + w / 2, (y - v[1]) * scale + mh * midY];
  const talk = speaking(sc.lines, s), row = sc.balls, n = row.length;
  const size = tall ? Math.min(212, (w * 0.84) / Math.max(2, n) - 14) : Math.min(150, (w * 0.8) / Math.max(4, n) - 18);
  const u = tall ? 1 : 0.95, who = row.findIndex((b) => b.id === talk?.who);
  const line = talk || sc.lines.find((l) => s > l.from && s < l.from + l.dur + 0.24), colour = (iso) => film.world.colours[iso] || '#3f8fd0';
  return <AbsoluteFill style={{background: '#0a1430', overflow: 'hidden'}}>
    <svg width={w} height={mh} style={{position: 'absolute', top: 0}}>
      <defs><radialGradient id="sea" cx="50%" cy="42%" r="80%"><stop offset="0" stopColor="#1d4a86" /><stop offset="1" stopColor="#0b1b42" /></radialGradient></defs>
      <rect width={w} height={mh} fill="url(#sea)" />
      <g transform={`translate(${w / 2 - v[0] * scale},${mh * midY - v[1] * scale}) scale(${scale})`} strokeLinejoin="round">
        {sc.land.map((id) => sc.show.includes(id) ? null : <path key={id} d={film.world.paths[id]} fill="#33456f" stroke="#1a274a" strokeWidth={1.6 / scale} />)}
        {sc.show.map((id, i) => {
          const k = pop(s, 0.5 + i * 0.16), lit = talk?.iso === id;
          return <g key={id}><path d={film.world.paths[id]} fill="#33456f" /><path d={film.world.paths[id]} fill={colour(id)} opacity={Math.min(1, k)} stroke={lit ? '#fff' : 'rgba(255,255,255,.75)'} strokeWidth={(lit ? 6 + Math.sin(s * 9) * 2 : 2.6) / scale} /></g>;
        })}
      </g>
      {[0, 1, 2, 3].map((i) => <g key={`c${i}`} transform={`translate(${((i * 0.31 * w + (s + sc.from) * (16 + i * 5)) % (w + 500)) - 250},${mh * (0.3 + 0.13 * i)}) scale(${1.1 + (i % 2) * 0.5})`} fill="#fff" opacity={0.1}><ellipse rx={120} ry={30} /><circle cx={-40} cy={-20} r={38} /><circle cx={30} cy={-26} r={48} /></g>)}
      {sc.show.length > 1 ? (() => {                                  // a plane goes from country to country all the time
        const n = sc.show.length, k = (s + sc.from) / 3.4, j = Math.floor(k), a = film.world.boxes[sc.show[j % n]], b = film.world.boxes[sc.show[(j + 1) % n]], q = Easing.inOut(Easing.quad)(k - j);
        const [x1, y1] = put(a[0], a[1]), [x2, y2] = put(b[0], b[1]), lift = Math.min(170, Math.hypot(x2 - x1, y2 - y1) * 0.28), at = (e) => [x1 + (x2 - x1) * e, y1 + (y2 - y1) * e - Math.sin(e * Math.PI) * lift], [px, py] = at(q), [nx, ny] = at(q + 0.01);
        return <g><path d={`M${x1},${y1} Q${(x1 + x2) / 2},${(y1 + y2) / 2 - lift * 2} ${x2},${y2}`} fill="none" stroke="#fff" strokeWidth={4} strokeDasharray="4 16" strokeLinecap="round" opacity={0.5} />
          <g transform={`translate(${px},${py}) rotate(${(Math.atan2(ny - py, nx - px) * 180) / Math.PI}) scale(1.15)`}><path d="M-26,-5 L16,-6 Q30,0 16,6 L-26,5Z M4,0 L-10,-26 H-18 L-10,0 L-18,26 H-10Z M-20,0 L-28,-12 H-34 L-28,0 L-34,12 H-28Z" fill="#fff" stroke="#0b1020" strokeWidth={3} /></g></g>;
      })() : null}
      {sc.values.map((x, i) => {
        const b = film.world.boxes[x.iso], [px, py] = put(b[0], b[1]), k = pop(s, x.at);
        return <g key={i} transform={`translate(${px},${py}) scale(${k * u})`}><rect x={-x.text.length * 12 - 16} y={-30} width={x.text.length * 24 + 32} height={58} rx={14} fill="#fff" stroke={INK} strokeWidth={4} /><text textAnchor="middle" y={13} fontSize={38} fontWeight={900} fontFamily={FONT} fill={INK}>{x.text}</text></g>;
      })}
      {sc.pins.map((p, i) => { const [px, py] = put(p.x, p.y); return <Pin key={i} x={px} y={py} k={pop(s, p.at)} text={p.name} colour={colour(p.iso)} u={u} />; })}
    </svg>
    {tall ? <div style={{position: 'absolute', left: 0, right: 0, top: mh * 0.8, height: mh * 0.2 + 2, background: 'linear-gradient(180deg, rgba(10,20,48,0), #0a1430)'}} /> : <AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(8,14,36,.55), transparent 24%, transparent 56%, rgba(8,14,36,.9))'}} />}
    {tall ? <AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(8,14,36,.75), transparent 22%)'}} /> : null}
    {sc.title ? <div style={{position: 'absolute', left: '6%', right: '6%', top: tall ? '8.5%' : '5%', textAlign: 'center', fontFamily: FONT, transform: `scale(${pop(s, 0.1)})`}}>
      <div style={{fontSize: Math.min(92, (w * 1.45) / Math.max(10, sc.title.length * 0.62)), fontWeight: 900, lineHeight: 1.06, color: '#fff', WebkitTextStroke: '12px #0b1020', paintOrder: 'stroke fill', textWrap: 'balance'}}>{sc.title}</div>
      {sc.text ? <div style={{fontSize: 42, fontWeight: 800, color: '#ffd84d', marginTop: 10, WebkitTextStroke: '8px #0b1020', paintOrder: 'stroke fill'}}>{sc.text}</div> : null}</div> : null}
    {line ? <div style={{position: 'absolute', left: tall ? '6%' : '18%', right: tall ? '6%' : '18%', bottom: tall ? h * 0.4 : size + h * 0.175, display: 'flex', justifyContent: 'center', fontFamily: FONT}}>
      <div style={{background: 'rgba(9,14,34,.93)', border: `5px solid ${colour(line.iso)}`, borderRadius: 30, padding: '20px 36px 22px', textAlign: 'center', transform: `scale(${0.85 + 0.15 * pop(s, line.from - 0.05)})`}}>
        {line.own ? <div style={{fontSize: Math.min(62, (w * 1.5) / Math.max(12, line.own.length * 0.6)), fontWeight: 900, color: '#fff', lineHeight: 1.16}}>{line.own}</div> : null}
        <div style={{fontSize: line.own ? 42 : 58, fontWeight: 800, color: line.own ? '#ffd9a8' : '#fff', lineHeight: 1.2, marginTop: line.own ? 8 : 0}}>{line.own ? line.text : piece(line, s, tall ? 7 : 11)}</div></div></div> : null}
    <div style={{position: 'absolute', left: '4%', right: tall ? '4%' : '4%', bottom: tall ? h * 0.205 : h * 0.075, display: 'flex', justifyContent: 'center', gap: tall ? 14 : 34}}>
      {row.map((b, i) => {
        const now = who === i, last = [...sc.lines].reverse().find((l) => l.who === b.id && l.mood && s >= l.from);
        return <div key={b.id} style={{width: size, textAlign: 'center', transform: `translateY(${(1 - pop(s, sc.before ? -1 : 0.2 + i * 0.1)) * 500}px) scale(${now ? 1.1 : who >= 0 ? 0.94 : 1})`, transformOrigin: '50% 100%'}}>
          <Ball c={b} size={size} t={s} mood={last?.mood || b.mood} mouth={now ? open(talk, s) : 0} talking={now} look={who >= 0 && !now ? Math.sign(who - i) : 0} seed={i * 0.9} />
          <div style={{fontFamily: FONT, fontWeight: 900, fontSize: Math.min(34, (size * 1.28) / Math.max(5, b.name.length)), color: '#fff', marginTop: 12, WebkitTextStroke: '6px #0b1020', paintOrder: 'stroke fill', whiteSpace: 'nowrap'}}>{b.name.toLocaleUpperCase('tr')}</div></div>;
      })}</div>
  </AbsoluteFill>;
};

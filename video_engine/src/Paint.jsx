// A painted scene that lives: the picture under a moving camera that cuts to what is being said, a cut-out character in front of it
// (its poses change with its words), labels that point at the right place, and air. core/youtube_paint.py paints and finds the places.
import React from 'react';
import {AbsoluteFill, Easing, Img, interpolate, random, spring, staticFile, useVideoConfig} from 'remotion';

const FONT = '"Segoe UI",Ubuntu,"DejaVu Sans",sans-serif';
const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'};

const Air = ({kind, t, w, h, seed}) => {
  if (!kind) return null;
  const n = {rain: 70, snow: 60, dust: 34, sparks: 26, leaves: 14, bubbles: 24, steam: 9}[kind] || 0;
  return <svg width={w} height={h} style={{position: 'absolute'}}>{[...Array(n).keys()].map((i) => {
    const a = random(`${seed}a${i}`), b = random(`${seed}b${i}`), c = random(`${seed}c${i}`);
    const fall = (v) => ((b + t * v * (0.7 + c * 0.6)) % 1.1) * h * 1.05 - h * 0.05, rise = (v) => h * 1.05 - ((b + t * v * (0.6 + c)) % 1.1) * h * 1.1;
    if (kind === 'rain') return <path key={i} d={`M${a * w * 1.1},${fall(1.5)} l-9,46`} stroke="#cfe4ff" strokeWidth={3} opacity={0.35} />;
    if (kind === 'snow') return <circle key={i} cx={a * w + Math.sin(t + i) * 30} cy={fall(0.11)} r={4 + c * 7} fill="#fff" opacity={0.75} />;
    if (kind === 'leaves') return <path key={i} d="M0,0 q16,-16 34,0 q-18,14 -34,0" fill={['#d98a2b', '#b5542a', '#e2b33c'][i % 3]} transform={`translate(${a * w + Math.sin(t * 1.3 + i) * 90},${fall(0.13)}) rotate(${t * 90 * (c - 0.5) + i * 40}) scale(${0.8 + c})`} />;
    if (kind === 'bubbles') return <circle key={i} cx={a * w + Math.sin(t * 2 + i) * 14} cy={rise(0.15)} r={6 + c * 16} fill="none" stroke="#fff" strokeWidth={3} opacity={0.5} />;
    if (kind === 'sparks') return <circle key={i} cx={a * w + Math.sin(t * 2 + i) * 26} cy={rise(0.2)} r={2 + c * 4} fill="#ffcf6b" opacity={0.4 + 0.5 * Math.abs(Math.sin(t * 5 + i))} />;
    if (kind === 'steam') return <circle key={i} cx={(0.25 + a * 0.5) * w + Math.sin(t + i) * 50} cy={rise(0.1)} r={60 + c * 90} fill="#fff" opacity={0.07} />;
    return <circle key={i} cx={a * w + Math.sin(t * 0.5 + i) * 60} cy={(b * h + Math.cos(t * 0.4 + i) * 50)} r={2 + c * 4} fill="#fff3d0" opacity={0.25 + 0.25 * Math.sin(t + i)} />;
  })}</svg>;
};

// Parts of a painted picture that move by themselves: leaves and cloth sway, water runs, lamps breathe, fire flickers, smoke climbs.
const SWAY = {water: [0.012, 0.05, 20, 2.1], leaves: [0.016, 0.016, 22, 1.6], cloth: [0.007, 0.012, 24, 1.3], animal: [0.005, 0.005, 12, 2.4], people: [0.005, 0.005, 10, 1.9]};
const Alive = ({picture, rows, s, w, h, tag}) => <React.Fragment>{rows.map((r, i) => {
  const cx = r.x * w, cy = r.y * h, rx = Math.max(40, r.w * w * 0.56), ry = Math.max(40, r.h * h * 0.56), m = SWAY[r.kind];
  if (m) {
    const id = `${tag}-${i}`, soft = `radial-gradient(ellipse ${rx}px ${ry}px at ${cx}px ${cy}px, #000 62%, transparent 100%)`;
    return <React.Fragment key={i}><svg width={0} height={0} style={{position: 'absolute'}}><filter id={id} x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency={`${m[0]} ${m[1]}`} numOctaves="1" seed={3 + i} result="n" /><feDisplacementMap in="SourceGraphic" in2="n" xChannelSelector="R" yChannelSelector="G" scale={m[2] * Math.sin(s * m[3] + i)} /></filter></svg>
      <div style={{position: 'absolute', inset: 0, WebkitMaskImage: soft, maskImage: soft}}><Img src={staticFile(picture)} style={{width: '100%', height: '100%', objectFit: 'cover', filter: `url(#${id})`}} /></div></React.Fragment>;
  }
  if (r.kind === 'smoke') return <svg key={i} width={w} height={h} style={{position: 'absolute', inset: 0, filter: 'blur(16px)'}}>{[...Array(8).keys()].map((j) => {const k = (s * 0.17 + j / 8) % 1; return <circle key={j} cx={cx + Math.sin(k * 6 + j) * 26 + k * 40} cy={cy + ry * 0.6 - k * ry * 2.4} r={20 + k * rx * 0.7} fill="#fff" opacity={0.2 * (1 - k) * Math.min(1, k * 6)} />;})}</svg>;
  const fire = r.kind === 'fire', glow = fire ? 0.42 + 0.2 * Math.sin(s * 13 + i) * Math.sin(s * 7.3) : 0.26 + 0.12 * Math.sin(s * 1.9 + i) - (random(`fl${tag}${i}${Math.floor(s * 12)}`) > 0.95 ? 0.18 : 0);
  return <div key={i} style={{position: 'absolute', inset: 0, mixBlendMode: 'screen', opacity: Math.max(0, glow), background: `radial-gradient(ellipse ${rx * 2.1}px ${ry * 2.1}px at ${cx}px ${cy}px, ${fire ? '#ff9a3c' : '#ffd98a'}, transparent 70%)`}} />;
})}</React.Fragment>;

const Mark = ({m, s, w, h, z, side}) => {
  const k = spring({frame: Math.max(0, (s - m.at) * 30), fps: 30, config: {damping: 12}});
  if (k < 0.01) return null;
  const size = 40, wide = m.text.length * size * 0.58 + 44, x = m.x * w, y = m.y * h;
  const bx = Math.max(wide / 2 / z + 24, Math.min(w - wide / 2 / z - 24, x + side * (w * 0.2) / z)), by = Math.max(h * 0.2, y - (h * 0.1) / z);
  return <g opacity={Math.min(1, k * 1.4)}><path d={`M${x},${y} L${bx},${by}`} stroke="#fff" strokeWidth={6 / z} strokeDasharray={900} strokeDashoffset={900 * (1 - Math.min(1, k))} />
    <circle cx={x} cy={y} r={(13 + Math.sin(s * 6) * 3) / z} fill="#ffd84d" stroke="#1b1310" strokeWidth={5 / z} />
    <g transform={`translate(${bx},${by}) scale(${k / z})`}><rect x={-wide / 2} y={-38} width={wide} height={72} rx={18} fill="#fffdf6" stroke="#1b1310" strokeWidth={6} /><text textAnchor="middle" y={13} fontSize={size} fontWeight={900} fontFamily={FONT} fill="#1b1310">{m.text}</text></g></g>;
};

export const Painted = ({sc, s, i}) => {
  const {width: w, height: h} = useVideoConfig();
  const now = [...sc.cuts].reverse().find((c) => s >= c.from - 0.02) || sc.cuts[0], n = sc.cuts.indexOf(now);
  const p = Math.min(1, Math.max(0, (s - now.from) / now.dur)), e = Easing.out(Easing.quad)(p), into = (n + i) % 2 === 0;
  const z = now.zoom * (1.04 + (into ? e : 1 - e) * 0.09) + interpolate(s - now.from, [0, 0.22], [0.05, 0], clamp);
  // the point looked at goes to the middle of the free picture, but no edge ever shows
  const keep = (v, least) => Math.min(-least, Math.max(least, v));
  const drift = (into ? 1 : -1) * (p - 0.5) * 0.02;
  const dx = keep((0.5 - now.x + drift) * z, (1 - z) / 2), dy = keep((0.46 - now.y) * z, (1 - z) / 2);
  const talk = sc.lines.find((l) => s >= l.from && s <= l.from + l.dur), mouth = talk ? (Number(talk.env?.[Math.floor((s - talk.from) * 15)]) || 0) / 9 : 0;
  const hero = sc.hero, said = [...sc.lines].reverse().find((l) => s >= l.from - 0.05), pose = hero && ((said && said.pose) || hero.pose);
  const turned = hero && sc.lines.filter((l) => s >= l.from).pop(), since = turned ? s - turned.from : s, enter = hero && i === 0 ? 1 : interpolate(s, [0, 0.45], [0, 1], {...clamp, easing: Easing.out(Easing.back(1.3))});
  const was = sc.cuts[n - 1]?.aside ? 1 : 0, gone = interpolate(s - now.from, [0, 0.28], [was, now.aside ? 1 : 0], clamp);        // out of the way of what is shown
  const front = 1 + (z - 1) * 1.12, hh = h * (h > w ? 0.5 : 0.72);
  return <AbsoluteFill style={{background: '#000', overflow: 'hidden'}}>
    <AbsoluteFill style={{transform: `translate(${dx * 100}%, ${dy * 100}%) scale(${z * 1.02}) perspective(1700px) rotateY(${Math.sin(s * 0.55 + i) * 1.5}deg) rotateX(${Math.cos(s * 0.45 + i) * 0.8}deg)`}}>
      <Img src={staticFile(sc.picture)} style={{width: '100%', height: '100%', objectFit: 'cover'}} />
      <Alive picture={sc.picture} rows={sc.alive || []} s={s + sc.from} w={w} h={h} tag={`al${i}`} />
      <svg width={w} height={h} style={{position: 'absolute', inset: 0}}>{sc.marks.map((m, k) => <Mark key={k} m={m} s={s} w={w} h={h} z={now.zoom} side={k % 2 ? 1 : -1} />)}</svg></AbsoluteFill>
    {hero && hero.poses[pose] ? <AbsoluteFill style={{transform: `translate(${dx * 108}%, ${dy * 104}%) scale(${front})`}}>
      <div style={{position: 'absolute', left: hero.x * w, bottom: h * (h > w ? 0.17 : 0.02), width: 0, transform: `translateX(${Math.max(1 - enter, gone) * (hero.x > 0.5 ? 1 : -1) * w * 0.75}px)`}}>
        <Img src={staticFile(hero.poses[pose])} style={{height: hh, position: 'absolute', bottom: 0, left: 0, maxWidth: 'none', filter: 'drop-shadow(0 16px 14px rgba(0,0,0,.35))', transformOrigin: '50% 100%',
          transform: `translateX(-50%) scaleX(${hero.flip ? -1 : 1}) rotate(${Math.sin(s * 2.4) * 1.3 + mouth * 1.6 * Math.sin(s * 13)}deg) scale(${1 - mouth * 0.02}, ${1 + mouth * 0.035 + Math.max(0, 0.07 - since * 0.35)})`}} /></div></AbsoluteFill> : null}
    <Air kind={sc.air} t={s} w={w} h={h} seed={`air${i}`} />
    <AbsoluteFill style={{background: 'radial-gradient(ellipse at 50% 45%, transparent 55%, rgba(0,0,0,.38))'}} />
    {sc.title ? <div style={{position: 'absolute', left: '6%', right: '6%', top: h > w ? '10%' : '7%', textAlign: 'center', fontFamily: FONT, fontWeight: 900, fontSize: Math.min(88, (w * 1.4) / Math.max(10, sc.title.length * 0.6)), lineHeight: 1.08, color: '#fff', WebkitTextStroke: '14px #1b1310', paintOrder: 'stroke fill', textWrap: 'balance', opacity: interpolate(s, [0, 0.2, 2.8, 3.2], [0, 1, 1, 0], clamp)}}>{sc.title}</div> : null}
  </AbsoluteFill>;
};

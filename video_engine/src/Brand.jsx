// The pictures of a channel: round picture, wide banner, small mark for the corner of the films. Drawn, so that the words are always
// spelled right and the three belong together. core/youtube_brand.py asks for them.
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {Cast, height, isToon} from './Toon.jsx';
import {Place, THINGS} from './Places.jsx';

const FONT = '"Trebuchet MS","Segoe UI",Ubuntu,"DejaVu Sans",sans-serif';
const lum = (hex) => { const n = parseInt(hex.slice(1), 16); return (0.3 * (n >> 16) + 0.59 * ((n >> 8) & 255) + 0.11 * (n & 255)) / 255; };
const on = (hex) => (lum(hex) > 0.6 ? '#1b1630' : '#ffffff');
const poses = new Map();
const pose = (a, i) => {
  const k = `${a.kind}${a.color}${i}`;
  if (!poses.has(k)) poses.set(k, {dur: 2, from: 0, actors: [{id: 'a', x: 0.5, act: 'idle', mood: 'happy', flip: i % 2 === 1, size: 1, ...a}], lines: [{who: 'a', text: 'aaa aaa', from: 0.1, dur: 1.6, act: i % 2 ? 'wave' : 'present', mood: 'happy'}]});
  return poses.get(k);
};
const Star = ({a, i = 0, w, h, unit, ground, tag}) => (isToon(a.kind) ? <Cast sc={pose(a, i)} s={0.75} w={w} h={h} ground={ground} unit={unit / height(a, 1)} tag={tag} /> : null);
const Emblem = ({b, size}) => {
  const Icon = THINGS[b.icon];
  return Icon ? <svg width={size} height={size} viewBox="-100 -100 200 200" style={{overflow: 'visible'}}>{Icon}</svg>
    : <div style={{fontFamily: FONT, fontWeight: 900, fontSize: size * 0.62, color: on(b.main), letterSpacing: -size * 0.03}}>{b.letters}</div>;
};

const Round = ({b}) => {
  const s = 800, star = b.cast?.[0];
  return <AbsoluteFill style={{background: b.main, alignItems: 'center', justifyContent: 'center', overflow: 'hidden'}}>
    <div style={{position: 'absolute', width: s * 0.86, height: s * 0.86, borderRadius: '50%', background: b.second}} />
    {star ? <svg width={s} height={s} viewBox={`0 0 ${s} ${s}`} style={{position: 'absolute'}}><Star a={star} w={s} h={s} unit={s * (height(star, 1) < 0.85 ? 0.72 : 1.35)} ground={s * (height(star, 1) < 0.85 ? 0.8 : 1.42)} tag="r" /></svg>
      : <div style={{position: 'absolute', width: s * 0.86, height: s * 0.86, borderRadius: '50%', background: b.main, border: `${s * 0.03}px solid ${b.accent}`, boxSizing: 'border-box', display: 'flex', alignItems: 'center', justifyContent: 'center'}}><Emblem b={b} size={s * 0.5} /></div>}
  </AbsoluteFill>;
};

// 2560 × 1440; phones show only the middle 1546 × 423: name, slogan and faces stay inside it.
const Wide = ({b}) => {
  const w = 2560, h = 1440, safe = {x: 507, y: 508, w: 1546, h: 424}, cast = (b.cast || []).slice(0, 2);
  const room = safe.w - (cast.length || 1) * 330 - 40, size = Math.min(150, (room * 1.62) / Math.max(5, b.name.length));
  return <AbsoluteFill style={{background: b.main, overflow: 'hidden'}}>
    {b.place ? <AbsoluteFill><svg width={w} height={h} viewBox={`0 0 ${w} ${h}`}><Place name={b.place} light={b.light || 'day'} w={w} h={h} ground={h * 0.62} t={1} seed="brand" /></svg></AbsoluteFill> : null}
    {b.place ? <AbsoluteFill style={{background: `linear-gradient(90deg, ${b.main}f2 0%, ${b.main}cc 55%, ${b.main}33 100%)`}} />
      : <svg width={w} height={h} style={{position: 'absolute'}}>{[0, 1, 2, 3].map((i) => <circle key={i} cx={2020 + i * 40} cy={720} r={980 - i * 210} fill={i % 2 ? b.main : b.second} opacity={0.5} />)}</svg>}
    <div style={{position: 'absolute', left: safe.x, top: safe.y, width: room, height: safe.h, display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 18}}>
      <div style={{fontFamily: FONT, fontWeight: 900, fontSize: size, lineHeight: 1, color: on(b.main), letterSpacing: -2, whiteSpace: 'nowrap'}}>{b.name}</div>
      <div style={{width: 130, height: 12, borderRadius: 6, background: b.accent}} />
      <div style={{fontFamily: FONT, fontWeight: 700, fontSize: Math.min(54, (room * 1.75) / Math.max(12, b.slogan.length)), lineHeight: 1.15, color: on(b.main), whiteSpace: 'nowrap'}}>{b.slogan}</div>
    </div>
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} style={{position: 'absolute'}}>
      {cast.map((a, i) => <g key={i} transform={`translate(${safe.x + safe.w - (cast.length - i) * 330 - 1115},0)`}><Star a={a} i={i} w={w} h={h} unit={safe.h * (height(a, 1) < 0.85 ? 0.82 : 0.98)} ground={safe.y + safe.h - 62} tag={`w${i}`} /></g>)}
    </svg>
    {cast.length ? null : <div style={{position: 'absolute', left: safe.x + safe.w - 340, top: safe.y + 52, width: 320, height: 320, borderRadius: '50%', background: b.main, border: `14px solid ${b.accent}`, boxSizing: 'border-box', display: 'flex', alignItems: 'center', justifyContent: 'center'}}><Emblem b={b} size={190} /></div>}
  </AbsoluteFill>;
};
export const BrandRound = (p) => <Round b={p.brand} />;
export const BrandWide = (p) => <Wide b={p.brand} />;

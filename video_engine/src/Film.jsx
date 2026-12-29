// FRIDAY's film: one JSON script (core/youtube_film.py) drawn scene by scene. No code comes from a model here, only words,
// names of places and characters, and times. The sound is one finished WAV, so mouths follow the real voice.
import React from 'react';
import {AbsoluteFill, Audio, Easing, Img, OffthreadVideo, Sequence, interpolate, random, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {Actor} from './Actors.jsx';
import {Cast, HOP, height, isToon} from './Toon.jsx';
import {Place, THINGS} from './Places.jsx';
import {Drawn, Ink} from './Drawn.jsx';
import {Near} from './Life.jsx';
import {Ball, World} from './World.jsx';
import {Painted} from './Paint.jsx';

// The look of a film: ground colours, accent, card colour, letter shape.
export const LOOKS = {
  cheerful: {bg: ['#ffd36b', '#ff8a5c'], ink: '#38245a', accent: '#6b3fd4', card: '#ffffff', font: '"Trebuchet MS","Segoe UI",Ubuntu,"DejaVu Sans",sans-serif', round: 34},
  night: {bg: ['#171a44', '#4b2a78'], ink: '#ffffff', accent: '#ffcf4a', card: 'rgba(255,255,255,.12)', font: '"Segoe UI",Ubuntu,"DejaVu Sans",sans-serif', round: 24},
  paper: {bg: ['#f5efe2', '#e6dac2'], ink: '#33291f', accent: '#c9482f', card: '#fffaf0', font: 'Georgia,"DejaVu Serif",serif', round: 8},
  neon: {bg: ['#06070f', '#111a33'], ink: '#eaf6ff', accent: '#22e6c8', card: 'rgba(34,230,200,.10)', font: 'Bahnschrift,"Segoe UI",Ubuntu,"DejaVu Sans",sans-serif', round: 14},
  pastel: {bg: ['#d8ecff', '#f6dcf0'], ink: '#3b3a63', accent: '#e8607c', card: '#ffffff', font: '"Trebuchet MS","Segoe UI",Ubuntu,"DejaVu Sans",sans-serif', round: 40},
  clean: {bg: ['#ffffff', '#e8eef7'], ink: '#14213d', accent: '#1767e0', card: '#ffffff', font: '"Segoe UI",Arial,"DejaVu Sans",sans-serif', round: 20},
};
const DARK = new Set(['night', 'neon']);                          // looks whose accent is light: dark letters on it
const look = (n, hand) => (hand ? {...(LOOKS[n] || LOOKS.cheerful), font: '"Trebuchet MS","Segoe UI",Ubuntu,"DejaVu Sans",sans-serif'} : LOOKS[n] || LOOKS.cheerful);
const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'};
const fit = (text, wide, most, least = 26, lines = 2) => Math.max(least, Math.min(most, (wide * lines) / Math.max(4, String(text).length * 0.6)));

const Thing = ({name, size, style}) => <svg width={size} height={size} viewBox="-100 -100 200 200" style={{overflow: 'visible', flex: 'none', ...style}}>{THINGS[name] || THINGS.star}</svg>;

// Soft moving shapes behind words, so that no frame stands still.
const Ground = ({L, t, seed}) => {
  const {width: w, height: h} = useVideoConfig();
  return <AbsoluteFill style={{background: `linear-gradient(${150 + t * 3}deg, ${L.bg[0]}, ${L.bg[1]})`}}>
    <svg width={w} height={h}>{[...Array(9).keys()].map((i) => {
      const r = 60 + random(`${seed}r${i}`) * 190;
      return <circle key={i} cx={random(`${seed}x${i}`) * w + Math.sin(t * 0.4 + i) * 60} cy={random(`${seed}y${i}`) * h + Math.cos(t * 0.33 + i * 2) * 60} r={r} fill={i % 3 ? '#fff' : L.accent} opacity={i % 3 ? 0.1 : 0.12} />;
    })}</svg></AbsoluteFill>;
};

const openAt = (line, s) => {
  if (!line || s < line.from || s > line.from + line.dur) return 0;
  const i = Math.floor((s - line.from) * 15);
  return (Number(line.env?.[i]) || 0) / 9;
};

// The words being said, the one that is spoken now in the accent colour.
export const Caption = ({lines, s, L, names, how}) => {
  const {width: w, height: h} = useVideoConfig();
  const line = lines.find((l) => s >= l.from - 0.05 && s <= l.from + l.dur + 0.18);
  if (!line) return null;
  const tall = h > w;
  const words = line.text.split(/\s+/);
  const per = tall ? 5 : 9;                                    // words on the screen at once
  const share = words.map((x) => x.length + 2);
  const all = share.reduce((a, b) => a + b, 0);
  const done = Math.max(0, Math.min(0.999, (s - line.from) / line.dur)) * all;
  let at = 0, sum = 0;
  while (at < words.length - 1 && sum + share[at] <= done) sum += share[at++];
  const page = Math.floor(at / per);
  const shown = words.slice(page * per, page * per + per);
  const size = tall ? 68 : 52;
  if (how === 'big') {                                          // two or three words at a time, large, as in short videos
    const few = tall ? 3 : 4, turn = Math.floor(at / few);
    return <div style={{position: 'absolute', left: '6%', right: '6%', bottom: tall ? '23%' : '7%', textAlign: 'center', fontFamily: L.font, fontWeight: 900, fontSize: fit(words.slice(turn * few, turn * few + few).join(' '), w * 0.86, tall ? 104 : 92, 48, tall ? 1.7 : 1), lineHeight: 1.08, color: '#fff', WebkitTextStroke: '16px #1b1310', paintOrder: 'stroke fill'}}>
      {words.slice(turn * few, turn * few + few).map((x, i) => <span key={i} style={{color: turn * few + i === at ? '#ffd84d' : '#fff'}}>{x.toLocaleUpperCase('tr')} </span>)}</div>;
  }
  return <div style={{position: 'absolute', left: '5%', right: '5%', bottom: tall ? '20%' : '6%', textAlign: 'center', fontFamily: L.font}}>
    {names && line.name ? <div style={{display: 'inline-block', background: '#fff', color: '#2b2440', fontWeight: 800, fontSize: size * 0.56, lineHeight: 1.3, padding: '3px 24px', borderRadius: 99, marginBottom: 12}}>{line.name}</div> : null}
    <div><span style={{display: 'inline-block', background: 'rgba(18,14,38,.80)', borderRadius: 24, padding: '14px 32px', fontSize: size, lineHeight: 1.25, fontWeight: 800, color: '#fff'}}>
      {shown.map((x, i) => <span key={i} style={{color: page * per + i === at ? '#ffd84d' : '#fff'}}>{x}{i < shown.length - 1 ? ' ' : ''}</span>)}</span></div>
  </div>;
};

const Bubble = ({text, x, y, w, left}) => {
  const size = Math.max(30, Math.min(46, (w * 0.62) / Math.max(6, text.length * 0.56)));
  const wide = Math.min(w * 0.6, text.length * size * 0.56 + 76), cx = Math.max(wide / 2 + 16, Math.min(w - wide / 2 - 16, x + (left ? -1 : 1) * wide * 0.28));
  return <g><path d={`M${cx - 22},${y - 14} L${x + (left ? -26 : 26)},${y + 52} L${cx + 26},${y - 14} Z`} fill="#fffdf6" stroke="#241a16" strokeWidth={6} strokeLinejoin="round" />
    <rect x={cx - wide / 2} y={y - size * 2} width={wide} height={size * 2} rx={size} fill="#fffdf6" stroke="#241a16" strokeWidth={6} /><path d={`M${cx - 18},${y - 6} L${cx + 22},${y - 6}`} stroke="#fffdf6" strokeWidth={14} />
    <text x={cx} y={y - size * 0.68} textAnchor="middle" fontSize={size} fontWeight={800} fontFamily='"Trebuchet MS","Segoe UI","DejaVu Sans",sans-serif' fill="#241a16">{text}</text></g>;
};

// Who does what now: a line may bring its own act and feeling. The act lasts as long as the line (a jump until the feet are down again),
// the feeling until the character's next line. core/youtube_film.py (`_feet`) puts the sound of the feet at the same moments.
const HOPS = new Set(['jump']);
const OLD = {present: 'point', shrug: 'think', laugh: 'dance', clap: 'cheer', cry: 'idle', idea: 'point', scared: 'idle', read: 'idle', excited: 'happy', laughing: 'happy', none: 'normal', crying: 'sad', smug: 'normal', curious: 'surprised', proud: 'happy'};
const actingAt = (a, lines, s) => {
  let act = a.act, mood = a.mood, at = 0;
  for (const l of lines) {
    if (l.who !== a.id || s < l.from) continue;
    if (l.mood) mood = l.mood;
    const end = l.from + (HOPS.has(l.act) ? Math.ceil(l.dur / HOP) * HOP : l.dur + 0.15);
    if (l.act && s < end) { act = l.act; at = l.from; } else if (l.act) { act = a.act; at = end; }
  }
  return {act, mood, at};
};

// The camera cuts to whoever begins to speak, and back to everyone: 0 = the scene's own shot, otherwise the speaker's line.
const cutTo = (sc, s) => {
  if (sc.bubble || sc.shot === 'pan' || sc.actors.length < 2) return null;
  let last = null, turn = 0, now = null;
  for (const l of sc.lines) {
    if (s < l.from - 0.1) break;
    if (l.who === last) continue;
    last = l.who;
    now = turn % 3 && l.dur > 1.1 && sc.actors.some((a) => a.id === l.who) ? l : null;
    turn += 1;
  }
  return now;
};

const Stage = ({sc, s, seed, film}) => {
  const own = film.drawings || {}, ink = film.hand ? 'url(#ink)' : undefined;
  const {width: w, height: h} = useVideoConfig();
  const tall = h > w;
  const ground = h * (tall ? 0.66 : 0.75);
  const many = sc.actors.length;
  const base = tall ? (w * (many > 2 ? 0.46 : many > 1 ? 0.62 : sc.things.some((x) => !x.high) ? 0.66 : 0.9)) / 400 : (h * (many > 3 ? 0.42 : 0.54)) / 400;
  const biggest = Math.max(0.5, ...sc.actors.map((a) => height(a, 1)));
  const unit = (base * 390) / biggest ** 0.75;                  // small ones alone on the stage are shown larger
  const p = s / sc.dur;
  const shot = {wide: [1, 1.05], close: [1.28, 1.36], push: [1, 1.24], pull: [1.26, 1], pan: [1.1, 1.1]}[sc.shot] || [1, 1.06];
  const zoom = interpolate(p, [0, 1], shot, clamp);
  const z = tall && many > 1 ? 1 + (zoom - 1) * 0.35 : zoom;       // upright, two characters fill the picture already
  const speaker = sc.lines.find((l) => s >= l.from && s <= l.from + l.dur);
  const who = sc.actors.find((a) => a.id === speaker?.who);
  const fx = (sc.shot === 'close' || sc.shot === 'push') && (who || sc.actors[0]) ? (who || sc.actors[0]).x : 0.5;
  const cut = cutTo(sc, s), star = cut && sc.actors.find((a) => a.id === cut.who), cutX = cut && star.x;
  const cutY = cut && ((ground - height(star, unit) * 0.62) / h) * 100;            // the camera goes to the face, not to the feet
  const ox = cut ? cutX : sc.shot === 'pan' ? interpolate(p, [0, 1], [0.2, 0.8]) : 0.5 + (fx - 0.5) * 0.8;
  return <AbsoluteFill style={{transform: `scale(${cut ? (HOPS.has(cut.act) ? 1.22 : tall ? 1.3 : 1.42) + 0.05 * Math.min(1, (s - cut.from) / 3) : z})`, transformOrigin: `${ox * 100}% ${cut ? Math.min(tall ? 56 : 62, cutY + 8) : tall ? 56 : 62}%`}}>
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`}>
      <defs><filter id="outline" x="-6%" y="-6%" width="112%" height="112%"><feMorphology in="SourceAlpha" operator="dilate" radius="3" result="fat" /><feFlood floodColor="#2a201e" /><feComposite in2="fat" operator="in" result="line" /><feMerge><feMergeNode in="line" /><feMergeNode in="SourceGraphic" /></feMerge></filter></defs>
      {own[sc.place] ? <g><Drawn d={own[sc.place]} t={s + sc.from} /><Near name="" light={sc.light} w={w} h={h} ground={ground} t={s + sc.from} seed={`${seed}${sc.place}`} /></g> : <Place name={sc.place} light={sc.light} w={w} h={h} ground={ground} t={s + sc.from} seed={`${seed}${sc.place}`} pan={p} />}
      {sc.things.map((x, i) => {
        const inn = spring({frame: Math.max(0, (s - 0.4 - i * 0.25) * 30), fps: 30, config: {damping: 11}});
        const big = (h / 1080) * (tall ? 0.8 : 1.05) * (x.size || 1), half = Math.min(0.5, (100 * big) / w);       // whole on the picture, feet on the ground
        return <g key={i} transform={`translate(${Math.max(half, Math.min(1 - half, x.x)) * w},${x.high ? h * 0.24 + Math.sin(s * 2 + i) * 12 : ground + 44 - 86 * big}) scale(${inn * big})`} filter={own[x.name] ? undefined : ink}>{own[x.name] ? <Drawn d={own[x.name]} t={s} /> : THINGS[x.name]}</g>;
      })}
      {sc.actors.some((a) => isToon(a.kind)) ? <g filter={ink}><Cast sc={sc} s={s} w={w} h={h} ground={ground} unit={unit} tag={`${seed}${Math.round(sc.from * 30)}`.replace(/\W/g, '')} /></g> : null}
      {sc.actors.map((a, i) => {
        if (isToon(a.kind)) return null;                             // the penguin is still FRIDAY's own drawing, with the same ink line round it
        const side = a.x < 0.5 ? -0.25 : 1.25;
        const comes = a.enter ? interpolate(s, [0, 1.3], [side, a.x], {...clamp, easing: Easing.out(Easing.quad)}) : a.x;
        const goes = a.act === 'walk' || a.act === 'run' ? (a.flip ? -1 : 1) * interpolate(p, [0, 1], [-0.045, 0.045]) : 0;
        const line = sc.lines.find((l) => l.who === a.id && s >= l.from && s <= l.from + l.dur);
        const now = actingAt(a, sc.lines, s);
        const act = a.enter && s < 1.3 ? 'walk' : OLD[now.act] || now.act;
        const gaze = who && who.id !== a.id ? Math.sign(who.x - a.x) : null;
        return <g key={a.id} transform={`translate(${(comes + goes) * w},${ground + (tall ? 46 : 54) + (i % 2) * 20}) scale(${unit * 0.92 * (a.size || 1) / 400})`} filter={ink || 'url(#outline)'}>
          <Actor kind={a.kind} color={a.color} person={a.person} act={act} mood={OLD[now.mood] || now.mood} at={now.at} gaze={gaze} t={s} open={openAt(line, s)} flip={a.enter && s < 1.3 ? a.x >= 0.5 : a.flip} seed={i * 0.8} /></g>;
      })}
      {sc.bubble && s > 0.5 ? (() => {
        const a = who || sc.actors[0];
        return a ? <Bubble text={sc.bubble} x={a.x * w} y={ground - height(a, unit)} w={w} left={a.x > 0.5} /> : null;
      })() : null}
    </svg></AbsoluteFill>;
};

const Title = ({text, L, size, s, at = 0, style}) => {
  const up = spring({frame: Math.max(0, (s - at) * 30), fps: 30, config: {damping: 13}});
  return <div style={{fontFamily: L.font, color: L.ink, fontWeight: 900, fontSize: size, lineHeight: 1.12, letterSpacing: -size * 0.012, opacity: Math.min(1, up * 1.4), transform: `translateY(${(1 - up) * 50}px)`, textWrap: 'balance', ...style}}>{text}</div>;
};

const Words = ({sc, s, L, seed, name: lookName}) => {
  const {width: w, height: h} = useVideoConfig();
  const tall = h > w;
  const pad = tall ? w * 0.08 : w * 0.09;
  const room = tall ? h * 0.24 : h * 0.17;                      // the caption's own place stays free
  const box = {position: 'absolute', left: pad, right: pad, top: tall ? h * 0.1 : h * 0.09, bottom: room};
  const col = {...box, display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: tall ? 34 : 28};
  const pop = (at) => spring({frame: Math.max(0, (s - at) * 30), fps: 30, config: {damping: 12}});
  const card = {background: L.card, borderRadius: L.round, boxShadow: '0 14px 40px rgba(20,10,50,.16)', fontFamily: L.font, color: L.ink};
  const head = sc.title ? <Title text={sc.title} L={L} s={s} size={fit(sc.title, w - pad * 2, tall ? 92 : 84)} /> : null;
  let body = null;
  if (sc.kind === 'title' || sc.kind === 'end') {
    body = <div style={{...col, alignItems: 'center', textAlign: 'center'}}>
      {sc.icon ? <Thing name={sc.icon} size={tall ? 330 : 270} style={{transform: `scale(${pop(0.1)}) rotate(${Math.sin(s * 1.5) * 6}deg)`}} /> : null}
      <Title text={sc.title} L={L} s={s} at={0.15} size={fit(sc.title, w - pad * 2, tall ? 124 : 132)} />
      {sc.text ? <Title text={sc.text} L={L} s={s} at={0.5} size={fit(sc.text, w - pad * 2, 58)} style={{fontWeight: 600, opacity: 0.85}} /> : null}</div>;
  } else if (sc.kind === 'points') {
    body = <div style={col}>{head}{sc.items.map((it, i) => {
      const k = pop(it.at);
      return <div key={i} style={{...card, display: 'flex', alignItems: 'center', gap: 30, padding: tall ? '24px 32px' : '18px 32px', opacity: Math.min(1, k * 1.5), transform: `translateX(${(1 - k) * -90}px)`}}>
        <Thing name={it.icon} size={tall ? 110 : 88} style={{transform: `scale(${k})`}} /><div style={{fontSize: fit(it.text, w - pad * 2 - 210, tall ? 54 : 48), fontWeight: 700, lineHeight: 1.2}}>{it.text}</div></div>;
    })}</div>;
  } else if (sc.kind === 'number') {
    const k = interpolate(s, [0.3, 1.7], [0, 1], {...clamp, easing: Easing.out(Easing.cubic)});
    const v = sc.value * k;
    const shown = Number.isInteger(sc.value) ? Math.round(v).toLocaleString('tr-TR') : v.toLocaleString('tr-TR', {minimumFractionDigits: 1, maximumFractionDigits: 1});
    const whole = Number(sc.value).toLocaleString('tr-TR') + (sc.unit || '');
    body = <div style={{...col, alignItems: 'center', textAlign: 'center'}}>{sc.icon ? <Thing name={sc.icon} size={210} style={{transform: `scale(${pop(0.05)})`}} /> : null}
      <div style={{fontFamily: L.font, fontWeight: 900, color: L.accent, fontSize: fit(whole, w - pad * 2, tall ? 270 : 290, 60, 0.92), lineHeight: 1, fontVariantNumeric: 'tabular-nums'}}>{shown}{sc.unit ? ` ${sc.unit}` : ''}</div>{head}</div>;
  } else if (sc.kind === 'compare') {
    body = <div style={col}>{head}<div style={{display: 'flex', flexDirection: tall ? 'column' : 'row', gap: 30}}>{sc.sides.map((x, i) => {
      const k = pop(x.at);
      return <div key={i} style={{...card, flex: 1, padding: 34, textAlign: 'center', opacity: Math.min(1, k * 1.5), transform: `scale(${0.8 + k * 0.2})`, borderTop: `14px solid ${i ? L.accent : '#3fb578'}`}}>
        <Thing name={x.icon} size={tall ? 150 : 170} /><div style={{fontSize: 56, fontWeight: 900, margin: '10px 0'}}>{x.name}</div><div style={{fontSize: fit(x.text, tall ? w - pad * 2 : w * 0.34, 42, 28, 3), fontWeight: 600, lineHeight: 1.3}}>{x.text}</div></div>;
    })}</div></div>;
  } else if (sc.kind === 'quiz') {
    const left = Math.max(0, sc.show - s), told = s >= sc.show;
    body = <div style={col}>{head}<div style={{display: 'grid', gridTemplateColumns: tall ? '1fr' : '1fr 1fr', gap: 24}}>{sc.options.map((o, i) => {
      const k = pop(0.5 + i * 0.18), right = told && i === sc.answer;
      return <div key={i} style={{...card, background: right ? '#3fb578' : L.card, color: right ? '#fff' : L.ink, padding: '26px 32px', fontSize: fit(o, tall ? w - pad * 2 - 160 : w * 0.3, 52), fontWeight: 800, display: 'flex', gap: 24, alignItems: 'center', opacity: k * (told && !right ? 0.4 : 1), transform: `scale(${right ? 1.04 : 1})`}}>
        <span style={{background: right ? '#2b8c5b' : L.accent, color: right || !DARK.has(lookName) ? '#fff' : '#14122b', borderRadius: 99, width: 74, height: 74, display: 'grid', placeItems: 'center', flex: 'none', fontSize: 40}}>{'ABCD'[i]}</span>{o}</div>;
    })}</div>{<div style={{height: 20, borderRadius: 20, background: 'rgba(120,120,160,.25)', overflow: 'hidden', opacity: told ? 0 : 1}}><div style={{height: '100%', borderRadius: 20, width: `${(left / sc.show) * 100}%`, background: L.accent}} /></div>}</div>;
  }
  return <AbsoluteFill><Ground L={L} t={s} seed={seed} />{body}</AbsoluteFill>;
};

const Picture = ({sc, s, L, i}) => {
  const {width: w, height: h} = useVideoConfig();
  const p = s / sc.dur;
  return <AbsoluteFill style={{background: '#000', overflow: 'hidden'}}>
    <Img src={staticFile(sc.picture)} style={{width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${1.06 + (i % 2 ? 1 - p : p) * 0.14}) translateX(${(i % 3 - 1) * (p - 0.5) * 3}%)`}} />
    <AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(0,0,0,.45), transparent 30%, transparent 62%, rgba(0,0,0,.6))'}} />
    {sc.title ? <Title text={sc.title} L={L} s={s} at={0.3} size={fit(sc.title, w * 0.84, h > w ? 88 : 78)} style={{position: 'absolute', left: '7%', right: '7%', top: h > w ? '11%' : '8%', color: '#fff', textShadow: '0 4px 26px rgba(0,0,0,.6)'}} /> : null}
  </AbsoluteFill>;
};

// Real footage, cut every few seconds, always moving a little; the film's own sound is the only one.
const Cut = ({c}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p = f / fps / c.dur, k = interpolate(f, [0, 8], [0, 1], clamp);
  const z = c.way % 2 ? 1.1 - p * 0.08 : 1.02 + p * 0.08;
  const how = {width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${z}) translateX(${c.way === 2 ? (1 - k) * 6 : 0}%)`, opacity: c.from > 0 ? k : 1};
  return c.still ? <Img src={staticFile(c.file)} style={how} /> : <OffthreadVideo muted src={staticFile(c.file)} trimBefore={Math.round(c.start * fps)} playbackRate={c.rate} style={how} />;
};
const Footage = ({sc, s, L}) => {
  const {width: w, height: h, fps} = useVideoConfig();
  return <AbsoluteFill style={{background: '#000', overflow: 'hidden'}}>
    {sc.clips.map((c, i) => <Sequence key={i} from={Math.round(c.from * fps)} durationInFrames={Math.round(c.dur * fps) + (i < sc.clips.length - 1 ? 9 : 14)}><Cut c={c} /></Sequence>)}
    <AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(0,0,0,.35), transparent 24%, transparent 60%, rgba(0,0,0,.5))'}} />
    {sc.title ? <Title text={sc.title} L={L} s={s} at={0.2} size={fit(sc.title, w * 0.84, h > w ? 88 : 78)} style={{position: 'absolute', left: '7%', right: '7%', top: h > w ? '13%' : '9%', color: '#fff', textAlign: h > w ? 'center' : 'left', textShadow: '0 4px 26px rgba(0,0,0,.65)'}} /> : null}
  </AbsoluteFill>;
};

const Shot = ({sc, i, film}) => {
  const f = useCurrentFrame();
  const {fps, width: w, height: h} = useVideoConfig();
  const s = f / fps;
  const L = look(film.look, film.hand);
  const hard = sc.kind === 'paint' || (sc.kind === 'map' && film.scenes[i - 1]?.kind === 'map');       // these cut, or fly on by themselves
  const k = i === 0 || hard ? 1 : interpolate(f, [0, 11], [0, 1], {...clamp, easing: Easing.inOut(Easing.quad)});
  // three ways into the next scene, in turn: an iris, a slide, a wipe
  const way = i % 3;
  const style = k >= 1 ? {} : way === 0 ? {clipPath: `circle(${k * Math.hypot(w, h) * 0.55}px at 50% 50%)`} : way === 1 ? {transform: `translateX(${(1 - k) * 100}%)`} : {clipPath: `inset(${(1 - k) * 100}% 0 0 0)`};
  const seed = `${film.seed}-${i}`;
  return <AbsoluteFill style={style}>
    {sc.kind === 'stage' ? <Stage sc={sc} s={s} seed={film.seed} film={film} /> : sc.kind === 'map' ? <World sc={sc} s={s} film={film} /> : sc.kind === 'paint' ? <Painted sc={sc} s={s} i={i} /> : sc.kind === 'clip' ? <Footage sc={sc} s={s} L={L} /> : sc.kind === 'picture' ? <Picture sc={sc} s={s} L={L} i={i} /> : <Words sc={sc} s={s} L={L} seed={seed} name={film.look} />}
    {sc.kind === 'stage' && sc.title ? <Title text={sc.title} L={L} s={s} at={0.2} size={fit(sc.title, w * 0.84, h > w ? 84 : 74)} style={{position: 'absolute', left: '7%', right: '7%', top: h > w ? '10%' : '6%', textAlign: 'center', color: '#fff', WebkitTextStroke: '10px #2b2440', paintOrder: 'stroke fill', opacity: interpolate(s, [2.6, 3.1], [1, 0], clamp)}} /> : null}
    {film.captions === 'none' || sc.kind === 'map' ? null : <Caption lines={sc.lines} s={s} L={L} how={film.captions} names={film.names && sc.kind === 'stage'} />}
  </AbsoluteFill>;
};

export const Film = (film) => {
  const {fps} = useVideoConfig();
  const last = film.scenes.length - 1;
  return <AbsoluteFill style={{background: '#000'}}>
    {film.scenes.map((sc, i) => <Sequence key={i} from={Math.round(sc.from * fps)} durationInFrames={Math.round(sc.dur * fps) + (i < last ? 12 : 2)}><Shot sc={sc} i={i} film={film} /></Sequence>)}
    {film.hand ? <Ink t={useCurrentFrame() / fps} /> : null}
    {film.mark ? <div style={{position: 'absolute', right: '5%', top: film.tall ? '7%' : '4%', fontFamily: look(film.look, film.hand).font, fontWeight: 800, fontSize: 34, color: '#fff', opacity: 0.85, WebkitTextStroke: '7px rgba(27,19,16,.7)', paintOrder: 'stroke fill'}}>{film.mark}</div> : null}
    {film.sound ? <Audio src={staticFile(film.sound)} /> : null}
  </AbsoluteFill>;
};

// The star of the cover: caught in the middle of a word.
const covers = new WeakMap();
const COVER = (c) => {
  if (!covers.has(c)) covers.set(c, {dur: 2, actors: [{id: 'star', x: 0.76, flip: true, act: 'idle', mood: c.mood || 'surprised', ...c.actor, size: 1}], lines: [{who: 'star', text: 'aaa aaa aaa', from: 0.1, dur: 1.6, act: 'present', mood: c.mood || 'surprised'}]});
  return covers.get(c);
};

// The picture people click on: one character or thing, big, and at most four words.
export const Cover = (film) => {
  const {width: w, height: h} = useVideoConfig();
  const c = film.cover;
  const L = look(film.look, film.hand);
  const words = String(c.words || '').toLocaleUpperCase(film.lang || 'tr');
  const size = Math.min(190, (w * 0.52) / (Math.max(3, ...words.split(/\s+/).map((x) => x.length)) * 0.78), (h * 0.74) / Math.max(1, words.split(/\s+/).length) / 1.02);
  return <AbsoluteFill style={{overflow: 'hidden', background: `linear-gradient(135deg, ${L.bg[0]}, ${L.bg[1]})`}}>
    {c.balls?.length ? <AbsoluteFill style={{background: 'radial-gradient(circle at 70% 40%, #2a62b0, #0a1430)'}}>{c.balls.slice(0, 3).map((b, i) => <div key={i} style={{position: 'absolute', left: w * [0.6, 0.76, 0.47][i], top: h * [0.36, 0.1, 0.62][i]}}><Ball c={b} size={h * [0.5, 0.36, 0.3][i]} t={0.4} mood={['surprised', 'happy', 'angry'][i]} mouth={0.7} talking={i === 0} seed={1} /></div>)}</AbsoluteFill>
    : c.picture ? <Img src={staticFile(c.picture)} style={{position: 'absolute', width: '100%', height: '100%', objectFit: 'cover'}} />
      : <svg width={w} height={h} style={{position: 'absolute'}}>
        {(film.drawings || {})[c.place] ? <g transform={`translate(${w / 2},${h / 2}) scale(${Math.max(w / film.width, h / film.height)}) translate(${-film.width / 2},${-film.height * (film.tall ? 0.52 : 0.5)})`}><Drawn d={film.drawings[c.place]} t={2} /></g> : c.actor ? <Place name={c.place} light={c.light} w={w} h={h} ground={h * 0.86} t={2} seed={film.seed} /> : [...Array(18).keys()].map((i) => <path key={i} d={`M${w * 0.74},${h / 2} L${w * 0.74 + Math.cos(i * 0.349) * 1500},${h / 2 + Math.sin(i * 0.349) * 1500} L${w * 0.74 + Math.cos(i * 0.349 + 0.17) * 1500},${h / 2 + Math.sin(i * 0.349 + 0.17) * 1500} Z`} fill="#fff" opacity={0.12} />)}
        {c.actor && isToon(c.actor.kind) ? <Cast sc={COVER(c)} s={0.7} w={w} h={h} ground={h * (height(c.actor, 1) < 0.8 ? 0.86 : 1.1)} unit={(h * (height(c.actor, 1) < 0.8 ? 0.68 : 0.98)) / height(c.actor, 1)} tag="cover" />
          : c.actor ? <g transform={`translate(${w * 0.76},${h * 1.12}) scale(${h / 440})`}><Actor kind={c.actor.kind} color={c.actor.color} person={c.actor.person} act="cheer" mood={OLD[c.mood] || c.mood || 'surprised'} t={0} open={0.75} flip seed={0.4} /></g>
          : <g transform={`translate(${w * 0.76},${h * 0.5}) scale(${h / 330})`}>{THINGS[c.icon] || THINGS.star}</g>}
      </svg>}
    <AbsoluteFill style={{background: 'linear-gradient(90deg, rgba(20,10,50,.62), rgba(20,10,50,.25) 48%, transparent 66%)'}} />
    <div style={{position: 'absolute', left: '4.5%', top: 0, bottom: 0, width: '56%', display: 'flex', flexDirection: 'column', justifyContent: 'center', fontFamily: L.font}}>
      {words.split(/\s+/).map((x, i) => <div key={i} style={{fontSize: size, lineHeight: 1.02, fontWeight: 900, color: i % 2 ? '#ffd84d' : '#fff', WebkitTextStroke: `${size * 0.1}px #1c1236`, paintOrder: 'stroke fill'}}>{x}</div>)}
    </div>
  </AbsoluteFill>;
};

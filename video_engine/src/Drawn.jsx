// Drawings made for one topic (core/youtube_draw.py): plain shapes as data, checked in Python before they come here. No code,
// no addresses, no letters. A group may move in one of a few ways.
import React from 'react';

const move = (kind, [x, y], t, i) => {
  if (kind === 'sway') return `rotate(${Math.sin(t * 1.7 + i) * 5} ${x} ${y})`;
  if (kind === 'bob') return `translate(0 ${Math.sin(t * 2 + i) * 9})`;
  if (kind === 'spin') return `rotate(${(t * 60) % 360} ${x} ${y})`;
  if (kind === 'pulse') return `translate(${x} ${y}) scale(${1 + Math.sin(t * 3 + i) * 0.05}) translate(${-x} ${-y})`;
  if (kind === 'drift') return `translate(${Math.sin(t * 0.5 + i) * 40} 0)`;
  return null;
};

const Node = ({n, t, i}) => {
  const [tag, attrs, kids, how] = n;
  const inner = (kids || []).map((k, j) => <Node key={j} n={k} t={t} i={i * 7 + j} />);
  const el = React.createElement(tag, attrs, inner.length ? inner : undefined);
  return how ? <g transform={move(how.move, how.at, t, i)} opacity={how.move === 'blink' ? 0.55 + 0.45 * Math.sin(t * 5 + i) : undefined}>{el}</g> : el;
};

export const Drawn = ({d, t}) => <g>{d.tree.map((n, i) => <Node key={i} n={n} t={t} i={i} />)}</g>;

// Ink around everything and a line that trembles a little, as if every few frames were drawn anew.
export const Ink = ({t}) => {
  const seed = 1 + (Math.floor(t * 6) % 4);
  return <svg width={0} height={0} style={{position: 'absolute'}}><defs>
    <filter id="ink" x="-6%" y="-6%" width="112%" height="112%">
      <feMorphology in="SourceAlpha" operator="dilate" radius="4" result="fat" />
      <feFlood floodColor="#241a16" /><feComposite in2="fat" operator="in" result="line" />
      <feMerge result="both"><feMergeNode in="line" /><feMergeNode in="SourceGraphic" /></feMerge>
      <feTurbulence type="fractalNoise" baseFrequency="0.018" numOctaves="1" seed={seed} result="n" />
      <feDisplacementMap in="both" in2="n" scale="7" />
    </filter></defs></svg>;
};

// All new drawings side by side with their names, for the check before the film is made.
export const Sheet = ({drawings}) => {
  const ids = Object.keys(drawings || {});
  const cols = ids.length > 4 ? 3 : 2;
  return <div style={{width: 1500, height: 1000, background: '#f3ead8', display: 'grid', gridTemplateColumns: `repeat(${cols}, 1fr)`, gridAutoRows: `${1000 / Math.ceil(Math.max(1, ids.length) / cols) - 10}px`, gap: 8, padding: 4, boxSizing: 'border-box', fontFamily: 'sans-serif'}}>
    {ids.map((id) => {
      const d = drawings[id];
      return <div key={id} style={{background: '#fff', position: 'relative', overflow: 'hidden'}}>
        <svg width="100%" height="100%" viewBox={d.kind === 'place' ? `0 0 ${d.w} ${d.h}` : '-115 -115 230 230'}><Drawn d={d} t={1} /></svg>
        <b style={{position: 'absolute', left: 8, top: 6, background: '#fff', padding: '2px 8px', fontSize: 24}}>{id}</b></div>;
    })}</div>;
};

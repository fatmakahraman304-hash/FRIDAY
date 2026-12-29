// A piece of the owner's own recording as an upright Short: the picture whole on a soft ground, or filling the screen, its own sound,
// the words as they are said, a headline for the first seconds. core/youtube_cut.py makes it.
import React from 'react';
import {AbsoluteFill, OffthreadVideo, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {Caption, LOOKS} from './Film.jsx';

export const Clip = (p) => {
  const {width: w, height: h, fps} = useVideoConfig(), s = useCurrentFrame() / fps, src = staticFile(p.file);
  const at = interpolate(s, [0, 0.35, 4.2, 4.6], [0, 1, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const size = Math.min(92, (w * 0.86 * 3.3) / Math.max(8, p.headline.length));
  return <AbsoluteFill style={{background: '#000', overflow: 'hidden'}}>
    {p.fill ? null : <OffthreadVideo muted src={src} style={{position: 'absolute', width: '100%', height: '100%', objectFit: 'cover', filter: 'blur(38px) brightness(.55)', transform: 'scale(1.15)'}} />}
    <OffthreadVideo src={src} style={{position: 'absolute', width: '100%', height: '100%', objectFit: p.fill ? 'cover' : 'contain', objectPosition: `${p.side * 100}% 50%`}} />
    <AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(0,0,0,.35), transparent 22%, transparent 62%, rgba(0,0,0,.45))'}} />
    {p.headline ? <div style={{position: 'absolute', left: '7%', right: '7%', top: '12%', textAlign: 'center', opacity: at, fontFamily: LOOKS.clean.font, fontWeight: 900, fontSize: size, lineHeight: 1.08, color: '#fff', textShadow: '0 6px 26px rgba(0,0,0,.7)', textWrap: 'balance'}}>{p.headline}</div> : null}
    <Caption lines={p.lines} s={s} L={LOOKS.clean} names={false} how="big" />
    <div style={{position: 'absolute', left: 0, bottom: 0, height: 10, width: `${(s / p.seconds) * 100}%`, background: '#ffd84d'}} />
  </AbsoluteFill>;
};

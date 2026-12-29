// A piece of the owner's own recording as an upright Short: made upright by core/media.py, its own sound,
// the words as they are said, a headline for the first seconds. core/youtube_cut.py makes it.
import React from 'react';
import {AbsoluteFill, Audio, Img, OffthreadVideo, Sequence, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {Caption, LOOKS} from './Film.jsx';

// The picture stands still and dims while the channel says its own word about it.
const Note = ({n}) => {
  const {width: w, fps} = useVideoConfig(), s = useCurrentFrame() / fps, k = interpolate(s, [0, 0.25], [0, 1], {extrapolateRight: 'clamp'});
  const line = [{text: n.text, from: 0.05, dur: Math.max(0.4, n.dur - 0.4), who: '', env: ''}];
  return <AbsoluteFill style={{overflow: 'hidden', background: '#000'}}>
    <Img src={staticFile(n.still)} style={{position: 'absolute', width: '100%', height: '100%', objectFit: 'cover', filter: `brightness(${1 - k * 0.45}) saturate(${1 - k * 0.6})`, transform: `scale(${1 + s * 0.02})`}} />
    <div style={{position: 'absolute', left: 0, right: 0, top: '14%', textAlign: 'center'}}><span style={{background: '#ffd84d', color: '#1b1310', fontFamily: LOOKS.clean.font, fontWeight: 900, fontSize: w * 0.042, padding: '10px 30px', borderRadius: 99}}>YORUM</span></div>
    <Caption lines={line} s={s} L={LOOKS.clean} names={false} how="big" /><Audio src={staticFile(n.sound)} /></AbsoluteFill>;
};
const Piece = ({src, start = 0}) => {
  const {fps} = useVideoConfig();
  return <OffthreadVideo src={src} trimBefore={Math.round(start * fps) || undefined} style={{position: 'absolute', width: '100%', height: '100%', objectFit: 'cover'}} />;
};

export const Clip = (p) => {
  const {width: w, height: h, fps} = useVideoConfig(), s = useCurrentFrame() / fps, src = staticFile(p.file);
  const at = interpolate(s, [0, 0.35, 4.2, 4.6], [0, 1, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const size = Math.min(92, (w * 0.86 * 3.3) / Math.max(8, p.headline.length));
  return <AbsoluteFill style={{background: '#000', overflow: 'hidden'}}>
    {p.segs?.length ? p.segs.map((g, i) => <Sequence key={i} from={Math.round(g.from * fps)} durationInFrames={Math.max(1, Math.round((p.segs[i + 1]?.from ?? p.seconds + 0.2) * fps) - Math.round(g.from * fps))}>{g.kind === 'note' ? <Note n={g} /> : <Piece src={src} start={g.start} />}</Sequence>) : <Piece src={src} />}
    <AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(0,0,0,.35), transparent 22%, transparent 62%, rgba(0,0,0,.45))'}} />
    {p.headline && p.segs?.[0]?.kind !== 'note' ? <div style={{position: 'absolute', left: '7%', right: '7%', top: '12%', textAlign: 'center', opacity: at, fontFamily: LOOKS.clean.font, fontWeight: 900, fontSize: size, lineHeight: 1.08, color: '#fff', textShadow: '0 6px 26px rgba(0,0,0,.7)', textWrap: 'balance'}}>{p.headline}</div> : null}
    {p.segs?.some((g) => g.kind === 'note' && s >= g.from - 0.02 && s < g.from + g.dur) ? null : <Caption lines={p.lines} s={s} L={LOOKS.clean} names={false} how="big" />}
    {p.mark ? <div style={{position: 'absolute', left: 0, right: 0, bottom: '16%', textAlign: 'center', fontFamily: LOOKS.clean.font, fontWeight: 700, fontSize: 30, color: '#fff', opacity: 0.8, textShadow: '0 2px 8px #000'}}>{p.mark}</div> : null}
    <div style={{position: 'absolute', left: 0, bottom: 0, height: 10, width: `${(s / p.seconds) * 100}%`, background: '#ffd84d'}} />
  </AbsoluteFill>;
};

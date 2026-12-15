// Placeholder. FRIDAY writes each video's Scene.jsx into its own copy of this
// engine (core/video_studio.py); this one only shows the engine works.
import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';

export const Scene = ({title = 'FRIDAY'}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  return (
    <AbsoluteFill style={{background: '#02070d', alignItems: 'center', justifyContent: 'center'}}>
      <div style={{color: '#35d4ff', fontSize: 140, fontFamily: 'sans-serif',
        transform: `scale(${spring({frame: f, fps})})`,
        opacity: interpolate(f, [0, 20], [0, 1], {extrapolateRight: 'clamp'})}}>{title}</div>
    </AbsoluteFill>
  );
};

import React from 'react';
import {Composition, getInputProps} from 'remotion';
import {Scene} from './Scene.jsx';

// The size, length and frame rate come from FRIDAY (render.mjs --props), the picture from Scene.jsx.
const p = getInputProps();
export const Root = () => (
  <Composition
    id="Main"
    component={Scene}
    durationInFrames={Math.max(30, Math.round((p.seconds || 8) * (p.fps || 30)))}
    fps={p.fps || 30}
    width={p.width || 1920}
    height={p.height || 1080}
    defaultProps={p}
  />
);

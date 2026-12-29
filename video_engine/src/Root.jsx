import React from 'react';
import {Composition, Still, getInputProps} from 'remotion';
import {Scene} from './Scene.jsx';
import {Cover} from './Film.jsx';
import {Sheet} from './Drawn.jsx';
import {BrandRound, BrandWide} from './Brand.jsx';

// The size, length and frame rate come from FRIDAY (render.mjs --props), the picture from Scene.jsx.
const p = getInputProps();
export const Root = () => (
  <>
    <Composition
      id="Main"
      component={Scene}
      durationInFrames={Math.max(30, Math.round((p.seconds || 8) * (p.fps || 30)))}
      fps={p.fps || 30}
      width={p.width || 1920}
      height={p.height || 1080}
      defaultProps={p}
    />
    {p.sheet ? <Still id="Sheet" component={Sheet} width={1500} height={1000} defaultProps={p} /> : null}
    {p.brand ? <Still id="Round" component={BrandRound} width={800} height={800} defaultProps={p} /> : null}
    {p.brand ? <Still id="Wide" component={BrandWide} width={2560} height={1440} defaultProps={p} /> : null}
    {p.cover ? <Still id="Cover" component={Cover} width={1280} height={720} defaultProps={p} /> : null}
  </>
);

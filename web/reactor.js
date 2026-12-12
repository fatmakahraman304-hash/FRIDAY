/* FRIDAY · MARK HUD core. A JARVIS-style holographic ring stack drawn
 * procedurally on a 2D canvas: segmented arcs that turn at different speeds,
 * a tick ring, a radial voice spectrum and a breathing arc-reactor centre.
 * Public API shared by every device: FridayReactor(canvas, opts) ->
 * {state, level, name, fps, paused}. No images, no downloads. */
(function(){'use strict';
 window.FridayReactor=function(canvas,opts={}){
  const ctx=canvas.getContext('2d');
  const api={state:'idle',level:0,name:opts.name||'',fps:opts.fps||0,paused:false};
  const reduced=window.matchMedia('(prefers-reduced-motion: reduce)');
  const SPECTRUM=72;const bars=new Float32Array(SPECTRUM);
  // ring: [radius, width, segments, gap(0..1), speed, alpha]
  const RINGS=[[.97,.010,1,0,0,.35],[.90,.030,48,.35,.05,.75],[.82,.012,6,.18,-.11,.9],
               [.72,.050,3,.30,.18,.55],[.62,.010,90,.55,-.04,.6],[.52,.020,12,.25,.27,.85]];
  let t=0,last=performance.now(),drawn=0,amp=0,think=0;
  function colour(name,fallback){return getComputedStyle(document.documentElement).getPropertyValue(name).trim()||fallback;}
  function rgba(hex,a){const m=/^#?([0-9a-f]{6})$/i.exec(hex);if(!m)return hex;const n=parseInt(m[1],16);
   return `rgba(${n>>16&255},${n>>8&255},${n&255},${Math.max(0,Math.min(1,a)).toFixed(3)})`;}
  function frame(now){
   requestAnimationFrame(frame);
   const cap=api.fps||(reduced.matches?12:opts.small?24:40);
   if(api.paused||document.hidden||now-drawn<1000/cap-1)return;
   render(now);
  }
  // one frame on demand: browsers (iPhone Safari above all) do not run
  // animation frames in a hidden page or frame, and the self-check looks there
  api.drawNow=()=>render(performance.now());
  function render(now){
   drawn=now;const dt=Math.min(.1,Math.max(0,(now-last)/1000));last=now;
   const asleep=['sleeping','offline'].includes(api.state);
   const thinking=api.state==='thinking';
   if(!reduced.matches)t+=dt*(asleep?.15:thinking?2.4:1);
   amp+=((api.state==='speaking'?Math.max(0,Math.min(1,api.level)):.03)-amp)*.25;
   think+=((thinking?1:0)-think)*.08;
   const dpr=Math.min(devicePixelRatio||1,opts.small?1.5:2);
   const w=Math.max(1,Math.round(canvas.clientWidth*dpr)),h=Math.max(1,Math.round(canvas.clientHeight*dpr));
   if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
   ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,w,h);
   const x=w/2,y=h/2,R=Math.min(w,h)*.46;
   const cyan=colour('--pri','#35d4ff'),ice=colour('--acc','#9eeaff'),amber=colour('--amber','#ffb341'),white=colour('--text','#e6f7ff');
   const dimK=asleep?.35:1;
   // soft halo
   const halo=ctx.createRadialGradient(x,y,R*.05,x,y,R*1.05);
   halo.addColorStop(0,rgba(cyan,.30*dimK+amp*.25));halo.addColorStop(.45,rgba(cyan,.06*dimK));halo.addColorStop(1,rgba(cyan,0));
   ctx.fillStyle=halo;ctx.fillRect(0,0,w,h);
   ctx.lineCap='butt';
   // rotating segmented rings
   RINGS.forEach(([rr,lw,segs,gap,speed,alpha],i)=>{
    const rad=R*rr,rot=t*speed*(1+think*1.5)+i*.7;const span=Math.PI*2/segs;
    ctx.lineWidth=Math.max(1,R*lw);
    ctx.strokeStyle=rgba(i===3?ice:cyan,alpha*dimK);
    for(let s=0;s<segs;s++){
     const a0=rot+s*span,a1=a0+span*(1-gap);
     ctx.beginPath();ctx.arc(x,y,rad,a0,a1);ctx.stroke();
    }
   });
   // amber "thinking" sweep arc
   if(think>.02){ctx.lineWidth=Math.max(2,R*.022);ctx.strokeStyle=rgba(amber,.9*think);
    ctx.beginPath();ctx.arc(x,y,R*.77,t*1.9,t*1.9+Math.PI*.55);ctx.stroke();
    ctx.beginPath();ctx.arc(x,y,R*.77,t*1.9+Math.PI,t*1.9+Math.PI*1.55);ctx.stroke();}
   // tick ring with cardinal marks
   ctx.strokeStyle=rgba(white,.55*dimK);
   for(let k=0;k<120;k++){const a=k/120*Math.PI*2-t*.02,long=k%10===0;
    const r0=R*(long?1.0:1.02),r1=R*1.05;ctx.lineWidth=long?Math.max(1.2,R*.007):Math.max(.6,R*.003);
    ctx.beginPath();ctx.moveTo(x+Math.cos(a)*r0,y+Math.sin(a)*r0);ctx.lineTo(x+Math.cos(a)*r1,y+Math.sin(a)*r1);ctx.stroke();}
   // radial voice spectrum
   for(let b=0;b<SPECTRUM;b++){
    const n=Math.sin(t*3+b*.9)*.5+Math.sin(t*5.3+b*2.1)*.5;
    const target=asleep?0:(.08+amp*(.45+.55*Math.abs(n)))*(api.state==='speaking'?1:.35+.25*Math.abs(Math.sin(t*.8+b*.3)));
    bars[b]+=(target-bars[b])*.3;
    const a=b/SPECTRUM*Math.PI*2+t*.05,r0=R*.40,r1=r0+R*.10*bars[b]*2.2;
    ctx.lineWidth=Math.max(1,R*.012);ctx.strokeStyle=rgba(b%9===0?amber:ice,.55+bars[b]*.4);
    ctx.beginPath();ctx.moveTo(x+Math.cos(a)*r0,y+Math.sin(a)*r0);ctx.lineTo(x+Math.cos(a)*r1,y+Math.sin(a)*r1);ctx.stroke();
   }
   // arc-reactor centre: triangle in a breathing disc
   const pulse=.85+.15*Math.sin(t*2)+amp*.35;
   const core=ctx.createRadialGradient(x,y,0,x,y,R*.34);
   core.addColorStop(0,rgba('#ffffff',.95*dimK));core.addColorStop(.25,rgba(ice,.75*dimK*pulse));
   core.addColorStop(.7,rgba(cyan,.18*dimK));core.addColorStop(1,rgba(cyan,0));
   ctx.fillStyle=core;ctx.beginPath();ctx.arc(x,y,R*.34,0,Math.PI*2);ctx.fill();
   ctx.lineWidth=Math.max(1.4,R*.016);ctx.strokeStyle=rgba(white,.9*dimK);
   ctx.beginPath();for(let k=0;k<3;k++){const a=-Math.PI/2+k*Math.PI*2/3-t*.15;const px=x+Math.cos(a)*R*.22*pulse,py=y+Math.sin(a)*R*.22*pulse;
    k?ctx.lineTo(px,py):ctx.moveTo(px,py);}ctx.closePath();ctx.stroke();
   ctx.strokeStyle=rgba(cyan,.8*dimK);ctx.lineWidth=Math.max(1,R*.008);
   ctx.beginPath();ctx.arc(x,y,R*.30,0,Math.PI*2);ctx.stroke();
   if(api.name){ctx.fillStyle=rgba(white,.85);ctx.font=`600 ${Math.max(10,R*.075)}px Bahnschrift,'Segoe UI',system-ui,sans-serif`;
    ctx.textAlign='center';ctx.fillText(api.name.split('').join(String.fromCharCode(8202)),x,y+R*1.18);}
  }
  requestAnimationFrame(frame);return api;
 };
})();

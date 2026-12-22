/* FRIDAY's core: a liquid orb of cyan light inside slow instrument rings, drawn on a 2D
 * canvas — the same as the desktop's gui/orb.py. The outline flows slowly at rest
 * and swells with the voice; listening sends ripples outward, thinking sets sparks
 * orbiting it, asleep it dims. It gathers from points of light when it starts.
 * Public API shared by every device: FridayReactor(canvas, opts) ->
 * {state, level, name, fps, paused, drawNow}. No images, no downloads. */
(function(){'use strict';
 window.FridayReactor=function(canvas,opts={}){
  const ctx=canvas.getContext('2d');
  const api={state:'idle',level:0,name:opts.name||'',fps:opts.fps||0,paused:false};
  const reduced=window.matchMedia('(prefers-reduced-motion: reduce)');
  const EDGE=96,SPARKS=14;
  let t=0,flow=0,last=performance.now(),drawn=0,amp=0,think=0,listen=0,energy=.62,born=reduced.matches?1:0;
  let ripples=[],nextRipple=0;
  function colour(name,fallback){return getComputedStyle(document.documentElement).getPropertyValue(name).trim()||fallback;}
  function rgb(hex){const m=/^#?([0-9a-f]{6})$/i.exec(hex);if(!m)return[53,212,255];const n=parseInt(m[1],16);return[n>>16&255,n>>8&255,n&255];}
  function rgba(c,a){return `rgba(${c[0]},${c[1]},${c[2]},${Math.max(0,Math.min(1,a)).toFixed(3)})`;}
  function mix(a,b,k){return a.map((x,i)=>Math.round(x+(b[i]-x)*k));}
  function frame(now){
   requestAnimationFrame(frame);
   const cap=api.fps||(reduced.matches?12:opts.small?24:40);
   if(api.paused||document.hidden||now-drawn<1000/cap-1)return;
   render(now);
  }
  // one frame on demand: browsers (iPhone Safari above all) do not run
  // animation frames in a hidden page or frame, and the self-check looks there
  api.drawNow=()=>render(performance.now());
  function radiusAt(th,R){
   const wob=.016*Math.sin(2*th+flow*1.3)+.011*Math.sin(3*th-flow*1.9+1.1)+.006*Math.sin(5*th+flow*2.7+2.3)+.004*Math.sin(7*th-flow*3.4);
   const b=born<1?1+2.4*Math.pow(born-1,3)+1.4*Math.pow(born-1,2):1;
   return R*b*(.66+.02*energy+wob*(.5+1.2*energy)+.07*amp*(.5+.5*Math.sin(4*th+flow*6)));
  }
  function render(now){
   drawn=now;const dt=Math.min(.1,Math.max(0,(now-last)/1000));last=now;
   const s=api.state,asleep=['sleeping','offline'].includes(s),thinking=s==='thinking',speaking=s==='speaking',listening=s==='listening';
   const lv=asleep?0:Math.max(0,Math.min(1,api.level||0));
   const rate=asleep?.10:thinking?1.4:speaking?.7+.55*lv:listening?.45+.3*lv:.26;
   const en=asleep?.34:thinking?.95:speaking?.85+.15*lv:listening?.78+.22*lv:.62;
   const k=1-Math.exp(-dt/.25);
   energy+=(en-energy)*k;amp+=(lv-amp)*(1-Math.exp(-dt/.07));
   think+=((thinking?1:0)-think)*k;listen+=((listening?1:0)-listen)*k;
   if(!reduced.matches){flow+=dt*rate;t+=dt;}
   born=Math.min(1,born+dt/1.6);
   ripples=ripples.map(r=>r+dt*(.55+.5*amp)).filter(r=>r<1);
   if((listening||speaking)&&!reduced.matches&&t>=nextRipple){ripples.push(0);nextRipple=t+(1.4-.8*amp);}
   const dpr=Math.min(devicePixelRatio||1,opts.small?1.5:2);
   const w=Math.max(1,Math.round(canvas.clientWidth*dpr)),h=Math.max(1,Math.round(canvas.clientHeight*dpr));
   if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
   ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,w,h);
   const x=w/2,y=h/2,R=Math.min(w,h)*.40;
   let main=rgb(colour('--pri','#35d4ff')),acc=rgb(colour('--acc','#ffb341'));const white=[255,255,255];
   if(asleep){main=mix(main,[106,101,133],.7);acc=main;}
   const deep=mix(main,[11,6,36],.55);
   // forming: points of light gathering
   if(born<1){for(let i=0;i<36;i++){const th=i*2.399963+t*.8,d=R*(.66+1.4*(1-born)*(.6+.4*Math.sin(i*1.7)));
    ctx.fillStyle=rgba(mix(main,acc,(i%5)/4),(1-Math.abs(2*born-1))*.9);ctx.beginPath();ctx.arc(x+Math.cos(th)*d,y+Math.sin(th)*d,(1.2+1.8*(1-born))*dpr,0,Math.PI*2);ctx.fill();}}
   const g=Math.max(.05,born<1?1+2.4*Math.pow(born-1,3)+1.4*Math.pow(born-1,2):1);
   ctx.globalAlpha=Math.min(1,g);
   // halo
   const halo=ctx.createRadialGradient(x,y,R*.1,x,y,R*1.3);
   halo.addColorStop(0,rgba(main,.45*(.55+.45*energy)));halo.addColorStop(.4,rgba(mix(main,acc,.4),.16));halo.addColorStop(1,rgba(acc,0));
   ctx.fillStyle=halo;ctx.fillRect(0,0,w,h);
   // instrument rings: a fine scale and three broken arcs; they turn faster while FRIDAY works
   if(!opts.small){const a=(asleep?.25:.55+.45*energy)*Math.min(1,g);
    const arc=(rad,from,len,lw,c,al)=>{ctx.lineWidth=lw*dpr;ctx.strokeStyle=rgba(c,al*a);ctx.beginPath();ctx.arc(x,y,rad,from,from+len);ctx.stroke();};
    ctx.lineCap='butt';
    ctx.lineWidth=1*dpr;for(const [step,len,al] of [[3,.025,.28],[30,.06,.7]]){ctx.strokeStyle=rgba(main,al*a);ctx.beginPath();
     for(let d=0;d<360;d+=step){const th=d*Math.PI/180+flow*.12,c=Math.cos(th),sn=Math.sin(th);ctx.moveTo(x+c*R*1.10,y+sn*R*1.10);ctx.lineTo(x+c*R*(1.10+len),y+sn*R*(1.10+len));}ctx.stroke();}
    arc(R*1.03,0,Math.PI*2,.8,main,.16);
    arc(R*1.03,-flow*.8,1.15,2.2,main,.75);arc(R*1.03,-flow*.8+Math.PI,.62,2.2,main,.45);
    arc(R*.94,flow*1.3,.85,1.4,white,.35);arc(R*.94,flow*1.3+2.6,.35,1.4,main,.6);
    arc(R*1.21,flow*.35+1,.42+.5*amp,3,acc,.55+.3*think);}
   // ripples
   ctx.lineCap='round';
   for(const r of ripples){ctx.lineWidth=(1.4+1.6*(1-r))*dpr;ctx.strokeStyle=rgba(mix(main,acc,r),Math.pow(1-r,1.6)*(.35+.35*listen));
    ctx.beginPath();ctx.arc(x,y,R*(.70+.58*r),0,Math.PI*2);ctx.stroke();}
   // body
   const body=new Path2D();
   for(let i=0;i<=EDGE;i++){const th=i/EDGE*Math.PI*2,rr=radiusAt(th,R);i?body.lineTo(x+Math.cos(th)*rr,y+Math.sin(th)*rr):body.moveTo(x+Math.cos(th)*rr,y+Math.sin(th)*rr);}
   body.closePath();
   const r=R*g;
   const fill=ctx.createRadialGradient(x-r*.16,y-r*.2,0,x,y,r*.98);
   fill.addColorStop(0,rgba(mix(main,white,.3),1));fill.addColorStop(.3,rgba(main,1));fill.addColorStop(.7,rgba(mix(main,deep,.65),1));fill.addColorStop(1,rgba(mix(deep,acc,.45),1));
   ctx.fillStyle=fill;ctx.fill(body);
   // light flowing inside
   ctx.save();ctx.clip(body);ctx.globalCompositeOperation='lighter';
   const churn=.35+.65*Math.max(amp,think*.6);
   [[acc,.9,1.3,0,.5],[mix(main,acc,.5),1.4,.8,2.1,.55],[mix(white,main,.6),1.1,1.7,4.2,.3]].forEach(([c,sx,sy,ph,sz])=>{
    const bx=x+r*.32*Math.sin(flow*sx*(1+churn)+ph),by=y+r*.28*Math.cos(flow*sy*(1+churn)+ph*.7),br=r*sz*(.9+.25*amp);
    const gr=ctx.createRadialGradient(bx,by,0,bx,by,br);gr.addColorStop(0,rgba(c,.16+.16*energy));gr.addColorStop(1,rgba(c,0));
    ctx.fillStyle=gr;ctx.beginPath();ctx.arc(bx,by,br,0,Math.PI*2);ctx.fill();});
   ctx.restore();
   // rim light
   ctx.lineWidth=(1.2+1.3*energy)*dpr;
   const rim=ctx.createLinearGradient(x-r,y-r,x+r,y+r);
   rim.addColorStop(0,rgba(white,.85));rim.addColorStop(.35,rgba(acc,.5));rim.addColorStop(.7,rgba(main,.15));rim.addColorStop(1,rgba(acc,.45));
   ctx.strokeStyle=rim;ctx.stroke(body);
   // specular highlight
   const hl=ctx.createRadialGradient(x-r*.26,y-r*.30,0,x-r*.26,y-r*.30,r*.24);
   hl.addColorStop(0,rgba(white,.55*(.5+.5*energy)));hl.addColorStop(1,rgba(white,0));
   ctx.fillStyle=hl;ctx.beginPath();ctx.ellipse(x-r*.26,y-r*.30,r*.24,r*.16,0,0,Math.PI*2);ctx.fill();
   // thinking sparks
   if(think>.02){for(let i=0;i<SPARKS;i++){const th=t*1.6+i*Math.PI*2/SPARKS,ax=Math.cos(th)*r*.98,ay=Math.sin(th)*r*.34,tl=.45;
    const px=ax*Math.cos(tl)-ay*Math.sin(tl),py=ax*Math.sin(tl)+ay*Math.cos(tl),front=Math.sin(th)>0;
    ctx.fillStyle=rgba(mix(acc,white,.5),think*(front?.95:.35));ctx.beginPath();ctx.arc(x+px,y+py,(front?3.4:2)*dpr*(.65+.35*Math.sin(t*5+i)),0,Math.PI*2);ctx.fill();}}
   ctx.globalAlpha=1;
   if(api.name){ctx.fillStyle=rgba(white,.85);ctx.font=`600 ${Math.max(10,R*.09)}px 'Segoe UI',system-ui,sans-serif`;
    ctx.textAlign='center';ctx.fillText(api.name.split('').join(String.fromCharCode(8202)),x,y+R*1.18);}
  }
  requestAnimationFrame(frame);return api;
 };
})();

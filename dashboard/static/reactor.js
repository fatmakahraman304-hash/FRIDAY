/* FRIDAY's core: the arc reactor of the laptop (gui/reactor.py), drawn the same way on a 2D canvas for the phone,
 * tablet, TV, projector, watch and the phone panel. tests/test_same_core.py draws both and compares the pictures.
 *   - the scale, three dashed rings and ten segments turn at a rate the state sets; thinking sends sparks round it;
 *   - the cyan arc is the laptop's processor and the amber one its memory (setLoad), as on the laptop;
 *   - the bars round the core and its brightness follow the real voice; listening sends ripples outward;
 *   - asleep or offline it dims to a slow glow; it gathers from points of light when it starts.
 * FridayReactor(canvas, opts) -> {state, level, name, fps, paused, setLoad(cpu, ram), drawNow, pose}. No images, no downloads. */
(function(){'use strict';
 const TAU=Math.PI*2,TICKS=72,SEGMENTS=10,BARS=64,SPARKS=12;
 window.FridayReactor=function(canvas,opts={}){
  const ctx=canvas.getContext('2d');
  const api={state:'idle',level:0,name:opts.name||'',fps:opts.fps||0,paused:false};
  const reduced=window.matchMedia('(prefers-reduced-motion: reduce)');
  // everything that moves; pose() sets it by hand (the comparison with the laptop's drawing)
  const m={flow:0,t:0,rate:.26,energy:.62,amp:0,listen:0,think:0,cpu:0,ram:0,born:reduced.matches?1:0,ripples:[]};
  let last=performance.now(),drawn=0,nextRipple=0,cpuTo=0,ramTo=0;
  const norm=v=>{v=Number(v);if(!Number.isFinite(v))return 0;return Math.max(0,Math.min(1,v>1?v/100:v));};
  api.setLoad=(cpu,ram)=>{cpuTo=norm(cpu);ramTo=norm(ram);};
  function colour(name,fallback){return getComputedStyle(document.documentElement).getPropertyValue(name).trim()||fallback;}
  function rgb(hex){const k=/^#?([0-9a-f]{6})$/i.exec(hex);if(!k)return[53,212,255];const n=parseInt(k[1],16);return[n>>16&255,n>>8&255,n&255];}
  const rgba=(c,a)=>`rgba(${c[0]},${c[1]},${c[2]},${Math.max(0,Math.min(1,a)).toFixed(3)})`;
  const mix=(a,b,k)=>a.map((x,i)=>Math.round(x+(b[i]-x)*k));
  function frame(now){
   requestAnimationFrame(frame);
   const cap=api.fps||(reduced.matches?12:opts.small?24:40);
   if(api.paused||document.hidden||now-drawn<1000/cap-1)return;
   render(now);
  }
  // one frame on demand: browsers (iPhone Safari above all) do not run
  // animation frames in a hidden page or frame, and the self-check looks there
  api.drawNow=()=>render(performance.now());
  api.pose=p=>{Object.assign(m,p);size();paint(api.state==='sleeping'||api.state==='offline');};
  function step(dt,asleep){
   const s=api.state,thinking=s==='thinking',speaking=s==='speaking',listening=s==='listening',a=asleep?0:Math.max(0,Math.min(1,api.level||0));
   const rate=asleep?.10:thinking?1.4:speaking?.70+.55*a:listening?.45+.30*a:.26;
   const energy=asleep?.34:thinking?.95:speaking?.85+.15*a:listening?.78+.22*a:.62;
   const k=1-Math.exp(-dt/.25),kl=1-Math.exp(-dt/.6);
   m.rate+=(rate-m.rate)*k;m.energy+=(energy-m.energy)*(1-Math.exp(-dt/.18));m.amp+=(a-m.amp)*(1-Math.exp(-dt/.07));
   m.listen+=((listening?1:0)-m.listen)*k;m.think+=((thinking?1:0)-m.think)*k;
   m.cpu+=(cpuTo-m.cpu)*kl;m.ram+=(ramTo-m.ram)*kl;
   if(!reduced.matches){m.flow+=dt*m.rate;m.t+=dt;}
   m.born=Math.min(1,m.born+dt/1.6);
   m.ripples=m.ripples.map(r=>r+dt*(.55+.5*m.amp)).filter(r=>r<1);
   if((listening||speaking)&&!reduced.matches&&m.t>=nextRipple){m.ripples.push(0);nextRipple=m.t+(1.4-.8*m.amp);}
  }
  function size(){
   const dpr=Math.min(devicePixelRatio||1,opts.small?1.5:2);
   const w=Math.max(1,Math.round(canvas.clientWidth*dpr)),h=Math.max(1,Math.round(canvas.clientHeight*dpr));
   if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
  }
  function render(now){
   drawn=now;const dt=Math.min(.1,Math.max(0,(now-last)/1000));last=now;
   const asleep=['sleeping','offline'].includes(api.state);
   step(dt,asleep);size();paint(asleep);
  }
  function paint(asleep){
   const w=canvas.width,h=canvas.height,x=w/2,y=h/2,full=Math.min(w,h)/2/1.18,{flow:f,t,energy:e,amp}=m;
   // the laptop's line widths are for a core of about 220 pixels; here they follow the size
   const u=full/220,speaking=api.state==='speaking';
   ctx.setTransform(1,0,0,1,0,0);ctx.globalAlpha=1;ctx.clearRect(0,0,w,h);
   let main=rgb(colour('--pri','#35d4ff')),amber=rgb(colour('--amber','#ffb341')),acc=rgb(colour('--pri-dim','#7fe3ff'));const white=[255,255,255];
   if(asleep){const grey=[90,110,124];main=mix(main,grey,.7);acc=main;amber=mix(amber,grey,.7);}
   const b=m.born,grown=b<1?1+2.4*Math.pow(b-1,3)+1.4*Math.pow(b-1,2):1,g=Math.max(0,Math.min(1,grown));
   const dot=(px,py,s,c)=>{ctx.fillStyle=c;ctx.beginPath();ctx.arc(px,py,Math.max(0,s),0,TAU);ctx.fill();};
   const ring=(rad,lw,c)=>{ctx.lineWidth=lw;ctx.strokeStyle=c;ctx.beginPath();ctx.arc(x,y,rad,0,TAU);ctx.stroke();};
   // clockwise from twelve o'clock, in degrees
   const arc=(rad,from,span,lw,c,cap)=>{ctx.lineCap=cap;ctx.lineWidth=lw;ctx.strokeStyle=c;ctx.beginPath();const a=(from-90)*Math.PI/180;ctx.arc(x,y,rad,a,a+span*Math.PI/180);ctx.stroke();};
   if(b<1){for(let i=0;i<36;i++){const th=i*2.399963+t*.8,d=full*(.9+1.2*(1-b)*(.6+.4*Math.sin(i*1.7)));
    dot(x+Math.cos(th)*d,y+Math.sin(th)*d,(1.2+1.8*(1-b))*u*1.2,rgba(mix(main,white,(i%5)/8),(1-Math.abs(2*b-1))*.9));}
    if(g<=.01)return;}
   const r=full*Math.max(.05,grown);
   // 1. glow
   ctx.globalAlpha=(.6+.4*e)*g;
   const glow=ctx.createRadialGradient(x,y,0,x,y,r*1.2);glow.addColorStop(0,rgba(main,.42));glow.addColorStop(.3,rgba(main,.14));glow.addColorStop(1,rgba(main,0));
   ctx.fillStyle=glow;ctx.fillRect(x-r*1.2,y-r*1.2,r*2.4,r*2.4);ctx.globalAlpha=g;ctx.lineCap='butt';
   // 2. ripples
   for(const k of m.ripples)ring(r*(.42+.62*k),(1.2+1.4*(1-k))*u,rgba(main,Math.pow(Math.max(0,1-k),1.6)*(.30+.30*m.listen)));
   // 3. the scale
   for(const major of [false,true]){ctx.lineWidth=(major?2:1.1)*u;ctx.strokeStyle=rgba(main,major?.85:.38);ctx.lineCap='square';ctx.beginPath();
    for(let i=0;i<TICKS;i++){if((i%6===0)!==major)continue;const th=TAU*i/TICKS,c=Math.cos(th),s=Math.sin(th),l=major?.955:.972;ctx.moveTo(x+c*r*l,y+s*r*l);ctx.lineTo(x+c*r,y+s*r);}ctx.stroke();}
   // 4. three dashed rings; the pattern counts in line widths
   ctx.lineCap='square';
   for(const [rad,speed,on,off,al,lw] of [[.93,22,3,6,.55,1.2],[.62,-34,10,8,.42,1.4],[.48,55,1,5,.60,1.6]]){const q=lw*u;
    ctx.setLineDash([on*q,off*q]);ctx.lineDashOffset=((f*speed)%400)*q;ctx.lineWidth=q;ctx.strokeStyle=rgba(main,al);
    ctx.beginPath();ctx.arc(x,y,r*rad,0,-TAU,true);ctx.stroke();}
   ctx.setLineDash([]);
   // 5. load: processor (cyan), memory (amber)
   for(const [rad,val,c] of [[.855,m.cpu,main],[.79,m.ram,amber]]){ctx.lineCap='butt';ring(r*rad,6*u,rgba(c,.14));
    if(val>.004){arc(r*rad,0,360*val,11*u,rgba(c,.30),'round');arc(r*rad,0,360*val,4*u,rgba(mix(c,white,.25),.95),'round');}}
   // 6. ten segments
   const rot=(f*9)%360;
   for(let i=0;i<SEGMENTS;i++)arc(r*.695,rot+i*360/SEGMENTS,360/SEGMENTS-7,r*.07,rgba(main,.35+.45*Math.max(0,Math.sin(t*1.3+i*.9))*(.4+.6*e)),'butt');
   // 7. the voice round the core
   const live=Math.max(amp,speaking||amp>.04?amp:0);ctx.lineCap='round';ctx.lineWidth=1.6*u;ctx.strokeStyle=rgba(mix(main,white,.3),.35+.6*live);ctx.beginPath();
   for(let i=0;i<BARS;i++){const th=TAU*i/BARS-Math.PI/2,wv=(Math.sin(i*.7+t*7)*.5+.5)*(Math.sin(i*.23-t*3)*.4+.6),hh=r*(.012+.085*live*wv),c=Math.cos(th),s=Math.sin(th);
    ctx.moveTo(x+c*r*.38,y+s*r*.38);ctx.lineTo(x+c*(r*.38+hh),y+s*(r*.38+hh));}ctx.stroke();
   // 8. the core
   const rc=r*(.30+.025*live),core=ctx.createRadialGradient(x,y,0,x,y,rc);
   core.addColorStop(0,rgba(white,.98));core.addColorStop(.28,rgba(mix(white,main,.35),.95));core.addColorStop(.62,rgba(main,.55+.3*e));core.addColorStop(1,rgba(main,0));
   dot(x,y,rc,core);ring(r*.25,1.6*u,rgba(main,.85));
   ctx.lineWidth=2.2*u;ctx.strokeStyle=rgba(white,.55+.35*e);ctx.beginPath();
   for(let i=0;i<3;i++){const th=(-90+i*120+(f*12)%360)*Math.PI/180,c=Math.cos(th),s=Math.sin(th);ctx.moveTo(x+c*r*.10,y+s*r*.10);ctx.lineTo(x+c*r*.21,y+s*r*.21);}ctx.stroke();
   // 9. thinking
   if(m.think>.02)for(let i=0;i<SPARKS;i++){const th=t*1.8+i*TAU/SPARKS,d=r*(1.06+.03*Math.sin(t*4+i));
    dot(x+Math.cos(th)*d,y+Math.sin(th)*d,2.6*u*(.6+.4*Math.sin(t*5+i)),rgba(mix(acc,white,.4),m.think*.9));}
   ctx.globalAlpha=1;
   if(api.name){ctx.fillStyle=rgba(white,.85);ctx.font=`600 ${Math.max(10,r*.09)}px 'Segoe UI',system-ui,sans-serif`;
    ctx.textAlign='center';ctx.fillText(api.name.split('').join(String.fromCharCode(8202)),x,y+r*1.12);}
  }
  requestAnimationFrame(frame);return api;
 };
})();

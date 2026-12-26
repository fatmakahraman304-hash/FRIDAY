/* FRIDAY's three cores and her hologram for the phone, tablet, TV, projector, watch and the phone panel: the laptop's own
 * drawings (gui/reactor.py, core/friday_face.py, core/look.py) on a 2D canvas. tests/test_same_core.py compares the pictures.
 *   - Kor burns inside turning metal rings, Fırtına is a magnet's field, Kristal glass inside glass;
 *   - the two long outer arcs are the laptop's processor and memory (setLoad), the ring of bars follows the real voice;
 *   - thinking sends a light round the outside; asleep or offline it dims; it gathers itself when it starts.
 * FridayLook: which core and whether the face shows, kept on this device; the page's colours follow it (friday-theme.css).
 * FridayReactor(canvas, opts) -> {state, level, fps, paused, progress, setLoad(cpu, ram), drawNow, pose}.
 * Nothing is downloaded for a core; the face reads its two pictures the first time it is chosen. */
(function(){'use strict';
 const TAU=Math.PI*2,TICKS=240,BARS=150,WEAVE=46,DUST=620,SCALE=.262,MOST=760;
 const LIGHT={
  kor:{hot:[255,244,222],a:[255,178,84],b:[255,84,62],c:[168,26,70],cool:[150,214,255],metal:[38,20,24]},
  buz:{hot:[240,252,255],a:[128,220,255],b:[44,140,255],c:[40,50,190],cool:[255,196,120],metal:[14,26,44]},
  mor:{hot:[255,242,255],a:[255,150,214],b:[178,84,255],c:[78,40,190],cool:[140,236,230],metal:[30,20,48]}};
 const SKIN_AT=[0,.16,.36,.56,.76,1];
 const SKIN={kor:['#14060a','#4a1018','#b8362c','#ff8a42','#ffd08a','#fff6e6'],buz:['#050a18','#0c2350','#1f5fc0','#4fb4ff','#b0e8ff','#f6fdff'],
  mor:['#0d0618','#2c1260','#7a36d0','#c878ff','#f6b8f4','#fff4ff']};
 const EDGE={kor:'#9ad8ff',buz:'#ffc890',mor:'#9cf0e6'};
 const FACE={frame:[0,0,470,680],centre:235,middle:265,mouth:[85,226,300,280],mouths_at:[0,680],lids:[75,146,320,96],lids_at:[0,1520],
  eyes:[[158.06,195.56,40.85,158.58,196.2],[311.94,195.56,40.85,311.42,196.2]]};
 const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x));
 const rgba=(c,a)=>`rgba(${c[0]|0},${c[1]|0},${c[2]|0},${clamp(a).toFixed(3)})`;
 const ease=x=>{x=clamp(x);return x*x*(3-2*x);},land=x=>1-Math.pow(1-clamp(x),4);
 const wob=(a,b,c)=>Math.sin(a*1.7+c)*.5+Math.sin(b*2.3-c*1.3)*.3+Math.sin((a+b)*3.1+c*.7)*.2;
 const canvasOf=(w,h)=>{const c=document.createElement('canvas');c.width=w;c.height=h;return c;};
 const base=(document.currentScript&&document.currentScript.src)||location.href;

 // ── the choice, and the page's colours with it ──
 const NAMES={kor:'Kor',buz:'Fırtına',mor:'Kristal'};
 const Look=window.FridayLook={names:NAMES,kind:'kor',face:false,get light(){return rgba(LIGHT[this.kind].a,1);},
  set(change){Object.assign(this,change);if(!NAMES[this.kind])this.kind='kor';this.face=!!this.face;document.documentElement.dataset.core=this.kind;
   const bg=getComputedStyle(document.documentElement).getPropertyValue('--bg').trim();const meta=document.querySelector('meta[name=theme-color]');if(meta&&bg)meta.content=bg;
   try{localStorage.setItem('friday_look',JSON.stringify({kind:this.kind,face:this.face}));}catch(_){/* private window: the choice lasts until it is closed */}
   window.dispatchEvent(new Event('friday-look'));}};
 try{const kept=JSON.parse(localStorage.getItem('friday_look')||'{}');if(NAMES[kept.kind])Look.kind=kept.kind;Look.face=kept.face===true;}catch(_){/* nothing kept yet */}
 document.documentElement.dataset.core=Look.kind;

 // ── shapes that never change ──
 function sphere(n){const out=[];for(let i=0;i<n;i++){const y=1-2*(i+.5)/n,r=Math.sqrt(1-y*y),p=i*2.39996;out.push([Math.cos(p)*r,y,Math.sin(p)*r]);}return out;}
 const unit=v=>{const l=Math.hypot(...v);return v.map(k=>k/l);};
 const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
 const dust=sphere(DUST).map((p,i)=>[...p,(i*.7548)%1,(i*.5698)%1]);
 const threads=sphere(WEAVE).map(n=>{const e=unit(cross(n,Math.abs(n[1])>.9?[1,0,0]:[0,1,0]));return[e,cross(n,e)];});
 const GR=(1+Math.sqrt(5))/2,V=[[-1,GR,0],[1,GR,0],[-1,-GR,0],[1,-GR,0],[0,-1,GR],[0,1,GR],[0,-1,-GR],[0,1,-GR],[GR,0,-1],[GR,0,1],[-GR,0,-1],[-GR,0,1]].map(unit);
 const ico=[[0,11,5],[0,5,1],[0,1,7],[0,7,10],[0,10,11],[1,5,9],[5,11,4],[11,10,2],[10,7,6],[7,1,8],[3,9,4],[3,4,2],[3,2,6],[3,6,8],[3,8,9],[4,9,5],[2,4,11],[6,2,10],[8,6,7],[9,8,1]].map(f=>f.map(i=>V[i]));
 const mid=(p,q)=>unit([p[0]+q[0],p[1]+q[1],p[2]+q[2]]);
 const gem=ico.flatMap(([a,b,c])=>{const x=mid(a,b),y=mid(b,c),z=mid(c,a);return[[a,x,z],[x,b,y],[z,y,c],[x,y,z]];});
 function turn(p,ax,ay,az){let[x,y,z]=p,c=Math.cos(az),s=Math.sin(az);[x,y]=[x*c-y*s,x*s+y*c];
  c=Math.cos(ax);s=Math.sin(ax);[y,z]=[y*c-z*s,y*s+z*c];c=Math.cos(ay);s=Math.sin(ay);return[x*c+z*s,y,z*c-x*s];}

 // ── the face's pictures, coloured once for each core ──
 const faces={};let sheets=null;
 async function picture(name){const got=await fetch(new URL(name,base));if(!got.ok)throw new Error(name+' '+got.status);const bmp=await createImageBitmap(await got.blob()),c=canvasOf(bmp.width,bmp.height);c.getContext('2d').drawImage(bmp,0,0);return c;}
 const hex=h=>[1,3,5].map(i=>parseInt(h.substr(i,2),16));
 function coloured(raw,kind){const c=canvasOf(raw.width,raw.height),g=c.getContext('2d'),d=raw.getContext('2d').getImageData(0,0,raw.width,raw.height),px=d.data;
  const skin=SKIN[kind].map(hex),edge=hex(EDGE[kind]).map((v,i)=>v*.55+skin[4][i]*.45),ramp=[];
  for(let v=0;v<256;v++){const at=Math.pow(clamp(v/255*1.1),1.18);let k=0;while(k<4&&at>SKIN_AT[k+1])k++;const f=clamp((at-SKIN_AT[k])/(SKIN_AT[k+1]-SKIN_AT[k]));ramp.push(skin[k].map((s,i)=>s+(skin[k+1][i]-s)*f));}
  for(let i=0;i<px.length;i+=4){const r=ramp[px[i]],e=px[i+1]/255,b=px[i+2]*1.65/255;for(let j=0;j<3;j++)px[i+j]=Math.min(255,(r[j]*(1-e)+edge[j]*e)*b);}
  g.putImageData(d,0,0);return c;}
 function faceOf(kind){if(faces[kind])return faces[kind].sheet?faces[kind]:null;const f=faces[kind]={};
  sheets=sheets||Promise.all([picture('face.webp'),picture('eye.webp')]);
  sheets.then(([sheet,eye])=>{f.eye=coloured(eye,kind);f.sheet=coloured(sheet,kind);}).catch(()=>{sheets=null;setTimeout(()=>delete faces[kind],15000);});return null;}
 function between(x,last){x=clamp(x,0,last);const i=Math.min(last,Math.floor(x)),f=x-i;return f<.02?[[i,1]]:f>.98?[[i+1,1]]:[[i,1-f],[i+1,f]];}

 window.FridayReactor=function(canvas,opts={}){
  const ctx=canvas.getContext('2d');
  const api={state:'idle',level:0,fps:opts.fps||0,paused:false,progress:null,birth:1.6,kind:opts.kind||'',face:null};
  const reduced=window.matchMedia('(prefers-reduced-motion: reduce)');
  // everything that moves; pose() sets it by hand (the comparison with the laptop's drawing)
  const m={flow:0,t:5,rate:.26,energy:.62,amp:0,listen:0,think:0,cpu:0,ram:0,born:reduced.matches?1:0};
  const head={mouth:0,lids:1,next:3,shut:0,gx:0,gy:0,tx:0,ty:0,look:2};
  let last=performance.now(),drawn=0,cpuTo=0,ramTo=0,most=MOST,cost=0,sprites={},g=null,L=null,X=0,R=0,u=1,T=0,buf=null,low=[],mix=null;
  const norm=v=>{v=Number(v);if(!Number.isFinite(v))return 0;return clamp(v>1?v/100:v);};
  api.setLoad=(cpu,ram)=>{cpuTo=norm(cpu);ramTo=norm(ram);};
  function frame(now){
   requestAnimationFrame(frame);
   const cap=api.fps||(reduced.matches?12:opts.small?24:40);
   if(api.paused||document.hidden||now-drawn<1000/cap-1)return;
   render(now);
  }
  // one frame on demand: browsers (iPhone Safari above all) do not run
  // animation frames in a hidden page or frame, and the self-check looks there
  api.drawNow=()=>render(performance.now());
  api.pose=p=>{Object.assign(m,p);size();paint();};
  function step(dt,asleep){
   const s=api.state,thinking=s==='thinking',speaking=s==='speaking',listening=s==='listening',a=asleep?0:clamp(api.level||0);
   const rate=asleep?.10:thinking?1.4:speaking?.70+.55*a:listening?.45+.30*a:.26;
   const energy=asleep?.34:thinking?.95:speaking?.85+.15*a:listening?.78+.22*a:.62;
   const k=1-Math.exp(-dt/.25),kl=1-Math.exp(-dt/.6);
   m.rate+=(rate-m.rate)*k;m.energy+=(energy-m.energy)*(1-Math.exp(-dt/.18));m.amp+=(a-m.amp)*(1-Math.exp(-dt/.07));
   m.listen+=((listening?1:0)-m.listen)*k;m.think+=((thinking?1:0)-m.think)*k;
   m.cpu+=(cpuTo-m.cpu)*kl;m.ram+=(ramTo-m.ram)*kl;
   if(!reduced.matches){m.flow+=dt*m.rate;m.t+=dt*(asleep?.45:1+.35*m.think);}
   m.born=Math.min(1,m.born+dt/api.birth);
   // her face: the lips follow the voice, now and then a blink and a glance
   head.mouth+=((speaking?Math.min(1,a*1.5)*(.62+.38*Math.sin(m.t*17)*Math.sin(m.t*7.3)):0)-head.mouth)*(1-Math.exp(-dt/.05));
   if((head.next-=dt)<0){head.next=2.4+Math.random()*3.4;head.shut=.18;}
   head.shut=Math.max(0,head.shut-dt);const open=asleep?.12:head.shut>0?Math.abs(head.shut/.09-1):1;head.lids+=(open-head.lids)*(1-Math.exp(-dt/.03));
   if((head.look-=dt)<0){head.look=1.2+Math.random()*2.6;const away=Math.random()<.4;head.tx=away?(Math.random()-.5)*1.1:0;head.ty=away?(Math.random()-.5)*.7:0;}
   head.gx+=(head.tx-head.gx)*(1-Math.exp(-dt/.09));head.gy+=(head.ty-head.gy)*(1-Math.exp(-dt/.09));
  }
  function size(){
   const dpr=Math.min(devicePixelRatio||1,opts.small?1.5:2),cw=canvas.clientWidth,ch=canvas.clientHeight,k=Math.min(dpr,most/Math.max(1,Math.min(cw,ch)));
   const w=Math.max(1,Math.round(cw*k)),h=Math.max(1,Math.round(ch*k));
   if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
  }
  function render(now){
   drawn=now;const dt=Math.min(.1,Math.max(0,(now-last)/1000));last=now;
   step(dt,['sleeping','offline'].includes(api.state));size();
   const began=performance.now();paint();cost+=(performance.now()-began-cost)*.06;
   if(cost>16&&most>360){most-=110;cost=8;}               // a slow phone draws it smaller, never late
  }
  // ── pieces ──
  function sprite(c){const k=c.join();if(sprites[k])return sprites[k];const s=canvasOf(64,64),x=s.getContext('2d'),q=x.createRadialGradient(32,32,0,32,32,32);
   for(const[at,a]of[[0,1],[.08,.82],[.2,.4],[.42,.12],[.7,.03],[1,0]])q.addColorStop(at,rgba(c,a));x.fillStyle=q;x.fillRect(0,0,64,64);return sprites[k]=s;}
  function glow(c,x,y,r,a){if(a<=.004||r<=0)return;g.globalAlpha=Math.min(1,a);g.drawImage(sprite(c),x-r,y-r,r*2,r*2);g.globalAlpha=1;}
  const see=p=>{const s=4.2/(4.2-p[2]);return[X+p[0]*s*R,X-p[1]*s*R,p[2],s];};
  const trace=P=>{g.beginPath();P.forEach((q,j)=>j?g.lineTo(q[0],q[1]):g.moveTo(q[0],q[1]));};
  const line=(P,c,w,a)=>{trace(P);g.strokeStyle=rgba(c,a);g.lineWidth=w;g.stroke();};
  function band(front,o,k){
   const{r,w,d,tx,ty,spin,seg,gap,col}=o,st=TAU/seg,light=T*.5+(o.ph||0),M=L.metal,n=Math.max(2,Math.ceil(st*(1-gap)/.09));
   for(let i=0;i<seg;i++){if(o.skip!=null&&i%11===o.skip)continue;const O=[],I=[],B=[];let z=0;const a0=i*st+spin;
    for(let j=0;j<=n;j++){const a=a0+st*(1-gap)*j/n,c=Math.cos(a),s=Math.sin(a),q=see(turn([c*(r+w),0,s*(r+w)],tx,ty,0));O.push(q);I.push(see(turn([c*r,0,s*r],tx,ty,0)));B.push(see(turn([c*(r+w),-d,s*(r+w)],tx,ty,0)));z+=q[2];}
    z/=n+1;if((z>=0)!==front)continue;
    const hi=Math.pow(Math.max(0,Math.cos(a0+st*(1-gap)/2-light)),10),dep=.35+.65*(z/(r+w)+1)/2,s=k*dep;
    g.globalCompositeOperation='source-over';trace(O.concat(B.slice().reverse()));g.closePath();g.fillStyle=rgba(M.map(v=>v*.55),.92*k);g.fill();
    trace(O.concat(I.slice().reverse()));g.closePath();g.fillStyle=rgba(M.map((v,q)=>Math.min(255,v*(.35+dep*.5)+col[q]*(.02+dep*.05+hi*.6))),.94*k);g.fill();
    g.globalCompositeOperation='lighter';const C=O.map((q,j)=>[(q[0]+I[j][0])/2,(q[1]+I[j][1])/2]);
    line(I,col,1.6*u,s*(.75+hi*.25));line(O,col,u,s*(.35+hi*.6));line(C,col,.8*u,s*.22);if(hi>.05)line(I,L.hot,2.6*u,s*hi);
    if(o.lamp&&i%o.lamp===0){const q=C[n>>1];glow(L.hot,q[0],q[1],9*u,s);}}
  }
  function heart(r,b,lv){
   g.globalCompositeOperation='lighter';glow(L.c,X,X,R*1.88,.36*b);glow(L.b,X,X,R*r*3.2,(.52+lv*.3)*b);
   const sets={};threads.forEach(([e,f],i)=>{const s0=T*(.5+(i%7)*.12)*(i%2?1:-1),len=2.2+(i%5)*.6,P=[];
    for(let j=0;j<33;j++){const a=s0+len*j/32,k=r*(1+.10*wob(a*2,i,T*1.6)*(1+lv*2.2)),c=Math.cos(a)*k,s=Math.sin(a)*k;P.push(see(turn([e[0]*c+f[0]*s,e[1]*c+f[1]*s,e[2]*c+f[2]*s],T*.13,T*.21,0)));}
    for(let from=0,j=1;j<=33;j++)if(j===33||(P[j][2]>0)!==(P[from][2]>0)){if(j-from>1){const key=(P[from][2]>0?'f':'b')+(i%3?'':'h');(sets[key]=sets[key]||[]).push(P.slice(from,Math.min(33,j+1)));}from=j;}});
   for(const key in sets){const[c,w,a]=key[1]?[L.hot,1.4,.62]:key[0]==='f'?[L.a,1.5,.72]:[L.b,1,.34];g.beginPath();
    for(const P of sets[key])P.forEach((q,j)=>j?g.lineTo(q[0],q[1]):g.moveTo(q[0],q[1]));g.strokeStyle=rgba(c,a*b);g.lineWidth=w*u;g.stroke();}
   glow(L.a,X,X,R*r*(1.35+lv*.5),.5*b);glow(L.hot,X,X,R*r*(.62+lv*.35+Math.sin(T*2.2)*.03),.95*b);
  }
  function kor(b,lv,gather,full){
   const rings=[{r:.80,w:.085,d:.05,tx:.95+Math.sin(T*.23)*.22,ty:T*.22,seg:14,gap:.10,spin:T*.55,col:L.a,lamp:7},
    {r:1,w:.06,d:.06,tx:-1.05+Math.sin(T*.19+1)*.2,ty:.5-T*.16,seg:36,gap:.24,spin:-T*.4,col:L.b,ph:2},
    {r:1.18,w:.13,d:.05,tx:1.22+Math.sin(T*.15+2)*.14,ty:-.5+Math.sin(T*.12)*.5,seg:22,gap:.07,spin:T*.2,col:L.a,ph:4,skip:4,lamp:11}];
   const go=front=>rings.forEach((q,i)=>{const e=land((full-.30-i*.11)/.22);if(e>0)band(front,{...q,r:q.r*(1+(1-e)*.9),spin:q.spin+(1-e)*3},e*(.4+.6*b));});
   go(false);heart(.40,b,lv);
   dust.forEach((q,i)=>{const k=.62*(1+wob(q[0]*2.5,q[1]*2.5,T*.8+q[2])*(.07+lv*.22))+(1-gather)*(1.2+q[3]*2.6),v=see(turn([q[0]*k,q[1]*k,q[2]*k],.25,T*.16+(1-gather)*2.4,.1)),d=clamp((v[2]/.62+1)/2,0,1.4);
    const a=(.12+.88*d*d)*b*(.55+.45*Math.sin(T*1.6+q[4]*40));if(a>.02)glow(i%9===0?L.hot:i%4===0?L.b:L.a,v[0],v[1],4.6*(.7+q[3])*v[3]*u,a);});
   go(true);g.globalCompositeOperation='lighter';
  }
  function buz(b,lv,gather){
   const ax=.42+Math.sin(T*.21)*.1,az=.32,lines=[];g.globalCompositeOperation='lighter';glow(L.c,X,X,R*1.88,.6*b);
   [[.62,18,1],[1.02,26,.75],[1.5,30,.5]].forEach(([S,n,al],li)=>{for(let i=0;i<n;i++){const ph=i/n*TAU+T*(.12+li*.05)*(li%2?-1:1),M=S*(1+.05*wob(ph*2,li,T)*(1+lv*3))*(1+(1-gather)*1.4),P=[];
    for(let j=0;j<37;j++){const th=.16+(Math.PI-.32)*j/36,s=Math.sin(th),r=M*s*s;P.push(see(turn([r*s*Math.cos(ph),r*Math.cos(th),r*s*Math.sin(ph)],ax,0,az)));}lines.push({P,z:P[18][2]/M,al,li,i});}});
   const field=front=>lines.forEach(({P,z,al,li,i})=>{if((z>0)!==front)return;const d=(z+1)/2;line(P,[L.a,L.b,L.c][li],(1+d)*u,al*(.12+.42*d)*b*(li?1:.7));
    for(let k=0;k<2;k++){const q=P[Math.floor((T*(.35+li*.1)+i*.377+k*.5)%1*36)];glow(i%5?L.a:L.hot,q[0],q[1],(6+7*d)*u,(.3+.7*d)*b);}});
   const disc=front=>dust.forEach((q,i)=>{const r=.42+q[3]*q[3]*1.25+(1-gather)*2,a=q[4]*TAU+T*.9/Math.pow(r,1.5),v=see(turn([Math.cos(a)*r,q[1]*.035*r,Math.sin(a)*r],ax,0,az));if((v[2]>0)===front)glow(i%7?L.a:L.cool,v[0],v[1],(3+q[3]*2.6)*v[3]*u,(.75-q[3]*.5)*b);});
   field(false);disc(false);heart(.3,b*.8,lv);disc(true);field(true);
  }
  function shell(set,r,ax,ay,front,k,c1,c2,push,gather){
   const out=set.map((t,i)=>{const M=[0,1,2].map(j=>(t[0][j]+t[1][j]+t[2][j])/3),ex=push*(1+.5*wob(i,i*2,T*.8))+(1-gather)*(1+(i%5)*.5);
    return{P:t.map(q=>see(turn([0,1,2].map(j=>q[j]*r*.93+M[j]*ex),ax,ay,0))),n:turn(M,ax,ay,0)};}).filter(q=>(q.n[2]>0)===front).sort((a,q)=>a.n[2]-q.n[2]);
   g.globalCompositeOperation='lighter';const c=c1.map((v,i)=>(v+c2[i])/2);
   for(const{P,n}of out){const li=Math.max(0,-.45*n[0]+.7*n[1]+.55*n[2]),ed=Math.pow(1-Math.abs(n[2]),2);trace(P);g.closePath();
    g.fillStyle=rgba(c,(.5*(.03+ed*.22+Math.pow(li,9)*.8)+.5*(.05+ed*.16+li*.08))*k);g.fill();g.strokeStyle=rgba(front?c1:c2,(front?.75:.25)*k);g.lineWidth=(front?1.4:.8)*u;g.stroke();}
  }
  function mor(b,lv,gather){
   g.globalCompositeOperation='lighter';glow(L.c,X,X,R*1.88,.65*b);const push=.05+lv*.28,k=b*.72,o=[gem,1.12,T*.14,T*.2],i=[ico,.66,-T*.3,-T*.24];
   shell(...o,false,.8*k,L.a,L.c,push,gather);shell(...i,false,.9*k,L.a,L.b,push*.5,gather);heart(.34,k,lv);shell(...i,true,.9*k,L.hot,L.b,push*.5,gather);shell(...o,true,.8*k,L.a,L.b,push,gather);
   for(let j=0,n=0;j<DUST;j+=3,n++){const q=dust[j],r=1.3+q[3]*.25,a=q[4]*TAU+T*.3,v=see(turn([Math.cos(a)*r,q[1]*.05,Math.sin(a)*r],1.15,0,.3));glow(n%6?L.a:L.cool,v[0],v[1],(3.4+q[3]*4)*u,.7*b*gather);}
  }
  function hologram(art,lv){
   const S=X*2,reach=S*.385,st=S*.0108,n=Math.floor(reach/st),sweep=(T*.13%1.4)-.2,k=S*.87/FACE.frame[3];
   g.globalCompositeOperation='lighter';
   for(const[c,r,a]of[[L.c,.49,.5+lv*.2],[L.b,.36,.14+lv*.28]]){const q=g.createRadialGradient(X,X,0,X,X,S*r);for(const[at,w]of[[0,1],[.2,.55],[.5,.16],[1,0]])q.addColorStop(at,rgba(c,w*a*.5));g.fillStyle=q;g.fillRect(X-S*r,X-S*r,S*r*2,S*r*2);}
   for(let i=-n;i<=n;i++){const x=i*st,h=Math.sqrt(Math.max(0,reach*reach-x*x))*(.97+lv*.05*Math.sin(i*.8-T*8)),sh=.5+.5*Math.sin(i*.7+T*.9)*Math.sin(i*.23-T*.5),a=(.10+.26*sh+lv*.25)*(1-Math.pow(Math.abs(x)/reach,3)),q=g.createLinearGradient(0,X-h,0,X+h);
    q.addColorStop(0,rgba(L.b,0));q.addColorStop(.18,rgba(L.b,a));q.addColorStop(clamp(sweep,.2,.8),rgba(L.a,a*1.5));q.addColorStop(.82,rgba(L.b,a));q.addColorStop(1,rgba(L.b,0));
    g.strokeStyle=q;g.lineWidth=1.2*u;g.beginPath();g.moveTo(X+x,X-h);g.lineTo(X+x,X+h);g.stroke();}
   // the face: lips and lids are mixed from the pictures of the sheet
   const[,,FW,FH]=FACE.frame;mix=mix||canvasOf(FW,FH);const w=mix.getContext('2d');w.globalCompositeOperation='copy';w.globalAlpha=1;w.drawImage(art.sheet,0,0,FW,FH,0,0,FW,FH);w.globalCompositeOperation='lighter';
   const swap=(box,parts)=>{const[x,y,bw,bh]=box,e=4;w.clearRect(x+e,y+e,bw-2*e,bh-2*e);for(const[sx,sy,a]of parts){w.globalAlpha=a;w.drawImage(art.sheet,sx+e,sy+e,bw-2*e,bh-2*e,x+e,y+e,bw-2*e,bh-2*e);}w.globalAlpha=1;};
   const lips=between(head.mouth*3,3),lids=between((1-clamp(head.lids))*3,3),mb=FACE.mouth,lb=FACE.lids;
   if(lips.length>1||lips[0][0])swap(mb,lips.map(([r,a])=>r?[FACE.mouths_at[0]+mb[2],FACE.mouths_at[1]+(r-1)*mb[3],a]:[mb[0],mb[1],a]));
   if(lids.length>1||lids[0][0])swap(lb,lids.map(([r,a])=>r?[FACE.lids_at[0]+(r-1)*lb[2],FACE.lids_at[1],a]:[lb[0],lb[1],a]));
   g.save();g.globalCompositeOperation='source-over';g.translate(X,X+S*.0025*Math.sin(T*.8));g.scale(k,k);g.translate(-FACE.centre,-FACE.middle);const E=art.eye.height;
   for(const[ix,iy,r,cx,cy]of FACE.eyes){g.drawImage(art.eye,0,0,E,E,cx-r,cy-r,r*2,r*2);const x=ix+head.gx*r*.2,y=iy-head.gy*r*.12;g.drawImage(art.eye,E,0,E,E,x-r,y-r,r*2,r*2);g.drawImage(art.eye,2*E,0,E,E,x-head.gx*r*.08-r,y+head.gy*r*.05-r,r*2,r*2);}
   g.drawImage(mix,0,0);g.restore();
  }
  function instrument(b,lv){
   if(b<=0)return;g.globalCompositeOperation='lighter';
   const arc=(r,a0,a1,w,c,a)=>{g.beginPath();g.arc(X,X,R*r,a0,a1);g.lineWidth=w*u;g.strokeStyle=rgba(c,a*b);g.stroke();};
   g.beginPath();for(let i=0;i<TICKS;i++){const a=i/TICKS*TAU,n=i%20===0?.055:i%5===0?.03:.014,c=Math.cos(a)*R,s=Math.sin(a)*R;g.moveTo(X+c*1.62,X+s*1.62);g.lineTo(X+c*(1.62+n),X+s*(1.62+n));}g.lineWidth=u;g.strokeStyle=rgba(L.a,.38*b);g.stroke();
   const s=T*.12;for(const[q,w]of[[1.25,1.6],[4.4,4.7],[5.1,5.9]])arc(1.75,q+s,w+s,2,L.a,.55);arc(1.83,5.2-s*1.7,5.5-s*1.7,1,L.cool,.5);
   arc(1.75,2+s,2+s+.25+2*m.cpu,2,L.a,.8);arc(1.83,.4-s*1.7,.4-s*1.7+.25+3.6*m.ram,1.2,L.cool,.6);
   g.beginPath();for(let i=0;i<BARS;i++){const a=i/BARS*TAU-Math.PI/2,q=Math.abs(i/BARS*2-1),h=.012+lv*.2*Math.abs(Math.sin(q*21+T*7)*Math.sin(q*8-T*3.1))*(1-q*.35),c=Math.cos(a)*R,z=Math.sin(a)*R;g.moveTo(X+c*1.5,X+z*1.5);g.lineTo(X+c*(1.5+h),X+z*(1.5+h));}
   g.lineWidth=2*u;g.strokeStyle=rgba(lv>.1?L.hot:L.a,(.35+lv*.5)*b);g.stroke();
   if(api.progress!=null)arc(1.68,-Math.PI/2,-Math.PI/2+TAU*clamp(api.progress),3.5,L.hot,.95);
   if(m.think>.02){const a=T*3.4;for(let i=0;i<26;i++)arc(1.68,a-i*.05,a-i*.05+.055,4,L.hot,(1-i/26)*m.think);}
  }
  function paint(){
   const cw=canvas.width,ch=canvas.height,w=Math.max(2,Math.min(cw,ch)),kind=LIGHT[api.kind]?api.kind:Look.kind,off=api.state==='offline';
   if(!buf||buf.width!==w){buf=canvasOf(w,w);low=[4,10,24].map(d=>canvasOf(Math.max(2,w/d|0),Math.max(2,w/d|0)));}
   ctx.setTransform(1,0,0,1,0,0);ctx.globalAlpha=1;ctx.globalCompositeOperation='source-over';ctx.clearRect(0,0,cw,ch);
   if(m.born<=.01)return;
   g=buf.getContext('2d');L=LIGHT[kind];T=m.t;X=w/2;R=w*SCALE;u=R/230;g.globalCompositeOperation='source-over';g.globalAlpha=1;g.clearRect(0,0,w,w);g.lineCap=g.lineJoin='round';
   const full=m.born>=1?9:m.born,gather=land((full-.04)/.42),lv=Math.min(1,m.amp+.10*m.listen);
   const b=ease(full/.16)*(full>=.75?1:.55+.45*ease((full-.3)/.4))*(.55+.45*Math.min(1,m.energy/.62));
   const art=(api.face==null?Look.face:api.face)&&api.progress==null?faceOf(kind):null;
   if(art)hologram(art,lv);else({kor,buz,mor})[kind](b,lv,gather,full);
   instrument(ease((full-.45)/.3),lv);
   if(full>.8&&full<1)glow(L.hot,X,X,R*1.88*land((full-.8)/.2),.7*(1-(full-.8)/.2));
   // light spills over: three smaller, softer copies are added
   let src=buf;low.forEach(c=>{const q=c.getContext('2d');q.globalCompositeOperation='copy';q.globalAlpha=1;q.imageSmoothingQuality='high';q.drawImage(src,0,0,c.width,c.height);src=c;});
   const near=low[0].getContext('2d');near.globalCompositeOperation='lighter';near.drawImage(low[1],0,0,low[0].width,low[0].height);near.drawImage(low[2],0,0,low[0].width,low[0].height);
   g.globalCompositeOperation='lighter';g.globalAlpha=.24;g.drawImage(low[0],0,0,w,w);g.globalAlpha=1;
   ctx.globalAlpha=(off?.42:1)*Math.min(1,m.born*8);ctx.drawImage(buf,(cw-w)/2,(ch-w)/2);ctx.globalAlpha=1;
  }
  requestAnimationFrame(frame);return api;
 };
})();

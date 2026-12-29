/* FRIDAY's shell. Rearranges the live controls of every FRIDAY page
 * into a holographic heads-up display: the chosen core and its colours, a telemetry column,
 * the holographic core in the centre and a command deck at the bottom.
 * It only moves existing elements, so every id app.js relies on keeps working. */
(() => {
 const app=document.querySelector('.app')||document.querySelector('.wrap');
 if(!app)return;
 const body=document.body;
 body.classList.add('friday-stark');
 const icon=(path)=>`<svg viewBox="0 0 24 24" fill="none" width="22" height="22" aria-hidden="true"><path d="${path}" stroke="currentColor" stroke-width="1.6" stroke-linecap="square" stroke-linejoin="miter"/></svg>`;
 const el=(tag,cls,html)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(html!=null)n.innerHTML=html;return n;};

 // viewport frame: four brackets and a scan line, purely decorative
 const frame=el('div','stark-frame');frame.setAttribute('aria-hidden','true');
 frame.innerHTML='<i class="tl"></i><i class="tr"></i><i class="bl"></i><i class="br"></i><b class="scan"></b>';
 body.prepend(frame);

 // header: wordmark + system status
 const brand=document.querySelector('.brand');
 if(brand){
  const sub=brand.querySelector('small');if(sub&&/AI OS/i.test(sub.textContent))sub.textContent='KİŞİSEL ASİSTAN';
  const status=el('div','stark-status',`<span class="stark-led"></span><span id="stark-status-text">TÜM SİSTEMLER ÇEVRİMİÇİ</span>`);
  status.setAttribute('aria-live','polite');brand.append(status);
 }

 // centre: the core inside a HUD reticle with live readouts around it
 const core=document.querySelector('.core')||document.querySelector('.reactor');
 const title=document.querySelector('#st-title'),sub=document.querySelector('#st-sub');
 if(core&&title&&!body.classList.contains('watch')){
  const stage=el('section','stark-stage');
  stage.innerHTML=`<div class="stark-reticle"></div>
   <div class="stark-read l"><small>ZAMAN</small><b id="stark-clock">--:--:--</b><small>TARİH</small><b id="stark-date">—</b></div>
   <div class="stark-read r"><small>AĞ</small><b id="stark-net">—</b><small>GÜÇ</small><b id="stark-power">—</b></div>
   <div class="stark-caption" aria-live="polite"></div>`;
  const main=document.querySelector('.main')||app;
  if(main!==app)main.tabIndex=-1;   // a scroll box, not a stop on the keyboard / TV-remote path
  if(main===app)document.querySelector('.top').after(stage);else main.prepend(stage);
  stage.querySelector('.stark-reticle').append(core);
  stage.querySelector('.stark-caption').append(title);if(sub)stage.querySelector('.stark-caption').append(sub);
 }

 // which core, and core or face: on every screen but the watch, kept on this device
 const stageEl=document.querySelector('.stark-reticle'),Look=window.FridayLook;
 if(stageEl&&Look){
  const row=el('div','fr-look');row.setAttribute('role','radiogroup');row.setAttribute('aria-label','Çekirdek');
  const tones={kor:'#ff8a42',buz:'#4fb4ff',mor:'#c878ff'};
  row.innerHTML='<button type="button" class="swap"></button>'+Object.entries(Look.names).map(([k,n])=>`<button type="button" role="radio" data-kind="${k}" aria-label="${n}" title="${n}"><i style="--c:${tones[k]}"></i></button>`).join('');
  const swap=row.querySelector('.swap');swap.innerHTML=icon('M4 7.5a9.5 9.5 0 0 1 16 0M4 16.5a9.5 9.5 0 0 0 16 0M12 7c4 0 4 3 3.4 5.5-.6 2.3-2 3.5-3.4 3.5s-2.8-1.2-3.4-3.5C8 10 8 7 12 7');
  const show=()=>{const say=Look.face?'Çekirdeğe geç':'Holograma geç';swap.title=say;swap.setAttribute('aria-label',say);row.querySelectorAll('[data-kind]').forEach(b=>b.setAttribute('aria-checked',String(b.dataset.kind===Look.kind)));};
  swap.onclick=()=>{Look.set({face:!Look.face});show();};
  row.querySelectorAll('[data-kind]').forEach(b=>b.onclick=()=>{Look.set({kind:b.dataset.kind});show();});
  show();stageEl.append(row);
 }
 // FRIDAY açılıyor: once per opening of the app, over in four seconds; a touch or a key ends it at once. It hides nothing from the page's own work.
 const quiet=matchMedia('(prefers-reduced-motion: reduce)').matches||/[?&]selftest=1/.test(location.search)||navigator.webdriver;
 let opened=true;try{opened=sessionStorage.getItem('friday_opened')==='1';sessionStorage.setItem('friday_opened','1');}catch(_){/* private window: no opening */}
 if(stageEl&&!opened&&!quiet&&!document.hidden){
  body.classList.add('fr-opening');
  const word=el('div','fr-word','FRIDAY açılıyor<small></small>'),steps=['Sesini dinlemeye hazırlanıyorum','Hafızamı açıyorum','Bilgisayarına bağlanıyorum','Geldim'],from=performance.now();
  word.setAttribute('aria-hidden','true');body.append(word);
  const end=()=>{clearInterval(run);body.classList.remove('fr-opening');word.remove();removeEventListener('pointerdown',end,true);removeEventListener('keydown',end,true);};
  const run=setInterval(()=>{const k=(performance.now()-from)/4200;if(k>=1||body.dataset.state==='setup'){end();return;}word.lastChild.textContent=steps[Math.min(3,k*4|0)];},120);
  addEventListener('pointerdown',end,true);addEventListener('keydown',end,true);
 }

 // command deck: tools become a module drawer, plus section navigation
 const ask=document.querySelector('.ask');
 if(ask){
  const tools=document.querySelector('.tools');
  if(tools){const drawer=el('details','stark-modules','<summary><span>MODÜLLER</span><em>＋</em></summary>');tools.before(drawer);drawer.append(tools);}
  const nav=el('nav','stark-nav');nav.setAttribute('aria-label','FRIDAY bölümleri');
  nav.innerHTML='<button type="button" data-stark-device="chat" aria-current="page">'+icon('M4 4h16v11H10l-6 5Z')+'KONUŞ</button>'+
   '<button type="button" data-stark-device="devices">'+icon('M3 5h13v9H3ZM1 18h13M18 9h4v11h-6v-2')+'CİHAZLAR</button>'+
   '<button type="button" data-stark-device="diagnostics">'+icon('M2 12h5l3-7 4 14 3-7h5')+'DENETİM</button>';
  (document.querySelector('.bottom')||app).append(nav);
  nav.querySelectorAll('button').forEach(button=>button.onclick=()=>{
   nav.querySelectorAll('button').forEach(b=>b.removeAttribute('aria-current'));button.setAttribute('aria-current','page');
   const what=button.dataset.starkDevice;
   if(what==='devices'){(document.querySelector('#t-devs')||document.querySelector('#m-refresh'))?.click();return;}
   if(what==='diagnostics'){location.href=document.querySelector('script[src^="/assets/"]')?'/denetim':'denetim.html';return;}
   document.querySelector('#inp')?.focus();
  });
 }

 // line icons for the header and microphone
 for(const [ids,path] of [[['mic','mic-btn'],'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0ZM6 10v2a6 6 0 0 0 12 0v-2M12 18v4M8 22h8'],[['b-menu','menu-btn'],'M3 6h18M3 12h12M3 18h18'],[['b-chat'],'M4 4h16v11H10l-6 5Z'],[['t-clip'],'M20 11l-8.5 8.5a5 5 0 0 1-7-7L13 4a3.4 3.4 0 0 1 4.8 4.8L9.5 17a1.7 1.7 0 0 1-2.4-2.4L14.5 7.2'],[['b-set'],'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM12 1v4M12 19v4M1 12h4M19 12h4M4.2 4.2l2.8 2.8M17 17l2.8 2.8M4.2 19.8 7 17M17 7l2.8-2.8']]){
  for(const id of ids){const b=document.getElementById(id);if(b)b.innerHTML=icon(path);}
 }

 // the tools: the same drawn icons everywhere instead of each phone's own emoji
 const TOOLS={'t-cam':'M3 7h4l2-3h6l2 3h4v12H3ZM12 9.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7Z','t-screen':'M3 4h18v12H3ZM8 20h8M12 16v4','t-devs':'M3 5h13v9H3ZM1 18h13M18 9h4v11h-6v-2',
  't-image':'M3 4h18v16H3ZM3 16l5-5 4 4 4-5 5 6','t-pc':'M5 5h14v10H5ZM2 19h20','t-agenda':'M4 6h16v14H4ZM4 10h16M8 3v4M16 3v4','t-remote':'M8 2h8v20H8ZM12 6v3M10.5 7.5h3M11 14h2M11 17h2',
  't-plan':'M4 6h16v14H4zM4 10h16M8 3v5M16 3v5M8 14h3M8 17h6',
  't-eye':'M3 8V4h4M17 4h4v4M21 16v4h-4M7 20H3v-4M7 16V8h10v8ZM12 8v4h5','t-is':'M12 3l2 6 6 2-6 2-2 6-2-6-6-2 6-2ZM19 16v5M16.5 18.5h5','t-laptop':'M4 5h16v10H4ZM2 19h20M10 8l5 3-2.3.6L11.5 14Z','t-kod':'M8 8l-5 4 5 4M16 8l5 4-5 4M14 5l-4 14','t-yt':'M3 6h18v12H3ZM10 9.5v5l4.5-2.5Z',
  't-site':'M3 20 20 3v17ZM8 20v-3M12 20v-3M16 20v-3',
  't-fal':'M4 9h12v5a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5ZM16 10h4v5h-4M8 3v3M12 3v3','t-update':'M12 20V6M6 11l6-6 6 6M5 21h14'};
 for(const [id,path] of Object.entries(TOOLS)){const b=document.getElementById(id);if(!b)continue;
  const name=b.textContent.replace(/^[^\p{L}]+/u,'').trim();b.innerHTML=icon(path)+`<span>${name}</span>`;}

 // live readouts
 const $=id=>document.getElementById(id);
 const pad=n=>String(n).padStart(2,'0');
 function tick(){const d=new Date();
  if($('stark-clock'))$('stark-clock').textContent=`${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  if($('stark-date'))$('stark-date').textContent=d.toLocaleDateString('tr-TR',{day:'2-digit',month:'short',year:'numeric'}).toUpperCase();
  if($('stark-net')){const c=navigator.connection;$('stark-net').textContent=navigator.onLine?(c&&c.effectiveType?c.effectiveType.toUpperCase():'VAR'):'YOK';}
  // the page's own state decides too: "all systems online" stood over "the computer cannot be reached"
  const s=$('stark-status-text');if(s){const st=body.dataset.state||'',on=navigator.onLine&&st!=='offline';
   const say=!navigator.onLine?'BAĞLANTI YOK · YEREL MOD':st==='offline'?'BAĞLANTI YOK':st==='setup'?'KURULUM GEREKLİ':st==='connecting'?'BAĞLANIYOR':'TÜM SİSTEMLER ÇEVRİMİÇİ';
   if(s.textContent!==say)s.textContent=say;body.classList.toggle('stark-offline',!on);}
 }
 tick();setInterval(tick,1000);
 if(navigator.getBattery)navigator.getBattery().then(b=>{const up=()=>{if($('stark-power'))$('stark-power').textContent=`%${Math.round(b.level*100)}${b.charging?' · ŞARJ':''}`;};up();b.onlevelchange=b.onchargingchange=up;}).catch(()=>{});
 else if($('stark-power'))$('stark-power').textContent='ŞEBEKE';
 // HUD pulse on every press, and a hologram reveal when a sheet opens.
 // Visual only: the listener is passive and never stops or changes a click.
 const fx=document.createElement('div');fx.className='stark-fx';fx.setAttribute('aria-hidden','true');document.body.appendChild(fx);
 const calm=window.matchMedia?matchMedia('(prefers-reduced-motion: reduce)'):{matches:false};
 document.addEventListener('pointerdown',e=>{
  if(calm.matches)return;
  const t=e.target.closest&&e.target.closest('button,[role=button],a[href],summary,input[type=checkbox],input[type=submit],.chip,.tile');
  if(!t||t.disabled||t.getAttribute('aria-disabled')==='true')return;
  const p=document.createElement('span');
  p.className='stark-pulse'+(t.classList.contains('danger')||t.classList.contains('warn')?' warn':'');
  p.style.left=e.clientX+'px';p.style.top=e.clientY+'px';
  fx.appendChild(p);setTimeout(()=>p.remove(),700);
 },{passive:true});
 const shown=new WeakMap();
 const visible=el=>!el.hidden&&el.getClientRects().length>0&&getComputedStyle(el).visibility!=='hidden';
 const watch=new MutationObserver(list=>{
  for(const m of list){const el=m.target;if(!(el instanceof HTMLElement)||!el.matches('.sheet,dialog,[data-reveal]'))continue;
   const now=visible(el),before=shown.get(el);shown.set(el,now);
   if(now&&before===false&&!calm.matches){el.classList.remove('stark-reveal');void el.offsetWidth;el.classList.add('stark-reveal');setTimeout(()=>el.classList.remove('stark-reveal'),600);}
  }
 });
 document.querySelectorAll('.sheet,dialog,[data-reveal]').forEach(el=>shown.set(el,visible(el)));
 watch.observe(document.body,{subtree:true,attributes:true,attributeFilter:['hidden','open','class','style']});
 // ── HUD cards: what FRIDAY is doing, as small holograms (same as the desktop) ──
 // window.FRIDAY_HUD.card({id, kind:'action'|'info'|'gauge', title, icon, detail, value, state})
 // state: running | ok | fail | waiting. The same id updates a card in place.
 const deck=document.createElement('div');deck.className='fhud-deck';deck.setAttribute('aria-live','polite');document.body.appendChild(deck);
 const cards=new Map();
 const esc=t=>String(t??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
 const life={ok:3800,fail:7000,waiting:5000,info:7000,gauge:3200};
 function drop(id){const c=cards.get(id);if(!c)return;cards.delete(id);c.el.classList.add('out');setTimeout(()=>c.el.remove(),450);}
 function card(spec){
  if(!spec||!spec.kind)return;
  if(spec.kind==='timer'){const left=Math.max(0,Math.round((spec.ends_at||0)-Date.now()/1000));
   spec=Object.assign({},spec,{kind:'info',value:`${String(Math.floor(left/60)).padStart(2,'0')}:${String(left%60).padStart(2,'0')}`});}
  const id=String(spec.id||('c'+Date.now()+Math.random()));
  let c=cards.get(id);
  if(!c){const el=document.createElement('div');el.className='fhud-card';el.onclick=()=>drop(id);deck.prepend(el);c={el};cards.set(id,c);
   while(cards.size>3){drop(cards.keys().next().value);}}
  const st=spec.state||'running', kind=spec.kind;
  const glyph=st==='running'||kind!=='action'?(spec.icon||'•'):({ok:'✓',fail:'✕',waiting:'…'}[st]||spec.icon||'•');
  const val=kind==='gauge'&&typeof spec.value==='number'?spec.value:null;
  c.el.className=`fhud-card k-${kind} s-${st} flare`;
  c.el.innerHTML=`<div class="fhud-disc"${val!=null?` style="--v:${Math.max(0,Math.min(100,val))}"`:''}><span>${esc(val!=null?val:glyph)}</span></div>`+
   `<div class="fhud-text"><b>${esc(spec.title)}</b>${(kind!=='action'&&spec.value!=null&&val==null)?`<strong>${esc(spec.value)}</strong>`:''}<small>${esc(spec.detail||({running:'çalışıyor…',ok:'tamam',fail:'olmadı',waiting:'arka planda'}[st]||''))}</small></div>`;
  setTimeout(()=>c.el.classList.remove('flare'),600);
  clearTimeout(c.t);
  const ms=kind==='action'&&st==='running'?180000:(kind==='action'?life[st]:life[kind])||4000;
  c.t=setTimeout(()=>drop(id),ms);
 }
 window.FRIDAY_HUD={card,drop};
})();

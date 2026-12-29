/* FRIDAY — work the laptop does in the background for the phone (core/phone_jobs.py): pictures, websites, games, the plan of a room.
 * A finished one opens in front of whatever is there; when the owner is in the middle of something it waits on the strip above the box.
 */
(() => {
  'use strict';
  const F = window.FRIDAY, L = window.FridayLine; if (!F || !L || !F.is('phone', 'tablet')) return;
  const $ = F.$, esc = F.esc;
  F.css(`
    #jobs{display:flex;align-items:center;gap:10px;width:100%;min-height:44px;padding:8px 12px;background:var(--panel);border:1px solid var(--line2);color:var(--text);font:inherit;font-size:14px;text-align:left} #jobs[hidden]{display:none}
    #jobs i{flex:0 0 auto;width:9px;height:9px;border-radius:50%;background:var(--acc)} #jobs.busy i{animation:jobs-b 1.2s infinite} #jobs.bad i{background:var(--red,#ff8a80)} #jobs span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap} @keyframes jobs-b{50%{opacity:.25}} @media(prefers-reduced-motion:reduce){#jobs.busy i{animation:none}}
    #s-is .kinds{display:flex;gap:8px;margin-bottom:10px} #s-is .kinds .btn{flex:1;min-height:46px} #s-is textarea{width:100%;resize:none;line-height:1.4} #is-list{display:grid;margin-top:14px} #is-list button{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 10px;padding:12px 2px;min-height:56px;background:none;border:0;border-bottom:1px solid var(--line);color:var(--text);font:inherit;font-size:15px;text-align:left}
    #is-list small{grid-column:1/-1;color:var(--dim);font-size:13px} #is-list .on{color:var(--acc);font-size:13px} #is-list .no{color:var(--red,#ff8a80);font-size:13px} #is-list span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    #pop{position:fixed;inset:0;z-index:65;background:var(--dark,#07050a);color:var(--text);display:grid;grid-template-rows:auto minmax(0,1fr) auto;font-family:var(--hud-font)} #pop[hidden]{display:none} #pop header{display:flex;align-items:center;gap:8px;padding:max(8px,env(safe-area-inset-top)) 12px 8px} #pop header b{flex:1;font-size:16px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    #pop .ib{min-width:44px;min-height:44px} #pop .see{overflow:auto;display:grid;align-content:start;gap:12px;padding:0 12px} #pop img{width:100%;display:block;background:#fff} #pop .said{white-space:pre-wrap;line-height:1.5;font-size:15px;overflow-wrap:anywhere} #pop footer{display:grid;gap:8px;padding:10px 12px max(12px,env(safe-area-inset-bottom))} #pop .row{display:flex;flex-wrap:wrap;gap:8px} #pop .btn{min-height:46px} #pop form{display:flex;gap:8px} #pop input{flex:1;min-width:0;background:#000;color:var(--text);border:1px solid var(--line);border-radius:4px;font:inherit;font-size:16px;padding:11px 12px}
  `);
  const s = document.createElement('section'); s.className = 'sheet'; s.id = 's-is'; s.hidden = true;
  s.innerHTML = `<h2><span>Yaptır</span> <button class="ib" type="button" aria-label="Kapat">✕</button></h2><div class="kinds" role="radiogroup">${[['image', 'Resim'], ['site', 'Web sitesi'], ['game', 'Oyun']].map(([k, n]) => `<button class="btn" data-k="${k}" type="button" role="radio">${n}</button>`).join('')}</div>
    <textarea id="is-ask" rows="3" aria-label="Ne yapayım"></textarea><div class="row" style="margin-top:10px"><button class="btn pri" id="is-go" type="button">Arka planda yap</button></div><p id="is-say" role="status" style="min-height:20px;margin-top:8px"></p><div id="is-list"></div>`;
  $('s-image').after(s); s.querySelector('.ib').onclick = () => F.closeSheets();
  const pop = document.createElement('section'); pop.id = 'pop'; pop.hidden = true; pop.setAttribute('aria-label', 'Biten iş');
  pop.innerHTML = '<header><b></b><button class="ib" type="button" aria-label="Kapat">✕</button></header><div class="see"></div><footer><div class="row"></div><form autocomplete="off"><input placeholder="Neyi değiştireyim?" aria-label="Değişiklik"><button class="btn" type="submit">Değiştir</button></form></footer>'; document.body.append(pop);
  const strip = document.createElement('button'); strip.type = 'button'; strip.id = 'jobs'; strip.hidden = true; strip.innerHTML = '<i></i><span></span>'; $('ask').before(strip);
  const HINT = { image: 'ör. gün batımında taş ev, suluboya', site: 'ör. Lefkoşa\'daki kafem için tek sayfalık site', game: 'ör. gemiyle meteorlardan kaçılan bir oyun' };
  const jobs = new Map(), mine = new Map(), seen = new Set(); let kind = 'image', shown = null, urls = [], timer = 0;
  const running = j => j.state === 'queued' || j.state === 'running';
  const pick = k => { kind = k; s.querySelectorAll('[data-k]').forEach(b => { b.classList.toggle('pri', b.dataset.k === k); b.setAttribute('aria-checked', String(b.dataset.k === k)); }); $('is-ask').placeholder = HINT[k]; };
  s.querySelectorAll('[data-k]').forEach(b => b.onclick = () => pick(b.dataset.k)); pick('image');
  const ready = () => { const l = F.findPc(''); return !!l && F.online(l) && (l.caps || []).includes('studio'); };

  async function start(k, text, { photos = [], options = {}, after = '', tag = '' } = {}) {
    const { got } = await L.ask('job.start', { kind: k, text, photos, options, after, tag, to: F.S.id }, { seconds: 45 });
    jobs.set(got.id, got); mine.set(got.id, { k, text, options }); paint(); look(); return got;
  }
  /** A picture for a job, in the laptop's own box; returns its name there. */
  async function photo(blob) {
    const id = F.newId('f'), up = await L.open(), size = up ? 132 * 1024 : blob.size, of = Math.ceil(blob.size / size); let got = {};
    for (let n = 0; n < of; n = Math.max(n + 1, got.next || 0)) got = (await L.ask('file.put', { id, name: 'foto.jpg', photo: true, n, of, data: await F.b64(blob.slice(n * size, (n + 1) * size)) }, { seconds: 60 })).got;
    return got.token;
  }

  // ── what is going on ──
  function paint() {
    const all = [...jobs.values()].sort((a, b) => b.at - a.at), busy = all.filter(running), wait = all.filter(j => j.fresh && !running(j)), top = wait[0] || busy[0];
    strip.hidden = !top; if (top) { strip.className = running(top) ? 'busy' : top.state === 'failed' ? 'bad' : ''; strip.querySelector('span').textContent = running(top) ? `${top.name} yapılıyor${top.stage ? ' · ' + top.stage : ''}${busy.length > 1 ? ` (+${busy.length - 1})` : ''}` : `${top.name} ${top.state === 'done' ? 'hazır, aç' : 'olmadı'}`; strip.onclick = () => running(top) ? F.panel.yaptir() : show(top); }
    $('is-list').innerHTML = all.map(j => `<button type="button" data-id="${esc(j.id)}"><span>${esc(j.text || j.name)}</span><span class="${j.state === 'failed' ? 'no' : running(j) ? 'on' : ''}">${{ queued: 'Sırada', running: 'Yapılıyor', done: '', failed: 'Olmadı' }[j.state] || ''}</span><small>${esc(j.name)}${running(j) && j.stage ? ' · ' + esc(j.stage) : ''}</small></button>`).join('');
    $('is-list').querySelectorAll('[data-id]').forEach(b => b.onclick = () => { const j = jobs.get(b.dataset.id); if (j && !running(j)) show(j); });
  }
  async function look() {
    clearTimeout(timer); if (document.hidden) return;
    try { const { got } = await L.ask('job.list'); for (const j of got.rows) { const old = jobs.get(j.id); jobs.set(j.id, { ...j, fresh: old?.fresh }); if (old && running(old) && !running(j)) ended(j); } $('is-say').textContent = ''; } catch (e) { if (!s.hidden) $('is-say').textContent = e.message; }
    paint(); if ([...jobs.values()].some(running)) timer = setTimeout(look, L.up ? 2000 : 15000);
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden && [...jobs.values()].some(running)) look(); });

  function ended(j) {
    if (seen.has(j.id)) return; seen.add(j.id);
    const own = mine.get(j.id); jobs.set(j.id, { ...j });
    if (j.state === 'failed' && own?.paint) { F.toast('Laptop çizemedi, burada çiziyorum.'); F.paint(own.text, own.k === 'edit', own.options.aspect || ''); paint(); return; }
    const busy = !pop.hidden || F.typing() || ['lap', 'eye', 'live', 'ar'].some(id => $(id) && !$(id).hidden); F.vibrate([30, 60, 30]);
    if (busy) { jobs.get(j.id).fresh = true; F.toast(`${j.name} ${j.state === 'done' ? 'hazır' : 'olmadı'}`); } else show(j);
    paint(); F.tellBrain(j.state === 'done' ? `İstediği ${j.name.toLowerCase()} hazır ve ekranda.${j.kind === 'room' ? ' ' + j.note.slice(0, 500) : ''}` : `İstediği ${j.name.toLowerCase()} yapılamadı: ${j.note.slice(0, 300)}`);
  }
  L.on('job', m => ended(m.job)); F.on('inbox', c => { if (c.kind !== 'job' || !c.job) return false; ended(c.job); return true; });

  // ── in front ──
  const row = pop.querySelector('.row'), see = pop.querySelector('.see'), button = (text, fn, pri) => { const b = document.createElement('button'); b.type = 'button'; b.className = 'btn' + (pri ? ' pri' : ''); b.textContent = text; b.onclick = async () => { b.disabled = true; const was = b.textContent; try { await fn(b); } catch (e) { F.toast(e.message || String(e)); } b.textContent = was; b.disabled = false; }; return b; };
  async function show(j) {
    F.closeSheets(); if (pop.hidden) history.pushState({ pop: 1 }, ''); shown = j.id; jobs.set(j.id, { ...j, fresh: false }); paint(); urls.forEach(u => URL.revokeObjectURL(u)); urls = [];
    pop.hidden = false; pop.querySelector('b').textContent = j.kind === 'room' ? j.name : j.text || j.name; see.replaceChildren(); row.replaceChildren(); pop.querySelector('form').hidden = j.state !== 'done'; pop.querySelector('input').value = '';
    const note = document.createElement('div'); note.className = 'said'; note.textContent = j.note;
    for (let n = 0; n < j.pics && j.state === 'done'; n++) { const im = new Image(); im.alt = j.name; im.onclick = () => { im.style.width = im.style.width ? '' : '240%'; }; see.append(im);      // a touch brings the drawing near, another puts it back
      L.ask('job.pic', { id: j.id, n }).then(async ({ blob }) => { if (shown !== j.id) return; const u = URL.createObjectURL(blob); urls.push(u); im.src = u; if (!n && ['image', 'edit', 'design'].includes(j.kind)) F.keepImage({ data: await F.b64(blob), mime: 'image/jpeg', url: '', prompt: j.text, en: '', seed: 0, job: j.id }); }, e => { im.remove(); note.textContent = [j.note, e.message].filter(Boolean).join('\n'); }); }
    see.append(note);
    if (j.state === 'done') {
      if (j.live) { const run = async b => F.live(await (await L.ask('job.page', { id: j.id }, { progress: p => { if (b) b.textContent = '%' + Math.round(p * 100); } })).blob.text(), j.text || j.name); row.append(button(j.kind === 'game' ? 'Oyna' : 'Siteyi aç', run, true)); if (L.up) run().catch(e => F.toast(e.message)); }
      if (j.link) row.append(button(j.kind === 'game' ? 'Oyna' : 'Siteyi aç', () => { window.open(j.link, '_blank', 'noopener'); }, true));
      for (const name of j.files) row.append(button(({ dxf: 'AutoCAD', pdf: 'PDF' }[name.split('.').pop()] || 'Resmi') + ' indir', async b => { const { blob } = await L.ask('job.file', { id: j.id, name }, { progress: p => { b.textContent = '%' + Math.round(p * 100); } }), a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); }));
      row.append(button('Laptopta aç', async () => { await L.ask('job.show', { id: j.id }); F.toast('Laptopta açıldı.'); }));
    }
  }
  const shut = (back = true) => { if (pop.hidden) return; pop.hidden = true; shown = null; if (back && history.state?.pop) history.back(); };
  pop.querySelector('header .ib').onclick = () => shut(); addEventListener('popstate', () => { if (!history.state?.pop) shut(false); });
  pop.querySelector('form').addEventListener('submit', async e => { e.preventDefault(); const text = pop.querySelector('input').value.trim(); if (!text || !shown) return; const b = e.submitter; if (b) b.disabled = true; F.source.userSaid(text); try { await start('', text, { after: shown }); shut(); F.toast('Değiştiriyorum; bitince önüne gelecek.'); } catch (x) { F.toast(x.message); } if (b) b.disabled = false; });

  $('is-go').onclick = async () => { const text = $('is-ask').value.trim(), b = $('is-go'); if (!text) { $('is-ask').focus(); return; } b.disabled = true; $('is-say').textContent = 'Laptopa veriyorum…'; F.source.userSaid(text);
    try { await start(kind, text); $('is-ask').value = ''; $('is-say').textContent = 'Başladı. Kapatabilirsin; bitince önüne gelir.'; } catch (e) { $('is-say').textContent = e.message; } b.disabled = false; };

  window.FridayJobs = { start, photo, ready,
    /** The phone's brain wants a picture: the laptop's painter when it is on; '' = draw it here. */
    image(prompt, edit, aspect) {
      const last = F.lastImage; if (!prompt || !ready() || edit && !last?.data && !last?.job) return '';
      (async () => {
        try { const from = edit && !last.job ? [await photo(new Blob([Uint8Array.from(atob(last.data), c => c.charCodeAt(0))], { type: last.mime }))] : []; const j = await start(edit ? 'edit' : 'image', prompt, { photos: from, options: { aspect }, after: edit && last.job || '' }); mine.get(j.id).paint = true; }
        catch { F.paint(prompt, edit, aspect); }
      })();
      return edit ? 'Resmi değiştirmeye başladım; laptopta arka planda sürüyor, bitince önüne gelecek. Kullanıcıya kısaca "değiştiriyorum" de.' : 'Çizmeye başladım; laptopta arka planda sürüyor, bitince önüne gelecek. Kullanıcıya kısaca "çiziyorum" de.';
    } };
  F.panel = F.panel || {}; F.panel.yaptir = () => { F.openSheet('s-is'); paint(); look(); }; $('t-is').hidden = false; $('t-is').onclick = () => F.panel.yaptir();
  F.tool({ name: 'make_on_laptop', description: 'Laptopta ARKA PLANDA web sitesi ya da oyun yaptır; bitince telefonda açılır. "bana bir site yap", "yılan oyunu yap" → bunu kullan (background_task ya da computer_command değil). Resim için make_image. Durum için action=status.',
    parameters: { type: 'OBJECT', properties: { action: { type: 'STRING', description: 'make | status' }, kind: { type: 'STRING', description: 'site | game' }, text: { type: 'STRING', description: 'ne isteniyor, kullanıcının sözleriyle ve bütün ayrıntılarıyla' } }, required: ['action'] } },
    async a => {
      if (a.action === 'status') { const all = [...jobs.values()].sort((x, y) => y.at - x.at).slice(0, 4); return all.map(j => `${j.name} (${j.text.slice(0, 60)}): ${{ queued: 'sırada', running: 'yapılıyor, ' + (j.stage || ''), done: 'hazır', failed: 'olmadı: ' + j.note.slice(0, 120) }[j.state]}`).join('\n') || 'Süren ya da biten bir iş yok.'; }
      const k = { site: 'site', web: 'site', game: 'game', oyun: 'game' }[String(a.kind || 'site').toLowerCase()] || 'site', text = String(a.text || '').trim(); if (!text) return 'Ne yapayım? Biraz anlat.';
      if (!ready()) return 'Laptop kapalı ya da FRIDAY orada güncel değil; site ve oyun laptopta yapılıyor.';
      try { const j = await start(k, text); return `${j.name} laptopta yapılmaya başladı; birkaç dakika sürer, bitince telefonda açılacak.`; } catch (e) { return `Başlatılamadı: ${e.message}`; }
    });
})();

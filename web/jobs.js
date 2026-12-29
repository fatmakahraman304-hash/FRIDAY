/* FRIDAY — work done in the background for the phone, by the laptop (core/phone_jobs.py) or, with it off, by the phone itself (web/workshop.js):
 * pictures, websites, games, the plan of a room.
 * A finished one opens in front of whatever is there; when the owner is in the middle of something it waits on the strip above the box.
 */
(() => {
  'use strict';
  const F = window.FRIDAY, L = window.FridayLine, W = window.FridayWorkshop; if (!F || !L || !W || !F.is('phone', 'tablet')) return;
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
  const jobs = new Map(), seen = new Set(); let kind = 'image', shown = null, urls = [], timer = 0;
  const running = j => j.state === 'queued' || j.state === 'running';
  const pick = k => { kind = k; s.querySelectorAll('[data-k]').forEach(b => { b.classList.toggle('pri', b.dataset.k === k); b.setAttribute('aria-checked', String(b.dataset.k === k)); }); $('is-ask').placeholder = HINT[k]; };
  s.querySelectorAll('[data-k]').forEach(b => b.onclick = () => pick(b.dataset.k)); pick('image');

  async function start(k, text, { photos = [], options = {}, after = '', tag = '' } = {}) {
    const { got } = await W.ask('job.start', { kind: k, text, photos, options, after, tag, to: F.S.id }, { seconds: 45 });
    jobs.set(got.id, got); paint(); look(); return got;
  }
  // ── what is going on ──
  function paint() {
    const all = [...jobs.values()].sort((a, b) => b.at - a.at), busy = all.filter(running), wait = all.filter(j => j.fresh && !running(j)), top = wait[0] || busy[0];
    strip.hidden = !top; if (top) { strip.className = running(top) ? 'busy' : top.state === 'failed' ? 'bad' : ''; strip.querySelector('span').textContent = running(top) ? `${top.name} yapılıyor${top.stage ? ' · ' + top.stage : ''}${busy.length > 1 ? ` (+${busy.length - 1})` : ''}` : `${top.name} ${{ done: 'hazır, aç', waiting: 'laptopu bekliyor' }[top.state] || 'olmadı'}`; strip.onclick = () => running(top) ? F.panel.yaptir() : show(top); }
    $('is-list').innerHTML = all.map(j => `<button type="button" data-id="${esc(j.id)}"><span>${esc(j.text || j.name)}</span><span class="${j.state === 'failed' ? 'no' : running(j) ? 'on' : ''}">${{ queued: 'Sırada', running: 'Yapılıyor', waiting: 'Laptopu bekliyor', done: '', failed: 'Olmadı' }[j.state] || ''}</span><small>${esc(j.name)}${running(j) && j.stage ? ' · ' + esc(j.stage) : ''}</small></button>`).join('');
    $('is-list').querySelectorAll('[data-id]').forEach(b => b.onclick = () => { const j = jobs.get(b.dataset.id); if (j && !running(j)) show(j); });
  }
  async function look() {
    clearTimeout(timer); if (document.hidden) return;
    try { const { got } = await W.ask('job.list'); for (const j of got.rows) { const old = jobs.get(j.id); jobs.set(j.id, { ...j, fresh: old?.fresh }); if (old && running(old) && !running(j)) ended(j); } $('is-say').textContent = got.why || ''; } catch (e) { if (!s.hidden) $('is-say').textContent = e.message; }
    paint(); const busy = [...jobs.values()].filter(running); if (busy.length) timer = setTimeout(look, L.up || busy.every(j => j.here) ? 1500 : 15000);
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden && [...jobs.values()].some(running)) look(); });

  function ended(j) {
    if (seen.has(j.id)) return; seen.add(j.id);
    if (j.tag && jobs.delete(j.tag)) W.arrived(j.tag); jobs.set(j.id, { ...j });
    const busy = !pop.hidden || F.typing() || ['lap', 'eye', 'live', 'ar'].some(id => $(id) && !$(id).hidden); F.vibrate([30, 60, 30]);
    if (busy) { jobs.get(j.id).fresh = true; F.toast(`${j.name} ${{ done: 'hazır', waiting: 'laptopu bekliyor' }[j.state] || 'olmadı'}`); } else show(j);
    paint(); F.tellBrain(j.state === 'waiting' ? `İstediği ${j.name.toLowerCase()} şu an çizilemedi: ${j.note.slice(0, 300)} Bunu açıkça söyle, çizildi deme.` : j.state === 'done' ? `İstediği ${j.name.toLowerCase()} hazır ve ekranda.${j.kind === 'room' ? ' ' + j.note.slice(0, 500) : ''}` : `İstediği ${j.name.toLowerCase()} yapılamadı: ${j.note.slice(0, 300)}`);
  }
  W.on(ended); L.on('job', m => ended(m.job)); F.on('inbox', c => { if (c.kind !== 'job' || !c.job) return false; ended(c.job); return true; });

  // ── in front ──
  const row = pop.querySelector('.row'), see = pop.querySelector('.see'), button = (text, fn, pri) => { const b = document.createElement('button'); b.type = 'button'; b.className = 'btn' + (pri ? ' pri' : ''); b.textContent = text; b.onclick = async () => { b.disabled = true; const was = b.textContent; try { await fn(b); } catch (e) { F.toast(e.message || String(e)); } b.textContent = was; b.disabled = false; }; return b; };
  async function show(j) {
    F.closeSheets(); if (pop.hidden) history.pushState({ pop: 1 }, ''); shown = j.id; jobs.set(j.id, { ...j, fresh: false }); paint(); urls.forEach(u => URL.revokeObjectURL(u)); urls = [];
    pop.hidden = false; pop.querySelector('b').textContent = j.kind === 'room' ? j.name : j.text || j.name; see.replaceChildren(); row.replaceChildren(); pop.querySelector('form').hidden = j.state !== 'done'; pop.querySelector('input').value = '';
    const note = document.createElement('div'); note.className = 'said'; note.textContent = j.note;
    for (let n = 0; n < j.pics && j.state === 'done'; n++) { const im = new Image(); im.alt = j.name; im.onclick = () => { im.style.width = im.style.width ? '' : '240%'; }; see.append(im);      // a touch brings the drawing near, another puts it back
      W.ask('job.pic', { id: j.id, n }).then(async ({ blob }) => { if (shown !== j.id) return; const u = URL.createObjectURL(blob); urls.push(u); im.src = u; if (!n && ['image', 'edit', 'design'].includes(j.kind)) F.keepImage({ data: await F.b64(blob), mime: 'image/jpeg', url: '', prompt: j.text, en: '', seed: 0, job: j.id }); }, e => { im.remove(); note.textContent = [j.note, e.message].filter(Boolean).join('\n'); }); }
    see.append(note);
    if (j.state === 'done') {
      if (j.live) { const run = async b => F.live(await (await W.ask('job.page', { id: j.id }, { progress: p => { if (b) b.textContent = '%' + Math.round(p * 100); } })).blob.text(), j.text || j.name); row.append(button(j.kind === 'game' ? 'Oyna' : 'Siteyi aç', run, true)); if (L.up || j.here) run().catch(e => F.toast(e.message)); }
      if (j.link) row.append(button(j.kind === 'game' ? 'Oyna' : 'Siteyi aç', () => { window.open(j.link, '_blank', 'noopener'); }, true));
      if (j.live && j.here) row.append(button(j.kind === 'game' ? 'Oyunu indir' : 'Siteyi indir', async () => F.giveFile((await W.ask('job.page', { id: j.id })).blob, 'index.html')));
      for (const name of j.files) row.append(button(({ dxf: 'AutoCAD', pdf: 'PDF' }[name.split('.').pop()] || (/tefris/.test(name) ? 'Tefrişi' : 'Resmi')) + ' indir', async b => { const { blob } = await W.ask('job.file', { id: j.id, name }, { progress: p => { b.textContent = '%' + Math.round(p * 100); } }); await F.giveFile(blob, name); }));
      if (!j.here) row.append(button('Laptopta aç', async () => { await L.ask('job.show', { id: j.id }); F.toast('Laptopta açıldı.'); }));
    }
    if (j.state === 'waiting') {
      row.append(button('Gemini\'de çiz', async () => { try { await navigator.clipboard.writeText(j.wish); F.toast('Tarif kopyalandı; Gemini\'de yapıştır.'); } catch { F.toast('Tarif kopyalanamadı; Gemini\'de elle yaz.'); } window.open('https://gemini.google.com/app', '_blank', 'noopener'); }, true),
        button('Vazgeç', async () => { await W.ask('job.drop', { id: j.id }); jobs.delete(j.id); paint(); shut(); }));
    }
    if (j.state === 'failed' && j.here && j.text && ['image', 'site', 'game'].includes(j.kind)) row.append(button('Yeniden dene', async () => { await start(j.kind, j.text); shut(); }, true));
  }
  const shut = (back = true) => { if (pop.hidden) return; pop.hidden = true; shown = null; if (back && history.state?.pop) history.back(); };
  pop.querySelector('header .ib').onclick = () => shut(); addEventListener('popstate', () => { if (!history.state?.pop) shut(false); });
  pop.querySelector('form').addEventListener('submit', async e => { e.preventDefault(); const text = pop.querySelector('input').value.trim(); if (!text || !shown) return; const b = e.submitter; if (b) b.disabled = true; F.source.userSaid(text); try { await start('', text, { after: shown }); shut(); F.toast('Değiştiriyorum; bitince önüne gelecek.'); } catch (x) { F.toast(x.message); } if (b) b.disabled = false; });

  $('is-go').onclick = async () => { const text = $('is-ask').value.trim(), b = $('is-go'); if (!text) { $('is-ask').focus(); return; } b.disabled = true; $('is-say').textContent = 'Başlatıyorum…'; F.source.userSaid(text);
    try { await start(kind, text); $('is-ask').value = ''; $('is-say').textContent = W.laptop() ? 'Laptopta başladı. Kapatabilirsin; bitince önüne gelir.' : 'Telefonda başladı. FRIDAY açık kalsın; bitince önüne gelir.'; } catch (e) { $('is-say').textContent = e.message; } b.disabled = false; };

  window.FridayJobs = { start,
    /** The phone's brain wants a picture. */
    image(prompt, edit, aspect) {
      const last = F.lastImage; if (!prompt) return 'Ne çizeyim?'; if (edit && !last?.data && !last?.job) return 'Değiştirilecek resim yok; önce bir resim çizeyim mi?';
      const from = edit && !last.job ? [new Blob([Uint8Array.from(atob(last.data), c => c.charCodeAt(0))], { type: last.mime })] : [];
      start(edit ? 'edit' : 'image', prompt, { photos: from, options: { aspect }, after: edit && last.job || '' }).catch(e => { F.toast(e.message); F.tellBrain('Resim başlatılamadı: ' + e.message); });
      return (edit ? 'Resmi Gemini değiştirecek' : 'Resmi Gemini çizecek') + `; arka planda sürüyor, bitince önüne gelecek. Kullanıcıya kısaca "${edit ? 'değiştiriyorum' : 'çiziyorum'}" de; bitti deme.`;
    } };
  F.panel = F.panel || {}; F.panel.yaptir = () => { F.openSheet('s-is'); paint(); look(); }; $('t-is').hidden = false; $('t-is').onclick = () => F.panel.yaptir();
  F.tool({ name: 'make_site_or_game', description: 'ARKA PLANDA web sitesi ya da oyun yap (laptop açıksa orada, kapalıysa telefonun kendisinde); bitince telefonda açılır. "bana bir site yap", "yılan oyunu yap" → bunu kullan (background_task ya da computer_command değil). Resim için make_image. Durum için action=status.',
    parameters: { type: 'OBJECT', properties: { action: { type: 'STRING', description: 'make | status' }, kind: { type: 'STRING', description: 'site | game' }, text: { type: 'STRING', description: 'ne isteniyor, kullanıcının sözleriyle ve bütün ayrıntılarıyla' } }, required: ['action'] } },
    async a => {
      if (a.action === 'status') { const all = [...jobs.values()].sort((x, y) => y.at - x.at).slice(0, 4); return all.map(j => `${j.name} (${j.text.slice(0, 60)}): ${{ queued: 'sırada', running: 'yapılıyor, ' + (j.stage || ''), waiting: 'laptopun açılmasını bekliyor', done: 'hazır', failed: 'olmadı: ' + j.note.slice(0, 120) }[j.state]}`).join('\n') || 'Süren ya da biten bir iş yok.'; }
      const k = { site: 'site', web: 'site', game: 'game', oyun: 'game' }[String(a.kind || 'site').toLowerCase()] || 'site', text = String(a.text || '').trim(); if (!text) return 'Ne yapayım? Biraz anlat.';
      try { const j = await start(k, text); return `${j.name} ${j.here ? 'telefonda yapılmaya başladı; FRIDAY açık kalsın' : 'laptopta yapılmaya başladı'}. Birkaç dakika sürer, bitince önüne açılacak.`; } catch (e) { return `Başlatılamadı: ${e.message}`; }
    });
})();

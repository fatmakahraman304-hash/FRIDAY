/* FRIDAY — the coding agent and the YouTube studio on the phone: the laptop's own when it is on, the phone's own workshop (web/workshop.js) when not.
 * The conversations and films are the laptop's own (core/phone_panel.py): what is written here is seen there, and the other way round.
 */
(() => {
  'use strict';
  const F = window.FRIDAY, L = window.FridayLine, W = window.FridayWorkshop; if (!F || !L || !W || !F.is('phone', 'tablet')) return;
  const $ = F.$, esc = F.esc;
  F.css(`
    .pn{display:none} .pn .foot{display:flex;gap:8px;align-items:flex-end;margin-top:12px} .pn textarea{flex:1;min-width:0;resize:none;line-height:1.4;max-height:30vh}
    html body .sheet.pn:not([hidden]){display:flex;flex-direction:column;top:max(12px,env(safe-area-inset-top) + 8px);height:auto;max-height:none;overflow:hidden;padding:26px 16px 14px;background:var(--dark)}
    html body .sheet.pn h2:first-child{display:flex;align-items:center;gap:8px;position:static;margin:-26px -16px 14px;padding:10px 12px 10px 16px;flex:0 0 auto} .pn h2 .t{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap} .pn .ib{min-width:44px;min-height:44px}
    .pn .body{flex:1;min-height:0;overflow-y:auto;overscroll-behavior:contain;display:flex;flex-direction:column;gap:12px}
    .pn .state{font-size:13px;color:var(--dim);min-height:18px;margin:8px 0 0} .pn .state.bad{color:var(--red,#ff8a80)}
    .pn .item{display:flex;flex-direction:column;align-items:flex-start;gap:4px;width:100%;text-align:left;background:none;border:0;border-bottom:1px solid var(--line);color:var(--text);padding:12px 2px;font:inherit;font-size:15px;min-height:56px}
    .pn .item small{color:var(--dim);font-size:13px} .pn .item .on{color:var(--acc)}
    .pn .said{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.5;font-size:15px} .pn .me{width:fit-content;margin-left:auto;max-width:86%;background:rgba(var(--acc-c),.12);padding:10px 13px;border-radius:12px 12px 2px 12px}
    .pn .step{font-size:13px;color:var(--dim);overflow-wrap:anywhere} .pn .step.fail{color:var(--red,#ff8a80)} .pn .step b{color:var(--med);font-weight:600}
    .pn .said code{font-family:ui-monospace,monospace;font-size:.92em;color:var(--pri-dim)} .pn .said pre{background:#000;border-radius:6px;padding:10px;overflow-x:auto;font-size:13px;white-space:pre;margin:6px 0}
    .pn .ask1{border:1px solid var(--acc);border-radius:8px;padding:12px;display:grid;gap:10px;font-size:15px;overflow-wrap:anywhere}
    .pn .row{display:flex;flex-wrap:wrap;gap:8px} .pn .btn{min-height:44px}
    .pn img.shot{width:100%;border-radius:8px;border:1px solid var(--line);display:block}
    .pn video{width:100%;max-height:56vh;border-radius:8px;background:#000} .pn select{width:100%} .pn .two{display:grid;grid-template-columns:1fr 1fr;gap:8px}
    .pn .bar{height:4px;background:rgba(255,255,255,.12);border-radius:2px;overflow:hidden} .pn .bar i{display:block;height:100%;background:var(--acc);width:0;transition:width .2s}
    .pn .tabs{display:flex;gap:6px;margin-bottom:12px} .pn .tabs .btn{flex:1;padding:8px 4px}
    #quick{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px} #quick .chip{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;min-height:60px;padding:8px 2px;font-size:12px;white-space:nowrap}
    body:has(#reply:not([hidden])) #quick,body:has(.stark-modules[open]) #quick{display:none}
    #live{position:fixed;inset:0;z-index:70;background:#fff;display:grid;grid-template-rows:auto minmax(0,1fr)} #live[hidden]{display:none}
    #live header{display:flex;align-items:center;gap:8px;background:#0b0b0b;color:#ddd;padding:max(6px,env(safe-area-inset-top)) 10px 6px;font-size:14px} #live .ib{min-width:44px;min-height:44px} #live header span{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    #live iframe{width:100%;height:100%;border:0;background:#fff}
  `);
  const sheet = (id, title, inner) => {
    const s = document.createElement('section'); s.className = 'sheet pn'; s.id = id; s.hidden = true;
    s.innerHTML = `<h2><button class="ib back" type="button" aria-label="Geri" hidden>‹</button><span class="t">${title}</span><button class="ib shut" type="button" aria-label="Kapat">✕</button></h2>${inner}`;
    $('s-image').after(s); s.querySelector('.shut').onclick = () => F.closeSheets();
    return s;
  };
  const state = (s, text, bad = false) => { const e = s.querySelector('.state'); e.textContent = text; e.classList.toggle('bad', bad); };
  const ago = t => { const m = Math.round((Date.now() / 1000 - t) / 60); return m < 1 ? 'şimdi' : m < 60 ? m + ' dk önce' : m < 1440 ? Math.round(m / 60) + ' saat önce' : new Date(t * 1000).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long' }); };
  const save = F.giveFile;
  // what the agent writes: paragraphs, **bold**, `code` and blocks of code; never the page's own HTML
  const words = t => esc(t).split(/```[^\n]*\n?/).map((p, i) => i % 2 ? `<pre>${p.replace(/\n$/, '')}</pre>` : p.replace(/`([^`\n]+)`/g, '<code>$1</code>').replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>').replace(/^#{1,4} +(.+)$/gm, '<b>$1</b>')).join('');
  /** Look again and again while the sheet is open: quick over the direct line, seldom through the shared memory. */
  function watch(s, look, near = () => L.up || !W.laptop()) {
    let t = 0, on = false;
    const go = async () => { clearTimeout(t); if (s.hidden || document.hidden || on) return; on = true; let quick = false; try { quick = await look(); } finally { on = false; } clearTimeout(t); if (!s.hidden) t = setTimeout(go, near() ? (quick ? 900 : 2500) : quick ? 9000 : 25000); };
    new MutationObserver(() => { if (s.hidden) clearTimeout(t); }).observe(s, { attributes: true, attributeFilter: ['hidden'] });
    document.addEventListener('visibilitychange', go);
    return go;
  }

  // ── Kod Ajanı ────────────────────────────────────────────────────────────
  const code = sheet('s-kod', 'Kod Ajanı', `<div class="body" id="kod-body"></div><p class="state" role="status"></p>
    <form class="foot"><textarea id="kod-inp" rows="1" placeholder="Ne yapayım?" aria-label="Kod Ajanı'na iste"></textarea><button class="btn pri" type="submit">Gönder</button></form>`);
  const body = $('kod-body'), inp = $('kod-inp');
  let at = '', mark = '', drawn = new Map(), shots = new Map(), working = false;
  const TOOL = { read: 'Okudu', search: 'Aradı', run: 'Çalıştırdı', write: 'Yazdı', edit: 'Değiştirdi', delete: 'Sildi', web: 'İnternete baktı' };
  const kodAgain = watch(code, () => at ? one() : list(), () => L.up || !W.laptop() || W.mine(at));

  async function list() {
    try {
      const { got } = await W.ask('code.list'); if (at) return true;
      state(code, got.why || (W.laptop() ? '' : 'Laptop kapalı; yeni işler bu telefonda yapılır.'));
      const html = got.rows.map(r => `<button class="item" type="button" data-id="${esc(r.id)}">${esc(r.title)}<small>${r.asks ? '<span class="on">Sana soruyor</span>' : r.busy ? '<span class="on">Çalışıyor</span>' : ago(r.at)} · ${esc(r.folder)}</small></button>`).join('') || '<p>Henüz bir iş yok. Aşağıya ne istediğini yaz: site, oyun, program. Yapıp burada açar.</p>';
      if (html !== mark) { mark = html; body.innerHTML = html; body.querySelectorAll('[data-id]').forEach(b => b.onclick = () => go(b.dataset.id, b.firstChild.textContent)); }
      return got.rows.some(r => r.busy);
    } catch (e) { state(code, e.message, true); return false; }
  }
  function go(id, title = 'Kod Ajanı') {
    at = id; mark = ''; drawn.clear(); body.innerHTML = ''; working = false; shots.forEach(u => URL.revokeObjectURL(u)); shots.clear();
    code.querySelector('.t').textContent = title; code.querySelector('.back').hidden = !id; inp.placeholder = id ? 'Yanıtla ya da değiştir…' : 'Ne yapayım?';
    state(code, 'Açılıyor…'); kodAgain();
  }
  code.querySelector('.back').onclick = () => go('');

  function draw(i, asks) {
    if (i.kind === 'user') return `<div class="said me">${esc(i.text || 'Dosya')}</div>`;
    if (i.kind === 'assistant') return `<div class="said">${words(i.text || '')}</div>`;
    if (i.kind === 'error') return `<div class="step fail">${esc(i.text || 'Hata')}</div>`;
    if (i.kind === 'notice' || i.kind === 'btw') return `<div class="step">${esc(i.text || '')}</div>`;
    if (i.kind === 'plan') return `<div class="step">${(i.steps || []).map(s => esc(typeof s === 'string' ? s : (/(done|ok|bitti)/.test(s.status || s.state || '') ? '✓ ' : '· ') + (s.text || s.step || s.title || ''))).join('<br>')}</div>`;
    if (i.kind === 'tool') {
      const row = `<div class="step${i.status === 'fail' ? ' fail' : ''}"><b>${esc(TOOL[i.tool] || (i.tool || '').replace(/_/g, ' '))}</b> ${esc(i.target || '')}${i.status === 'run' ? ' …' : i.status === 'fail' ? ' — olmadı' : ''}</div>`;
      return asks === i.id ? `<div class="ask1"><span>İzin istiyor: <b>${esc(i.target || i.tool || '')}</b>${i.why ? '<br>' + esc(i.why) : ''}</span><div class="row"><button class="btn pri" data-do="yes" type="button">Yap</button><button class="btn" data-do="always" type="button">Hep izin ver</button><button class="btn" data-do="no" type="button">Yapma</button></div></div>` : row;
    }
    if (i.kind === 'design') return `<div style="display:grid;gap:10px">${i.shot ? `<img class="shot" alt="Tasarımın görüntüsü" data-shot="${esc(i.shot)}">` : ''}${i.note ? `<div class="said">${esc(i.note)}</div>` : ''}
      <div class="row">${/\.html?$/i.test(i.path || '') ? `<button class="btn${i.past ? '' : ' pri'}" data-do="live" type="button">Canlı aç</button>` : ''}${i.past ? '' : '<button class="btn" data-do="like" type="button">Beğendim</button><button class="btn" data-do="again" type="button">Baştan yap</button>'}</div></div>`;
    if (i.kind === 'choice') return `<div class="${i.past ? 'step' : 'ask1'}"><span>${esc(i.text || '')}</span>${i.past ? '' : `<div class="row">${i.options.map((o, n) => `<button class="btn" data-do="pick" data-n="${n}" type="button">${esc(o)}</button>`).join('')}</div>`}</div>`;
    if (i.kind === 'files') return `<div style="display:grid;gap:8px">${i.note ? `<div class="said">${esc(i.note)}</div>` : ''}<div class="row">${i.given.map((f, n) => `<button class="btn" data-do="file" data-n="${n}" type="button">⬇ ${esc(f.path.split('/').pop())}</button>`).join('')}</div></div>`;
    if (i.kind === 'end') { const f = i.files || []; return `<div class="step">${i.stopped ? 'Durduruldu.' : f.length ? `${f.length} dosya değişti: ${esc(f.slice(0, 4).map(x => x.path).join(', '))}${f.length > 4 ? '…' : ''}` : 'Bitti.'}${i.unproven ? ' Deneyip doğrulayamadı.' : ''}</div>`; }
    return '';
  }
  async function one() {
    const id = at;
    try {
      const { got } = await W.ask('code.open', { id, mark }); if (at !== id) return true;
      if (got.same) return working;
      mark = got.mark; working = got.busy; code.querySelector('.t').textContent = got.title;
      const low = body.scrollHeight - body.scrollTop - body.clientHeight < 80 || !drawn.size, ids = new Set(got.items.map(i => i.id));
      for (const [k, row] of drawn) if (!ids.has(k)) { row.el.remove(); drawn.delete(k); }
      for (const i of got.items) {
        const html = draw(i, got.asks); let row = drawn.get(i.id);
        if (!row) { row = { el: document.createElement('div'), html: '' }; drawn.set(i.id, row); body.append(row.el); }
        if (row.html !== html) { row.html = html; row.el.innerHTML = html; row.el.hidden = !html; wire(row.el, i); }
      }
      state(code, got.asks ? 'Cevabını bekliyor' : got.busy ? W.mine(id) ? 'Çalışıyor… Bu ekranı kapatabilirsin; FRIDAY açık kalsın.' : 'Çalışıyor… Kapatabilirsin, laptopta sürer.' : '');
      code.querySelector('.foot').dataset.busy = got.busy ? '1' : ''; stop.hidden = !got.busy;
      if (low) body.scrollTop = body.scrollHeight;
      return got.busy;
    } catch (e) { state(code, e.message, true); return working; }
  }
  const stop = document.createElement('button'); stop.type = 'button'; stop.className = 'btn'; stop.textContent = 'Durdur'; stop.hidden = true; code.querySelector('.foot').prepend(stop);
  stop.onclick = async () => { stop.disabled = true; try { await W.ask('code.stop', { id: at }); } catch (e) { state(code, e.message, true); } stop.disabled = false; kodAgain(); };
  async function doIt(b, op, args) {
    const row = b?.closest('.row'); if (row) row.querySelectorAll('button').forEach(x => x.disabled = true);
    try { const { got } = await W.ask(op, args); if (got.id && got.id !== at) go(got.id); else { working = true; mark = ''; kodAgain(); } return true; }
    catch (e) { state(code, e.message, true); if (row) row.querySelectorAll('button').forEach(x => x.disabled = false); return false; }
  }
  function wire(el, i) {
    const img = el.querySelector('[data-shot]');
    if (img) (async () => { const k = i.shot; try { if (!shots.has(k)) shots.set(k, URL.createObjectURL((await W.ask('code.shot', { id: at, shot: k })).blob)); img.src = shots.get(k); img.onload = () => { if (body.scrollHeight - body.scrollTop - body.clientHeight < img.height + 160) body.scrollTop = body.scrollHeight; }; } catch { img.remove(); } })();
    el.querySelectorAll('[data-do]').forEach(b => b.onclick = async () => {
      const id = at, what = b.dataset.do;
      if (['yes', 'always', 'no'].includes(what)) return doIt(b, 'code.answer', { id, item: i.id, choice: what });
      if (what === 'like' || what === 'again') return doIt(b, 'code.verdict', { id, yes: what === 'like' });
      if (what === 'pick') return doIt(b, 'code.send', { id, text: i.options[+b.dataset.n] });
      b.disabled = true; const was = b.textContent, pct = p => { b.textContent = '%' + Math.round(p * 100); };
      try {
        const path = what === 'live' ? i.path : i.given[+b.dataset.n].path;
        const { blob } = await W.ask(what === 'live' ? 'code.page' : 'code.file', { id, path }, { progress: pct });
        if (what === 'live') await live(await blob.text(), code.querySelector('.t').textContent); else save(blob, path.split('/').pop());
      } catch (e) { state(code, e.message, true); }
      b.textContent = was; b.disabled = false;
    });
  }
  const grow = t => { t.style.height = 'auto'; t.style.height = Math.min(t.scrollHeight + 2, innerHeight * 0.3) + 'px'; };
  inp.addEventListener('input', () => grow(inp));
  code.querySelector('form').addEventListener('submit', async e => {
    e.preventDefault(); const text = inp.value.trim(); if (!text) { inp.focus(); return; }
    const b = e.submitter || code.querySelector('[type=submit]'); b.disabled = true; state(code, 'Gönderiliyor…'); F.source.userSaid(text);
    if (await doIt(null, 'code.send', { id: at, text })) { inp.value = ''; grow(inp); }
    b.disabled = false;
  });

  // the design itself, running
  const stage = document.createElement('section'); stage.id = 'live'; stage.hidden = true;
  stage.innerHTML = '<header><span></span><button class="ib" type="button" aria-label="Kapat">✕</button></header>'; document.body.append(stage);
  const closeLive = () => { stage.hidden = true; stage.querySelector('iframe')?.remove(); };
  stage.querySelector('button').onclick = () => history.state?.live ? history.back() : closeLive();
  addEventListener('popstate', closeLive);
  function live(html, title) {
    stage.querySelector('iframe')?.remove(); stage.querySelector('span').textContent = title;
    const f = document.createElement('iframe'); f.setAttribute('sandbox', 'allow-scripts allow-pointer-lock'); f.allow = 'fullscreen; gyroscope; accelerometer'; f.title = 'Tasarım'; f.src = 'onizleme.html';
    stage.append(f); stage.hidden = false; history.pushState({ live: 1 }, '');
    return new Promise(done => { f.onload = () => { f.onload = null; f.contentWindow.postMessage({ html }, '*'); done(); }; });
  }

  // ── YouTube ──────────────────────────────────────────────────────────────
  const yt = sheet('s-yt', 'YouTube', `<div class="tabs" role="tablist"><button class="btn pri" data-tab="make" type="button">Üret</button><button class="btn" data-tab="films" type="button">Videolar</button><button class="btn" data-tab="numbers" type="button">Kanal</button></div>
    <div class="body"><div data-page="make" style="display:grid;gap:12px"><label for="yt-topic">Video ne anlatsın?</label><textarea id="yt-topic" rows="3" placeholder="ör. Volkanlar neden patlar?"></textarea>
      <div class="two"><select id="yt-format" aria-label="Tür"></select><select id="yt-shape" aria-label="Biçim"><option value="1">Shorts (dik)</option><option value="">Uzun (yatay)</option></select></div>
      <select id="yt-kids" aria-label="Kimin için"><option value="">Kimin için? (YouTube sorar)</option><option value="0">Herkes için</option><option value="1">Çocuklar için</option></select>
      <div class="row"><button class="btn pri" id="yt-make" type="button">Videoyu üret</button><button class="btn" id="yt-script" type="button">Senaryosunu yaz</button></div><div id="yt-job"></div><div class="said" id="yt-text"></div></div>
      <div data-page="films" hidden></div><div data-page="numbers" hidden style="display:grid;gap:12px"><div class="row"><button class="btn pri" data-ask="stats" type="button">Sayılar</button><button class="btn" data-ask="analyze" type="button">Kanalı analiz et</button><button class="btn" data-ask="ideas" type="button">Fikir ver</button><button class="btn" data-ask="comments" type="button">Yorumlar</button></div><div class="foot" style="margin:0"><input id="yt-url" inputmode="url" placeholder="Bir YouTube bağlantısı" aria-label="İncelenecek video" style="flex:1;min-width:0"><button class="btn" id="yt-look" type="button">İncele</button></div><div class="said" id="yt-said"></div></div>
      <div data-page="film" hidden style="display:grid;gap:12px"></div></div><p class="state" role="status"></p>`);
  const page = k => yt.querySelector(`[data-page=${k}]`);
  let tab = 'make', film = null, now = null, first = true, jobMark = '', filmMark = '', videoUrl = '', lastFolder = null, script = null;
  function open(k) {
    tab = k; yt.querySelectorAll('[data-page]').forEach(p => p.hidden = p.dataset.page !== k); page(k).style.display = page(k).hidden ? 'none' : 'grid';
    yt.querySelectorAll('[data-tab]').forEach(b => b.classList.toggle('pri', b.dataset.tab === k)); yt.querySelector('.back').hidden = k !== 'film';
    if (k !== 'film') { film = null; if (videoUrl) { URL.revokeObjectURL(videoUrl); videoUrl = ''; } page('film').innerHTML = ''; }
  }
  yt.querySelectorAll('[data-page]').forEach(p => { if (p.hidden) p.style.display = 'none'; });
  yt.querySelectorAll('[data-tab]').forEach(b => b.onclick = () => open(b.dataset.tab)); yt.querySelector('.back').onclick = () => open('films');
  const ytAgain = watch(yt, async () => {
    try {
      const { got } = await W.ask('yt.state', { first }); now = got;
      if (first && got.formats) { first = false; $('yt-format').innerHTML = got.formats.map(([k, n]) => `<option value="${esc(k)}">${esc(n)}</option>`).join(''); yt.privacies = got.privacies; }
      const run = got.state === 'running';
      state(yt, got.off ? 'Laptop kapalı. Senaryo, fikir ve video inceleme burada çalışır; video üretimi laptop açılınca başlar.' : got.channel ? `Kanal: ${got.channel}` : 'Kanal bağlı değil; laptopta YouTube ekranı › Kurulum\'dan bağlanır.');
      $('yt-make').disabled = run; $('yt-make').textContent = run ? 'Üretim sürüyor…' : got.off ? 'Laptop açılınca üret' : 'Videoyu üret';
      const html = run ? `<div class="said"><b>${esc(got.topic || 'Çalışıyorum')}</b></div>${got.steps.map(s => `<div class="step${s.state === 'fail' ? ' fail' : ''}">${s.state === 'ok' ? '✓' : s.state === 'fail' ? '✕' : '…'} ${esc(s.name)}</div>`).join('')}<div class="step">${esc(got.stage)} · ${Math.floor(got.secs / 60)} dk</div><button class="btn" data-j="stop" type="button">Durdur</button>`
        : got.note || got.waiting ? `<div class="said">${esc(got.note)}</div><div class="row">${got.folder ? '<button class="btn pri" data-j="see" type="button">Videoyu gör</button>' : ''}${got.waiting ? '<button class="btn" data-j="resume" type="button">Yarım kalana devam et</button>' : ''}</div>` : '';
      if (html !== jobMark) { jobMark = html; $('yt-job').innerHTML = html; $('yt-job').style.cssText = 'display:grid;gap:8px'; $('yt-job').querySelectorAll('[data-j]').forEach(b => b.onclick = () => b.dataset.j === 'see' ? see(now.folder) : simple(b, 'yt.' + b.dataset.j)); }
      const rows = got.films.map(f => `<button class="item" type="button" data-key="${esc(f.key)}">${esc(f.title)}<small>${f.id ? `Kanalda · ${f.views} izlenme` : '<span class="on">Yüklenmedi</span>'} · ${ago(f.at)}</small></button>`).join('') || `<p>${got.off ? 'Videolar laptopta; açılınca burada görünür.' : 'Henüz video yok.'}</p>`;
      if (rows !== filmMark) { filmMark = rows; page('films').innerHTML = rows; page('films').style.gap = 0; page('films').querySelectorAll('[data-key]').forEach(b => b.onclick = () => see(b.dataset.key)); }
      if (lastFolder === null) lastFolder = got.folder; else if (got.folder && got.folder !== lastFolder && !run) { lastFolder = got.folder; if (tab === 'make') see(got.folder); }
      return run;
    } catch (e) { state(yt, e.message, true); return false; }
  });
  async function simple(b, op, args = {}, into = null) {
    b.disabled = true; if (into) into.textContent = 'Çalışıyorum…';
    try { const { got } = await W.ask(op, args, { seconds: 120 }); if (into) into.textContent = got.said || 'Tamam.'; else if (got.said) F.toast(got.said.slice(0, 160)); ytAgain(); return true; }
    catch (e) { if (into) into.textContent = e.message; else F.toast(e.message); return false; } finally { b.disabled = false; }
  }
  $('yt-make').onclick = async e => {
    const topic = $('yt-topic').value.trim(), kids = $('yt-kids').value;
    if (!topic) { $('yt-topic').focus(); F.toast('Önce konuyu yaz.'); return; }
    if (!kids) { $('yt-kids').focus(); F.toast('Kimin için olduğunu seç; YouTube bunu ister.'); return; }
    await simple(e.currentTarget, 'yt.make', { topic, ...(script?.topic === topic ? { text: script.text.slice(0, 6000) } : {}), kids: kids === '1', format: $('yt-format').value, shorts: $('yt-shape').value === '1' });
  };
  $('yt-script').onclick = async e => { const topic = $('yt-topic').value.trim(); if (!topic) { $('yt-topic').focus(); F.toast('Önce konuyu yaz.'); return; } if (await simple(e.currentTarget, 'yt.script', { topic, kids: $('yt-kids').value === '1', shorts: $('yt-shape').value === '1' }, $('yt-text'))) script = { topic, text: $('yt-text').textContent }; };
  $('yt-look').onclick = e => { const url = $('yt-url').value.trim(); if (!url) { $('yt-url').focus(); return; } simple(e.currentTarget, 'yt.look', { url }, $('yt-said')); };
  yt.querySelectorAll('[data-ask]').forEach(b => b.onclick = () => simple(b, 'yt.' + b.dataset.ask, {}, $('yt-said')));
  async function see(key) {
    open('film'); const p = page('film'); film = key; p.innerHTML = '<p>Açılıyor…</p>';
    let f; try { f = (await W.ask('yt.film', { key })).got; } catch (e) { p.innerHTML = `<p>${esc(e.message)}</p>`; return; }
    if (film !== key) return;
    p.innerHTML = `<div id="yf-pic"></div>${f.size ? `<button class="btn pri" id="yf-play" type="button">▶ İzle (${(f.size / 1048576).toFixed(0)} MB)</button><div class="bar" hidden><i></i></div>` : ''}<div class="said"><b>${esc(f.title)}</b></div>
      ${f.id ? `<div class="row"><a class="btn" href="https://youtu.be/${esc(f.id)}" target="_blank" rel="noopener">YouTube'da aç</a></div>` : `<div class="two"><select id="yf-who" aria-label="Kimler görsün">${(yt.privacies || []).map(([k, v]) => `<option value="${esc(k)}">${esc(v)}</option>`).join('')}</select><button class="btn pri" id="yf-up" type="button">Beğendim, yükle</button></div>`}
      <div class="foot"><textarea id="yf-change" rows="1" placeholder="Neyi değiştireyim?" aria-label="Değişiklik"></textarea><button class="btn" id="yf-again" type="button">Değiştir</button></div>
      ${f.script ? `<details><summary>Senaryo</summary><div class="said">${esc(f.script)}</div></details>` : ''}<details><summary>Açıklama</summary><div class="said">${esc(f.about)}</div></details>`;
    if (f.cover) W.ask('yt.cover', { key }).then(({ blob }) => { if (film !== key || $('yf-pic').firstChild) return; const im = new Image(); im.className = 'shot'; im.alt = 'Kapak'; im.src = URL.createObjectURL(blob); im.onload = () => URL.revokeObjectURL(im.src); $('yf-pic').append(im); }).catch(() => {});
    if ($('yf-play')) $('yf-play').onclick = async () => {
      const b = $('yf-play'), bar = p.querySelector('.bar'); b.disabled = true; bar.hidden = false;
      try {
        const { blob } = await W.ask('yt.video', { key }, { progress: x => { bar.firstChild.style.width = x * 100 + '%'; b.textContent = `Geliyor %${Math.round(x * 100)}`; } }); if (film !== key) return;
        videoUrl = URL.createObjectURL(blob); const v = document.createElement('video'); v.controls = true; v.playsInline = true; v.src = videoUrl; $('yf-pic').replaceChildren(v); b.remove(); bar.remove(); v.play().catch(() => {});
      } catch (e) { b.disabled = false; bar.hidden = true; b.textContent = '▶ Yeniden dene'; F.toast(e.message); }
    };
    if ($('yf-up')) $('yf-up').onclick = async e => { if (await simple(e.currentTarget, 'yt.upload', { key, privacy: $('yf-who').value })) open('make'); };
    $('yf-again').onclick = async e => { const text = $('yf-change').value.trim(); if (!text) { $('yf-change').focus(); return; } if (await simple(e.currentTarget, 'yt.change', { key, text })) open('make'); };
  }

  // ── opening them ─────────────────────────────────────────────────────────
  F.live = live;                           // web/jobs.js shows sites and games with it
  F.panel = F.panel || {};
  F.panel.kod = () => { F.openSheet('s-kod'); go(at); L.open().then(kodAgain); };
  F.panel.youtube = () => { F.openSheet('s-yt'); state(yt, ''); ytAgain(); L.open().then(ytAgain); };
  for (const [id, k] of [['t-laptop', 'laptop'], ['t-kod', 'kod'], ['t-yt', 'youtube']]) { $(id).hidden = false; $(id).onclick = () => F.panel[k](); }
  // the screens used most stand open on a phone tall enough for them; on a small one they stay among the modules
  if (F.is('phone') && matchMedia('(min-height: 760px)').matches) {
    const row = document.createElement('nav'); row.id = 'quick'; row.setAttribute('aria-label', 'Sık kullanılanlar');
    row.append(...['t-laptop', 't-eye', 't-is', 't-kod'].map($)); $('ask').before(row);
  }
  F.tool({ name: 'open_panel', description: 'Telefonda bir çalışma ekranını aç (kod ve youtube laptop kapalıyken de çalışır): laptop ("laptopu telefondan kullanayım", "laptopun ekranını telefona ver": dokunarak kullanır) | kod ("kod ajanını aç": istek yazar, tasarımı görür) | youtube ("YouTube stüdyosunu aç": video üretir, izler, yükler). Yalnız ekranda ne olduğunu sormak için computer_screen kullan.',
    parameters: { type: 'OBJECT', properties: { panel: { type: 'STRING', description: 'laptop | kod | youtube' } }, required: ['panel'] } },
    a => { const k = { laptop: 'laptop', bilgisayar: 'laptop', kod: 'kod', code: 'kod', youtube: 'youtube' }[String(a.panel || '').toLowerCase()]; if (!k) return 'Hangisi: laptop, kod ya da youtube?'; F.panel[k](); return { laptop: 'Laptopun ekranı telefonda açılıyor; dokunarak kullanabilir.', kod: 'Kod Ajanı telefonda açıldı.', youtube: 'YouTube ekranı telefonda açıldı.' }[k]; });
})();

/* FRIDAY — the user's own plan on the phone, tablet and TV, in the memory every device shares:
 *   teslimler        hand-in dates, days left, a plan counted backwards from the day
 *   şantiye defteri  notes from the site; the laptop turns them into a Word file
 *   şu an            what the live session is told about the user's moment, so FRIDAY answers the person
 * Same shapes and sums as core/deadlines.py, core/site_diary.py and core/user_now.py; tests/test_user_first.py compares them.
 */
(function (root) {
  'use strict';
  const DUE = 'teslim: ', SITE = 'şantiye: ', TODO = 'yapılacak: ', DAY = 864e5, TEXT_MAX = 300;
  const STAGES = [['konsept ve kararlar', 0.15], ['plan, kesit, görünüş', 0.35], ['3B model', 0.20], ['render', 0.12], ['pafta ve baskı', 0.10]];
  const KINDS = ['iş', 'sorun', 'karar', 'ölçü', 'teslimat'];
  const MONTHS = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık'];
  const DAYS = ['Pazar', 'Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi'];
  const p2 = n => String(n).padStart(2, '0');
  const iso = t => new Date(t).toISOString().slice(0, 10), val = e => String(e && typeof e === 'object' ? e.value || '' : e || '');
  /** A calendar day as UTC milliseconds, so summer time never shifts it; null when it is not a real day. */
  function parseDay(text) {
    const t = String(text || '').trim(); let m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(t), a = m && [m[1], m[2], m[3]];
    if (!a) { m = /^(\d{1,2})[./](\d{1,2})[./](\d{4})$/.exec(t); a = m && [m[3], m[2], m[1]]; }
    if (!a) return null;
    const ms = Date.UTC(+a[0], a[1] - 1, +a[2]), d = new Date(ms);
    return d.getUTCMonth() === a[1] - 1 && d.getUTCDate() === +a[2] ? ms : null;
  }
  const left = (day, today) => { const n = Math.round((day - today) / DAY); return n === 0 ? 'bugün' : n === 1 ? 'yarın' : n > 0 ? `${n} gün kaldı` : `${-n} gün geçti`; };
  const sayDay = day => { const d = new Date(day); return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${DAYS[d.getUTCDay()]}`; };
  function dues(mem) {
    return Object.entries(mem?.notes || {}).filter(([k]) => k.startsWith(DUE)).map(([k, v]) => [k.slice(DUE.length), parseDay(val(v))])
      .filter(e => e[1] != null).sort((a, b) => a[1] - b[1] || (a[0] < b[0] ? -1 : 1));
  }
  function planOf(day, today) {
    const n = Math.round((day - today) / DAY); if (n < 3) return [];
    let share = 0;
    return STAGES.map(([name, part]) => { share += part; return [name, today + Math.min(n - 1, Math.max(1, Math.round(n * share))) * DAY]; });
  }
  const clean = (s, n) => Array.from(String(s || '').split(/\s+/).filter(Boolean).join(' ').replace(/\s*\|\s*/g, ' / ')).slice(0, n).join('');
  const siteKey = d => `${SITE}${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())} ${p2(d.getHours())}:${p2(d.getMinutes())}:${p2(d.getSeconds())}`;
  const siteValue = (text, kind, project) => { const k = clean(kind, 12).toLocaleLowerCase('tr'); return `${KINDS.includes(k) ? k : 'iş'} | ${clean(project, 60)} | ${clean(text, TEXT_MAX)}`; };
  function siteRows(mem, project = '', since = '') {
    const out = [];
    for (const [k, v] of Object.entries(mem?.notes || {})) {
      const m = /^şantiye: (\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d)$/.exec(k), s = val(v), i = s.indexOf(' | '), j = i < 0 ? -1 : s.indexOf(' | ', i + 3);
      if (!m || j < 0 || parseDay(m[1]) == null) continue;
      const e = { when: `${m[1]} ${m[2]}`, kind: s.slice(0, i), project: s.slice(i + 3, j).trim(), text: s.slice(j + 3) };
      if ((project && !e.project.toLowerCase().includes(project.toLowerCase())) || (since && m[1] < since)) continue;
      out.push(e);
    }
    return out.sort((a, b) => a.when < b.when ? -1 : 1);
  }
  function siteText(rows) {
    const lines = []; let day = '';
    for (const r of rows) {
      if (r.when.slice(0, 10) !== day) { day = r.when.slice(0, 10); lines.push((lines.length ? '\n' : '') + sayDay(parseDay(day))); }
      lines.push(`${r.when.slice(11, 16)} · ${r.kind}${r.project ? ' · ' + r.project : ''}: ${r.text}`);
    }
    return lines.join('\n');
  }
  const partOfDay = h => h < 5 ? 'gece geç saat' : h < 11 ? 'sabah' : h < 14 ? 'öğle' : h < 18 ? 'öğleden sonra' : h < 23 ? 'akşam' : 'gece';
  const span = m => { m = Math.floor(m); return m < 60 ? `${m} dakika` : m < 2880 ? `${Math.floor(m / 60)} saat` : `${Math.floor(m / 1440)} gün`; };
  /** What the session is told about the user's moment. o = { reminders, lastSpoke, battery } */
  function nowFacts(mem, now, o = {}) {
    const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()), t = now.getTime(), hm = x => { const d = new Date(x); return `${p2(d.getHours())}:${p2(d.getMinutes())}`; };
    const out = [`It is ${partOfDay(now.getHours())} for them (${hm(t)}, ${DAYS[now.getDay()]}).`];
    if (o.lastSpoke && t - o.lastSpoke >= 6 * 36e5) out.push(`You last talked ${span((t - o.lastSpoke) / 6e4)} ago.`);
    const soon = dues(mem).filter(([, d]) => { const n = Math.round((d - today) / DAY); return n >= -3 && n <= 14; }).slice(0, 4);
    if (soon.length) out.push('Hand-ins: ' + soon.map(([n, d]) => `${n} — ${sayDay(d)}, ${left(d, today)}`).join('; ') + '.');
    const ahead = (o.reminders || []).filter(r => !r.cancelled && r.text && r.due > t && r.due < t + 18 * 36e5).sort((a, b) => a.due - b.due).slice(0, 3);
    if (ahead.length) out.push('Coming up: ' + ahead.map(r => `${hm(r.due)} ${r.text.slice(0, 80)}`).join('; ') + '.');
    const todos = Object.keys(mem?.notes || {}).filter(k => k.startsWith(TODO)).map(k => k.slice(TODO.length));
    if (todos.length) out.push(`Open on their list (${todos.length}): ${todos.slice(-3).map(x => x.slice(0, 60)).join(', ')}.`);
    return out;
  }
  const RULE = 'Use this silently to shape what you say: the length, the tone, what you offer, what you leave out. Bring up at most one ' +
    'of these, only when it helps right now, in your own words; never read it out as a list, never mention that you were given it.';
  const api = { parseDay, left, sayDay, dues, planOf, siteKey, siteValue, siteRows, siteText, nowFacts, RULE };
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; return; }

  const F = root.FRIDAY; if (!F) return;
  const nowLocal = () => { const d = new Date(); return Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()); };
  F.prompt(() => {
    const said = F.transcript.length ? 0 : Math.max(0, ...(F.recent || []).filter(t => t.role === 'user').map(t => Date.parse(t.ts) || 0));
    return '[THE USER RIGHT NOW]\n' + nowFacts(F.memory, new Date(), { reminders: F.pendingRem(), lastSpoke: said }).map(x => '- ' + x).join('\n') + '\n' + RULE;
  });

  F.dues = () => { const t = nowLocal(); return dues(F.memory).filter(([, d]) => d >= t).map(([n, d]) => `${n} — ${left(d, t)}`); };

  // ── the two tools; the words are the same as on the laptop ──
  const fold = s => String(s || '').replace(/İ/g, 'i').replace(/I/g, 'ı').toLowerCase().trim();
  const put = (key, value) => F.runTool('remember', { category: 'notes', key, value }), drop = key => F.runTool('forget', { category: 'notes', key });
  async function deadlineTool(a) {
    const act = String(a.action || 'list').toLowerCase(), name = clean(a.name, 80), today = nowLocal(), items = dues(F.memory);
    if (act === 'add') {
      const day = parseDay(a.date);
      if (!name) return 'Neyin teslimi olduğunu söyle, yazayım.';
      if (day == null) return 'Hangi gün teslim? Günü ve ayı söylemen yeterli.';
      if (day < today) return `${sayDay(day)} geçmiş bir gün; doğru tarihi söyle.`;
      const old = (items.find(e => fold(e[0]) === fold(name)) || [name])[0];
      await put(DUE + old, iso(day)); F.renderHud(); return `Yazıldı: ${old} teslimi ${sayDay(day)}, ${left(day, today)}.`;
    }
    if (!['list', 'plan', 'done'].includes(act)) return 'add, list, plan ya da done.';
    if (!items.length) return 'Kayıtlı bir teslim yok. Neyin ne gün biteceğini söylersen takip ederim.';
    if (act === 'list') { open('due'); return items.map(([n, d]) => `${n}: ${sayDay(d)} — ${left(d, today)}`).join('\n'); }
    const q = fold(name), some = items.filter(e => fold(e[0]).includes(q)), exact = some.filter(e => fold(e[0]) === q), hits = q ? (exact.length ? exact : some) : items;
    if (!hits.length) return `Bu adla bir teslim bulamadım. Kayıtlı olanlar: ${items.map(e => e[0]).join(', ')}.`;
    if (hits.length > 1) return `Hangisi? ${hits.map(e => e[0]).join(', ')}.`;
    const [hit, day] = hits[0];
    if (act === 'done') { await drop(DUE + hit); F.renderHud(); return `${hit} teslim edildi olarak listeden çıktı.`; }
    const steps = planOf(day, today);
    if (!steps.length) return `${hit}: ${left(day, today)}. Araya aşama koyacak gün yok; önce olmazsa olmaz paftaları bitirmek gerekir.`;
    shown = hit; open('due');
    return `${hit} için plan (${left(day, today)}):\n${steps.map(([s, d]) => `${sayDay(d)}: ${s} biter`).join('\n')}\n${sayDay(day)}: teslim`;
  }
  async function siteTool(a) {
    const act = String(a.action || 'list').toLowerCase(), project = clean(a.project, 60), now = new Date();
    if (act === 'add') {
      if (!String(a.text || '').trim()) return 'Deftere ne yazayım?';
      const when = new Date(now); while (F.memory.notes && siteKey(when) in F.memory.notes) when.setSeconds(when.getSeconds() + 1);
      await put(siteKey(when), siteValue(a.text, a.kind, project));
      return `Şantiye defterine yazıldı (${p2(when.getHours())}:${p2(when.getMinutes())}).` + (Array.from(clean(a.text, 1e6)).length > TEXT_MAX ? ' Uzun olduğu için sonu kesildi; kalanını ayrı not olarak söyle.' : '');
    }
    if (!['list', 'report', 'undo'].includes(act)) return 'add, list, report ya da undo.';
    if (act === 'undo') { const all = siteRows(F.memory), last = all[all.length - 1]; if (!last) return 'Defterde silinecek not yok.'; await drop(SITE + last.when); return `Son şantiye notu silindi: ${last.text}`; }
    const days = Math.min(366, Math.max(1, parseInt(a.days, 10) || 7)), rows = siteRows(F.memory, project, iso(nowLocal() - (days - 1) * DAY));
    if (!rows.length) return `Son ${days} günde ${project ? project + ' için ' : ''}şantiye notu yok.`;
    if (act === 'list') { open('site'); return siteText(rows); }
    // the Word file is written where the documents live: the laptop, now or when it next opens
    return `${await F.queueToPc(`Son ${days} günün ${project ? project + ' ' : ''}şantiye raporunu Word olarak hazırla`)} Rapor laptopta Belgeler / FRIDAY / Santiye klasörüne yazılır.`;
  }
  const props = o => ({ type: 'OBJECT', properties: Object.fromEntries(Object.entries(o).map(([k, d]) => [k, { type: k === 'days' ? 'INTEGER' : 'STRING', description: d }])), required: ['action'] });
  F.tool({ name: 'deadlines', description: "Teslim ve son tarih takibi, bütün cihazlarda aynı liste: 'villa teslimi 30 Aralık' → add; 'neye kaç gün kaldı' → list; 'plan çıkar' → plan; 'villayı teslim ettim' → done.",
    parameters: props({ action: 'add | list | plan | done', name: 'neyin teslimi', date: "add: YYYY-MM-DD ('haftaya cuma' gibi sözü sen hesapla)" }) }, deadlineTool);
  F.tool({ name: 'site_diary', description: "Şantiye defteri: 'şantiye notu: …' → add; 'şantiyede ne oldu' → list; 'şantiye raporu / Word yap' → report (laptop yazar); 'son notu sil' → undo. Notta kullanıcının sözlerini koru.",
    parameters: props({ action: 'add | list | report | undo', text: 'add: not', kind: 'iş | sorun | karar | ölçü | teslimat', project: 'hangi proje', days: 'list/report: son kaç gün, varsayılan 7' }) }, siteTool);

  let shown = '', open = () => {};
  if (F.selftest || F.kind === 'watch') return;
  F.css(`
    #s-plan .tabs{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:14px}
    #s-plan .due{display:grid;grid-template-columns:1fr auto;gap:4px 12px;align-items:center;padding:12px 0;border-bottom:1px solid var(--line)}
    #s-plan .due b{font-size:16px;font-weight:600;overflow-wrap:anywhere}#s-plan .due small{color:var(--dim)}
    #s-plan .due em{font-style:normal;color:var(--pri-dim);font-variant-numeric:tabular-nums}#s-plan .due.near em{color:var(--amber)}
    #s-plan .due .acts{grid-column:1/-1;display:flex;gap:8px;margin-top:4px}
    #s-plan .steps{grid-column:1/-1;margin:6px 0 0;padding:0;list-style:none;color:var(--med);font-size:14px;line-height:1.8}
    #s-plan .steps i{font-style:normal;color:var(--dim);display:inline-block;min-width:10.5em}
    #s-plan .add{display:grid;grid-template-columns:1fr 1fr;gap:0 10px;margin-top:14px}#s-plan .add .wide{grid-column:1/-1}
    #s-plan textarea{width:100%;min-height:76px;resize:vertical}
    #s-plan .log{white-space:pre-wrap;overflow-wrap:anywhere;font-size:14.5px;line-height:1.65;margin-top:14px;user-select:text;-webkit-user-select:text}`);
  const sheet = document.createElement('section'); sheet.className = 'sheet'; sheet.id = 's-plan'; sheet.hidden = true;
  sheet.innerHTML = `<h2>PLANIM <button class="ib" type="button" data-x aria-label="Kapat">✕</button></h2>
    <div class="tabs"><button class="btn" type="button" data-tab="due">Teslimler</button><button class="btn" type="button" data-tab="site">Şantiye defteri</button></div>
    <div data-pane="due"><div id="pl-due"></div><form class="add" id="pl-add"><div class="wide"><label for="pl-name">Neyin teslimi</label><input id="pl-name" maxlength="80" autocomplete="off"></div>
      <div><label for="pl-day">Gün</label><input id="pl-day" type="date"></div><div style="align-self:end"><button class="btn pri" type="submit" style="width:100%;min-height:46px">Ekle</button></div></form></div>
    <div data-pane="site"><form class="add" id="pl-note" style="margin-top:0"><div class="wide"><label for="pl-text">Not</label><textarea id="pl-text" maxlength="${TEXT_MAX}"></textarea></div>
      <div><label for="pl-kind">Tür</label><select id="pl-kind">${KINDS.map(k => `<option>${k}</option>`).join('')}</select></div><div><label for="pl-proj">Proje</label><input id="pl-proj" maxlength="60" autocomplete="off"></div>
      <div class="wide" style="margin-top:10px"><button class="btn pri" type="submit" style="width:100%;min-height:46px">Deftere yaz</button></div></form>
      <div class="log" id="pl-log"></div><div class="row"><button class="btn" id="pl-word" type="button">Word raporu (laptop)</button><button class="btn" id="pl-share" type="button">Paylaş</button></div></div>`;
  document.body.appendChild(sheet);
  const $ = id => document.getElementById(id), esc = F.esc;
  sheet.querySelector('[data-x]').onclick = () => F.closeSheets();
  function drawDue() {
    const today = nowLocal(), items = dues(F.memory);
    $('pl-due').innerHTML = items.map(([n, d], i) => `<div class="due${d - today <= 3 * DAY ? ' near' : ''}"><b>${esc(n)}</b><em>${left(d, today)}</em><small>${sayDay(d)}</small>
      ${n === shown ? `<ul class="steps">${planOf(d, today).map(([s, x]) => `<li><i>${sayDay(x)}</i>${s}</li>`).join('') || '<li>Araya aşama koyacak gün yok.</li>'}</ul>` : ''}
      <div class="acts"><button class="btn" type="button" data-plan="${i}">${n === shown ? 'Planı kapat' : 'Plan'}</button><button class="btn" type="button" data-done="${i}">Teslim ettim</button></div></div>`).join('')
      || '<p>Henüz teslim yok. Aşağıdan ekle ya da "villa teslimi 30 Aralık" de.</p>';
    $('pl-due').querySelectorAll('[data-plan]').forEach(b => { b.onclick = () => { const n = items[b.dataset.plan][0]; shown = shown === n ? '' : n; drawDue(); }; });
    $('pl-due').querySelectorAll('[data-done]').forEach(b => { b.onclick = async () => { const n = items[b.dataset.done][0]; F.toast(await deadlineTool({ action: 'done', name: n })); drawDue(); }; });
  }
  function drawSite() { $('pl-log').textContent = siteText(siteRows(F.memory, '', iso(nowLocal() - 6 * DAY))) || 'Son yedi günde not yok.'; }
  $('pl-add').onsubmit = async e => { e.preventDefault(); const t = await deadlineTool({ action: 'add', name: $('pl-name').value, date: $('pl-day').value }); F.toast(t); if (t.startsWith('Yazıldı')) { $('pl-name').value = ''; $('pl-day').value = ''; } drawDue(); };
  $('pl-note').onsubmit = async e => { e.preventDefault(); const t = await siteTool({ action: 'add', text: $('pl-text').value, kind: $('pl-kind').value, project: $('pl-proj').value }); F.toast(t); if (t.startsWith('Şantiye defterine')) $('pl-text').value = ''; drawSite(); };
  $('pl-word').onclick = async () => F.toast(await siteTool({ action: 'report' }));
  $('pl-share').onclick = async () => { const text = siteText(siteRows(F.memory, '', iso(nowLocal() - 6 * DAY))); if (!text) return F.toast('Paylaşacak not yok.');
    try { if (navigator.share) await navigator.share({ title: 'Şantiye defteri', text }); else { await navigator.clipboard.writeText(text); F.toast('Kopyalandı.'); } } catch (e) { if (e.name !== 'AbortError') F.toast('Paylaşılamadı.'); } };
  function tab(name) {
    sheet.querySelectorAll('[data-tab]').forEach(b => b.classList.toggle('pri', b.dataset.tab === name));
    sheet.querySelectorAll('[data-pane]').forEach(p => { p.hidden = p.dataset.pane !== name; });
    (name === 'site' ? drawSite : drawDue)();
  }
  sheet.querySelectorAll('[data-tab]').forEach(b => { b.onclick = () => tab(b.dataset.tab); });
  open = name => { F.openSheet('s-plan'); tab(name); };
  const chip = $('t-plan'); if (chip) chip.onclick = async () => { open('due'); await F.syncNow(); if (!sheet.hidden && !sheet.contains(document.activeElement)) tab(sheet.querySelector('[data-pane]:not([hidden])').dataset.pane); };
})(typeof window !== 'undefined' ? window : globalThis);

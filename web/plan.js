/* FRIDAY — the user's own plan on the phone, tablet and TV, in the memory every device shares:
 *   teslimler        hand-in dates, days left, a plan counted backwards from the day
 *   şantiye defteri  notes from the site; the laptop turns them into a Word file
 *   ölçüler         rooms measured on site; the laptop turns them into Excel, DXF or a plan
 *   şu an            what the live session is told about the user's moment, so FRIDAY answers the person
 * Same shapes and sums as core/deadlines.py, core/site_diary.py, core/survey.py and core/user_now.py;
 * tests/test_user_first.py and tests/test_survey.py compare them.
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
  const SAID = 'teslim haberi: ', WARN = [0, 1, 3, 7];
  /** The one hand-in worth a word today, as in core/deadlines.warning: [key, name, day, days left] or null. */
  function dueWarning(mem, today) {
    for (const [name, day] of dues(mem)) {
      const n = Math.round((day - today) / DAY), mark = n < 0 ? undefined : WARN.find(w => n <= w), key = `${name}|${new Date(day).toISOString().slice(0, 10)}`;
      const v = val(mem.notes[SAID + key]); if (mark !== undefined && mark < (/^\d+$/.test(v) ? +v : 99)) return [key, name, day, n];
    }
    return null;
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
  const ROOM = 'ölçü: ';
  const num = (v, lo, hi) => { const s = String(v ?? '').trim().replace(',', '.'), n = s ? Number(s) : NaN; return Number.isFinite(n) && n >= lo && n <= hi ? Math.round(n * 1000) / 1000 : null; };
  const word = (s, n) => Array.from(String(s || '').split(/\s+/).filter(Boolean).join(' ').replace(/\s*[|/]\s*/g, ' ')).slice(0, n).join('').trim();
  const roomKey = (project, room) => `${ROOM}${word(project, 50) || 'Rölöve'} / ${word(room, 40)}`;
  const roomValue = (w, l, h, gap = 0, note = '') => [w, l, h, gap, word(note, 120)].join(' | ');
  const r2 = n => Math.round(n * 100) / 100, m2 = n => n.toFixed(2).replace(/\.?0+$/, '').replace('.', ',');
  function rooms(mem, project = '') {
    const out = [];
    for (const [k, v] of Object.entries(mem?.notes || {})) {
      const i = k.indexOf(' / '); if (!k.startsWith(ROOM) || i < 0) continue;
      const head = k.slice(ROOM.length, i), p = val(v).split('|'), w = num(p[0], .2, 100), l = num(p[1], .2, 100), h = num(p[2], 1, 20), gap = num(p[3], 0, 500);
      if ([w, l, h, gap].includes(null) || (project && !head.toLowerCase().includes(project.toLowerCase()))) continue;
      const around = 2 * (w + l);
      out.push({ project: head, room: k.slice(i + 3), width: w, length: l, height: h, openings: gap, note: p.slice(4).join('|').trim(), area: r2(w * l), around: r2(around), walls: r2(Math.max(0, around * h - gap)), volume: r2(w * l * h) });
    }
    return out.sort((a, b) => (a.project + '\0' + a.room) < (b.project + '\0' + b.room) ? -1 : 1);
  }
  function roomText(rows) {
    const lines = [], sum = k => m2(rows.reduce((t, r) => t + r[k], 0)); let project = null;
    for (const r of rows) {
      if (r.project !== project) { project = r.project; lines.push((lines.length ? '\n' : '') + project); }
      lines.push(`${r.room}: ${m2(r.width)} × ${m2(r.length)} m, h ${m2(r.height)} — ${m2(r.area)} m², duvar ${m2(r.walls)} m²${r.note ? ` (${r.note})` : ''}`);
    }
    lines.push(`\nToplam ${rows.length} mekân: ${sum('area')} m² alan, ${sum('walls')} m² net duvar, ${sum('around')} m süpürgelik.`);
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
  // ── FRIDAY listens to herself: core/manner.py, same rules ──
  const HABITS = { label: 'you spoke in labels with colons or in lists; say it in a sentence', clipped: 'you spoke in clipped fragments; join them the way a person would',
    patron: "you said 'patron' more than once in a reply; once is enough", loud: 'you used exclamation marks or emoji; leave them out',
    tic: 'you keep opening replies the same way; open differently', offer: 'you end nearly every reply with an offer or a question; let some simply end' };
  const wordsOf = t => t.replace(/İ/g, 'i').replace(/I/g, 'ı').toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
  function habits(reply) {
    const out = new Set(), said = reply.trim().split(/[.!?]+(?:\s+|$)/).filter(s => s.trim()), n = re => (reply.match(re) || []).length;
    if (n(/(?:^|[.!?\n]\s*)\p{L}[\p{L}\p{N}_ ]{1,22}: \S/gu) >= 2 || n(/^\s*(?:[-•*]|\d+[.)])\s+\S/gm) >= 2) out.add('label');
    if (said.length >= 3 && said.reduce((t, s) => t + wordsOf(s).length, 0) / said.length <= 3) out.add('clipped');
    if (wordsOf(reply).filter(w => w === 'patron').length > 1) out.add('patron');
    if (/!|[\u{1F300}-\u{1FAFF}\u2600-\u27BF]/u.test(reply)) out.add('loud');
    if (/(?:ister misin|istersen[^.?!]*|yapayım mı|edeyim mi|bakayım mı|başka bir (?:şey|isteğin)[^.?!]*)\s*[.?!]?\s*$/i.test(reply.replace(/İ/g, 'i').trim())) out.add('offer');
    return out;
  }
  function review(replies) {
    const last = replies.filter(r => wordsOf(r).length >= 2).slice(-14); if (last.length < 6) return [];
    const count = Object.fromEntries(Object.keys(HABITS).map(k => [k, last.filter(r => habits(r).has(k)).length])), opens = last.map(r => wordsOf(r).slice(0, 2).join(' '));
    count.tic = Math.max(...opens.map(o => opens.filter(x => x === o).length));
    return Object.keys(HABITS).filter(k => count[k] >= Math.max(k === 'tic' ? 3 : 2, last.length * ({ offer: .6, tic: .35 }[k] || .2)));
  }
  // paint, floor and skirting for the measured rooms: core/survey.py materials, same sums
  function materials(rows, cover = 10, coats = 2, waste = 10) {
    const sum = k => rows.reduce((t, r) => t + r[k], 0), area = sum('area'), walls = sum('walls'), half = n => Math.ceil(n * 2 - 1e-9) / 2;
    return { walls, ceilings: area, wall_paint: half(walls * coats / cover), ceiling_paint: half(area * coats / cover), floor: Math.ceil(area * (1 + waste / 100) * 10 - 1e-6) / 10, skirting: Math.ceil(sum('around') * 1.05 - 1e-6) };
  }
  const RULE = 'Use this silently to shape what you say: the length, the tone, what you offer, what you leave out. Bring up at most one ' +
    'of these, only when it helps right now, in your own words; never read it out as a list, never mention that you were given it.';
  const api = { parseDay, left, sayDay, dues, dueWarning, planOf, siteKey, siteValue, siteRows, siteText, num, roomKey, roomValue, rooms, roomText, materials, habits, review, nowFacts, RULE };
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; return; }

  const F = root.FRIDAY; if (!F) return;
  const nowLocal = () => { const d = new Date(); return Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()); };
  F.prompt(() => {
    const said = F.transcript.length ? 0 : Math.max(0, ...(F.recent || []).filter(t => t.role === 'user').map(t => Date.parse(t.ts) || 0));
    return '[THE USER RIGHT NOW]\n' + nowFacts(F.memory, new Date(), { reminders: F.pendingRem(), lastSpoke: said }).map(x => '- ' + x).join('\n') + '\n' + RULE;
  });

  F.prompt(() => { const found = review((F.recent || []).filter(t => t.role !== 'user').map(t => String(t.text || '')));
    return found.length ? '[LISTEN TO YOURSELF — counted in your own last replies]\n' + found.map(k => `- ${HABITS[k]}.`).join('\n') + '\nChange this from the first reply on; do not mention it.' : ''; });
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
    if (!['list', 'plan', 'move', 'done', 'remove'].includes(act)) return 'add, list, plan, move, done ya da remove.';
    if (!items.length) return 'Kayıtlı bir teslim yok. Neyin ne gün biteceğini söylersen takip ederim.';
    if (act === 'list') { open('due'); return items.map(([n, d]) => `${n}: ${sayDay(d)} — ${left(d, today)}`).join('\n'); }
    const names = root.FridayTurkish.find(name, items.map(e => e[0])), hits = fold(name) ? items.filter(e => names.includes(e[0])) : items;
    if (!hits.length) return `Bu adla bir teslim bulamadım. Kayıtlı olanlar: ${items.map(e => e[0]).join(', ')}.`;
    if (hits.length > 1) return `Hangisi? ${hits.map(e => e[0]).join(', ')}.`;
    const [hit, day] = hits[0];
    if (act === 'move') {
      const by = parseInt(a.days, 10) || 0, to = parseDay(a.date) ?? (by && Math.abs(by) <= 1500 ? day + by * DAY : null);
      if (to == null) return `${hit} teslimi ${sayDay(day)}. Hangi güne alayım, ya da kaç gün kaydı?`;
      if (to < today) return `${sayDay(to)} geçmiş bir gün; ${hit} teslimi ${sayDay(day)} olarak kaldı.`;
      if (to === day) return `${hit} teslimi zaten ${sayDay(day)}.`;
      await put(DUE + hit, iso(to)); F.renderHud(); const gap = Math.round((to - day) / DAY);
      return `${hit} teslimi ${sayDay(day)} yerine ${sayDay(to)}: ${Math.abs(gap)} gün ${gap > 0 ? 'ertelendi' : 'öne alındı'}, ${left(to, today)}.`;
    }
    if (act === 'remove') { await drop(DUE + hit); F.renderHud(); return `${hit} teslimi (${sayDay(day)}) listeden çıktı.`; }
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
  async function surveyTool(a) {
    const act = String(a.action || 'list').toLowerCase(), room = word(a.room, 40), project = word(a.project, 50); let rows = rooms(F.memory);
    if (act === 'add') {
      if (!room) return 'Hangi mekânın ölçüsü?';
      const same = rows.filter(r => fold(r.room) === fold(room) && (!project || fold(r.project) === fold(project))), old = same.length === 1 ? same[0] : {};
      const [w, l, h] = [['width', .2, 100], ['length', .2, 100], ['height', 1, 20]].map(([k, lo, hi]) => num(a[k] ?? old[k], lo, hi));
      const missing = [['en', w], ['boy', l], ['tavan yüksekliği', h]].filter(x => x[1] == null).map(x => x[0]);
      if (missing.length) return `${room} için ${missing.join(', ')} kaç metre?`;
      const gap = num(a.openings || old.openings || 0, 0, 500); if (gap == null) return 'Kapı ve pencere alanı anlaşılmadı; metrekare olarak söyle.';
      const heads = new Set(rows.map(r => r.project)), head = old.project || project || (heads.size === 1 ? rows[0].project : '');
      await put(roomKey(head, old.room || room), roomValue(w, l, h, gap, a.note || old.note));
      return `${room} yazıldı: ${m2(w)} × ${m2(l)} m, h ${m2(h)}; ${m2(w * l)} m².`;
    }
    if (!['list', 'materials', 'excel', 'dxf', 'plan', 'remove'].includes(act)) return 'add, list, materials, excel, dxf, plan ya da remove.';
    if (project) rows = rows.filter(r => fold(r.project).includes(fold(project)));
    if (!rows.length) return 'Kayıtlı ölçü yok. Mekânı, enini, boyunu ve tavan yüksekliğini söyle; yazayım.';
    if (act === 'remove') { const hits = rows.filter(r => room && fold(r.room) === fold(room));
      if (hits.length !== 1) return `Hangisi? ${(hits.length ? hits : rows).map(r => r.project + ' / ' + r.room).join(', ')}.`;
      await drop(roomKey(hits[0].project, hits[0].room)); return `${hits[0].room} ölçüsü silindi.`; }
    if (act === 'list') { open('room'); return roomText(rows); }
    if (act === 'materials') {
      const some = room ? rows.filter(r => fold(r.room) === fold(room)) : rows; if (!some.length) return `'${room}' ölçülmemiş; ölçüsünü söylersen hesaplarım.`;
      const m = materials(some), bare = some.filter(r => !r.openings).map(r => r.room);
      return `${some.length === 1 ? some[0].room : some.length + ' mekân'} için malzeme:\nDuvar boyası: ${m2(m.walls)} m², 2 kat → ${m2(m.wall_paint)} litre\nTavan boyası: ${m2(m.ceilings)} m² → ${m2(m.ceiling_paint)} litre\n`
        + `Zemin kaplaması: %10 fireyle ${m2(m.floor)} m²\nSüpürgelik: %5 fireyle ${m.skirting} m (kapı boşlukları düşülmedi)\n1 litre boya tek katta 10 m² sayıldı.`
        + (bare.length ? `\n${bare.slice(0, 4).join(', ')} için kapı ve pencere alanı girilmemiş; duvar boyası bu yüzden fazla çıkar.` : '');
    }
    const heads = [...new Set(rows.map(r => r.project))]; if (heads.length > 1) return `Hangi proje? ${heads.join(', ')}.`;
    return await F.queueToPc({ excel: `${heads[0]} rölöve ölçülerinin metrajını Excel yap`, dxf: `${heads[0]} rölöve ölçülerini DXF yap`, plan: `${heads[0]} rölöve ölçülerinden plan çiz` }[act]);
  }
  const props = o => ({ type: 'OBJECT', properties: Object.fromEntries(Object.entries(o).map(([k, d]) => [k, { type: k === 'days' ? 'INTEGER' : ['width', 'length', 'height', 'openings'].includes(k) ? 'NUMBER' : 'STRING', description: d }])), required: ['action'] });
  F.tool({ name: 'deadlines', description: "Teslim ve son tarih takibi, bütün cihazlarda aynı liste: 'villa teslimi 30 Aralık' → add; 'neye kaç gün kaldı' → list; 'plan çıkar' → plan; 'bir hafta ertelendi' → move (days, öne alındıysa eksi; ya da date); 'villayı teslim ettim' → done; 'o iş iptal' → remove.",
    parameters: props({ action: 'add | list | plan | move | done | remove', name: 'neyin teslimi', date: "add / move: YYYY-MM-DD ('haftaya cuma' gibi sözü sen hesapla)", days: 'move: kaç gün' }) }, deadlineTool);
  F.tool({ name: 'site_diary', description: "Şantiye defteri: 'şantiye notu: …' → add; 'şantiyede ne oldu' → list; 'şantiye raporu / Word yap' → report (laptop yazar); 'son notu sil' → undo. Notta kullanıcının sözlerini koru.",
    parameters: props({ action: 'add | list | report | undo', text: 'add: not', kind: 'iş | sorun | karar | ölçü | teslimat', project: 'hangi proje', days: 'list/report: son kaç gün, varsayılan 7' }) }, siteTool);
  F.tool({ name: 'survey', description: "Rölöve / mekân ölçüleri: 'salon 4,20'ye 3,60, tavan 2,80' → add; 'toplam kaç metrekare' → list; 'boya, seramik ne kadar gider' → materials; 'metrajı Excel yap' → excel, 'DXF yap' → dxf, 'plan çiz' → plan (laptop yapar); remove. Söylenmeyen ölçüyü sor, uydurma.",
    parameters: props({ action: 'add | list | materials | excel | dxf | plan | remove', room: 'mekân', project: 'hangi yapı', width: 'en, m', length: 'boy, m', height: 'tavan, m', openings: 'kapı+pencere alanı, m²', note: 'kısa not' }) }, surveyTool);

  let shown = '', open = () => {};
  if (F.selftest || F.kind === 'watch') return;
  // the laptop warns while it is on; so does the device in the user's hand, once between them
  let lastSaid = 0;
  F.warnDue = async () => {
    const h = new Date().getHours();
    if (document.hidden || !F.owner || F.speaking || h < 8 || h >= 23 || Date.now() - lastSaid < 36e5 || !dueWarning(F.memory, nowLocal())) return false;
    await F.syncNow(); const hit = dueWarning(F.memory, nowLocal()); if (!hit) return false;      // another device may have said it
    lastSaid = Date.now(); await put(SAID + hit[0], String(hit[3]));
    const when = hit[3] === 0 ? 'bugün' : hit[3] === 1 ? 'yarın' : `${hit[3]} gün sonra`;
    F.toast(`${hit[1]} teslimi ${when}.`); F.tellBrain(`${hit[1]} teslimi ${when} (${sayDay(hit[2])}). Doğal bir cümleyle hatırlat, en fazla bir somut yardım öner.`);
    return true;
  };
  setTimeout(F.warnDue, 20000); setInterval(F.warnDue, 5 * 60000);
  F.css(`
    #s-plan .tabs{display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px;margin-bottom:14px}#s-plan .tabs .btn{padding-inline:6px}
    #s-plan .add.three{grid-template-columns:1fr 1fr 1fr}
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
    <div class="tabs"><button class="btn" type="button" data-tab="due">Teslimler</button><button class="btn" type="button" data-tab="site">Defter</button><button class="btn" type="button" data-tab="room">Ölçüler</button></div>
    <div data-pane="due"><div id="pl-due"></div><form class="add" id="pl-add"><div class="wide"><label for="pl-name">Neyin teslimi</label><input id="pl-name" maxlength="80" autocomplete="off"></div>
      <div><label for="pl-day">Gün</label><input id="pl-day" type="date"></div><div style="align-self:end"><button class="btn pri" type="submit" style="width:100%;min-height:46px">Ekle</button></div></form></div>
    <div data-pane="site"><form class="add" id="pl-note" style="margin-top:0"><div class="wide"><label for="pl-text">Not</label><textarea id="pl-text" maxlength="${TEXT_MAX}"></textarea></div>
      <div><label for="pl-kind">Tür</label><select id="pl-kind">${KINDS.map(k => `<option>${k}</option>`).join('')}</select></div><div><label for="pl-proj">Proje</label><input id="pl-proj" maxlength="60" autocomplete="off"></div>
      <div class="wide" style="margin-top:10px"><button class="btn pri" type="submit" style="width:100%;min-height:46px">Deftere yaz</button></div></form>
      <div class="log" id="pl-log"></div><div class="row"><button class="btn" id="pl-word" type="button">Word raporu (laptop)</button><button class="btn" id="pl-share" type="button">Paylaş</button></div></div>
    <div data-pane="room"><form class="add three" id="pl-room" style="margin-top:0"><div class="wide"><label for="pr-room">Mekân</label><input id="pr-room" maxlength="40" autocomplete="off" placeholder="Salon"></div>
      <div><label for="pr-w">En (m)</label><input id="pr-w" inputmode="decimal"></div><div><label for="pr-l">Boy (m)</label><input id="pr-l" inputmode="decimal"></div><div><label for="pr-h">Tavan (m)</label><input id="pr-h" inputmode="decimal" value="2,80"></div>
      <div class="wide"><label for="pr-proj">Proje</label><input id="pr-proj" maxlength="50" autocomplete="off"></div>
      <div class="wide" style="margin-top:10px"><button class="btn pri" type="submit" style="width:100%;min-height:46px">Ölçüyü yaz</button></div></form>
      <div class="log" id="pr-log"></div><div class="row"><button class="btn" data-pc="excel" type="button">Metraj Excel</button><button class="btn" data-pc="dxf" type="button">DXF</button><button class="btn" data-pc="plan" type="button">Plan çiz</button></div></div>`;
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
  function drawRoom() { const rows = rooms(F.memory); $('pr-log').textContent = rows.length ? roomText(rows) : 'Henüz ölçü yok.'; }
  $('pl-room').onsubmit = async e => { e.preventDefault(); const t = await surveyTool({ action: 'add', room: $('pr-room').value, project: $('pr-proj').value, width: $('pr-w').value, length: $('pr-l').value, height: $('pr-h').value });
    F.toast(t); if (t.includes(' yazıldı: ')) { for (const id of ['pr-room', 'pr-w', 'pr-l']) $(id).value = ''; $('pr-room').focus(); } drawRoom(); };
  sheet.querySelectorAll('[data-pc]').forEach(b => { b.onclick = async () => F.toast(await surveyTool({ action: b.dataset.pc, project: $('pr-proj').value })); });
  $('pl-add').onsubmit = async e => { e.preventDefault(); const t = await deadlineTool({ action: 'add', name: $('pl-name').value, date: $('pl-day').value }); F.toast(t); if (t.startsWith('Yazıldı')) { $('pl-name').value = ''; $('pl-day').value = ''; } drawDue(); };
  $('pl-note').onsubmit = async e => { e.preventDefault(); const t = await siteTool({ action: 'add', text: $('pl-text').value, kind: $('pl-kind').value, project: $('pl-proj').value }); F.toast(t); if (t.startsWith('Şantiye defterine')) $('pl-text').value = ''; drawSite(); };
  $('pl-word').onclick = async () => F.toast(await siteTool({ action: 'report' }));
  $('pl-share').onclick = async () => { const text = siteText(siteRows(F.memory, '', iso(nowLocal() - 6 * DAY))); if (!text) return F.toast('Paylaşacak not yok.');
    try { if (navigator.share) await navigator.share({ title: 'Şantiye defteri', text }); else { await navigator.clipboard.writeText(text); F.toast('Kopyalandı.'); } } catch (e) { if (e.name !== 'AbortError') F.toast('Paylaşılamadı.'); } };
  function tab(name) {
    sheet.querySelectorAll('[data-tab]').forEach(b => b.classList.toggle('pri', b.dataset.tab === name));
    sheet.querySelectorAll('[data-pane]').forEach(p => { p.hidden = p.dataset.pane !== name; });
    ({ site: drawSite, room: drawRoom }[name] || drawDue)();
  }
  sheet.querySelectorAll('[data-tab]').forEach(b => { b.onclick = () => tab(b.dataset.tab); });
  open = name => { F.openSheet('s-plan'); tab(name); };
  const chip = $('t-plan'); if (chip) chip.onclick = async () => { open('due'); await F.syncNow(); if (!sheet.hidden && !sheet.contains(document.activeElement)) tab(sheet.querySelector('[data-pane]:not([hidden])').dataset.pane); };
})(typeof window !== 'undefined' ? window : globalThis);

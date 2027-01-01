/* FRIDAY — how people say days, clocks and amounts in Turkish, for every tool of the page.
 * "haftaya cuma", "sabah dokuz buçuk", "iki bin", "yarım saat", "320 cm": the brain sometimes passes the words on as they
 * were said. The same reading as core/turkish.py; tests/test_turkish_reading.py compares the two. null = not certain: ask.
 */
(function (root) {
  'use strict';
  const MONTHS = ['ocak', 'subat', 'mart', 'nisan', 'mayis', 'haziran', 'temmuz', 'agustos', 'eylul', 'ekim', 'kasim', 'aralik'];
  const DAYS = ['pazartesi', 'sali', 'carsamba', 'persembe', 'cuma', 'cumartesi', 'pazar'];
  const ONES = { sifir: 0, bir: 1, iki: 2, uc: 3, dort: 4, bes: 5, alti: 6, yedi: 7, sekiz: 8, dokuz: 9 };
  const TENS = { on: 10, yirmi: 20, otuz: 30, kirk: 40, elli: 50, altmis: 60, yetmis: 70, seksen: 80, doksan: 90 };
  const BIG = { bin: 1e3, milyon: 1e6, milyar: 1e9 };
  const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
  const p2 = n => String(n).padStart(2, '0'), mod = (a, n) => ((a % n) + n) % n;
  const fold = s => String(s ?? '').replace(/İ/g, 'i').replace(/I/g, 'ı').toLowerCase().replace(/ı/g, 'i').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').split(/\s+/).filter(Boolean).join(' ');

  function digits(t) {
    if (/^-?\d{1,3}(\.\d{3})+(,\d+)?$/.test(t)) return parseFloat(t.replace(/\./g, '').replace(',', '.'));
    if (/^-?[1-9]\d{0,2},\d{3}$/.test(t)) return null;
    return /^-?\d+([.,]\d+)?$/.test(t) ? parseFloat(t.replace(',', '.')) : null;
  }
  const JOINED = '(?:sifir|bir|iki|uc|dort|bes|alti|yedi|sekiz|dokuz|onbir|on|yirmi|otuz|kirk|elli|altmis|yetmis|seksen|doksan|yuz|bin|milyon|milyar|bucuk)';
  /** "sekizyuzelli" and "5bin" are written together as often as apart. */
  const apart = t => t.replace(/(\d)(?=(?:bin|milyon|milyar|bucuk)\b)/g, '$1 ').split(' ').filter(Boolean)
    .map(w => w.length > 3 && new RegExp(`^${JOINED}+$`).test(w) ? w.match(new RegExp(JOINED, 'g')).join(' ').replace(/onbir/g, 'on bir') : w).join(' ');
  function words(t) {
    let total = 0, part = 0, seen = false, half = false; const w = apart(t).replace(/^yarim (?=milyon|milyar)/, '0,5 ').split(' ').filter(Boolean);
    for (let i = 0; i < w.length; i++) {
      if (half) return null;
      const n = digits(w[i]);
      if (n !== null) { if (part) return null; part = n; }
      else if (has(ONES, w[i])) { if (part % 10) return null; part += ONES[w[i]]; }
      else if (has(TENS, w[i])) { if (part % 100) return null; part += TENS[w[i]]; }
      else if (w[i] === 'yuz') { if (part >= 10) return null; part = (part || 1) * 100; }
      else if (has(BIG, w[i])) { total += (part || 1) * BIG[w[i]]; part = 0; }
      else if (w[i] === 'bucuk' && seen) { if (has(BIG, w[i + 1] || '') && part && part < 1000) part += 0.5; else half = true; }
      else return null;
      seen = true;
    }
    if (!seen || (half && !part && total)) return null;
    return total + part + (half ? 0.5 : 0);
  }
  function number(text) {
    if (typeof text === 'number') return Number.isFinite(text) ? text : null;
    if (typeof text !== 'string') return null;
    const t = fold(text).replace(/^(?:%\s*|yuzde\s+)|\s*%$/g, '').trim();
    if (t === 'yarim' && !text.trim().startsWith('%')) return 0.5;
    if (['yarim', 'yari', 'yarisi'].includes(t)) return null;
    let m;
    if ((m = /^eksi (.+)$/.exec(t))) { const n = number(m[1]); return n !== null ? -n : null; }
    if ((m = /^(.+) (?:virgul|nokta) ((?:sifir )*)(.+)$/.exec(t))) {      // "uc virgul bes" 3.5, "bir nokta sifir bes" 1.05
      const whole = number(m[1]), rest = number(m[3]);
      return Number.isInteger(whole) && Number.isInteger(rest) && whole >= 0 && rest >= 0 && rest < 1000 ? parseFloat(`${whole}.${'0'.repeat((m[2].match(/sifir/g) || []).length)}${rest}`) : null;
    }
    const d = digits(t); return d !== null ? d : words(t);
  }
  const TOP = /\b(?:sonuna(?: kadar)?|maksimum\w*|max|full?\w*|tam gu[cç]\w*|en (?:yukse[kg]|ust|son|fazla|cok)\w*)\b/, NO_AMOUNT = ['parca', 'tik', 'kademe', 'seviye', 'kat', 'sey', 'miktar', 'az', 'iki', 'nebze'];
  const VAGUE = ['biraz', 'azicik', 'biraz daha', 'az', 'az biraz', 'hafif', 'hafifce', 'bir tik', 'bir parca', 'bir kademe', 'a bit', 'a little'];
  /** How far something is turned: "yüzde otuz beşe" → [35, true], "on" → [10, false], "sonuna kadar" → [100, true]; true: it is to go there. */
  function level(text) {
    const t = fold(text).replace(/\byuzde\b|%/g, ' '), w = t.split(/\s+/).filter(Boolean);
    if (w.some(x => ['yari', 'yarisi', 'yarisina', 'yariya', 'yarida'].includes(x))) return [50, true];
    if (TOP.test(t)) return [100, true];
    for (let size = Math.min(4, w.length); size > 0; size--) for (let i = 0; i + size <= w.length; i++) {
      const said = w.slice(i, i + size).join(' '); let n = number(said), to = false;
      if (n === null) for (const end of [/['’]?y?[ae]$/, /['’]?[dt][ae]$/]) { const bare = said.replace(end, '').replace(/dord$/, 'dort'); if (n === null && bare !== said) n = number(bare); to = true; }
      if (n !== null && !(['bir', 'iki', 'uc'].includes(said) && NO_AMOUNT.includes(w[i + size]))) return [Math.round(n), to];
    }
    return null;
  }
  const NTH = ['birinci', 'ikinci', 'ucuncu', 'dorduncu', 'besinci', 'altinci', 'yedinci', 'sekizinci', 'dokuzuncu', 'onuncu'];
  /** Which one in a list: "ikinci", "3.", "5'inci", "sonuncu" (with the list's length); null: no place was said. */
  function nth(text, count = 0) {
    const t = fold(text).replace(/['’]/g, '').replace(/\s+(?:sirada\w*|madde\w*|numara\w*|olan\w*|kural\w*|resim|resmi|not\w*|hatirlatma\w*)$/, '');
    const m = /^(\d{1,3})\s*(?:\.|inci|nci|uncu|ncu|numara\w*)?(?:si|sini|yi|yu|i|u)?$/.exec(t);
    if (m) return +m[1];
    const i = NTH.findIndex(w => t === w || (t.startsWith(w) && t.length - w.length <= 5 && !t.includes(' '))); if (i >= 0) return i + 1;
    if (['ilk', 'ilki', 'ilkini', 'bastaki'].includes(t)) return 1;
    return /^son(?:uncu(?:su|sunu|yu)?|daki(?:ni)?)?$/.test(t) ? count || null : null;
  }
  const TIME = { saniye: 1, sn: 1, dakika: 60, dk: 60, saat: 3600, sa: 3600, gun: 86400, hafta: 604800 };
  const LEN = { mm: .001, milim: .001, milimetre: .001, cm: .01, santim: .01, santimetre: .01, m: 1, metre: 1, mt: 1, km: 1000, kilometre: 1000 };
  function measured(text, units) {
    const t = fold(String(text).replace(/'/g, ' ')).replace(/(\d)([a-z])/g, '$1 $2'); let out = 0, said = [], any = false, last = 0;
    for (const full of t.split(' ')) {
      const w = full.replace(/(\w{2})l[iu][kg](?:[iu](?:n[ae])?|[ae]|t[ae]n?)?$/, '$1');                      // "on dakikalık", "bir saatliğine"
      let base = has(units, w) ? w : null;
      if (!base) for (const n of [2, 3, 4]) if (w.length > n + 1 && has(units, w.slice(0, -n))) { base = w.slice(0, -n); break; }
      if (!base) { said.push(w); continue; }
      const s = said.join(' '), n = !s ? null : s === 'yarim' ? .5 : s === 'ceyrek' ? .25 : number(s);
      if (n === null) return null;
      out += n * units[base]; said = []; any = true; last = units[base];
    }
    const n = any && said.length ? number(said.join(' ')) : null;
    if (n !== null && Number.isInteger(n)) {
      if (units === LEN && last === 1 && n >= 10 && n <= 99) return out + n / 100;                 // "iki metre seksen" is 2,80
      if (units === TIME && last === 3600 && n >= 1 && n <= 59) return out + n * 60;               // "bir saat yirmi"
    }
    return any && !said.length ? out : null;
  }
  const duration = t => measured(t, TIME), metres = t => measured(t, LEN);

  // A day is kept as UTC milliseconds, so summer time never shifts it.
  const DAY = 864e5, utc = (y, m, d) => { const t = Date.UTC(y, m - 1, d), x = new Date(t); return x.getUTCMonth() === m - 1 && x.getUTCDate() === d ? t : null; };
  const iso = t => { const d = new Date(t); return `${d.getUTCFullYear()}-${p2(d.getUTCMonth() + 1)}-${p2(d.getUTCDate())}`; };
  const parts = t => { const d = new Date(t); return [d.getUTCFullYear(), d.getUTCMonth() + 1, d.getUTCDate(), (d.getUTCDay() + 6) % 7]; };
  const here = () => { const n = new Date(); return Date.UTC(n.getFullYear(), n.getMonth(), n.getDate()); };
  function coming(month, d, today, past) {
    for (let i = 0; i < 9; i++) { const g = utc(parts(today)[0] + (past ? -i : i), month, d); if (g !== null && (past ? g <= today : g >= today)) return g; }
    return null;
  }
  function monthAhead(today, n, d) { const [y, m] = parts(today), k = m - 1 + n; return utc(y + Math.floor(k / 12), mod(k, 12) + 1, d); }
  const MN = MONTHS.join('|'), DN = [...DAYS].sort((a, b) => b.length - a.length).join('|');
  // The feasts follow the moon; the same table as FEASTS in core/workdays.py (tests/test_turkish.py compares them).
  const FEASTS = { 2024: [[4, 10], [6, 16]], 2025: [[3, 30], [6, 6]], 2026: [[3, 20], [5, 27]], 2027: [[3, 9], [5, 16]], 2028: [[2, 26], [5, 5]], 2029: [[2, 14], [4, 24]], 2030: [[2, 4], [4, 13]], 2031: [[1, 24], [4, 2]], 2032: [[1, 14], [3, 22]] };
  const ENDING = '(?:s?[iu](?:n(?:d[ae](?:n|ki)?|[aeiu])?)?|y?[aeiu]|[dt][ae]n?|[iu]?nc[iu](?:s[iu](?:n(?:d[ae]|[ae])?)?)?)?', WE = '(?:ye|ya|a|e|yi|i|si|nin|in|un|dan|den|daki|deki|ki)?', ORDER = ['ilk', 'ikinci', 'ucuncu', 'dorduncu', 'besinci'];
  const NAMED = { cumhuriyet: '29 ekim', zafer: '30 agustos', cocuk: '23 nisan', genclik: '19 mayis', isci: '1 mayis' };
  /** "15", "besinde", "on besi" (folded): the day of a month. */
  function whichDay(said) {
    const m = new RegExp(`^(.+?)${ENDING}$`).exec(said); if (!m) return null;
    for (let cut = said.length; cut >= m[1].length; cut--) {
      const n = number(said.slice(0, cut).replace(/dord$/, 'dort'));
      if (n !== null && new RegExp(`^${ENDING}$`).test(said.slice(cut))) return Number.isInteger(n) && n >= 1 && n <= 31 ? n : null;
    }
    return null;
  }
  const pickDay = (days, today, past) => { const d = days.filter(x => x !== null && (past ? x <= today : x >= today)); return d.length ? (past ? Math.max : Math.min)(...d) : null; };
  function feast(t, today, past) {
    let name = null, tail = '', m;
    if ((m = /^(?:(ramazan|seker|kurban) )?(?:bayram(?:i|in)? )?arife(?:si)?(?:nde|ne|de|ye)?$/.exec(t))) { name = m[1] || null; tail = 'arife'; }
    else if ((m = /^(?:([a-z]+) )?bayram(?:inin|indan|inda|ina|in|i|dan|da|a)?(?: ([a-z0-9 ]+))?$/.exec(t))) {
      name = m[1] || null; tail = m[2] || '';
      if (name && has(NAMED, name)) return tail ? null : NAMED[name];
      if (![null, 'ramazan', 'seker', 'kurban'].includes(name)) return null;
    } else return null;
    const after = /^sonra(?:si|sinda|sina|ki|ya)?$/.test(tail);
    let n = tail === 'arife' ? -1 : !tail ? 0 : after ? null : ['birinci', 'ikinci', 'ucuncu', 'dorduncu'].indexOf(tail === 'ilk' ? 'birinci' : tail);
    if (n === -1 && tail !== 'arife') n = null;
    if (n === null && !after) return null;
    const out = [], y0 = parts(today)[0];
    for (let y = y0 - 1; y < y0 + 3; y++) (FEASTS[y] || []).forEach(([mo, d], i) => {
      const length = [3, 4][i];
      if ([['ramazan', 'seker', null], ['kurban', null]][i].includes(name) && (n || 0) < length) out.push(utc(y, mo, d) + (after ? length : n) * DAY);
    });
    return pickDay(out, today, past);
  }
  /** What people say besides the forms day() reads itself: a date, or the same day in one of those forms. The same as _said_day in core/turkish.py. */
  function saidDay(was, today, past) {
    let t = was.replace(/\b(ocag|aralig)(?=(?:a|i|in)\b)/g, w => w.slice(0, -1) + 'k').replace(new RegExp(`\\b(${MN}) ayi(?:nin|nda|na|n)?\\b`, 'g'), '$1')
      .replace(/\byil ?basi(?:nda|na|ni)?\b/g, 'yilbasi').replace(/\bsonu(?:nda|na|ni|nu)\b/g, 'sonu'), m;
    const fixed = { 'yarindan sonra': 'obur gun', 'yarindan sonraki gun': 'obur gun', 'yarindan sonraki': 'obur gun', 'seneye bugun': '1 yil sonra', 'yil sonu': '31 aralik', 'bu yil sonu': '31 aralik', 'yilin son': '31 aralik', yilbasi: '1 ocak',
      sevgililer: '14 subat', kadinlar: '8 mart', 'dunya kadinlar': '8 mart', anneler: 'mayisin ikinci pazari', babalar: 'haziranin ucuncu pazari', ogretmenler: '24 kasim' };
    if (has(fixed, t)) return fixed[t];
    if (t !== was) return t;
    if ((m = /^(.+) (gun|hafta|ay)(?:e|ya|a)$/.exec(t))) return number(m[1]) !== null ? `${m[1]} ${m[2]} sonra` : null;
    if ((m = new RegExp(`^(.+) hafta sonra(?:ki)? (${DN})(?:ye|ya|a|e|yi|i|si)?$`).exec(t))) {
      const n = number(m[1]); return n !== null && Number.isInteger(n) && n > 0 && n <= 500 ? today + (7 * n + DAYS.indexOf(m[2]) - parts(today)[3]) * DAY : null;
    }
    if ((m = new RegExp(`^ilk (${DN})(?:ye|ya|a|e|yi|i|si)?$`).exec(t))) return m[1];
    const [y0, m0] = parts(today), month = i => (past ? [-1, 0] : [0, 1]).map(k => [y0 + k, i]);
    if ((m = new RegExp(`^(${MN})(?:in|un)? ilk$`).exec(t))) return `1 ${m[1]}`;                    // "martin ilk gunu"
    if ((m = new RegExp(`^(${MN})(?:in|un)? sonu?$`).exec(t))) { const i = MONTHS.indexOf(m[1]) + 1; return pickDay(month(i).map(([y]) => utc(y + Math.floor(i / 12), i % 12 + 1, 1) - DAY), today, past); }
    if ((m = new RegExp(`^(?:(${MN})(?:in|un)?|(bu |gelecek |onumuzdeki )?ayin) (ilk|birinci|ikinci|ucuncu|dorduncu|besinci|son) (${DN})(?:si|i)?(?:nde|nda|ne|na|ni)?$`).exec(t))) {
      const k = y0 * 12 + m0 - 1 + (m[2] && m[2] !== 'bu ' ? 1 : 0), where = m[1] ? month(MONTHS.indexOf(m[1]) + 1) : (m[2] || past ? [k] : [k, k + 1]).map(j => [Math.floor(j / 12), j % 12 + 1]);
      return pickDay(where.map(([y, mo]) => {
        const hits = []; for (let i = 1; i < 32; i++) { const d = utc(y, mo, i); if (d !== null && DAYS[parts(d)[3]] === m[4]) hits.push(d); }
        const i = m[3] === 'son' ? hits.length - 1 : m[3] === 'birinci' ? 0 : ORDER.indexOf(m[3]); return i < hits.length ? hits[i] : null;
      }), today, past);
    }
    let n;
    if ((m = new RegExp(`^(${MN})(?:in|un)? (.+?)(?: (\\d{4}))?$`).exec(t))) return (n = whichDay(m[2])) ? `${n} ${m[1]}${m[3] ? ' ' + m[3] : ''}` : null;
    if ((m = new RegExp(`^([a-z ]+?) ((?:${MN}).*)$`).exec(t))) return (n = whichDay(m[1])) && number(m[1]) !== null ? `${n} ${m[2]}` : null;
    if ((m = /^((?:bu |gelecek |onumuzdeki )?ayin) (.+)$/.exec(t))) return (n = whichDay(m[2])) ? `${m[1]} ${n}` : null;
    return feast(t, today, past);
  }
  /** "yirmi mart iki bin on yedi" → "yirmi mart 2017". */
  function withYear(t) {
    const m = new RegExp(`^(.*\\b(?:${MN})[a-z]*\\b.*?) ((?:iki bin|bin (?:dokuz|sekiz) yuz)\\b.*)$`).exec(t);
    for (let cut = 0; m && cut < 5; cut++) {
      const end = m[2].length - cut, n = number(m[2].slice(0, end));
      if (n !== null && Number.isInteger(n) && n >= 1800 && n <= 2100 && /^(?:y?[aeiu]|[dt][ae](?:n|ki)?)?$/.test(m[2].slice(end))) return `${m[1]} ${n}`;
    }
    return null;
  }
  /** A day said twice ("yirmi dördü salı", "bugün beş mart") is that day when both agree. A number with its ending alone is a day of the month. */
  function beside(t, today, past) {
    let m, got, n;
    if ((m = new RegExp(`^(.+) (${DN})${WE}$`).exec(t))) { got = day(/^\d+$/.test(m[1]) ? `ayin ${m[1]}` : m[1], today, past); return got !== null && DAYS[parts(got)[3]] === m[2] ? got : null; }
    if ((m = /^(bugun|yarin|dun) (.+)$/.exec(t))) {
      got = day(m[1], today); const other = day(m[2], today, past) ?? day(m[2], today, !past);
      return got === other || (DAYS.includes(m[2]) && DAYS[parts(got)[3]] === m[2]) ? got : null;
    }
    if ((m = new RegExp(`^(?:(bu|gelecek|onumuzdeki) (?:yil|sene) (.*\\b(?:${MN})\\b.*)|seneye (.*\\b(?:${MN})\\b.*))$`).exec(t))) {
      got = day(m[2] || m[3], today, past); return got !== null ? utc(parts(today)[0] + (m[1] === 'bu' ? 0 : 1), parts(got)[1], parts(got)[2]) : null;
    }
    if ((m = /^(bu|gelecek|onumuzdeki) ay (.+)$/.exec(t))) return day(`${m[1]} ayin ${m[2]}`, today, past);
    if (number(t) === null && /^(?:\S+ \S+?s?[iu]|(?:\S+ )?\S+?s?[iu]n(?:d[ae](?:n|ki)?|[ae]))$/.test(t) && (n = whichDay(t))) return day(`ayin ${n}`, today, past);
    return null;
  }
  function day(text, today = here(), past = false) {
    const own = /^(\d{1,2})['’]?(?:s?[iu]|s?[iu]n(?:d[ae](?:n|ki)?|[ae]))$/.exec(fold(text)); if (own) return day(`ayin ${own[1]}`, today, past);
    let t = fold(text).replace(/(\d)['’][a-z]{1,6}\b/g, '$1').replace(/['’](?:i|si|u|un|in|nin|unun|sinin|e|a|ye|ya|de|da|te|ta|den|dan|ine|una|daki|deki|taki|teki)\b/g, '').replace(/^[ .]+|[ .]+$/g, '')
      .replace(/\byarin(?:ki|in|i|a|dan(?! sonra))\b/g, 'yarin').replace(/\bdun(?:ku|ki|un|u|e|den)\b/g, 'dun').replace(/\bbugun(?:ku|ki|un|u|e|den)\b/g, 'bugun').replace(/^(?:bundan|bugun(?:den)?|su andan|simdiden)(?: itibaren| baslayarak)? (?=.+ (?:sonra|sonraki|sonrasi)\w*$)/, '').replace(/\b(ertesi|obur|onceki|evvelsi) gun(?:un|e|ku|u|den)\b/g, '$1 gun');
    t = t.replace(/\b(?:gunu|gunune|gunude|gununde|gununu|gununun|gunundeki|gunku|gunki|tarihinde|tarihi|tarihine|icin|kadar)\b/g, ' ').split(/\s+/).filter(Boolean).join(' ');
    if (/^bu (?:sabah|ogle|oglen|ogleden sonra|aksam|gece)$/.test(t)) return today;
    t = t.replace(/(\w) (?:sabahi?|ogleden sonra|oglen|ogle|aksami?|gecesi|gece)$/, '$1');
    let m;
    if ((m = /^(\d{4})-(\d{1,2})-(\d{1,2})(?:$|[t ])/.exec(t))) return utc(+m[1], +m[2], +m[3]);
    if ((m = /^(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})$/.exec(t))) return utc(+m[3] < 100 ? +m[3] + 2000 : +m[3], +m[2], +m[1]);
    if ((m = /^(\d{1,2})[./](\d{1,2})$/.exec(t))) return coming(+m[2], +m[1], today, past);
    const near = { 'evvelsi gun': -2, 'onceki gun': -2, dun: -1, bugun: 0, 'obur gun': 2, 'ertesi gun': 2, yarin: 1 };
    if (has(near, t)) return today + near[t] * DAY;
    if ((m = /^(.+?) (gun|hafta|ay|yil) (sonra|sonraya|sonrasi|sonrasina|sonraki|once|onceki|icinde)$/.exec(t))) {
      let n = number(m[1]); if (n === null || !Number.isInteger(n) || n > 3000) return null;
      if (m[3].startsWith('once')) n = -n;
      if (m[2] === 'gun' || m[2] === 'hafta') return today + n * (m[2] === 'hafta' ? 7 : 1) * DAY;
      if (m[2] === 'yil') n *= 12;
      for (let d = parts(today)[2]; d > 27; d--) { const g = monthAhead(today, n, d); if (g !== null) return g; }
      return monthAhead(today, n, parts(today)[2]);
    }
    if (t === 'haftaya' || t === 'haftaya bugun') return today + 7 * DAY;
    if (['ay sonu', 'ayin sonu', 'bu ay sonu', 'ay sonuna'].includes(t)) return monthAhead(today, 1, 1) - DAY;
    if ((m = /^(bu |gelecek |onumuzdeki )?ayin (ilk|son)$/.exec(t))) {
      const first = monthAhead(today, (m[1] && m[1] !== 'bu ' ? 1 : 0) + (m[2] === 'son' || (!m[1] && !past && parts(today)[2] > 1) ? 1 : 0), 1);
      return m[2] === 'son' ? first - DAY : first;
    }
    const E = '(?:i|si|u|sinde|inde|unda|una|ine|sine)?';
    if ((m = new RegExp(`^(bu )?ayin (\\d{1,2})${E}$`).exec(t))) return past || m[1] || +m[2] >= parts(today)[2] ? utc(parts(today)[0], parts(today)[1], +m[2]) : monthAhead(today, 1, +m[2]);
    if ((m = new RegExp(`^(?:gelecek|onumuzdeki) ayin (\\d{1,2})${E}$`).exec(t))) return monthAhead(today, 1, +m[1]);
    if ((m = new RegExp(`^(\\d{1,2}) (${MN})(?:a|e|u|i|in|un|ta|da|de|te|tan|dan|den|ten|taki|daki|deki|teki|[iu]n(?:d)?[ae])?(?: (\\d{4}))?(?: (${DN}))?$`).exec(t))) {
      const mo = MONTHS.indexOf(m[2]) + 1, got = m[3] ? utc(+m[3], mo, +m[1]) : coming(mo, +m[1], today, past);
      return got !== null && m[4] && DAYS[parts(got)[3]] !== m[4] ? null : got;
    }
    if ((m = new RegExp(`^(?:(bu|haftaya|gelecek|onumuzdeki|gelecek hafta|onumuzdeki hafta|bu hafta|gecen|gecen hafta|gectigimiz) )?(${DN})${WE}$`).exec(t))) {
      const how = m[1] || '', want = DAYS.indexOf(m[2]), wd = parts(today)[3], monday = today - wd * DAY;
      if (['haftaya', 'gelecek hafta', 'onumuzdeki hafta'].includes(how)) return monday + (7 + want) * DAY;
      if (how === 'gecen hafta') return monday + (want - 7) * DAY;
      if (how === 'gecen' || how === 'gectigimiz' || (past && how !== 'bu hafta')) return today - (mod(wd - want, 7) || (past && ['', 'bu'].includes(how) ? 0 : 7)) * DAY;
      if (how === 'bu hafta') return monday + want * DAY;
      return today + (mod(want - wd, 7) || (how === 'bu' ? 0 : 7)) * DAY;
    }
    const said = withYear(t); if (said) return day(said, today, past);
    const got = saidDay(t, today, past);
    return (typeof got === 'string' ? (got === t ? null : day(got, today, past)) : got) ?? beside(t, today, past);
  }
  const PARTS = { 'ogleden sonra': 'pm', 'ogleden sonraki': 'pm', 'aksam uzeri': 'pm', aksamuzeri: 'pm', 'ogleden once': 'am', aksamustu: 'pm', sabahleyin: 'am', ogleyin: 'noon', ikindi: 'pm', sabaha: 'am', sabah: 'am', aksam: 'eve', oglen: 'noon', ogle: 'noon', gece: 'night' };
  function hourWord(w) {
    for (let cut = 0; cut < 4 && cut < w.length; cut++) { const n = number(w.slice(0, w.length - cut).trim()); if (n !== null && Number.isInteger(n) && n >= 0 && n <= 24) return n; }
    return w === 'dorde' || w === 'dordu' ? 4 : null;
  }
  /** Without what does not change the time: "pazar akşamı 8'de" is "pazar akşam 8'de", "yarın 10 gibi" is "yarın 10". The same rules as _tidy in core/turkish.py. */
  const tidy = t => t.replace(/\b(sabah|aksam)(?:in|ina|inda|i|a dogru|a karsi)\b/g, '$1').replace(/\bgece(?:sinde|sine|si|nin)\b(?! yarisi)/g, 'gece')
    .replace(/\bogle(?:nde|ni|ne|si|sinde)\b/g, 'ogle').replace(/\b(?:gibi|civari|civarinda|sularinda|suralarinda|tam|erkenden)\b/g, ' ')
    .replace(/\b(on|yirmi|otuz|kirk|elli)(?=(?:bir|iki|uc|dort|bes|alti|yedi|sekiz|dokuz)(?:da|de|ta|te|e|a|i|u|yi|ye)?\b)/g, '$1 ')
    .replace(/\byilbasi (?:aksam|gece)\b/g, '31 aralik gece').replace(/\byilbasi(?: gunu)?\b/g, '1 ocak').replace(/\bayin (\d{1,2})['’]?[a-z]+\b/g, 'ayin $1')
    .split(/\s+/).filter(Boolean).join(' ');
  function clock(text) {
    let t = tidy(fold(text)).replace(/['’][a-z]+/g, '')
      .replace(/^[ .]+|[ .]+$/g, '').replace(/^o\.? ?s\.? (?=\S)/, 'ogleden sonra ').replace(/^o\.? ?o\.? (?=\S)/, 'ogleden once ').replace(/([a-z]) (?:da|de|ta|te)$/, '$1').replace(/\b(kala|gece)(?:ye|ya)$/, '$1');
    if (['ona', 'onu', 'onun', 'ondan', 'bire', 'biri', 'birden', 'birinden'].includes(t)) return null;               // "onu iptal et": nobody's clock
    const noon = /^(saat |oglen |ogle |ogleyin |gece )*yarim(?:da|a|dan|i)?$/.exec(t); if (noon) return t.includes('gece') ? '00:30' : noon[1] ? '12:30' : null;
    t = t.replace(/^saat\s+/, '');      // a day in front of it is not dropped: "yarın 9" is not "9"
    if (['ogle', 'oglen', 'ogleyin'].includes(t)) return '12:00';
    if (/^gece ?yarisi(?:ni|na|nda|ndan)?$/.test(t)) return '00:00';
    let part = '', m;
    for (const w of Object.keys(PARTS).sort((a, b) => b.length - a.length)) {
      if (t.startsWith(w + ' ')) { part = PARTS[w]; t = t.slice(w.length).trim(); break; }
      if (w !== 'gece' && t.endsWith(' ' + w)) { part = PARTS[w]; t = t.slice(0, -w.length).trim(); break; }      // "saat 8 akşam"
    }
    t = t.replace(/^saat\s+/, '').replace(/ nokta /g, ' ');          // "on dört nokta otuz"
    t = apart(t);
    if (/^(?:.+ )?besinde(?:ki)?$/.test(t)) t = t.replace(/inde(?:ki)?$/, '');      // "sabahın beşinde": the s is its own, not the ending's
    if (number(t) === null && (m = /(?:s?[iu]n(?:d[ae](?:ki)?|[ae])|s[iu]|y?[aeiu]|[dt][ae]n)$/.exec(t))) {            // "altıya", "dokuzu", "dört buçuğa", "on iki otuza"
      const bare = t.slice(0, m.index).replace(/bucug$/, 'bucuk').replace(/dord$/, 'dort'); if (number(bare) !== null || number(bare.split(' ').pop()) !== null) t = bare;
    }
    if (number(t) === null) t = t.replace(/([a-z]{2})(?:da|de|ta|te)(?:ki(?:ni|nin)?)?$/, '$1');      // "dokuzda", "sekiz buçuktaki"
    let h = null, mi = 0; const w = t.split(' ');
    const two = (from, to, step, hi, bad) => { for (let c = from; c !== to; c += step) { const a = number(w.slice(0, c).join(' ')), b = number(w.slice(c).join(' ')); if (a !== null && b !== null && Number.isInteger(a) && a >= 0 && a <= hi && Number.isInteger(b) && b >= 10 && b < 60) { h = a; mi = b; return true; } } return !bad; };
    if ((m = /^(\d{1,2})(?:[:.](\d{2})(?::\d{2})?)?$/.exec(t))) { h = +m[1]; mi = +(m[2] || 0); }
    else if ((m = /^((?:on |yirmi )?\S+) (ceyrek|yarim|\S+(?: \S+)?) (gece|geciyor|gecerken|var|kala)$/.exec(t))) {
      const base = hourWord(m[1]), off = m[2] === 'ceyrek' ? 15 : number(m[2]); if (base === null || off === null || !(off > 0 && off < 60)) return null;
      const total = mod(base * 60 + (m[3].startsWith('gec') ? off : -off), 1440); h = Math.floor(total / 60); mi = total % 60;
    } else {
      const n = number(t);
      if (n === null) { if (!two(1, w.length, 1, 24, true)) return null; }
      else { if (n * 2 !== Math.floor(n * 2)) return null; h = Math.floor(n); mi = n % 1 ? 30 : 0; if (h > 24 && !(n % 1) && w.length > 1) two(w.length - 1, 0, -1, 23, false); }
    }
    if (h === null || h < 0 || h > 24 || mi < 0 || mi > 59 || (h === 24 && mi)) return null;
    h %= 24;
    if (part === 'eve' && h >= 1 && h <= 3) return null;               // "akşam 2": the afternoon or the night?
    if (((part === 'pm' || part === 'eve') && h >= 1 && h <= 11) || (part === 'noon' && h >= 1 && h <= 4) || (part === 'night' && h >= 6 && h <= 11)) h += 12;
    else if (['am', 'night', 'eve'].includes(part) && h === 12) h = 0;
    return `${p2(h)}:${p2(mi)}`;
  }
  /** "gece 12", "gece yarısı", "gece ikide", "akşam on iki": after midnight, and yet said of the evening before it. */
  const atNight = (said, at) => /^(?:saat )?(?:gece\b|aksam(?:in|i)? (?:saat )?(?:on ?iki|12(?!\d)))/.test(tidy(fold(said))) && (at || clock(said) || '9') < '06:00';
  /** "3'te", "beş buçukta": nothing says which half of the day. "03:00", "sabah 3" and "akşam 5" say it. The same as _half_said in core/turkish.py. */
  const halfSaid = (said, at) => { const t = tidy(fold(said)); return at >= '01:00' && at < '12:00' && !/\d[:.]\d|\b0\d/.test(t) && !/^(?:saat )?gece\b/.test(t) && !Object.keys(PARTS).some(w => w !== 'gece' && new RegExp(`\\b${w}\\b`).test(t)); };
  const afternoon = at => `${+at.slice(0, 2) + 12}${at.slice(2)}`;
  /** late: the clock at this moment, for "bu gece 2" (at one in the morning it is an hour away). */
  function moment(text, today = here(), late = '12:00') {
    const t = tidy(fold(text)).replace(/['’](?:da|de|ta|te|a|e|ya|ye)\b/g, ''); let m;
    if ((m = /^(\d{4}-\d{2}-\d{2})[t ](\d{2}:\d{2})(?::\d{2})?$/.exec(t))) return `${m[1]} ${m[2]}`;
    const w = t.replace(/^bu (?=sabah|ogle|aksam|gece|ikindi)/, 'bugun ').split(' ');
    for (let cut = 1; cut < w.length; cut++) {             // the shortest day first: in "yarın akşam 8" the evening belongs to the clock
      const d = day(w.slice(0, cut).join(' '), today); if (d === null) continue;
      const rest = w.slice(cut).join(' '), c = clock(rest), after = c && atNight(rest, c) && (d !== today || late >= '06:00' || c <= late);
      if (c && !after && d === today && c <= late && late < afternoon(c) && halfSaid(rest, c)) return `${iso(d)} ${afternoon(c)}`;      // "bugün 3'te", said at noon
      if (c) return `${iso(after ? d + DAY : d)} ${c}`;
    }
    return null;
  }
  /** "süt, ekmek ve yumurta" → three; without a comma it is one thing. */
  function items(text) {
    const a = String(text ?? '').trim().split(/\s*[,;\n]\s*/).map(s => s.replace(/^[ .]+|[ .]+$/g, ''));
    if (a.length > 1) a.splice(-1, 1, ...a[a.length - 1].replace(/^(?:ve|bir de)\s+/, '').split(/\s+(?:ve|ile|bir de|&)\s+/).map(s => s.replace(/^[ .]+|[ .]+$/g, '')));
    return a.filter(Boolean);
  }
  const ENDS = /^(?:lar|ler)?(?:im|um|in|un|imiz|umuz)?(?:i|u|si|su|yi|yu|ni|nu|a|e|ya|ye|na|ne|da|de|ta|te|nda|nde|dan|den|tan|ten|nin|nun|in|un|yla|yle|la|le|s[iu]n(?:[iuae]|[iu]n|d[ae]n?))?$/;
  function alike(said, name) {
    const a = fold(said), b = fold(name); if (!a || !b) return false; if (a === b) return true;
    const [long, short] = a.length > b.length ? [a, b] : [b, a], rest = long.slice(short.length);
    if (short.length === 2 && long.startsWith(short)) return /^(?:yu|yun|ya|da|de|dan|den|te|ten|i|u|e|in|un|im|um|ler|lar|leri|lari)$/.test(long.slice(2));      // su → suyu, ev → evi
    if (short.length >= 3 && long.startsWith(short) && !rest.includes(' ') && ENDS.test(rest)) return true;
    let same = 0; while (same < Math.min(a.length, b.length) && a[same] === b[same]) same++;       // toplantıyı ~ toplantısı
    for (let i = same; i > 3; i--) if (!(a.slice(i) + b.slice(i)).includes(' ') && ENDS.test(a.slice(i)) && ENDS.test(b.slice(i))) return true;
    const soft = { p: 'b', k: 'g', c: 'c', t: 'd' }[short[short.length - 1]];
    return !!(soft && short.length >= 4 && long.startsWith(short.slice(0, -1) + soft) && !rest.includes(' ') && ENDS.test(rest));
  }

  /** The names meant, best first: the same, the same with an ending, every said word in the name, the name inside what was said. */
  function find(said, names) {
    const s = fold(said), esc = x => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    for (const fits of [n => fold(n) === s, n => alike(said, n),
      n => !!s && s.split(' ').every(w => fold(n).split(' ').some(x => alike(w, x) || (w.length > 2 && x.startsWith(w)))),
      n => fold(n).length > 2 && new RegExp(`(?:^|[^a-z0-9_])${esc(fold(n))}`).test(s)]) { const hit = names.filter(fits); if (hit.length) return hit; }
    return [];
  }
  /** "yarın akşam 8", "cuma 10:00", "akşam 8" (the next one), "yarım saat sonra" → epoch ms on this device's clock; null: not certain. */
  function when(text, now = new Date()) {
    const s = String(text ?? '').trim().replace(/(?:bu|aynı|ayni) saat(?:te|lerde|ler)(?=\s|$)/g, `${p2(now.getHours())}:${p2(now.getMinutes())}`), base = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()), local = m => new Date(m.replace(' ', 'T') + ':00').getTime();
    const m = moment(s, base, `${p2(now.getHours())}:${p2(now.getMinutes())}`); if (m) return local(m);
    const c = clock(s); if (c) { const t = local(`${iso(base)} ${c}`), noon = t + 432e5; if (t <= now.getTime() && noon > now.getTime() && halfSaid(s, c)) return local(`${iso(base)} ${afternoon(c)}`); return t > now.getTime() ? t : local(`${iso(base + DAY)} ${c}`); }
    const d = duration(fold(s).replace(/^(?:bundan|su andan|simdiden)(?: itibaren)? /, '').replace(/\s+(?:sonra(?:ya|sina|si)?|icinde|kadar|daha)$/, '')); return d ? now.getTime() + d * 1000 : null;
  }

  // Words for one and the same step; only when a tool has exactly one of them is another taken for it (as in core/action_loader.py).
  const SAME_STEP = [['start', 'open', 'on', 'begin', 'enable', 'turn_on', 'baslat', 'ac'], ['stop', 'close', 'off', 'end', 'disable', 'turn_off', 'finish', 'kapat', 'bitir', 'durdur'],
    ['add', 'create', 'new', 'save', 'set', 'ekle', 'olustur', 'kaydet', 'yaz'], ['remove', 'delete', 'cancel', 'forget', 'done', 'sil', 'kaldir', 'iptal', 'iptal_et', 'unut'], ['list', 'listele', 'show_all', 'goster', 'show'],
    ['show', 'view', 'display', 'goster'], ['done', 'complete', 'finish', 'tamamla', 'bitti'], ['find', 'search', 'ara', 'bul'], ['next', 'sonraki', 'ileri'], ['prev', 'previous', 'onceki'],
    ['run', 'calistir', 'execute', 'start', 'baslat'], ['cancel', 'iptal', 'stop', 'durdur']];
  const YES = ['true', '1', 'yes', 'on', 'evet', 'ac', 'acik'], NO = ['false', '0', 'no', 'off', 'hayir', 'kapat', 'kapali'];
  /** The steps a tool names: in the field itself, or as "action: a | b | c" in the tool's own description. */
  function steps(decl) {
    const spec = decl?.parameters?.properties?.action; if (!spec) return [];
    if (spec.enum) return spec.enum;
    const bare = s => { let t = String(s || ''), was; do { was = t; t = t.replace(/\([^()]*\)/g, ''); } while (t !== was); return t; };
    const list = /^\s*([a-z_]+(?:\s*\|\s*[a-z_]+)+)/.exec(bare(spec.description)) || /action\s*[:=]\s*([a-z_]+(?:\s*\|\s*[a-z_]+)+)/.exec(bare(decl.description));
    return list ? list[1].split('|').map(s => s.trim()) : [];
  }
  function step(decl, said) {
    const have = steps(decl), word = fold(said).replace(/ /g, '_');
    if (!have.length || have.includes(said)) return said;
    if (have.includes(word)) return word;
    const fit = new Set(SAME_STEP.filter(row => row.includes(word)).flatMap(row => have.filter(h => row.includes(h))));
    return fit.size === 1 ? [...fit][0] : said;
  }
  /** What to answer when the step asked for does not exist (nothing is started then); '' when it does. */
  function unknownStep(decl, args) {
    const have = steps(decl), said = args?.action;
    if (!have.length || said === undefined || said === null || said === '' || have.includes(said)) return '';
    const known = new RegExp(`(?:^|[^\\p{L}_])${String(said).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:$|[^\\p{L}_])`, 'u').test(`${decl.description} ${decl.parameters.properties.action.description || ''}`);
    return known ? '' : `'${said}' diye bir adım yok; hiçbir şey yapmadım. Adımlar: ${have.join(', ')}.`;
  }

  const UNITS = { seconds: 1, minutes: 60, hours: 3600, days: 86400 };
  const clockNow = () => { const n = new Date(); return `${p2(n.getHours())}:${p2(n.getMinutes())}`; };
  /** A day and a clock in two fields: read apart, "yarın" + "gece 12" would be a day too early. */
  function nightFields(said, props, today) {
    const text = Object.entries(props).filter(([, p]) => String(p?.type || '').toUpperCase() === 'STRING').map(([k, p]) => [k, String(p?.description || '')]), isDay = a => /YYYY-(?:MM|AA)-(?:DD|GG)/.test(a);
    const days = text.filter(([, a]) => isDay(a) && !a.includes('HH:MM')), clocks = text.filter(([, a]) => !isDay(a) && !a.includes('HH:MM-') && /(^|[^:\w])HH:MM(?!:)/.test(a));
    if (days.length !== 1 || clocks.length !== 1) return {};
    const [d, c] = [days[0][0], clocks[0][0]], got = said?.[d] && atNight(said[c]) ? moment(`${said[d]} ${said[c]}`, today, clockNow()) : null;
    return got ? { [d]: got.slice(0, 10), [c]: got.slice(11) } : {};
  }
  /** The arguments in the form the tool's own declaration asks for; what is not certain stays as it came. */
  function fix(decl, args, today) {
    const props = decl?.parameters?.properties || {}, out = { ...(args || {}) };
    for (const [key, spec] of Object.entries(props)) {
      const v = out[key], about = String(spec?.description || ''), want = String(spec?.type || 'STRING').toUpperCase();
      if (want === 'BOOLEAN' && (typeof v === 'string' || typeof v === 'number')) {           // "hayır" is a full string, and a full string is true
        const w = fold(v); if (YES.includes(w)) out[key] = true; else if (NO.includes(w)) out[key] = false; else delete out[key];
        continue;
      }
      if (key === 'action' && typeof v === 'string' && v.trim()) out[key] = step(decl, v.trim());
      if (typeof v !== 'string' || !v.trim() || key === 'action') continue;
      if (want === 'NUMBER' || want === 'INTEGER') {
        if (Number.isFinite(Number(v))) { out[key] = Number(v); continue; }
        let n = number(v); const at = n === null && /^(?:ayin |her ayin )?(\d+)(?:['’]?(?:i|si|u|un|inci|nci|uncu|nin|ine|sine|inde|sinde)|\.)?$/.exec(fold(v));
        if (at) n = +at[1];
        if (n === null) n = nth(v);
        if (n === null && /default|varsayılan/i.test(about) && VAGUE.includes(fold(v))) { delete out[key]; continue; }        // "biraz" where the tool has a step of its own
        if (n === null && /%|percent|yüzde|0\s*[-–]\s*100/i.test(about) && fold(v).split(' ').length <= 4) { const l = level(v); if (l) n = l[0]; }
        if (n === null) { const u = Object.keys(UNITS).find(x => key === x || key.endsWith('_' + x)), low = about.toLowerCase(); const by = u ? UNITS[u] : low.includes('dakika') ? 60 : low.includes('saniye') ? 1 : 0; const s = by ? duration(v) : null; n = s === null ? null : s / by; }
        if (n === null) { const l = metres(v); if (l !== null) n = key.endsWith('_cm') ? +(l * 100).toFixed(4) : /\(m\)|, m\b|\bmetre\b| m(?:;|$)/.test(about) ? +l.toFixed(4) : null; }
        if (n !== null && (want === 'NUMBER' || Number.isInteger(n))) out[key] = n;
        continue;
      }
      if (want !== 'STRING') continue;
      const isoDay = /YYYY-(?:MM|AA)-(?:DD|GG)/.test(about), timed = /(^|[^:\w])HH:MM(?!:)/.test(about);
      if (/HH:MM-HH:MM/.test(about)) continue;
      if (isoDay && timed) out[key] = moment(v, today, clockNow()) || (/(?<!DD |GG |DDT|GGT)(?<![:\w])HH:MM(?!:)/.test(about) && clock(v)) || v;
      else if (isoDay) { const d = day(v, today, /boş: bugün|günün hâli/.test(about)); if (d !== null) out[key] = iso(d); }
      else if (timed) {
        const t0 = today ?? here(), late = clockNow(), m = clock(v) ? null : moment(v, t0, late), tonight = m && /^(?:bu |bugun )(?:gece|aksam)\b/.test(fold(v)) && m.slice(11) < '06:00';
        out[key] = clock(v) || (tonight || (m && m.slice(0, 10) === iso(t0) && m.slice(11) > late) ? m.slice(11) : v);       // "yarın 9" does not fit a field for the clock alone
      }
    }
    return Object.assign(out, nightFields(args, props, today));
  }
  const api = { fold, number, level, nth, duration, metres, day, clock, moment, items, alike, find, when, fix, steps, unknownStep, iso };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.FridayTurkish = api;
})(typeof window !== 'undefined' ? window : globalThis);

/* What the phone says of the weather hour by hour, of work outside, of gold and rates, and of what is around: the same sums and words as
 * core/hours.py, core/money.py and core/around.py on the computer; tests/test_phone_facts.py keeps them alike. No page and no network in here. */
(function (root) {
  'use strict';
  const Say = typeof module !== 'undefined' && module.exports ? require('./turkish.js') : root.FridayTurkish;
  const DAYS = ['Pazar', 'Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi'];
  const DAY = 864e5, iso = ms => new Date(ms).toISOString().slice(0, 10), p2 = n => String(n).padStart(2, '0');
  const PARTS = [['sabah', 7, 11], ['ogle', 11, 14], ['ikindi', 14, 17], ['aksam', 18, 22], ['gece', 22, 24]];
  // name, °C low, high, dry?, gust, damp, dry hours after, what is said
  const JOBS = {
    beton: ['beton dökümü', 5, 32, true, 60, 101, 4, '5–32 °C, döküm ve ardından 4 saat yağışsız; gece dona dikkat'], boya: ['dış cephe boyası', 5, 35, true, 40, 85, 3, '5–35 °C, nem %85 altı, 3 saat yağışsız'],
    vinc: ['vinçle kaldırma', -10, 45, false, 45, 101, 0, 'hamle 45 km/s altı; vincin kendi sınırı önce gelir'], cati: ['çatı işi', 2, 38, true, 45, 101, 0, 'kuru, hamle 45 km/s altı'],
    olcu: ['arazide ölçü ve rölöve', 0, 38, true, 50, 101, 0, 'kuru, 0–38 °C'] };
  const ALIAS = { beton: 'beton', dokum: 'beton', sap: 'beton', harc: 'beton', boya: 'boya', siva: 'boya', cephe: 'boya', mantolama: 'boya', vinc: 'vinc', celik: 'vinc', montaj: 'vinc', cati: 'cati', membran: 'cati', yalitim: 'cati',
    olcu: 'olcu', rolove: 'olcu', santiye: 'olcu', gezi: 'olcu' };
  const FIELDS = 'temperature_2m,precipitation_probability,precipitation,weather_code,wind_speed_10m,wind_gusts_10m,relative_humidity_2m';
  const jobOf = said => { const t = Say.fold(said || ''); const w = Object.keys(ALIAS).find(k => t.includes(k)); return w ? ALIAS[w] : ''; };
  const num = v => typeof v === 'number' && Number.isFinite(v) ? v : null;
  const py = n => { const f = Math.floor(n), r = n - f; return r > .5 || (r === .5 && f % 2) ? f + 1 : f; };         // as Python rounds: halves to the even one
  // "yarın öğlen" → [day, [11, 14]]; [null, null] when no single time was meant
  function asked(said, today) {
    let t = Say.fold(said || '');
    if (!t || /hafta(?!ya)|week|\b[2-7] gun\b/.test(t)) return [null, null];
    t = { today: 'bugun', tomorrow: 'yarin', tonight: 'bu gece' }[t] || t;
    const part = PARTS.find(([w]) => new RegExp('\\b' + w).test(t)); let span = part ? [part[1], part[2]] : null;
    const c = /\b(\d{1,2})[:.]\d\d\b/.exec(t) || /saat (\d{1,2})\b/.exec(t); let hour = c ? +c[1] : null;
    if (hour !== null && hour < 24) { if (t.includes('saat') && hour < 7 && !/gece|sabah/.test(t)) hour += 12; span = [hour, hour + 1]; }
    let bare = t.replace(/\bsaat \d{1,2}(?:[:.]\d\d)?(?:['’]?\w{1,3})?\b|\b\d{1,2}:\d\d(?:['’]\w{1,3})?\b|\b(?:sabah|ogle|ikindi|aksam|gece)\w*(?: sonra)?/g, ' ');
    bare = bare.replace(/\bbu\b/g, ' ').split(/\s+/).filter(Boolean).join(' ');
    const day = bare ? Say.day(bare, today) : today;
    return day !== null && day !== undefined && day >= today && (day - today) / DAY < 7 ? [day, span] : [null, null];
  }
  function rows(js) {
    const h = js.hourly || {};
    return (h.time || []).map((t, i) => { const v = k => num((h[k] || [])[i]);
      return { day: t.slice(0, 10), hour: +t.slice(11, 13), temp: v('temperature_2m'), rain: v('precipitation_probability'), mm: v('precipitation') || 0, code: v('weather_code'), wind: v('wind_speed_10m') || 0, gust: v('wind_gusts_10m') || 0,
        damp: v('relative_humidity_2m') || 0 }; }).filter(r => r.temp !== null);
  }
  const dayName = (d, today) => ({ 0: 'Bugün', 1: 'Yarın' })[Math.round((d - today) / DAY)] || DAYS[new Date(d).getUTCDay()];
  function runs(hours) { const out = []; for (const h of hours) { const l = out[out.length - 1]; if (l && l[1] === h) l[1] = h + 1; else out.push([h, h + 1]); } return out; }
  const said = rs => rs.map(([a, b]) => `${p2(a)}:00–${p2(b)}:00`).join(', ');
  function told(js, place, day, span, today, wmo) {
    const mine = rows(js).filter(r => r.day === iso(day) && (span ? r.hour >= span[0] && r.hour < span[1] : r.hour >= 6));
    if (!mine.length) return `${place}: o saatin tahmini yok.`;
    const when = dayName(day, today) + (span ? ` ${p2(span[0])}:00` + (span[1] - span[0] > 1 ? `–${p2(span[1])}:00` : '') : '');
    const low = py(Math.min(...mine.map(r => r.temp))), high = py(Math.max(...mine.map(r => r.temp)));
    const sky = mine.reduce((a, b) => b.mm > a.mm || (b.mm === a.mm && (b.code || 0) > (a.code || 0)) ? b : a), chances = mine.map(r => r.rain).filter(v => v !== null);
    let text = `${place}, ${when}: ${low === high ? low : `${low}–${high}`}°C, ${wmo[sky.code] || 'bilinmiyor'}` + (chances.length ? `, yağış ihtimali %${py(Math.max(...chances))}` : '');
    const wet = mine.filter(r => (r.rain || 0) >= 40 || r.mm >= .3);
    if (wet.length && !(span && span[1] - span[0] === 1)) text += ` (${said(runs(wet.map(r => r.hour)))}, toplam ${wet.reduce((s, r) => s + r.mm, 0).toFixed(1).replace('.', ',')} mm)`;
    const gust = Math.max(...mine.map(r => r.gust));
    return text + `, rüzgâr ${py(Math.max(...mine.map(r => r.wind)))} km/s` + (gust >= 40 ? `, hamlesi ${py(gust)}` : '') + '.';
  }
  function fits(r, after, [, low, high, dry, gust, damp, later]) {
    if (r.temp < low) return 'soğuk'; if (r.temp > high) return 'sıcak';
    if (dry && [r, ...after.slice(0, later)].some(x => (x.rain || 0) >= 40 || x.mm >= .2)) return 'yağış';
    return r.gust > gust ? 'rüzgâr' : r.damp > damp ? 'nem' : '';
  }
  function work(js, place, kind, nowHour, today) {
    const job = JOBS[kind], every = rows(js), good = [], bad = [], first = iso(today);
    for (const d of [...new Set(every.map(r => r.day))]) {
      const hours = [], why = {};
      every.forEach((r, i) => {
        if (r.day !== d || r.hour < 7 || r.hour >= 18 || r.day < first || (r.day === first && r.hour < nowHour)) return;
        const against = fits(r, every.slice(i + 1, i + 1 + job[6]), job);
        if (against) why[against] = (why[against] || 0) + 1; else hours.push(r.hour);
      });
      const ok = runs(hours).filter(([a, b]) => b - a >= 4), at = Date.parse(d + 'T00:00:00Z'), name = dayName(at, today);
      if (ok.length) {
        const night = every.filter(r => r.day === iso(at + DAY) && r.hour < 8).map(r => r.temp), cold = night.length ? Math.min(...night) : 9;
        good.push(`${name} ${said(ok)}` + (kind === 'beton' && cold <= 0 ? ` (gece ${py(cold)}°C: don, örtmek gerekir)` : ''));
      } else if (Object.keys(why).length) bad.push(`${name} (${Object.keys(why).reduce((a, b) => why[b] > why[a] ? b : a)})`);
    }
    return `${place}, ${job[0]} için ` + (good.length ? `uygun saatler: ${good.join('; ')}.` : 'önümüzdeki 7 günde dört saatlik uygun bir aralık görünmüyor.') + (bad.length ? ` Uygun değil: ${bad.join(', ')}.` : '') + ` Ölçü: ${job[7]}. Üç günden sonrası değişebilir.`;
  }

  // ── gold and rates ──
  const COINS = [['ceyrek', 'çeyrek altın', 1.754], ['yarim', 'yarım altın', 3.508], ['tam altin', 'tam altın', 7.016], ['cumhuriyet', 'cumhuriyet altını', 7.216], ['resat', 'reşat altını', 7.216]], OUNCE = 31.1034768;
  const metalOf = said => { const t = Say.fold(said || ''); return /gumus|silver|xag/.test(t) ? 'XAG' : /altin|gold|xau/.test(t) || COINS.some(([w]) => t.includes(w)) ? 'XAU' : ''; };
  const money = n => n.toLocaleString('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }).replace(/,00$/, '');
  function metal(what, amount, target, ounce, rate) {
    const t = Say.fold(what), code = metalOf(what), coin = code === 'XAU' ? COINS.find(([w]) => t.includes(w)) : null, gram = ounce / OUNCE * rate, each = coin ? gram * coin[2] * 22 / 24 : gram;
    return `${amount === 1 ? '' : money(amount) + ' '}${coin ? coin[1] : code === 'XAU' ? 'gram altın' : 'gram gümüş'} ≈ ${money(each * amount)} ${target} (dünya fiyatı: ons ${money(ounce)} USD). ` +
      (coin ? 'İçindeki altının değeri bu; kuyumcu işçilik ve makas ekler, satışta daha yüksektir.' : 'Kapalıçarşı ve kuyumcu fiyatı bundan biraz ayrılır.');
  }
  function since(said, today) {
    const t = Say.fold(said || ''), n = Say.number(t.split(' ')[0]) || 1, days = /hafta|week/.test(t) ? 7 : /\bay\b|month/.test(t) ? 30 : /yil|year/.test(t) ? 365 : 0;
    const first = days ? today - Math.trunc(days * n) * DAY : Say.day(said, today, true);
    return first !== null && first !== undefined && first < today && first >= Date.UTC(1999, 0, 4) ? iso(first) : null;
  }
  function moved(js, base, target) {
    const line = Object.entries(js.rates || {}).sort(([a], [b]) => a < b ? -1 : 1).filter(([, v]) => v && typeof v === 'object' && Number.isFinite(v[target])).map(([d, v]) => [d, v[target]]);
    if (line.length < 2) return 'Bu aralık için kur bulunamadı.';
    const [d0, a] = line[0], [d1, b] = line[line.length - 1], change = (b / a - 1) * 100, say = v => v >= 1 ? money(v) : v.toFixed(4).replace('.', ','), dmy = d => `${d.slice(8)}.${d.slice(5, 7)}.${d.slice(0, 4)}`;
    const top = line.reduce((x, y) => y[1] > x[1] ? y : x), low = line.reduce((x, y) => y[1] < x[1] ? y : x);
    return `1 ${base}: ${dmy(d0)} ${say(a)} ${target}, ${dmy(d1)} ${say(b)} ${target}; ${Math.abs(change) < .05 ? 'değişmedi' : `%${Math.abs(change).toFixed(1).replace('.', ',')} ${change > 0 ? 'arttı' : 'düştü'}`}. ` +
      `En yüksek ${say(top[1])} (${dmy(top[0])}), en düşük ${say(low[1])} (${dmy(low[0])}). Avrupa Merkez Bankası günlük kurları.`;
  }

  // ── what is around ──
  const KINDS = { eczane: ['eczane', 'amenity=pharmacy'], hastane: ['hastane', 'amenity=hospital', 'amenity=clinic'], benzin: ['benzin istasyonu', 'amenity=fuel'], sarj: ['elektrikli araç şarjı', 'amenity=charging_station'], otopark: ['otopark', 'amenity=parking'],
    market: ['market', 'shop=supermarket', 'shop=convenience'], firin: ['fırın', 'shop=bakery'], atm: ['ATM', 'amenity=atm', 'amenity=bank'], banka: ['banka', 'amenity=bank'], kafe: ['kafe', 'amenity=cafe'], restoran: ['restoran', 'amenity=restaurant'],
    yemek: ['yemek yeri', 'amenity=restaurant', 'amenity=fast_food'], otel: ['otel', 'tourism=hotel', 'tourism=guest_house'], nalbur: ['nalbur / yapı market', 'shop=hardware', 'shop=doityourself', 'shop=trade'], kirtasiye: ['kırtasiye', 'shop=stationery'],
    baski: ['baskı ve ozalit', 'shop=copyshop', 'craft=printer'], polis: ['polis', 'amenity=police'], durak: ['otobüs durağı', 'highway=bus_stop'], posta: ['postane', 'amenity=post_office'], lastik: ['lastikçi', 'shop=tyres'], tamir: ['oto tamir', 'shop=car_repair'] };
  const KALIAS = { petrol: 'benzin', akaryakit: 'benzin', bankamatik: 'atm', 'yapi market': 'nalbur', hirdavat: 'nalbur', ozalit: 'baski', fotokopi: 'baski', lokanta: 'restoran', supermarket: 'market', bakkal: 'market', klinik: 'hastane', acil: 'hastane', ptt: 'posta', kahve: 'kafe', otobus: 'durak' };
  function kindOf(said) {
    const t = Say.fold(said || ''), ws = t.split(' ');
    for (const w of [...Object.keys(KINDS), ...Object.keys(KALIAS)].sort((a, b) => b.length - a.length)) if (ws.some(p => p === w || (p.startsWith(w) && w.length > 3) || Say.alike(p, w)) || (w.includes(' ') && t.includes(w))) return KALIAS[w] || w;
    return '';
  }
  const query = (kind, lat, lon, km) => `[out:json][timeout:20];(${KINDS[kind].slice(1).map(t => { const [k, v] = t.split('='); return `nwr[${k}="${v}"](around:${Math.trunc(km * 1000)},${lat.toFixed(6)},${lon.toFixed(6)});`; }).join('')});out center tags 200;`;
  // The place search knows the same places, ten at a time: for when Overpass is full or shut
  const planB = (tag, lat, lon, reach) => { const dy = reach / 111.2, dx = reach / (111.2 * Math.max(.05, Math.cos(lat * Math.PI / 180)));
    return 'https://nominatim.openstreetmap.org/search?' + new URLSearchParams({ q: `[${tag}]`, format: 'jsonv2', extratags: 1, limit: 30, bounded: 1, viewbox: `${(lon - dx).toFixed(5)},${(lat + dy).toFixed(5)},${(lon + dx).toFixed(5)},${(lat - dy).toFixed(5)}` }); };
  const fromPlanB = list => (Array.isArray(list) ? list : []).map(p => ({ type: p.osm_type, id: p.osm_id, lat: +p.lat, lon: +p.lon, tags: { ...(p.extratags || {}), ...(p.name ? { name: p.name } : {}) } }));
  const km = (a, b, c, d) => { const r = x => x * Math.PI / 180, h = Math.sin(r(c - a) / 2) ** 2 + Math.cos(r(a)) * Math.cos(r(c)) * Math.sin(r(d - b) / 2) ** 2; return 12742 * Math.asin(Math.sqrt(h)); };
  const far = d => d < 1 ? `${py(d * 100) * 10} m` : `${d.toFixed(1).replace('.', ',')} km`;
  function around(js, kind, lat, lon) {
    const seen = new Set(), out = [];
    for (const e of js.elements || []) {
      const at = e.center || e, t = e.tags || {}; if (!Number.isFinite(at.lat) || !Number.isFinite(at.lon)) continue;
      const title = String(t['name:tr'] || t.name || t.brand || t.operator || KINDS[kind][0]).slice(0, 80), key = `${title}|${at.lat.toFixed(3)}|${at.lon.toFixed(3)}`;
      if (seen.has(key)) continue; seen.add(key);
      const d = km(lat, lon, at.lat, at.lon), street = [t['addr:street'], t['addr:housenumber']].filter(Boolean).join(' ');
      out.push({ title, km: d, lat: at.lat, lon: at.lon, lines: [`${far(d)} uzakta`, street, t.opening_hours && `saat: ${t.opening_hours}`, (t.phone || t['contact:phone']) && `tel: ${t.phone || t['contact:phone']}`].filter(Boolean) });
    }
    return out.sort((a, b) => a.km - b.km);
  }
  const aroundTold = (kind, list, place) => list.length ? `${place} çevresinde en yakın ${KINDS[kind][0]}:\n` + list.slice(0, 6).map(r => `- ${r.title}, ${r.lines.join(', ')}`).join('\n') +
    (kind === 'eczane' ? '\nNöbetçi eczane bilgisi haritada yok; o gün için internette ara.' : '') + '\nUzaklık kuş uçuşu.' : `${place} çevresinde haritada kayıtlı ${KINDS[kind][0]} yok.`;

  const api = { FIELDS, JOBS, KINDS, jobOf, asked, told, work, metalOf, metal, since, moved, kindOf, query, planB, fromPlanB, around, aroundTold, iso };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.FridayFacts = api;
})(typeof window !== 'undefined' ? window : globalThis);

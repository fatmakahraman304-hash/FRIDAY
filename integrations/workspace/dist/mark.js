/* FRIDAY · MARK HUD workspace shell — the simple version.
 * One command box ("give FRIDAY a job, it picks the agent"), four sections
 * instead of five modes and 37 tabs, and only the pages people use every day
 * in sight; the rest sit under "Diğer". Existing pages, permissions, models
 * and job handlers stay the source of truth — this only arranges them. */
(() => {
 const SECTIONS = [
  ['sohbet', 'SOHBET', '◉', ['Sohbet', 'Hafıza'], []],
  ['uret', 'ÜRET', '▶', ['Video Üret', 'Görsel Üret', 'Müzik Üret', 'Ses Üretim', 'Altyazı', 'Üretimler'],
   ['YouTube', 'Kendi Dosyamdan', 'Ekran Kaydı', 'FramePack', 'Medya Araçları', 'Kanal Video Havuzu', 'Yayın Planı', 'Kanallar']],
  ['ajanlar', 'AJANLAR', '◆', ['Görev Merkezi', 'Kod Asistanı', 'Projeler', 'Otonom Asistan', 'Hatırlatmalar'],
   ['Kod Arenası', 'Tartışma', 'Kendini Eğit', 'Kendini Geliştir', 'Finans']],
  ['sistem', 'SİSTEM', '⚙', ['Modeller', 'Motorlar', 'Sistem', 'Ayarlar'],
   ['Termal Kontrol', 'Depolama', 'Güvenlik', 'Kalite Kontrol', 'Araçlar', 'İşlem İzleri', 'FRIDAY Mod']],
 ];
 const LABEL = { 'Görev Merkezi': 'Ajanlar ve görevler', 'Otonom Asistan': 'Otonom ajan' };
 const sectionOf = p => SECTIONS.find(s => s[3].includes(p) || s[4].includes(p)) || SECTIONS[0];
 const sidebar = document.querySelector('aside'); sidebar.className = 'mark-navigation';
 const header = document.querySelector('header'); header.classList.add('mark-header');
 const content = document.querySelector('#content'); content.before(sidebar);
 sidebar.querySelector('.brand')?.remove(); sidebar.querySelector('.sidebar-bottom')?.remove(); sidebar.querySelector('.nav-label')?.remove();
 document.querySelectorAll('.header-right .avatar').forEach(e => e.remove());
 const quick = document.createElement('details'); quick.className = 'mark-quick'; quick.innerHTML = '<summary>İşlemler</summary>';
 const actions = document.querySelector('.desktop-actions'); if (actions) quick.append(actions); header.append(quick);
 const crumb = header.querySelector('div:not(.desktop-actions):not(.header-right)'); if (crumb) crumb.classList.add('mark-breadcrumb');

 // the one command box: FRIDAY picks the agent and starts the job
 const box = document.createElement('form'); box.className = 'mark-command'; box.autocomplete = 'off';
 box.innerHTML = '<span class="mark-prompt">›</span><input id="mark-task" placeholder="FRIDAY\'a bir iş ver — hangi ajanın yapacağını FRIDAY seçer" aria-label="Görev">' +
  '<button type="submit">BAŞLAT</button><button type="button" class="mark-find" title="Sayfa, araç veya ajan bul">⌕</button>';
 header.prepend(box);
 box.querySelector('.mark-find').onclick = () => openCommandPalette();
 box.onsubmit = async event => {
  event.preventDefault();
  const input = box.querySelector('input'), text = input.value.trim(); if (!text) return;
  const button = box.querySelector('[type=submit]'); button.disabled = true;
  try {
   if (typeof submit !== 'function') throw new Error('Görev motoru hazır değil');
   await submit('auto', { prompt: text, source: 'workspace' });
   input.value = ''; toast?.('Görev başladı — FRIDAY uygun ajanı seçti.'); navigate('Görev Merkezi');
  } catch (error) { (window.toast || alert)(error.message || String(error)); }
  finally { button.disabled = false; }
 };

 drawReferenceNavigation = function () {
  const active = sectionOf(page);
  const chip = t => `<button data-ref-page="${t}" class="${page === t ? 'active' : ''}">${LABEL[t] || t}</button>`;
  const more = active[4].length ? `<details class="mark-more"${active[4].includes(page) ? ' open' : ''}><summary>Diğer</summary>${active[4].map(chip).join('')}</details>` : '';
  document.querySelector('#nav').innerHTML =
   `<div class="mark-sections" role="navigation" aria-label="Çalışma bölümleri">${SECTIONS.map(([id, label, icon, pages]) =>
     `<button data-section="${id}" data-root="${pages[0]}" aria-current="${id === active[0] ? 'page' : 'false'}"><i>${icon}</i>${label}</button>`).join('')}</div>` +
   `<div class="mark-pages" aria-label="${esc(active[1])}">${active[3].map(chip).join('')}${more}</div>`;
  sidebar.querySelectorAll('[data-section]').forEach(b => b.onclick = () => navigate(b.dataset.root));
  sidebar.querySelectorAll('[data-ref-page]').forEach(b => b.onclick = () => navigate(b.dataset.refPage));
 };

 const previous = render;
 render = function () {
  previous(); drawReferenceNavigation();
  document.body.dataset.markPage = page;
  document.querySelectorAll('.mark-quick[open]').forEach(e => e.open = false);
  const welcome = document.querySelector('.welcome');
  if (welcome) {
   const suggestions = welcome.querySelector('.suggestions');
   const count = (window.AGENTS || window.agents || []).length;
   const lead = document.createElement('div'); lead.className = 'mark-lead';
   lead.innerHTML = `<div class="mark-kicker">▸ ÇALIŞMA ALANI ÇEVRİMİÇİ${count ? ` · ${count} AJAN HAZIR` : ''}</div>` +
    `<h1>Ne yapalım,<br><em>efendim?</em></h1><p>Yukarıdaki kutuya ne istediğini yaz; FRIDAY doğru ajanı seçip işi arka planda yürütür. Ya da bir başlangıç seç:</p>` +
    `<div class="mark-starters">${[
      ['Video üret', 'Fikirden kurgulanmış videoya', 'Video Üret'],
      ['Kod yaz', 'Proje kur, yaz, test et', 'Kod Asistanı'],
      ['Ajana iş ver', 'Araştırma, belge, veri, plan…', 'Görev Merkezi'],
      ['Üretimlerim', 'Bitmiş bütün çıktılar', 'Üretimler'],
     ].map(([label, note, target], i) => `<button data-mark-route="${target}"><span class="mark-step">0${i + 1}</span><b>${label}</b><small>${note}</small></button>`).join('')}</div>`;
   welcome.replaceChildren(lead);
   if (suggestions) { suggestions.classList.add('mark-suggestions'); welcome.append(suggestions); }
  }
  const chat = document.querySelector('.chat-workspace');
  if (chat) {
   for (const [selector, title] of [['.conversation-panel', 'Sohbetlerin ve projelerin'], ['.system-panel', 'Bağlı modeller ve cihazın']]) {
    const panel = chat.querySelector(selector); if (!panel || panel.closest('details')) continue;
    const detail = document.createElement('details'); detail.className = 'mark-context'; detail.innerHTML = `<summary>${title}</summary>`; panel.before(detail); detail.append(panel);
   }
  }
  for (const heading of content.querySelectorAll('h1')) { const first = heading.firstChild; if (first?.nodeType === Node.TEXT_NODE) first.textContent = first.textContent.replace(/^[^\p{L}\p{N}]+/u, ''); }
  content.querySelectorAll('[data-mark-route]').forEach(b => b.onclick = () => navigate(b.dataset.markRoute));
 };
 document.body.classList.add('mark-studio'); render();
})();

/* HUD pulse on every press (same effect as the desktop and the phone).
 * Passive: it never stops, delays or changes a click. */
(() => {
 const fx = document.createElement('div'); fx.className = 'mark-fx'; fx.setAttribute('aria-hidden', 'true');
 document.body.appendChild(fx);
 const calm = window.matchMedia ? matchMedia('(prefers-reduced-motion: reduce)') : {matches: false};
 document.addEventListener('pointerdown', e => {
  if (calm.matches) return;
  const t = e.target.closest && e.target.closest('button,[role=button],a[href],summary,[data-section],[data-mark-route]');
  if (!t || t.disabled) return;
  const p = document.createElement('span');
  p.className = 'mark-pulse' + (t.classList.contains('danger') ? ' warn' : '');
  p.style.left = e.clientX + 'px'; p.style.top = e.clientY + 'px';
  fx.appendChild(p); setTimeout(() => p.remove(), 700);
 }, {passive: true});
})();

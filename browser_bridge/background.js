// FRIDAY Köprüsü — lets FRIDAY (on this computer only) use the owner's own Chrome.
//
// It connects to ws://127.0.0.1:47115/bridge, where FRIDAY listens, and does a
// small, FIXED set of things it is asked: open a page in a minimised window of
// its own, read a page's state, type into the visible text box, press send,
// fetch a picture with the owner's cookies, open and dress a YouTube channel in
// YouTube's own form, close the window. It never runs
// code it is sent: every operation is written out below, so a compromised
// FRIDAY message cannot make it do anything else.
//
// FRIDAY accepts only this extension (its fixed ID comes from the "key" in
// manifest.json, checked against the connection's Origin) — and, since 1.8.0,
// only after it proves it holds the pairing secret the owner agreed to
// (pairing.json, written by FRIDAY into this folder). FRIDAY proves the same
// back; until it has, this extension carries out nothing it is sent.

const URL_ = 'ws://127.0.0.1:47115/bridge';
let ws = null;
let trusted = false;         // FRIDAY proved it holds the same secret on THIS connection
let windows = {};            // job name -> window id (FRIDAY's own windows only)
let jobTabs = {};            // job name -> {id, mine}: a tab in the owner's own window; mine: FRIDAY opened it
// Chrome puts this worker to sleep and starts it again; without this it forgot its windows and opened new ones.
const remembered = chrome.storage.session.get(['windows', 'jobTabs']).then(k => {
  windows = {...(k.windows || {}), ...windows}; jobTabs = {...(k.jobTabs || {}), ...jobTabs};
}).catch(() => {});
const remember = () => chrome.storage.session.set({windows, jobTabs}).catch(() => {});

// The window the owner browses in: the one used last, never one of FRIDAY's own and never a private one.
async function ownerWindow() {
  const own = new Set(Object.values(windows));
  const all = (await chrome.windows.getAll({windowTypes: ['normal']})).filter(w => !own.has(w.id) && !w.incognito);
  let last = null;
  try { last = await chrome.windows.getLastFocused({windowTypes: ['normal']}); } catch (e) {}
  return all.find(w => last && w.id === last.id) || all.find(w => w.state !== 'minimized') || all[0] || null;
}
// In front, at the size it has: only a minimised window is opened up, a full-screen one stays full.
async function front(tab) {
  await chrome.tabs.update(tab.id, {active: true});
  const w = await chrome.windows.get(tab.windowId);
  await chrome.windows.update(w.id, w.state === 'minimized' ? {state: 'normal', focused: true} : {focused: true});
}
const plainHost = u => hostOf(u).replace(/^(www|m)\./, '');
// Pages one replaces by the next: a video by another video, a search by another search. Nothing half written is lost there.
const flows = (u) => { try { const x = new URL(u), h = plainHost(u);
  return h === 'youtube.com' ? 'youtube' : /^google\.[a-z.]+$/.test(h) && x.pathname === '/search' ? 'google' : ''; } catch (e) { return ''; } };
// A page for the owner to see, in the window they already have: the tab it is open in, else a new tab there.
async function ownerTab(url, home) {
  const own = new Set(Object.values(windows));
  const tabs = (await chrome.tabs.query({})).filter(t => !own.has(t.windowId) && !t.incognito);
  const recent = (a, b) => (b.lastAccessed || 0) - (a.lastAccessed || 0);
  const pick = f => tabs.filter(f).sort(recent)[0];
  const bare = home && new URL(url).pathname === '/' && !new URL(url).search;
  let t = pick(x => x.url === url) || (bare && pick(x => plainHost(x.url || '') === plainHost(url)));
  if (t) return {tab: t, mine: false, reused: true};
  t = flows(url) && pick(x => flows(x.url || '') === flows(url));
  if (t) return {tab: await chrome.tabs.update(t.id, {url}), mine: false, reused: true};
  const w = await ownerWindow();
  if (w) return {tab: await chrome.tabs.create({windowId: w.id, url, active: true}), mine: true, reused: false};
  return {tab: (await chrome.windows.create({url, focused: true})).tabs[0], mine: true, reused: false};
}
// A messaging page FRIDAY follows: a quiet tab in the owner's window; a minimised window only when they have none.
async function quietTab(job, url) {
  const w = await ownerWindow();
  let tab;
  if (w) {
    tab = await chrome.tabs.create({windowId: w.id, url, active: false});
    jobTabs[job] = {id: tab.id, mine: true};
  } else {
    const n = await chrome.windows.create({url, focused: false, state: 'minimized'});
    windows[job] = n.id; tab = n.tabs[0];
  }
  await remember();
  return tab;
}

const hex = buf => [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, '0')).join('');
async function pairingSecret() {
  try {
    const r = await fetch(chrome.runtime.getURL('pairing.json'), {cache: 'no-store'});
    if (!r.ok) return '';
    const j = await r.json();
    return /^[0-9a-f]{64}$/.test(j.secret || '') ? j.secret : '';
  } catch (e) { return ''; }
}
async function hmacHex(secretHex, text) {
  const raw = new Uint8Array(secretHex.match(/../g).map(h => parseInt(h, 16)));
  const key = await crypto.subtle.importKey('raw', raw, {name: 'HMAC', hash: 'SHA-256'}, false, ['sign']);
  return hex(await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(text)));
}
function sameText(a, b) {                       // compare without stopping at the first difference
  if (typeof a !== 'string' || typeof b !== 'string' || a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

function connect() {
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;
  try { ws = new WebSocket(URL_); } catch (e) { ws = null; return; }
  const sock = ws;
  let nonce = '', secret = '', lastChallenge = '', welcomed = null;
  trusted = false;
  sock.onmessage = async (ev) => {
    let msg;
    try { msg = JSON.parse(ev.data); } catch (e) { return; }
    if (msg && msg.challenge && !trusted) {        // prove who we are, with a fresh nonce of our own
      lastChallenge = String(msg.challenge);
      secret = await pairingSecret();
      nonce = hex(crypto.getRandomValues(new Uint8Array(16)));
      const hello = {hello: 'friday-bridge', version: chrome.runtime.getManifest().version, nonce};
      if (secret) hello.proof = await hmacHex(secret, `ext|${msg.challenge}|${nonce}`);
      try { sock.send(JSON.stringify(hello)); } catch (e) {}
      return;
    }
    if (msg && msg.welcome && !trusted) {          // FRIDAY's proof back
      welcomed = (async () => {
        const want = secret ? await hmacHex(secret, `srv|${nonce}|${lastChallenge}`) : '';
        trusted = !!want && sameText(msg.welcome, want);
        if (!trusted) { try { sock.close(); } catch (e) {} }
      })();
      return;
    }
    // FRIDAY says which version it ships. An unpacked extension does not reload
    // its files by itself after FRIDAY updates them: do it now, once.
    if (msg && msg.want && msg.want !== chrome.runtime.getManifest().version) {
      // at most once in 10 minutes, so a folder that never changes cannot loop
      // for the same version; a newer one is fetched at once
      const {lastReload = 0, lastWant = ''} = await chrome.storage.local.get(['lastReload', 'lastWant']);
      if (Date.now() - lastReload > 600000 || lastWant !== msg.want) {
        await chrome.storage.local.set({lastReload: Date.now(), lastWant: String(msg.want)});
        try { ws.close(); } catch (e) {}
        chrome.runtime.reload();
      }
      return;
    }
    if (!msg || typeof msg.id === 'undefined') return;
    if (!trusted && welcomed) await welcomed;      // FRIDAY's proof may still be being checked
    if (!trusted) return;                          // nothing is carried out for an unproven FRIDAY
    let reply;
    try { reply = {id: msg.id, ok: true, result: await handle(msg)}; }
    catch (e) { reply = {id: msg.id, ok: false, error: String(e && e.message || e).slice(0, 500)}; }
    try { ws.send(JSON.stringify(reply)); } catch (e) { /* FRIDAY went away */ }
  };
  ws.onclose = () => { if (ws === sock) { ws = null; trusted = false; } };
  ws.onerror = () => { try { ws.close(); } catch (e) {} };
}

// Keep the service worker alive while connected; reconnect when FRIDAY starts.
setInterval(() => { if (ws && ws.readyState === WebSocket.OPEN) ws.send('{"ping":1}'); else connect(); }, 20000);
chrome.alarms.create('friday-bridge', {periodInMinutes: 0.5});
chrome.alarms.onAlarm.addListener(() => connect());
chrome.runtime.onStartup.addListener(() => connect());
chrome.runtime.onInstalled.addListener(() => connect());
connect();

// WhatsApp calls (wa_call.js in the WhatsApp page): commands go to it, its answers and the call's sound come back.
const callPorts = new Set();
let callN = 0; const callWait = new Map();
chrome.runtime.onConnect.addListener(p => {
  const from = hostOf((p.sender && (p.sender.origin || p.sender.url)) || '');
  if (p.name !== 'wa-call' || from !== 'web.whatsapp.com') { p.disconnect(); return; }
  callPorts.add(p);
  p.onDisconnect.addListener(() => callPorts.delete(p));
  p.onMessage.addListener(m => {
    if (m.audio) { if (ws && trusted) { try { ws.send(JSON.stringify({event: 'wa_call_audio', data: m.audio})); } catch (e) {} } return; }
    const f = callWait.get(m.n + '|' + p.sender.documentId); if (f) f(m.r);
  });
});
async function callAll(m) {                       // every WhatsApp page and call window; the answers side by side
  const ports = [...callPorts];
  if (!ports.length) throw new Error('arama köprüsü yok');
  return Promise.all(ports.map(p => new Promise(res => {
    const n = ++callN, k = n + '|' + p.sender.documentId;
    const done = r => { callWait.delete(k); res(r); };
    callWait.set(k, done); setTimeout(() => done({error: 'cevap yok'}), 5000);
    try { p.postMessage({...m, n}); } catch (e) { done({error: 'kapandı'}); }
  })));
}

function allowedUrl(u) {
  return typeof u === 'string' && /^https?:\/\//.test(u);
}
// Sites the owner's cookies may be sent to by 'fetch' (Gemini's pictures), and pages 'attach'/'attached'/
// 'answer' may work in. Anything else is refused even if FRIDAY asks.
const COOKIE_HOSTS = /(^|\.)(googleusercontent\.com|gstatic\.com|ggpht\.com|google\.com|gemini\.google\.com)$|^(127\.0\.0\.1|localhost)$/;
const ATTACH_HOSTS = /(^|\.)(gemini\.google\.com|aistudio\.google\.com)$|^(127\.0\.0\.1|localhost)$/;   // + FRIDAY's own test pages
const YOUTUBE_HOSTS = /(^|\.)youtube\.com$|^(127\.0\.0\.1|localhost)$/;                   // + FRIDAY's own test pages
function hostOf(u) { try { return new URL(u).hostname.toLowerCase(); } catch (e) { return ''; } }
async function attachTab(job) {
  const t = await tabOf(job);
  if (!ATTACH_HOSTS.test(hostOf(t.url || ''))) throw new Error('bu sayfada dosya işlemi yapılmaz');
  return t;
}

// WhatsApp: the owner's own open tab when there is one (WhatsApp Web works in only ONE tab at a time), else a
// minimised window of FRIDAY's. Nothing else is ever touched, and the owner's tab is never closed.
const WA_HOSTS = /^(web\.whatsapp\.com|127\.0\.0\.1|localhost)$/;
async function waTab() {
  const own = windows.whatsapp;
  const tabs = await chrome.tabs.query({url: 'https://web.whatsapp.com/*'});
  let t = tabs.find(x => x.windowId === own) || tabs[0];
  if (!t && own !== undefined) { try { t = await tabOf('whatsapp'); } catch (e) { delete windows.whatsapp; } }
  if (!t) throw new Error('WhatsApp sekmesi yok');
  if (!WA_HOSTS.test(hostOf(t.url || t.pendingUrl || ''))) throw new Error('bu sekme WhatsApp değil');
  return t;
}

// The same for Telegram Web. FRIDAY's own window opens …/k/; an open …/a/ tab of the owner's is used as it is.
async function tgTab() {
  const tabs = await chrome.tabs.query({url: 'https://web.telegram.org/*'});
  const t = tabs.find(x => x.windowId === windows.telegram) || tabs[0];
  if (!t) throw new Error('Telegram sekmesi yok');
  return t;
}
// Pages whose skeleton (no words of anybody's) may be read, for teaching FRIDAY a new platform.
const LEARN = {instagram: 'https://www.instagram.com/*', messenger: 'https://www.facebook.com/messages/*', whatsapp: 'https://web.whatsapp.com/*',
               telegram: 'https://web.telegram.org/*'};

async function tabOf(job) {
  if (job === 'active') {                 // the tab the owner is looking at, in their own window
    const [t] = await chrome.tabs.query({active: true, lastFocusedWindow: true});
    if (!t) throw new Error('açık sekme yok');
    if (!/^https?:/.test(t.url || '')) throw new Error('bu sekmede çalışılamaz: ' + (t.url || '').slice(0, 40));
    return t;
  }
  if (jobTabs[job]) {
    try { return await chrome.tabs.get(jobTabs[job].id); } catch (e) { delete jobTabs[job]; await remember(); }
  }
  const wid = windows[job];
  if (wid === undefined) throw new Error('pencere yok: ' + job);
  const tabs = await chrome.tabs.query({windowId: wid});
  if (!tabs.length) throw new Error('sekme yok: ' + job);
  return tabs[0];
}

async function waitLoaded(tabId, ms) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const t = await chrome.tabs.get(tabId);
    if (t.status === 'complete') return t;
    await new Promise(r => setTimeout(r, 200));
  }
  return chrome.tabs.get(tabId);
}

async function inPage(tabId, func, args) {
  const [res] = await chrome.scripting.executeScript({target: {tabId}, func, args: args || []});
  return res ? res.result : null;
}

async function handle(msg) {
  await remembered;
  const job = String(msg.job || 'default');
  switch (msg.op) {
    case 'ping':
      return {version: chrome.runtime.getManifest().version};
    case 'go': {                        // a page the owner asked to see
      if (!allowedUrl(msg.url)) throw new Error('yalnız http(s) adresleri');
      const got = await ownerTab(new URL(msg.url).href, true);
      await front(got.tab);
      const t = await waitLoaded(got.tab.id, msg.timeout || 15000);
      return {url: t.url, title: t.title || '', loaded: t.status === 'complete', reused: got.reused};
    }
    case 'open': {                      // a minimised window of FRIDAY's own, or reuse it; with `show` a tab the owner sees
      if (!allowedUrl(msg.url)) throw new Error('yalnız http(s) adresleri');
      if (msg.show && windows[job] === undefined) {
        let t = null;
        if (jobTabs[job]) { try { t = await chrome.tabs.update((await tabOf(job)).id, {url: msg.url}); } catch (e) { t = null; } }
        if (!t) {
          const got = await ownerTab(new URL(msg.url).href, false);
          t = got.tab; jobTabs[job] = {id: t.id, mine: got.mine};
          await remember();
          await front(t);
        }
        t = await waitLoaded(t.id, msg.timeout || 45000);
        return {url: t.url};
      }
      if (jobTabs[job]) { delete jobTabs[job]; await remember(); }      // shown before; from here on it works out of sight
      if (windows[job] !== undefined) {
        try {
          const tab = await tabOf(job);
          await chrome.tabs.update(tab.id, {url: msg.url});
          if (msg.show) await front(tab);
          const t = await waitLoaded(tab.id, msg.timeout || 45000);
          return {url: t.url};
        } catch (e) { delete windows[job]; await remember(); }
      }
      const w = await chrome.windows.create({url: msg.url, focused: false, state: 'minimized'});
      windows[job] = w.id;
      await remember();
      const t = await waitLoaded(w.tabs[0].id, msg.timeout || 45000);
      return {url: t.url};
    }
    case 'show': {
      await front(await tabOf(job));
      return true;
    }
    case 'hide': {
      if (jobTabs[job]) return true;                       // the owner's own window is theirs to put away
      const tab = await tabOf(job);
      await chrome.windows.update(tab.windowId, {state: 'minimized'});
      return true;
    }
    case 'close': {
      const wid = windows[job], mineTab = jobTabs[job];
      delete windows[job]; delete jobTabs[job];
      await remember();
      if (mineTab && mineTab.mine) { try { await chrome.tabs.remove(mineTab.id); } catch (e) {} }
      if (wid !== undefined) { try { await chrome.windows.remove(wid); } catch (e) {} }
      return true;
    }
    case 'state':
      return inPage((await tabOf(job)).id, opState, []);
    case 'type':
      return inPage((await tabOf(job)).id, opType, [String(msg.text || '')]);
    case 'send':
      return sendAndSee((await tabOf(job)).id);
    case 'observe':
      return inPage((await tabOf(job)).id, opObserve, []);
    case 'act':
      return inPage((await tabOf(job)).id, opAct, [String(msg.kind || ''), Number(msg.index), String(msg.text || ''),
                                                    String(msg.key || 'Enter')]);
    case 'status': {
      const t = await tabOf(job); return {status: t.status, url: t.url};
    }
    case 'arena_state':
      return inPage((await tabOf(job)).id, opArenaState, []);
    case 'arena_answers':
      return inPage((await tabOf(job)).id, opArenaAnswers, []);
    case 'arena_previews':
      return inPage((await tabOf(job)).id, opArenaPreviews, []);
    case 'arena_tab':
      return inPage((await tabOf(job)).id, opArenaTab, [String(msg.letter || 'A')]);
    case 'arena_type':
      return inPage((await tabOf(job)).id, opArenaType, [String(msg.text || '')]);
    case 'arena_send':
      return inPage((await tabOf(job)).id, opArenaSend, []);
    case 'chat_state':
      return inPage((await tabOf(job)).id, opChat, ['state', String(msg.site || ''), '']);
    case 'chat_type':
      return inPage((await tabOf(job)).id, opChat, ['type', String(msg.site || ''), String(msg.text || '')]);
    case 'chat_send':
      return inPage((await tabOf(job)).id, opChat, ['send', String(msg.site || ''), '']);
    case 'chat_answer':
      return inPage((await tabOf(job)).id, opChat, ['answer', String(msg.site || ''), '']);
    case 'wa_open': {                   // reuse the owner's WhatsApp tab, or open one out of sight
      try {
        const t = await waTab();
        if (t.discarded) { await chrome.tabs.reload(t.id); await waitLoaded(t.id, 45000); }
        return {reused: true};
      } catch (e) { /* none yet */ }
      const tab = await quietTab('whatsapp', 'https://web.whatsapp.com/');
      await waitLoaded(tab.id, msg.timeout || 45000);
      try { await chrome.tabs.update(tab.id, {autoDiscardable: false}); } catch (e) {}
      return {reused: false};
    }
    case 'wa_leave':                    // last resort: a call that will not close its window ends with the page
      await chrome.tabs.reload((await waTab()).id); return true;
    case 'tg_open': {
      try {
        const t = await tgTab();
        if (t.discarded) { await chrome.tabs.reload(t.id); await waitLoaded(t.id, 45000); }
        return {reused: true};
      } catch (e) { /* none yet */ }
      const tab = await quietTab('telegram', 'https://web.telegram.org/k/');
      await waitLoaded(tab.id, msg.timeout || 45000);
      try { await chrome.tabs.update(tab.id, {autoDiscardable: false}); } catch (e) {}
      return {reused: false};
    }
    case 'tg_show': {
      await front(await tgTab());
      return true;
    }
    case 'tg':
      return inPage((await tgTab()).id, opTg, [String(msg.kind || ''), {
        title: String(msg.title || ''), text: String(msg.text || ''), last: String(msg.last || '')}]);
    case 'skeleton': {
      const where = Object.hasOwn(LEARN, String(msg.site)) ? LEARN[msg.site] : '';
      if (!where) throw new Error('bu site tanınmıyor');
      const [t] = await chrome.tabs.query({url: where});
      if (!t) throw new Error('sayfa açık değil');
      return inPage(t.id, opSkeleton, []);
    }
    case 'wa_show': {
      await front(await waTab());
      return true;
    }
    case 'wa_phone': {                  // a contact with no chat yet: WhatsApp's own link, digits only
      const phone = String(msg.phone || '');
      if (!/^\d{8,15}$/.test(phone)) throw new Error('numara geçersiz');
      const t = await waTab();
      await chrome.tabs.update(t.id, {url: 'https://web.whatsapp.com/send?phone=' + phone});
      await waitLoaded(t.id, 45000);
      return true;
    }
    case 'wa_call':
      return callAll({cmd: String(msg.cmd || 'state'), what: String(msg.what || ''), data: String(msg.data || '')});
    case 'wa_call_ready': {              // pages opened before this extension version have no call code yet
      const t = await waTab();
      if ([...callPorts].some(p => p.sender.tab && p.sender.tab.id === t.id)) return {ready: true};
      await chrome.tabs.reload(t.id); await waitLoaded(t.id, 45000);
      return {ready: false, reloaded: true};
    }
    case 'wa_mute': {
      const t = await waTab(); await chrome.tabs.update(t.id, {muted: !!msg.on}); return true;
    }
    case 'wa_contacts':
      return inPage((await waTab()).id, opWaContacts, []);
    case 'wa':
      return inPage((await waTab()).id, opWa, [String(msg.kind || ''), {
        title: String(msg.title || ''), text: String(msg.text || ''), last: String(msg.last || '')}]);
    case 'page_text':
      return inPage((await tabOf(job)).id, opPageText, []);
    case 'click':
    case 'fill':
      return inPage((await tabOf(job)).id, opPage, [msg.op, {selector: String(msg.selector || ''), text: String(msg.text || ''),
                                                    value: String(msg.value || ''), clear: msg.clear !== false}]);
    case 'look': {                      // before the owner is asked: which tab, which page, what the step would reach
      const t = await tabOf(job);
      return {tab: t.id, ...await inPage(t.id, opPage, ['look', {selector: String(msg.selector || ''), text: String(msg.text || ''), step: String(msg.step || '')}])};
    }
    case 'youtube': {
      const t = await tabOf(job), kind = String(msg.kind || ''), host = hostOf(t.url || '');
      if (!/^(mark|look)$/.test(kind) && !YOUTUBE_HOSTS.test(host)) throw new Error('bu sayfada kanal işlemi yapılmaz');
      if (!YOUTUBE_HOSTS.test(host) && !/(^|\.)google\.com$/.test(host)) throw new Error('bu sayfaya bakılmaz');
      return inPage(t.id, opYoutube, [kind, {what: String(msg.what || ''), text: String(msg.text || ''), name: String(msg.name || 'resim.png'),
                                             mime: String(msg.mime || 'image/png'), data: String(msg.data || '')}]);
    }
    case 'key':
      return inPage((await tabOf(job)).id, opKey, [String(msg.key || 'Enter')]);
    case 'scroll':
      return inPage((await tabOf(job)).id, opScroll, [String(msg.direction || 'down'), Number(msg.amount || 500)]);
    case 'url': {
      const t = await tabOf(job); return {url: t.url, title: t.title};
    }
    case 'back':
      await chrome.tabs.goBack((await tabOf(job)).id); return true;
    case 'forward':
      await chrome.tabs.goForward((await tabOf(job)).id); return true;
    case 'reload':
      await chrome.tabs.reload((await tabOf(job)).id); return true;
    case 'close_tab':
      await chrome.tabs.remove((await tabOf(job)).id); return true;
    case 'screenshot': {
      const t = await tabOf(job);
      const data = await chrome.tabs.captureVisibleTab(t.windowId, {format: 'png'});
      return {data: data.split(',')[1]};
    }
    case 'attached':
      return inPage((await attachTab(job)).id, opAttached, []);
    case 'answer':
      return inPage((await attachTab(job)).id, opAnswer, []);
    case 'attach':
      return inPage((await attachTab(job)).id, opAttach, [String(msg.name || 'resim.png'), String(msg.mime || 'image/png'),
                                                      String(msg.data || '')]);
    case 'fetch': {                     // with the owner's cookies; the extension is not bound by CORS
      if (!allowedUrl(msg.url) && !/^blob:|^data:/.test(msg.url || '')) throw new Error('adres yok');
      if (/^blob:/.test(msg.url)) return inPage((await attachTab(job)).id, opBlob, [msg.url]);
      if (/^data:/.test(msg.url)) { const m = msg.url.match(/^data:([^;,]+)?(;base64)?,(.*)$/s);
        if (!m || !m[2]) throw new Error('adres yok'); return {mime: m[1] || 'image/png', data: m[3]}; }
      if (!COOKIE_HOSTS.test(hostOf(msg.url))) throw new Error('bu siteye çerezle istek gönderilmez');
      const r = await fetch(msg.url, {credentials: 'include'});
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const b = new Uint8Array(await r.arrayBuffer());
      let s = '';
      for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
      return {mime: (r.headers.get('content-type') || 'image/png').split(';')[0], data: btoa(s)};
    }
    default:
      throw new Error('bilinmeyen işlem: ' + msg.op);
  }
}

// ── the operations that run inside the page (fixed code, never sent by FRIDAY) ──

// One chat site's page (ChatGPT, Claude, Copilot, Grok, Le Chat, Perplexity): read its state, type, send, and
// read the last answer with its code blocks. Every selector lives here; FRIDAY only names the site.
function opChat(kind, site, text) {
  const SITES = {
    chatgpt: {editor: '#prompt-textarea, div.ProseMirror[contenteditable=true], textarea[name="prompt-textarea"]',
              send: 'button[data-testid="send-button"], button#composer-submit-button, button[aria-label*="Send" i], button[aria-label*="Gönder" i]',
              stop: 'button[data-testid="stop-button"], button[aria-label*="Stop" i], button[aria-label*="Durdur" i]',
              answer: '[data-message-author-role="assistant"]',
              login: /auth\.openai\.com|\/auth\/login|\/log-in/i},
    claude:  {editor: 'div.ProseMirror[contenteditable=true], [contenteditable=true][role=textbox], fieldset textarea',
              send: 'button[aria-label*="Send" i], button[aria-label*="Gönder" i], button[type=submit]',
              stop: 'button[aria-label*="Stop" i], button[aria-label*="Durdur" i]',
              answer: '.font-claude-response, .font-claude-message, [data-testid="assistant-message"]',
              streaming: '[data-is-streaming="true"]', login: /\/login|\/magic-link|\/onboarding/i},
    copilot: {editor: 'textarea#userInput, textarea[placeholder], [contenteditable=true][role=textbox]',
              send: 'button[aria-label*="Submit" i], button[aria-label*="Send" i], button[title*="Submit" i], button[aria-label*="Gönder" i]',
              stop: 'button[aria-label*="Stop" i], button[aria-label*="Durdur" i]',
              answer: '[data-content="ai-message"], [class*="ai-message"]', login: /login\.live\.com|\/signin/i},
    grok:    {editor: 'textarea, div.ProseMirror[contenteditable=true], [contenteditable=true]',
              send: 'button[type=submit], button[aria-label*="Submit" i], button[aria-label*="Send" i], button[aria-label*="Gönder" i]',
              stop: 'button[aria-label*="Stop" i], button[aria-label*="Durdur" i]',
              answer: '.message-bubble, [class*="response-content"]', login: /accounts\.x\.ai|\/sign-in/i},
    mistral: {editor: 'textarea, div.ProseMirror[contenteditable=true]',
              send: 'button[type=submit], button[aria-label*="Send" i], button[aria-label*="Gönder" i]',
              stop: 'button[aria-label*="Stop" i], button[aria-label*="Durdur" i]',
              answer: '[data-message-author-role="assistant"], [class*="assistant"] .prose, .prose', login: /auth\.mistral\.ai|\/login/i},
    perplexity: {editor: '#ask-input, textarea, [contenteditable=true][role=textbox]',
              send: 'button[aria-label*="Submit" i], button[aria-label*="Send" i], button[aria-label*="Gönder" i]',
              stop: 'button[aria-label*="Stop" i], button[aria-label*="Durdur" i]',
              answer: '.prose', login: /\/login|\/signin/i},
  };
  const S = SITES[site];
  if (!S) return {ok: false, why: 'bilinmeyen site: ' + site};
  // FRIDAY works in a MINIMISED window: Chrome may lay its page out at 0×0 and still call it 'visible', so a
  // size test there would find no editor on any site (the audit of 21.12.2026: all six "yazı kutusu yok").
  const hidden = document.visibilityState === 'hidden' || window.innerWidth < 200 || window.innerHeight < 200;
  const shown = e => { const cs = getComputedStyle(e); return cs.visibility !== 'hidden' && cs.display !== 'none' &&
                       !e.closest('[hidden],[aria-hidden="true"]'); };
  const vis = e => { const r = e.getBoundingClientRect();
                     return shown(e) && (hidden || (r.width > 4 && r.height > 4)); };
  const pick = sel => { try { return [...document.querySelectorAll(sel)]; } catch (e) { return []; } };
  const all = sel => { const v = pick(sel).filter(vis); return v.length ? v : (hidden ? pick(sel).filter(shown) : v); };
  // A site's own selector first; if its page changed, any text box the page shows (not a search field)
  const GENERIC = 'textarea:not([type=search]), [contenteditable=true][role=textbox], div[contenteditable=true]:not(.ql-clipboard)';
  const editor = () => { let eds = all(S.editor);
                         if (!eds.length) eds = all(GENERIC).filter(e => !/search|ara/i.test(
                             (e.getAttribute('aria-label') || '') + (e.getAttribute('placeholder') || '') +
                             (e.getAttribute('name') || '')) || e.tagName !== 'INPUT');
                         return eds[eds.length - 1] || null; };
  const answers = () => [...document.querySelectorAll(S.answer)].filter(e => (e.innerText || '').trim().length > 0);
  // News of the site laid over its whole page ("Mistral 5 ile tanışın", 25.12.2026) hides the text box behind it. Escape puts it away; if it
  // stays, its own close button. Never one that buys, agrees or signs in, and a box that speaks of terms is left to the owner.
  const popup = () => {
    const box = [...document.querySelectorAll('[role=dialog],[role=alertdialog],dialog[open]')].filter(vis).pop();
    if (!box) return false;
    const n = (window.__fridayPopup = (window.__fridayPopup || 0) + 1);
    if (n > 6) return false;                                    // it will not go: what the page asks for is the owner's to answer
    if (n % 2) {
      (box.contains(document.activeElement) ? document.activeElement : box)
          .dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', code: 'Escape', keyCode: 27, which: 27, bubbles: true}));
      return true;
    }
    if (/şartlar|koşullar|gizlilik|çerez|sözleşme|terms|privacy|cookie|consent|agreement/i.test(box.innerText || '')) return true;
    const say = e => ((e.innerText || '') + ' ' + (e.getAttribute('aria-label') || '')).trim();
    const b = [...box.querySelectorAll('button,[role=button]')].filter(vis).find(e =>
        /kapat|close|dismiss|şimdi değil|not now|daha sonra|later|skip|atla|devam et|devam edin|continue to/i.test(say(e)) &&
        !/yükselt|upgrade|satın|buy|subscri|abone|kabul|accept|agree|onayla|izin|allow|dene|try|google|apple|microsoft|e-?posta|email/i.test(say(e)));
    if (b) b.click();
    return true;
  };
  const LIMIT = /(you'?ve|you have) (reached|hit) (the|your|our)[^.]{0,40}limit|usage (cap|limit)|out of (free )?messages|message limit|limit (resets|will reset)|try again (in|after|later|at)|too many (requests|messages)|rate limit|sınırına ulaştın|limitine ulaştın|mesaj sınırı|daha sonra tekrar dene/i;
  if (kind === 'state') {
    const ed = editor();
    const covered = !ed && !S.login.test(location.href) && popup();
    const busy = all(S.stop).length > 0 || (S.streaming ? document.querySelector(S.streaming) !== null : false);
    const captcha = [...document.querySelectorAll('iframe')].some(f =>
        /recaptcha\/.*bframe|hcaptcha|challenges\.cloudflare|turnstile/.test(f.src || '') && vis(f));
    const btnLogin = [...document.querySelectorAll('a,button')].some(b =>
        /^\s*(log ?in|sign ?in|sign ?up|get started|continue with .{1,20}|oturum aç|giriş yap|giriş|kaydol|kayıt ol|başlayın|başla)\s*$/i
            .test(b.innerText || '') && shown(b));
    const login = S.login.test(location.href) || (!ed && !covered && btnLogin);
    const buttons = ed ? [] : [...document.querySelectorAll('button,a[role=button],a')].filter(shown)
        .map(b => (b.innerText || b.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ')).filter(Boolean)
        .slice(0, 10);
    const notes = [...document.querySelectorAll('[role=alert],[role=dialog],[role=status],[class*="toast" i],[class*="banner" i],[class*="limit" i]')]
        .filter(vis).map(e => (e.innerText || '').trim()).filter(Boolean).join(' | ').slice(0, 1500);
    const ans = answers();
    const last = ans[ans.length - 1];
    const lastText = last ? (last.innerText || '') : '';
    const limit = LIMIT.test(notes) || LIMIT.test(lastText.slice(-600)) ? (notes || lastText.slice(-300)) : '';
    return {editor: !!ed, busy, login, captcha, limit, notes, url: location.href, answers: ans.length,
            text: lastText.slice(-1500), title: document.title.slice(0, 80), buttons};
  }
  if (kind === 'type') {
    const ed = editor();
    if (!ed) return {ok: false, why: 'görünür yazı kutusu yok'};
    ed.scrollIntoView({block: 'center'});
    ed.focus();
    if (ed.tagName === 'TEXTAREA') {
      const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
      setter.call(ed, text); ed.dispatchEvent(new Event('input', {bubbles: true}));
    } else {
      const sel = window.getSelection(); const range = document.createRange();
      range.selectNodeContents(ed); sel.removeAllRanges(); sel.addRange(range);
      if (!document.execCommand('insertText', false, text)) {
        const p = document.createElement('p'); p.textContent = text; ed.replaceChildren(p);
        ed.dispatchEvent(new InputEvent('input', {bubbles: true, inputType: 'insertText', data: text}));
      }
    }
    const now = ed.value || ed.innerText || '';
    return {ok: now.replace(/\s+/g, ' ').indexOf(text.replace(/\s+/g, ' ').slice(0, 30)) >= 0, why: 'yazı kutuya girmedi'};
  }
  if (kind === 'send') {
    const b = all(S.send).find(b => !b.disabled && b.getAttribute('aria-disabled') !== 'true');
    if (b) { b.click(); return {ok: true, how: 'button'}; }
    const ed = editor();
    if (ed) {
      ed.focus();
      ed.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true}));
      return {ok: true, how: 'enter'};
    }
    return {ok: false, why: 'gönder düğmesi yok'};
  }
  if (kind === 'answer') {
    const ans = answers();
    const last = ans[ans.length - 1];
    if (!last) return {text: '', codes: [], count: 0, url: location.href};
    const codes = [...last.querySelectorAll('pre')].map(p => {
      const c = p.querySelector('code') || p;
      const lang = ((c.className || '').match(/language-([\w+#-]+)/) || ['', ''])[1];
      return {lang, code: c.textContent || ''};
    }).filter(c => c.code.trim().length > 0);
    return {text: (last.innerText || '').slice(0, 200000), codes, count: ans.length, url: location.href};
  }
  return {ok: false, why: 'bilinmeyen işlem'};
}

// WhatsApp Web: every selector lives here; FRIDAY only names the step. `send` re-checks, in the same instant it
// presses the button, that the open chat, the text in the box and the last message are the ones FRIDAY decided on.
function opWa(kind, a) {
  const clean = s => (s || '').replace(/[\u200b\u200e\u200f\u2066-\u2069]/g, '').replace(/\s+/g, ' ').trim();
  const words = el => { const c = el.cloneNode(true);                       // emoji are pictures with an alt text
    c.querySelectorAll('img[alt]').forEach(i => i.replaceWith(i.getAttribute('alt')));
    c.querySelectorAll('br').forEach(b => b.replaceWith(' ')); return clean(c.textContent); };
  const side = document.querySelector('#pane-side');
  const main = document.querySelector('#main');
  const header = main && main.querySelector('header');
  const titleOf = () => { if (!header) return '';
    const t = header.querySelector('[data-testid="conversation-info-header-chat-title"], span[dir="auto"][title], span[dir="auto"]');
    return t ? clean(t.getAttribute('title') || words(t)) : ''; };
  const composer = () => main && main.querySelector('footer [contenteditable="true"]');
  const boxText = () => { const c = composer(); return c ? words(c) : ''; };
  const search = () => document.querySelector('#side [contenteditable="true"], #side input[type="text"], #side input[role="textbox"]');
  const rows = () => {
    const found = [...document.querySelectorAll('#pane-side [role="row"], #pane-side [role="listitem"]')];
    return found.filter(r => !found.some(o => o !== r && r.contains(o))).map(r => {
      const t = r.querySelector('span[dir="auto"][title], span[title]');
      if (!t) return null;
      const badge = [...r.querySelectorAll('[aria-label]')].find(e =>
          /unread|okunmamış/i.test(e.getAttribute('aria-label')));
      const n = badge ? parseInt((words(badge).match(/\d+/) || badge.getAttribute('aria-label').match(/\d+/) || ['1'])[0], 10) : 0;
      const others = [...r.querySelectorAll('span[title], span[dir="ltr"], span[dir="auto"]')]
          .filter(e => e !== t && !t.contains(e) && !e.contains(t) && !(badge && (badge.contains(e) || e.contains(badge))));
      return {row: r, el: t, title: clean(t.getAttribute('title') || words(t)), unread: n,
              preview: others.length ? words(others[0]).slice(0, 200) : '',
              group: !!r.querySelector('[data-icon^="default-group"]')};
    }).filter(Boolean);
  };
  const messages = () => {
    if (!main) return [];
    // a sticker or a picture may come without WhatsApp's own in/out class: then the row itself is taken
    const known = [...main.querySelectorAll('.message-in, .message-out')];
    const bare = [...main.querySelectorAll('[data-id]')].filter(r => !r.querySelector('.message-in, .message-out, [data-id]') &&
        !r.closest('.message-in, .message-out') && r.querySelector('img[src^="blob:"], img[src^="data:"], video, [data-pre-plain-text]'));
    const inOrder = (x, y) => x.compareDocumentPosition(y) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1;
    const authorOf = m => { const p = m.querySelector('[data-pre-plain-text]');
      return p ? clean((p.getAttribute('data-pre-plain-text').match(/^\[[^\]]*\]\s*(.*?):\s*$/) || [])[1]) : ''; };
    const mine = new Set([...main.querySelectorAll('.message-out')].map(authorOf).filter(Boolean));
    const chat = titleOf(), area = main.getBoundingClientRect();
    // Whose message is it? The first sign that says so: WhatsApp's class, the id, the writer's name, the ticks (only
    // one's own messages have them), and last the side of the page it stands on.
    const isOut = (m, id) => {
      if (m.classList.contains('message-out')) return true;
      if (m.classList.contains('message-in')) return false;
      if (/^(true|false)_/.test(id)) return id.startsWith('true_');
      const who = authorOf(m);
      if (who && mine.has(who)) return true;
      if (who && same(who, chat)) return false;
      if (m.querySelector('[data-icon^="msg-"], [data-icon*="check"], [data-icon^="tail-out"]') || [...m.querySelectorAll('[aria-label]')]
          .some(e => /^(read|delivered|sent|pending|okundu|teslim edildi|iletildi|gönderildi|bekliyor)$/i.test(clean(e.getAttribute('aria-label'))))) return true;
      if (m.querySelector('[data-icon^="tail-in"]')) return false;
      const b = (m.querySelector('[data-pre-plain-text], img[src^="blob:"], video') || m).getBoundingClientRect();
      return area.width > 200 && b.width > 0 && b.left + b.width / 2 > area.left + area.width * 0.6;
    };
    return [...known, ...bare].sort(inOrder).map(m => {
      const holder = m.closest('[data-id]') || m.querySelector('[data-id]');
      const pre = m.querySelector('[data-pre-plain-text]');
      const meta = pre ? (pre.getAttribute('data-pre-plain-text').match(/^\[([^\]]*)\]\s*(.*?):\s*$/) || []) : [];
      const spans = [...m.querySelectorAll('span.selectable-text')].filter(e => !e.parentElement.closest('span.selectable-text')
          && !e.closest('[aria-label*="Quoted" i], [aria-label*="Alıntı" i], .quoted-mention'));
      let text = spans.length ? words(spans[spans.length - 1]) : '';
      let media = '';
      if (m.querySelector('img[alt*="sticker" i], img[alt*="çıkartma" i], [aria-label*="sticker" i], [aria-label*="çıkartma" i]')) media = 'çıkartma';
      else if (m.querySelector('[data-icon*="audio"], [data-icon*="ptt"], audio')) media = 'sesli mesaj';
      else if (m.querySelector('video, [data-icon*="video"]')) media = 'video';
      else if (m.querySelector('[data-icon*="document"]')) media = 'belge';
      else if (m.querySelector('img[src^="blob:"]')) media = 'fotoğraf';
      const icon = m.querySelector('[data-icon^="msg-"]');
      const id = (holder || m).getAttribute('data-id') || '';
      return {id, out: isOut(m, id),
              text: text.slice(0, 4000), media: media || (text ? '' : 'medya'), time: meta[1] || '', author: clean(meta[2]),
              tick: icon ? icon.getAttribute('data-icon').replace('msg-', '') : ''};
    }).filter(m => m.id).slice(-40);
  };
  const press = el => ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'].forEach(n =>
      el.dispatchEvent(new (n.startsWith('pointer') ? PointerEvent : MouseEvent)(n, {bubbles: true, cancelable: true, view: window, button: 0})));
  const put = (box, text) => {
    box.focus();
    if (box.tagName === 'INPUT') {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(box, text);
      box.dispatchEvent(new Event('input', {bubbles: true}));
      return;
    }
    const sel = window.getSelection(), range = document.createRange();
    range.selectNodeContents(box); sel.removeAllRanges(); sel.addRange(range);
    document.execCommand(text ? 'insertText' : 'delete', false, text);
  };
  const same = (x, y) => clean(x).toLocaleLowerCase('tr') === clean(y).toLocaleLowerCase('tr');

  if (kind === 'state') {
    const elsewhere = [...document.querySelectorAll('[role="dialog"] button, [data-animate-modal-body] button')]
        .some(b => /^(use here|burada kullan)$/i.test(words(b)));
    return {ready: !!side, elsewhere, open: titleOf(),
            login: !side && !!document.querySelector('canvas, [data-ref], [data-testid="link-device-qrcode"]')};
  }
  if (kind === 'chats') return {ready: !!side, open: titleOf(), chats: rows().map(({row, el, ...r}) => r)};
  if (kind === 'open') {
    if (same(titleOf(), a.title)) return {ok: true, already: true};
    const hit = rows().filter(r => same(r.title, a.title));
    if (hit.length > 1) return {ok: false, many: hit.length, why: 'aynı adla ' + hit.length + ' sohbet var'};
    if (!hit.length) return {ok: false, why: 'listede yok'};
    press(hit[0].el);
    return {ok: true};
  }
  if (kind === 'search') {
    const box = search();
    if (!box) return {ok: false, why: 'arama kutusu yok'};
    put(box, a.text);
    return {ok: true};
  }
  if (kind === 'read') {
    const list = messages();
    // in a chat with one person nobody but that person and the owner writes; the title is never a writer in a group
    const own = new Set(list.filter(m => m.out).map(m => m.author));
    const people = new Set(list.filter(m => !m.out && m.author && !own.has(m.author) && !same(m.author, titleOf())).map(m => m.author));
    const sub = header ? [...header.querySelectorAll('span[title]')].map(e => e.getAttribute('title')).slice(1).join(' ') : '';
    return {title: titleOf(), draft: boxText(), composer: !!composer(), messages: list,
            group: list.some(m => /@g\.us/.test(m.id)) ? 'kimlik' : people.size > 1 ? people.size + ' ayrı yazan'
                   : (sub.match(/,/g) || []).length >= 2 ? 'katılımcı listesi' : ''};
  }
  if (kind === 'type') {
    const box = composer();
    if (!box) return {ok: false, why: 'yazı kutusu yok'};
    if (!same(titleOf(), a.title)) return {ok: false, why: 'başka sohbet açık'};
    if (boxText()) return {ok: false, draft: true, why: 'kutuda yarım yazı var'};
    put(box, a.text);
    return {ok: true};
  }
  if (kind === 'clear') {                       // only FRIDAY's own text is ever removed
    const now = boxText();
    if (now && clean(a.text).startsWith(now)) put(composer(), '');
    return {ok: true};
  }
  if (kind === 'send') {
    if (!same(titleOf(), a.title)) return {ok: false, why: 'başka sohbet açık'};
    if (boxText() !== clean(a.text)) return {ok: false, why: 'kutudaki yazı beklenen değil'};
    const list = messages();
    if ((list.length ? list[list.length - 1].id : '') !== a.last) return {ok: false, changed: true, why: 'yeni mesaj geldi'};
    const icon = main.querySelector('footer [data-icon="send"], footer [data-icon*="send-filled"]');
    const b = (icon && icon.closest('button, [role="button"]')) ||
        [...main.querySelectorAll('footer button')].find(x => /^(send|gönder)$/i.test(x.getAttribute('aria-label') || ''));
    if (!b) return {ok: false, why: 'gönder düğmesi yok'};
    b.click();
    return {ok: true};
  }
  return {ok: false, why: 'bilinmeyen adım'};
}

// The address book WhatsApp Web itself keeps in this browser (names and numbers only, never messages).
async function opWaContacts() {
  const list = indexedDB.databases ? await indexedDB.databases() : [];
  if (!list.some(d => d.name === 'model-storage')) return {ok: false, why: 'WhatsApp rehberi bu tarayıcıda yok', contacts: []};
  const db = await new Promise((res, rej) => { const r = indexedDB.open('model-storage');
    r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  try {
    if (![...db.objectStoreNames].includes('contact')) return {ok: false, why: 'rehber tablosu yok', contacts: []};
    const all = await new Promise((res, rej) => { const r = db.transaction('contact', 'readonly').objectStore('contact').getAll();
      r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
    const str = v => typeof v === 'string' ? v : (v && (v._serialized || v.user)) || '';
    return {ok: true, contacts: all.slice(0, 20000).map(c => ({id: str(c.id), phone: str(c.phoneNumber),
      name: str(c.name), push: str(c.pushname) || str(c.verifiedName), saved: !!c.isAddressBookContact || !!c.name}))};
  } finally { db.close(); }
}

// Telegram Web, both versions (…/k/ and …/a/), written from their public source code. The same steps and the same checks as opWa.
function opTg(kind, a) {
  const clean = s => (s || '').replace(/[\u200b\u200e\u200f\u2066-\u2069]/g, '').replace(/\s+/g, ' ').trim();
  const words = (el, drop) => { if (!el) return ''; const c = el.cloneNode(true);
    if (drop) c.querySelectorAll(drop).forEach(e => e.remove());
    c.querySelectorAll('img[alt]').forEach(i => i.replaceWith(i.getAttribute('alt')));
    c.querySelectorAll('br').forEach(b => b.replaceWith(' ')); return clean(c.textContent); };
  const same = (x, y) => clean(x).toLocaleLowerCase('tr') === clean(y).toLocaleLowerCase('tr');
  const K = !!document.querySelector('#column-left, #auth-pages') || /^\/k/.test(location.pathname);
  const q = s => document.querySelector(s);
  const chat = K ? (q('.chats-container .chat.active') || q('#column-center .chat')) : q('#MiddleColumn');
  const S = K ? {
    list: '#column-left', rows: '#column-left .chatlist-chat', name: '.peer-title', badge: '.dialog-subtitle-badge-unread.unread, .dialog-subtitle-badge-unread',
    preview: '.dialog-subtitle', title: '.topbar .peer-title, .chat-info .peer-title', box: '.chat-input .input-message-input[contenteditable="true"]',
    button: '.chat-input .btn-send', msg: '.bubble[data-mid]:not(.service):not(.is-date):not(.is-sponsored)', text: '.message',
    drop: '.time, .reactions, reactions-element, .reply, .bubble-name, .web, .webpage', who: '.bubble-name .peer-title, .colored-name .peer-title, .name .peer-title',
    search: '#column-left .input-search input, #column-left input.input-search-input'
  } : {
    list: '#LeftColumn', rows: '#LeftColumn .Chat.chat-item-clickable, #LeftColumn .ListItem.chat-item-clickable', name: '.fullName', badge: '[data-testid="chat-unread"]',
    preview: '.subtitle .last-message, .subtitle', title: '.MiddleHeader .ChatInfo .fullName', box: '#editable-message-text[contenteditable="true"]',
    button: '.main-button', msg: '.message-list-item[data-message-id]', text: '.text-content',
    drop: '.MessageMeta, .Reactions, .message-subheader, .EmbeddedMessage, .WebPage', who: '.sender-title', search: '#telegram-search-input'
  };
  const own = e => K ? e.classList.contains('is-out') : e.classList.contains('own');
  const titleOf = () => { const t = chat && chat.querySelector(S.title); return t ? words(t) : ''; };
  const composer = () => { const b = chat && [...chat.querySelectorAll(S.box)].filter(e => !e.closest('.fake-wrapper, .clone')); return b && b.length ? b[0] : null; };
  const boxText = () => { const c = composer(); return c ? words(c) : ''; };
  const ident = r => K ? (r.dataset.peerId || '') : ((r.querySelector('a[href^="#"]') || r).getAttribute('href') || '').replace('#', '');
  const isGroup = r => /^-/.test(ident(r)) || r.classList.contains('group');
  const rows = () => { const seen = new Set();
    return [...document.querySelectorAll(S.rows)].filter(r => getComputedStyle(r).display !== 'none').map(r => {
      const t = r.querySelector(S.name), id = ident(r);
      if (!t || (id && seen.has(id))) return null;
      seen.add(id);
      const b = r.querySelector(S.badge), n = b ? parseInt(words(b), 10) || (words(b) || b.classList.contains('unread') ? 1 : 0) : 0;
      return {row: r, title: words(t), unread: n, preview: words(r.querySelector(S.preview), S.badge + ', .dialog-subtitle-badge').slice(0, 200), group: isGroup(r)};
    }).filter(Boolean); };
  const messages = () => !chat ? [] : [...chat.querySelectorAll(S.msg)].map(m => {
    const t = m.querySelector(S.text), out = own(m);
    const cls = m.className + ' ' + [...m.querySelectorAll('[class]')].slice(0, 60).map(e => typeof e.className === 'string' ? e.className : '').join(' ');
    const media = /sticker/i.test(cls) ? 'çıkartma' : /voice|\baudio/i.test(cls) ? 'sesli mesaj' : /\bvideo|round/i.test(cls) ? 'video' :
                  /\bphoto|media-photo/i.test(cls) ? 'fotoğraf' : /document|\bFile\b/.test(cls) ? 'belge' : '';
    const text = words(t, S.drop).slice(0, 4000);
    const who = m.querySelector(S.who);
    return {id: String(K ? m.dataset.mid : m.dataset.messageId), out, text, media: text ? '' : media || 'medya', time: '',
            author: out ? '' : words(who) || titleOf(), tick: ''};
  }).slice(-40);
  const press = el => ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'].forEach(n =>
      el.dispatchEvent(new (n.startsWith('pointer') ? PointerEvent : MouseEvent)(n, {bubbles: true, cancelable: true, view: window, button: 0, detail: 1})));
  const put = (box, text) => {
    box.focus();
    if (box.tagName === 'INPUT') {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(box, text);
      box.dispatchEvent(new Event('input', {bubbles: true}));
      return;
    }
    const sel = window.getSelection(), range = document.createRange();
    range.selectNodeContents(box); sel.removeAllRanges(); sel.addRange(range);
    document.execCommand(text ? 'insertText' : 'delete', false, text);
  };
  const auth = q('#auth-pages, #auth-qr-form, #auth-phone-number-form, #auth-code-form, #auth-password-form');
  const ready = !!q(S.list) && !(auth && getComputedStyle(auth).display !== 'none' && !rows().length);
  if (kind === 'state') return {ready, elsewhere: false, login: !!auth && !ready, open: titleOf()};
  if (kind === 'chats') return {ready, open: titleOf(), chats: rows().map(({row, ...r}) => r)};
  if (kind === 'open') {
    if (same(titleOf(), a.title)) return {ok: true, already: true};
    const hit = rows().filter(r => same(r.title, a.title));
    if (hit.length > 1) return {ok: false, many: hit.length, why: 'aynı adla ' + hit.length + ' sohbet var'};
    if (!hit.length) return {ok: false, why: 'listede yok'};
    press(K ? hit[0].row : hit[0].row.querySelector('.ListItem-button') || hit[0].row);
    return {ok: true};
  }
  if (kind === 'search') { const box = q(S.search); if (!box) return {ok: false, why: 'arama kutusu yok'}; put(box, a.text); return {ok: true}; }
  if (kind === 'read') {
    const row = rows().find(r => same(r.title, titleOf())), list = messages();
    const first = chat && chat.querySelector(S.msg);
    const group = (row && row.group) || (K && first && /^-/.test(first.dataset.peerId || '')) || !!(chat && chat.querySelector('.MiddleHeader .group-status'));
    return {title: titleOf(), draft: boxText(), composer: !!composer(), messages: list, group: group ? 'Telegram grubu' : ''};
  }
  if (kind === 'type') {
    const box = composer();
    if (!box) return {ok: false, why: 'bu sohbete yazılamıyor'};
    if (!same(titleOf(), a.title)) return {ok: false, why: 'başka sohbet açık'};
    if (boxText()) return {ok: false, draft: true, why: 'kutuda yarım yazı var'};
    put(box, a.text);
    return {ok: true};
  }
  if (kind === 'clear') { const now = boxText(); if (now && clean(a.text).startsWith(now)) put(composer(), ''); return {ok: true}; }
  if (kind === 'send') {
    if (!same(titleOf(), a.title)) return {ok: false, why: 'başka sohbet açık'};
    if (boxText() !== clean(a.text)) return {ok: false, why: 'kutudaki yazı beklenen değil'};
    const list = messages();
    if ((list.length ? list[list.length - 1].id : '') !== a.last) return {ok: false, changed: true, why: 'yeni mesaj geldi'};
    const b = [...chat.querySelectorAll(S.button)].find(x => x.classList.contains('send'));       // the same button records voice: never then
    if (!b) return {ok: false, why: 'gönder düğmesi hazır değil'};
    if (/paid|has-paid/.test(b.className) || b.querySelector('.btn-send-stars-badge:not(.hide)')) return {ok: false, why: 'bu kişiye mesaj ücretli'};
    b.click();
    return {ok: true};
  }
  return {ok: false, why: 'bilinmeyen adım'};
}

// The skeleton of a page FRIDAY does not know yet: tags, roles, classes and labels, with every letter of the people's own words
// (names, messages) turned into "x". For the owner to send to whoever teaches FRIDAY that page.
function opSkeleton() {
  const mask = s => (s || '').replace(/\s+/g, ' ').trim().slice(0, 60).replace(/[^\s\d\p{P}]/gu, 'x').replace(/\d/g, '0');
  const KNOWN = /^(message|messages|mesaj|mesajlar|search|ara|send|gönder|like|beğen|unread( message)?|okunmamış( mesaj)?|you sent|gönderdin|chats?|sohbetler|voice clip|sesli mesaj|call|video call|arama|görüntülü arama|join|katıl|accept|decline|kabul et|reddet|active now|şimdi aktif|today|bugün|seen|görüldü|sent|gönderildi|primary|general|requests|birincil|genel|istekler)$/i;
  const show = s => { const t = (s || '').replace(/\s+/g, ' ').trim(); return KNOWN.test(t) ? t : 'x:' + mask(t); };
  const out = []; let n = 0;
  const walk = (e, d) => {
    if (n > 6000 || /^(SCRIPT|STYLE|PATH|LINK|META|NOSCRIPT)$/i.test(e.tagName)) return;
    const at = [...e.attributes].filter(x => /^(role|aria-|data-|contenteditable|type|tabindex|dir|placeholder|title|alt|href|name)/.test(x.name)).map(x => {
      if (/^(aria-label|title|alt|placeholder|aria-placeholder|aria-roledescription|aria-description)$/.test(x.name)) return `${x.name}="${show(x.value)}"`;
      if (x.name === 'href') return `href="${x.value.split('?')[0].replace(/^https?:\/\/[^/]+/, '').split('/').map(p => /^(direct|messages|t|e2ee|inbox|p|call|)$/.test(p) ? p : 'X').join('/')}"`;
      return /^(role|contenteditable|type|tabindex|dir|aria-(hidden|selected|current|expanded|checked|live|haspopup))$/.test(x.name) ? `${x.name}="${x.value.slice(0, 30)}"` : x.name;
    }).join(' ');
    const own = [...e.childNodes].filter(c => c.nodeType === 3).map(c => c.nodeValue).join(' ').trim();
    const r = e.getBoundingClientRect(), w = getComputedStyle(e).fontWeight;
    if (at || own || e.children.length !== 1) { n++; out.push('  '.repeat(Math.min(d, 40)) + e.tagName.toLowerCase() + (at ? ' ' + at : '') + (own ? ` «${show(own)}» w${w}` : '') +
      ` @${Math.round(r.left)},${Math.round(r.top)},${Math.round(r.width)}x${Math.round(r.height)}`); d++; }
    if (/^svg$/i.test(e.tagName)) return;
    for (const c of e.children) walk(c, d);
  };
  walk(document.body, 0);
  return {host: location.hostname, path: location.pathname.split('/').map(p => /^(direct|messages|t|e2ee|inbox|)$/.test(p) ? p : 'X').join('/'),
          size: innerWidth + 'x' + innerHeight, lines: out.length, text: out.join('\n').slice(0, 900000)};
}

function opState() {
  // In a minimised window the page lays nothing out (sizes read 0): there only the style is judged.
  const hidden = document.visibilityState === 'hidden';
  const vis = e => { const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
                     return (hidden || (r.width > 30 && r.height > 8)) &&
                            cs.visibility !== 'hidden' && cs.display !== 'none'; };
  const eds = [...document.querySelectorAll('rich-textarea [contenteditable=true]:not(.ql-clipboard), div.ql-editor[contenteditable=true], ' +
      '[contenteditable=true][role=textbox], textarea')].filter(vis);
  const stop = [...document.querySelectorAll('button')].some(b =>
      /stop|durdur/i.test((b.getAttribute('aria-label') || '') + ' ' + (b.className || '')) && vis(b));
  const captcha = [...document.querySelectorAll('iframe')].some(f =>
      /recaptcha\/.*bframe|hcaptcha|challenges\.cloudflare/.test(f.src || '') && vis(f));
  const login = /accounts\.google\.com|ServiceLogin|signin/i.test(location.href) ||
      (!eds.length && [...document.querySelectorAll('a,button')].some(b =>
          /^\s*(sign in|oturum aç|giriş yap)\s*$/i.test(b.innerText || '') && vis(b)));
  const resp = [...document.querySelectorAll('model-response, .model-response, [data-response]')];
  const last = resp[resp.length - 1];
  // In FRIDAY's minimised window a lazily loaded picture never gets its address: load it now, and hand over
  // only real addresses (an empty one made "adres yok" — 21.12.2026, Gemini had drawn the picture).
  const pics = last ? [...last.querySelectorAll('img')] : [];
  pics.forEach(i => { if (i.loading === 'lazy') i.loading = 'eager'; });
  const imgs = pics
      .filter(i => (i.naturalWidth || i.width) >= 256 && !/avatar|profile|icon/i.test(i.className + i.alt))
      .map(i => i.currentSrc || i.src || i.getAttribute('data-src') || '')
      .filter(u => /^(https?:|blob:|data:image\/)/.test(u));
  const acct = [...document.querySelectorAll('a[aria-label*="@"], button[aria-label*="@"], [data-email]')]
      .map(e => e.getAttribute('data-email') || e.getAttribute('aria-label') || '')
      .map(t => (t.match(/[\w.+-]+@[\w-]+(\.[\w-]+)+/) || [''])[0]).find(Boolean) || '';
  return {editor: eds.length > 0, stop, captcha, login, url: location.href, responses: resp.length,
          account: acct, text: last ? (last.innerText || '').slice(0, 1500) : '', imgs};
}

function opType(text) {
  const hidden = document.visibilityState === 'hidden' || window.innerWidth < 200;      // a minimised window lays nothing out
  const vis = e => { const r = e.getBoundingClientRect(); return hidden || (r.width > 30 && r.height > 8); };
  const eds = [...document.querySelectorAll('rich-textarea [contenteditable=true]:not(.ql-clipboard), div.ql-editor[contenteditable=true], ' +
      '[contenteditable=true][role=textbox], textarea')].filter(vis);
  const ed = eds[eds.length - 1];
  if (!ed) return {ok: false, why: 'görünür yazı kutusu yok'};
  ed.scrollIntoView({block: 'center'});
  ed.focus();
  if (ed.tagName === 'TEXTAREA') {
    ed.value = text; ed.dispatchEvent(new Event('input', {bubbles: true}));
  } else {
    const sel = window.getSelection(); const range = document.createRange();
    range.selectNodeContents(ed); sel.removeAllRanges(); sel.addRange(range);
    if (!document.execCommand('insertText', false, text)) {
      const p = document.createElement('p'); p.textContent = text; ed.replaceChildren(p);
      ed.dispatchEvent(new InputEvent('input', {bubbles: true, inputType: 'insertText', data: text}));
    }
  }
  const now = ed.value || ed.innerText || '';
  return {ok: now.indexOf(text.slice(0, 30)) >= 0, why: 'yazı kutuya girmedi'};
}

function opSendStep(press) {
  // One look at the box, the button and the conversation; `press` ('button' | 'enter') presses first. Nothing waits in here: in a
  // minimised window Chrome lets a page's own timers run once a second, later once a minute.
  const hidden = document.visibilityState === 'hidden' || window.innerWidth < 200;
  const vis = e => { const r = e.getBoundingClientRect(); return hidden || (r.width > 4 && r.height > 4); };
  const eds = [...document.querySelectorAll('rich-textarea [contenteditable=true]:not(.ql-clipboard), div.ql-editor[contenteditable=true], ' +
      '[contenteditable=true][role=textbox], textarea')].filter(vis);
  const ed = eds[eds.length - 1];
  const found = [...document.querySelectorAll('button')].filter(vis).filter(b => {
    const name = (b.getAttribute('aria-label') || '') + ' ' + (b.className || '');
    return /send|gönder/i.test(name) && !/feedback|geri bildirim|share|paylaş/i.test(name); });
  const ready = found.find(b => !b.disabled && b.getAttribute('aria-disabled') !== 'true');
  if (press === 'button' && ready) ready.click();
  if (press === 'enter' && ed) {
    ed.focus();
    ed.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true, cancelable: true}));
  }
  return {text: ed ? (ed.value || ed.innerText || '').trim() : '', hidden,
          count: document.querySelectorAll('user-query, .user-query, model-response, .model-response, [data-response]').length,
          button: ready ? 'hazır' : found.length ? 'kapalı' : 'yok'};
}

async function sendAndSee(tabId) {
  // Press send and see it go: the box empties or an answer begins. A press the page did not take left FRIDAY waiting four minutes for a
  // picture nobody had asked for.
  const wait = ms => new Promise(done => setTimeout(done, ms));
  const look = press => inPage(tabId, opSendStep, [press || '']);
  const first = await look();
  if (!first || !first.text) return {sent: false, why: 'yazı kutusu boş', hidden: !!(first && first.hidden)};
  let now = first;
  for (let i = 0; i < 4; i++) {
    for (let t = 0; t < 8 && now.button !== 'hazır'; t++) { await wait(250); now = await look(); }
    const how = now.button === 'hazır' && i % 2 === 0 ? 'button' : 'enter';
    now = await look(how);
    for (let t = 0; t < 8; t++) {
      if (now.text !== first.text || now.count > first.count) return {sent: true, how};
      await wait(250); now = await look();
    }
  }
  return {sent: false, hidden: now.hidden, why: 'yazı kutuda kaldı (gönder düğmesi: ' + now.button + (now.hidden ? ', pencere küçültülmüş' : '') + ')'};
}

function opAnswer() {
  // The last answer: its text and every code block in it, exactly as written.
  const resp = [...document.querySelectorAll('model-response, .model-response, [data-response]')];
  const last = resp[resp.length - 1];
  if (!last) return {text: '', codes: [], canvas: false};
  const codes = [...last.querySelectorAll('pre')].map(p => {
    const c = p.querySelector('code') || p; return c.textContent || '';
  }).filter(t => t.trim().length > 0);
  const canvas = !!last.querySelector('immersive-entry-chip, [data-test-id*="immersive"], .immersive-entry-chip');
  return {text: (last.innerText || '').slice(0, 200000), codes, canvas};
}

function opAttach(name, mime, b64) {
  // Hand a picture to the page the way pasting it would.
  const bin = atob(b64); const u = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
  const file = new File([u], name, {type: mime});
  const dt = new DataTransfer(); dt.items.add(file);
  const hidden = document.visibilityState === 'hidden' || window.innerWidth < 200;
  const vis = e => { const r = e.getBoundingClientRect(); return hidden || (r.width > 30 && r.height > 8); };
  const eds = [...document.querySelectorAll('rich-textarea [contenteditable=true]:not(.ql-clipboard), div.ql-editor[contenteditable=true], ' +
      '[contenteditable=true][role=textbox], textarea')].filter(vis);
  const ed = eds[eds.length - 1];
  if (ed) {
    ed.focus();
    ed.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true}));
  }
  const inp = [...document.querySelectorAll('input[type=file]')].pop();
  if (inp && !ed) {
    inp.files = dt.files; inp.dispatchEvent(new Event('change', {bubbles: true}));
  }
  return {ok: !!(ed || inp)};
}

function opObserve() {
  const out = [];
  const seen = new Set();
  const sel = 'a[href],button,input,textarea,select,[role=button],[role=link],[role=tab],[role=menuitem],[role=option],[role=checkbox],[contenteditable=true],summary,label[for]';
  document.querySelectorAll('[data-fa]').forEach(e => e.removeAttribute('data-fa'));
  for (const el of document.querySelectorAll(sel)) {
    if (out.length >= 140) break;
    const r = el.getBoundingClientRect();
    const st = getComputedStyle(el);
    if (r.width < 2 || r.height < 2 || st.visibility === 'hidden' || st.display === 'none') continue;
    if (el.disabled) continue;
    const field = /^(input|textarea|select)$/i.test(el.tagName);
    const text = (el.getAttribute('aria-label') || (field ? (el.placeholder || el.labels?.[0]?.innerText) : el.innerText) ||
                  el.getAttribute('title') || el.getAttribute('alt') || el.name || (field ? '' : el.value) || '').trim().replace(/\s+/g, ' ');
    const value = field && el.type !== 'password' ? String(el.value || '').slice(0, 60) : '';
    const key = el.tagName + '|' + text + '|' + (el.getAttribute('href') || '');
    if (seen.has(key) && el.tagName === 'A') continue;
    seen.add(key);
    const i = out.length;
    el.setAttribute('data-fa', String(i));
    out.push({i, tag: el.tagName.toLowerCase(), type: (el.getAttribute('type') || '').toLowerCase(),
              role: el.getAttribute('role') || '', text: text.slice(0, 90),
              name: (el.name || el.id || '').slice(0, 40),
              autocomplete: (el.getAttribute('autocomplete') || '').toLowerCase(),
              href: (el.getAttribute('href') || '').slice(0, 120), value,
              inview: r.top < innerHeight && r.bottom > 0,
              form: !!el.closest('form')});
  }
  const text = (document.body ? document.body.innerText : '').replace(/\n{3,}/g, '\n\n').slice(0, 3500);
  return {url: location.href, title: document.title, elements: out, text};
}

function opAct(kind, index, text, key) {
  // Acts on an element opObserve numbered (data-fa).
  const el = document.querySelector('[data-fa="' + index + '"]');
  if (!el) return {ok: false, why: 'öğe artık yok'};
  el.scrollIntoView({block: 'center'});
  if (kind === 'click') { el.click(); return {ok: true}; }
  if (kind === 'type') {
    el.focus();
    if (el.isContentEditable) {
      const r = document.createRange(); r.selectNodeContents(el); const sel = getSelection();
      sel.removeAllRanges(); sel.addRange(r); document.execCommand('insertText', false, text);
    } else {
      const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype :
                    el.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
      const d = Object.getOwnPropertyDescriptor(proto, 'value');
      if (d && d.set) d.set.call(el, text); else el.value = text;
      el.dispatchEvent(new Event('input', {bubbles: true}));
      el.dispatchEvent(new Event('change', {bubbles: true}));
    }
    return {ok: true};
  }
  if (kind === 'press') {
    el.focus();
    const o = {key, code: key, keyCode: key === 'Enter' ? 13 : 0, which: key === 'Enter' ? 13 : 0, bubbles: true, cancelable: true};
    const go = el.dispatchEvent(new KeyboardEvent('keydown', o));
    el.dispatchEvent(new KeyboardEvent('keypress', o));
    el.dispatchEvent(new KeyboardEvent('keyup', o));
    if (key === 'Enter' && go && el.form) { el.form.requestSubmit ? el.form.requestSubmit() : el.form.submit(); }
    return {ok: true};
  }
  return {ok: false, why: 'bilinmeyen: ' + kind};
}

function opArenaState() {
  const vis = e => { const r = e.getBoundingClientRect();
                     return r.width > 40 && r.height > 40 &&
                            getComputedStyle(e).visibility !== 'hidden'; };
  const pm = document.querySelector('.ProseMirror');
  let composer = pm; for (let i = 0; i < 6 && composer; i++) composer = composer.parentElement;
  const stop = !!(composer && [...composer.querySelectorAll('button')]
      .some(b => /durdur|stop/i.test(b.getAttribute('aria-label') || '')));
  const captcha = [...document.querySelectorAll('iframe')].some(f =>
      /recaptcha\/.*bframe|challenges\.cloudflare|hcaptcha/.test(f.src || '') && vis(f));
  const dialogs = [...document.querySelectorAll('[role=dialog],[role=alertdialog]')]
      .filter(vis).map(d => (d.innerText || '').slice(0, 300)).join(' | ');
  const login = /sign in|log in|giriş yap|oturum aç|continue with|ile devam|create an account|hesap oluştur/i
      .test(dialogs);
  const limit = /rate limit|too many|limit reached|sınır|daily limit|günlük/i.test(dialogs);
  const busy = [...document.querySelectorAll('main *, body *')].some(e =>
      e.childElementCount === 0 && /^(Görüntü oluşturuluyor|Oluşturuluyor|Generating|Video oluşturuluyor)/
      .test((e.innerText || '').trim()));
  return { stop, captcha, login, limit, busy, dialogs, url: location.pathname, href: location.href, editor: !!pm };
}

function opArenaAnswers() {
  const re = /^(Asistan|Assistant|Seçenek|Option|Model)\s*([AB])$/;
  const heads = [...document.querySelectorAll('span,div,p,h2,h3,h4')]
      .filter(e => e.childElementCount === 0 && re.test((e.innerText || '').trim()));
  const out = {};
  for (const h of heads) {
    const letter = re.exec(h.innerText.trim())[2];
    const others = heads.filter(o => o !== h);
    // The answer card: the largest box around this header that holds no other
    // header.
    let n = h, card = null;
    for (let i = 0; i < 14 && n.parentElement; i++) {
      n = n.parentElement;
      if (others.some(o => n.contains(o))) break;
      card = n;
    }
    if (!card) continue;
    const text = (card.innerText || '').replace(h.innerText, '').trim();
    // Arena's pictures are loading="lazy"; in a minimised window they may not
    // have decoded yet, so their laid-out size counts as much as their pixels.
    const imgs = [...card.querySelectorAll('img')]
        .filter(i => /^https?:/.test(i.src) &&
                     (i.naturalWidth >= 200 || i.getBoundingClientRect().width >= 150))
        .map(i => i.src);
    const vids = [...card.querySelectorAll('video')]
        .map(v => v.currentSrc || v.src || (v.querySelector('source') || {}).src || '')
        .filter(s => /^https?:/.test(s));
    // A real answer has media or real text; the preview tab's copy of the
    // header has neither. Later in the page = newer turn, so the last real one wins.
    const real = imgs.length + vids.length > 0 || text.length > 150;
    if (out[letter] && out[letter]._real && !real) continue;
    out[letter] = { text, imgs, vids, _real: real };
  }
  return out;
}

function opArenaPreviews() {
  return [...document.querySelectorAll('iframe')]
    .filter(f => /^https?:/.test(f.src || '') && !/recaptcha|google\.com|cloudflare/.test(f.src))
    .filter(f => { const r = f.getBoundingClientRect(); return r.width > 200 && r.height > 150; })
    .map(f => f.src);
}

function opArenaTab(letter) {
  const re = new RegExp('(^|\\s)' + letter + '(\\s|$)');
  const tab = [...document.querySelectorAll('[role=tab]')].find(t => re.test((t.innerText || '').trim()));
  if (tab) { tab.click(); return true; }
  return false;
}

function opArenaType(text) {
  const ed = document.querySelector('.ProseMirror');
  if (!ed) return {ok: false, why: 'Arena yazı kutusu yok'};
  ed.focus();
  const r = document.createRange(); r.selectNodeContents(ed); const s = getSelection();
  s.removeAllRanges(); s.addRange(r);
  document.execCommand('insertText', false, text);
  return {ok: (ed.innerText || '').indexOf(text.slice(0, 30)) >= 0, why: 'yazı kutuya girmedi'};
}

function opArenaSend() {
  const ed = document.querySelector('.ProseMirror');
  const isSend = b => /send|gönder|submit/i.test((b.getAttribute('aria-label') || '') + ' ' + (b.type || '')) &&
                      !b.disabled && b.getAttribute('aria-disabled') !== 'true';
  // the composer's own send button: the nearest one going outwards from the editor
  let box = ed ? ed.parentElement : null, btn = null;
  for (let i = 0; i < 8 && box && !btn; i++, box = box.parentElement) btn = [...box.querySelectorAll('button')].find(isSend);
  if (btn) { btn.click(); return 'button'; }
  if (ed) ed.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', code: 'Enter', keyCode: 13, which: 13,
                                                         bubbles: true, cancelable: true}));
  return 'enter';
}

function opPageText() {
  return {url: location.href, title: document.title, text: (document.body ? document.body.innerText : '').slice(0, 60000)};
}

function opPage(kind, a) {
  // One step on an ordinary page: 'click', 'fill', or 'look' (what is there and what a step would reach, for the owner's yes).
  const label = e => ((e.innerText || e.value || e.getAttribute('aria-label') || e.title || '') + '').trim();
  const visible = e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    return r.width > 1 && r.height > 1 && cs.visibility !== 'hidden' && cs.display !== 'none'; };
  const chosen = () => { try { return a.selector ? [...document.querySelectorAll(a.selector)].find(visible) : null; } catch (e) { return null; } };
  const best = (pool, name) => { const want = a.text.trim().toLowerCase(), says = e => name(e).toLowerCase();
    return pool.find(e => says(e) === want) || pool.find(e => says(e).startsWith(want)) ||
           pool.filter(e => says(e).includes(want)).sort((x, y) => name(x).length - name(y).length)[0] || null; };
  const boxes = () => [...document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]),textarea,select,[contenteditable=true]')].filter(visible);
  const called = e => [e.getAttribute('aria-label'), ...[...(e.labels || [])].map(l => l.innerText), e.getAttribute('placeholder'), e.title, e.name].filter(Boolean).join(' ').trim();
  const button = () => chosen() || (a.text ? best([...document.querySelectorAll('a,button,[role=button],[role=link],[role=tab],[role=menuitem],' +
    'input[type=submit],input[type=button],label,summary,li,span,div')].filter(visible), label) : null);
  const field = () => {
    if (a.selector) return chosen();
    if (a.text) return best(boxes().filter(called), called);
    const at = document.activeElement;
    return at && (/^(INPUT|TEXTAREA)$/.test(at.tagName) || at.isContentEditable) ? at : boxes()[0];
  };
  if (kind === 'look') {
    const el = a.step === 'click' ? button() : a.step === 'fill' ? field() : document.activeElement;
    const all = [...document.querySelectorAll('input,textarea,select')].map(e => [e.type, e.value, e.checked, e.selectedIndex]);
    const text = document.body ? document.body.innerText : '';
    const money = text.match(/(?:[₺$€£]\s?\d[\d.,]*)|(?:\d[\d.,]*\s?(?:TL|₺|\$|€|£|USD|EUR))/g) || [];
    const what = JSON.stringify([all, el ? [el.tagName, el.id, el.type || '', el.getAttribute('href') || '', label(el).slice(0, 200)] : null, money.slice(0, 60)]);
    let h1 = 0xdeadbeef, h2 = 0x41c6ce57;                    // what is typed in the boxes stays in the page: only a number for it goes out
    for (let i = 0; i < what.length; i++) { const c = what.charCodeAt(i); h1 = Math.imul(h1 ^ c, 2654435761); h2 = Math.imul(h2 ^ c, 1597334677); }
    return {url: location.href, title: document.title, text: text.slice(0, 20000), found: !!el, state: (h1 >>> 0).toString(16) + (h2 >>> 0).toString(16)};
  }
  if (kind === 'click') {
    const el = button();
    if (!el) return {ok: false, why: 'bulunamadı: ' + (a.text || a.selector)};
    el.scrollIntoView({block: 'center'});
    el.click();
    return {ok: true, clicked: label(el).slice(0, 80)};
  }
  const el = field();
  if (!el) return {ok: false, why: a.selector || a.text ? 'yazılacak alan bulunamadı: ' + (a.text || a.selector) : 'yazılacak alan yok'};
  el.focus();
  if (el.isContentEditable) {
    if (a.clear) { const r = document.createRange(); r.selectNodeContents(el); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }
    document.execCommand('insertText', false, a.value);
    return {ok: true, same: a.clear && el.innerText.trim() === a.value.trim()};
  }
  const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value');
  const v = a.clear ? a.value : (el.value || '') + a.value;
  if (setter && setter.set) setter.set.call(el, v); else el.value = v;
  el.dispatchEvent(new Event('input', {bubbles: true}));
  el.dispatchEvent(new Event('change', {bubbles: true}));
  return {ok: true, same: a.clear && el.value === v};
}

// YouTube's own pages for a new channel and its look, and Google's page that says whose account is whose. FRIDAY names the step;
// what the buttons are called and where the form is stands here. Nothing at the top of YouTube (search, "Oluştur") is ever meant.
function opYoutube(kind, a) {
  const deep = (css, root) => { const got = [...(root || document).querySelectorAll(css)];     // also inside a page's own open elements
    for (const e of (root || document).querySelectorAll('*')) if (e.shadowRoot) got.push(...deep(css, e.shadowRoot));
    return got; };
  const small = window.innerWidth < 200;                                                       // a minimised window: everything is 0 wide
  const seen = e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    return cs.visibility !== 'hidden' && cs.display !== 'none' && (small ? e.getClientRects().length > 0 : r.width > 1 && r.height > 1); };
  const ours = e => !e.closest('ytd-masthead, #masthead, #masthead-container, ytcp-header, header, [role="banner"], [role="search"], form[action="/results"]') &&
    e.name !== 'search_query';
  const says = (e, re) => { const t = String(e.getAttribute('aria-label') || e.innerText || e.value || '').replace(/\s+/g, ' ').trim();
    return re.test(t.toLowerCase()) || re.test(t.toLocaleLowerCase('tr')); };
  const NAMES = {
    new: /^\+? ?((yeni )?(bir )?kanal oluştur(un)?|create a (new )?channel)$/, make: /^(kanalı? oluştur|oluştur|create channel|create)$/,
    done: /^(bitti|tamam|done|save|kaydet)$/, publish: /^(yayınla|publish)$/, cancel: /^(iptal|cancel)$/};
  const LABELS = {name: /^(ad|adı|isim|kanal adı|name|channel name)(?![\p{L}\d])/u, handle: /(tutamaç|tutamac|kullanıcı adı|handle)/};
  const BOX = 'input[type="text"], input:not([type]), textarea, [contenteditable="true"], [contenteditable=""]';
  const form = () => { for (const css of ['[role="dialog"], tp-yt-paper-dialog, ytd-channel-creation-dialog-renderer', 'form']) {
      const f = deep(css).filter(e => seen(e) && ours(e) && deep(BOX, e).some(seen)).pop();
      if (f) return f; } return null; };
  const fault = () => deep('[role="dialog"], tp-yt-paper-dialog, ytcp-dialog').filter(e => seen(e) && /^(hata|error)(\s|$)/i.test(String(e.innerText || '').trim())).pop() || null;
  const button = what => { const inside = what === 'make' ? form() : what === 'cancel' ? fault() : null, re = NAMES[what];
    const hit = deep('button, [role="button"], a[href], [role="link"], input[type="submit"], input[type="button"]', inside)
      .find(e => seen(e) && ours(e) && !e.disabled && e.getAttribute('aria-disabled') !== 'true' && says(e, re));
    if (hit || what !== 'new') return hit || null;
    return deep('div, span, p, yt-formatted-string').filter(e => seen(e) && ours(e) && says(e, re)).pop() || null; };       // a tile that is only text
  const field = what => { const f = form(), of = e => [e.getAttribute('aria-label'), ...[...(e.labels || [])].map(l => l.innerText),
        ...String(e.getAttribute('aria-labelledby') || '').split(/\s+/).filter(Boolean).map(id => (e.getRootNode().getElementById(id) || {}).innerText)].filter(Boolean);
    const all = deep(BOX, f).filter(e => seen(e) && ours(e) && !e.disabled && !e.readOnly);
    const own = what === 'name' && all.find(e => e.closest('ytcp-channel-editing-channel-name'));      // Studio's name box carries no label
    if (own) return own;
    const hit = all.find(e => of(e).some(t => LABELS[what].test(t.trim().toLowerCase()) || LABELS[what].test(t.trim().toLocaleLowerCase('tr'))));
    return hit || (f ? all[what === 'name' ? 0 : 1] : null) || null; };
  const value = e => (e.isContentEditable ? e.innerText : e.value).replace(/\s+/g, ' ').trim();
  // The round picture's own file box. Studio names its parts (seen there on 31.12.2026: ytcp-banner-upload, ytcp-profile-image-upload,
  // ytcp-video-watermark-upload); the words beside the banner's box speak of a "resim" too, and YouTube's search has a file box as well,
  // so words only count where no part is named, and only "profil".
  const round = () => { const all = deep('input[type="file"]').filter(ours);
    const up = e => { const o = []; for (let x = e; x; x = x.parentElement || (x.getRootNode() || {}).host) o.push(x); return o; };
    const named = all.filter(e => up(e).some(x => x.tagName.toLowerCase() === 'ytcp-profile-image-upload'));
    if (named.length) return named[0];
    return all.find(e => { const o = up(e); if (o.some(x => /-(banner|watermark)-/.test(x.tagName.toLowerCase()))) return false;
      const near = o.map(x => String(x.innerText || '').trim()).find(t => t.length > 12) || '';
      return /profil/i.test(near) && !/banner|filigran|watermark/i.test(near); }) || null; };
  const here = document.documentElement;
  if (kind === 'mark') { here.setAttribute('data-friday-left', '1'); return true; }
  if (kind === 'look') {
    const text = document.body ? document.body.innerText : '', html = here.outerHTML;
    const cfg = k => { let last = ''; for (const s of document.scripts) for (const m of s.textContent.matchAll(new RegExp('"?' + k + '"?\\s*:\\s*"?([^",}\\s]*)', 'g'))) last = m[1]; return last; };
    const google = location.hostname === 'accounts.google.com';
    return {url: location.href, ready: document.readyState !== 'loading' && !!document.body && !here.hasAttribute('data-friday-left'),
      password: deep('input[type="password"]').some(seen),
      captcha: deep('iframe[src*="recaptcha"], #captcha, iframe[title*="captcha" i]').some(seen),
      refused: deep('*').some(e => !e.childElementCount && seen(e) && /(kullanılamıyor|kullanımda|uygun değil|not available|isn.t available|already taken)/i.test(e.textContent)),
      who: deep('a[aria-label*="@"], [data-email], [aria-label*="@"]').map(e => e.getAttribute('aria-label') || e.getAttribute('data-email') || '').slice(0, 20),
      session: cfg('SESSION_INDEX'), brand: cfg('DELEGATED_SESSION_ID'), channel: cfg('CHANNEL_ID'),
      channels: [...new Set(html.match(/UC[\w-]{22}/g) || [])], mails: google ? [] : [...new Set((html.toLowerCase().match(/[\w.+-]+@[\w-]+(\.[\w-]+)+/g) || []))].slice(0, 50),
      title: (document.querySelector('meta[property="og:title"]') || {}).content || '', face: (document.querySelector('meta[property="og:image"]') || {}).content || '',
      inside: deep('ytd-account-item-renderer').filter(seen).map(e => String(e.innerText || '').trim().split(/\n+/).map(t => t.trim()).filter(Boolean))
        .filter(t => t.length && !t.slice(1).some(x => /^(kanal yok|no channel)$/i.test(x))).map(t => t[0].slice(0, 100)).slice(0, 100),
      listed: deep('ytd-account-item-renderer').some(seen),
      fault: ((fault() || {}).innerText || '').replace(/\s+/g, ' ').trim().slice(0, 160),
      denied: /izniniz yok|don.t have permission|do not have permission/i.test(document.title + ' ' + text.slice(0, 1500)), text: google ? text.slice(0, 3000) : ''};
  }
  if (kind === 'has') return !!(a.what in NAMES ? button(a.what) : a.what in LABELS && field(a.what));
  if (kind === 'leaving') {                                                                    // one step nearer to Studio's own link "YouTube içeriğini kaldır"; it is only read, never pressed
    const box = deep('ytcp-settings-dialog').find(seen), link = box && deep('a[href]', box).find(e => /\/youtubeoptions/.test(e.href));
    if (link) return {href: link.href};
    const next = !box ? deep('#settings-item').find(seen)
      : deep('[role="tab"]', box).filter(seen).find(e => /gelişmiş|advanced/i.test(e.innerText || '')) || deep('li#channel', box).find(seen);
    if (next) next.click();
    return {href: ''};
  }
  if (kind === 'channel') {                                                                    // on the list of an account's channels: the only one of this name
    const same = t => String(t || '').replace(/\s+/g, ' ').trim().toLocaleLowerCase('tr'), all = deep('ytd-account-item-renderer')
      .filter(e => seen(e) && same(String(e.innerText || '').trim().split('\n')[0]) === same(a.text));
    if (all.length !== 1) return false;
    (all[0].querySelector('tp-yt-paper-icon-item, a, button') || all[0]).click();
    return true;
  }
  if (kind === 'press') {
    const b = a.what in NAMES ? button(a.what) : null;
    if (!b) return {ok: false};
    b.scrollIntoView({block: 'center'}); b.click();
    return {ok: true};
  }
  if (kind === 'write') {
    const e = a.what in LABELS ? field(a.what) : null;
    if (!e) return {ok: false};
    e.focus();
    if (e.isContentEditable) {
      const r = document.createRange(); r.selectNodeContents(e); const s = getSelection(); s.removeAllRanges(); s.addRange(r);
      document.execCommand('insertText', false, a.text);
    } else {
      Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e), 'value').set.call(e, a.text);
      e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true}));
    }
    return {ok: true, value: value(e)};
  }
  if (kind === 'tick') {                                                                       // "yeni bir kanal oluşturduğumu anlıyorum"
    const f = form(); let n = 0;
    if (f) for (const c of deep('input[type="checkbox"], [role="checkbox"]', f))
      if (seen(c) && !(c.checked || c.getAttribute('aria-checked') === 'true')) { c.click(); n++; }
    return n;
  }
  if (kind === 'put') {
    const box = round();
    if (!box) return false;
    const bin = atob(a.data), u = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
    const dt = new DataTransfer(); dt.items.add(new File([u], a.name, {type: a.mime}));
    box.files = dt.files;
    box.dispatchEvent(new Event('input', {bubbles: true})); box.dispatchEvent(new Event('change', {bubbles: true}));
    return box.files.length > 0;
  }
  throw new Error('bilinmeyen adım: ' + kind);
}

function opKey(key) {
  const el = document.activeElement || document.body;
  const opts = {key, code: key, bubbles: true, cancelable: true};
  el.dispatchEvent(new KeyboardEvent('keydown', opts));
  el.dispatchEvent(new KeyboardEvent('keyup', opts));
  if (key === 'Enter' && el.form) { el.form.requestSubmit ? el.form.requestSubmit() : el.form.submit(); }
  return {ok: true};
}

function opScroll(direction, amount) {
  const d = direction === 'up' ? -amount : amount;
  window.scrollBy({top: d, behavior: 'instant'});
  return {ok: true, y: window.scrollY};
}

function opAttached() {
  return [...document.querySelectorAll('uploader-file-preview, .file-preview, [data-test-id*="file-preview"], img[src^="blob:"]')]
    .filter(e => { const r = e.getBoundingClientRect(); return r.width > 10; }).length;
}

async function opBlob(src) {
  const r = await fetch(src);
  const b = new Uint8Array(await (await r.blob()).arrayBuffer());
  let s = '';
  for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
  return {mime: 'image/png', data: btoa(s)};
}

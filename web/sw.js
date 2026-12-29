/* FRIDAY web — app shell cache. The page is asked for first, so an update reaches every
 * device on its next open; the cache answers when the network does not, or not in time. */
const BUILD = new URL(self.location.href).searchParams.get('v') || 'development';
const PREFIX = 'friday-web:' + self.registration.scope + ':';
const OLD_PREFIX = 'aether-web:' + self.registration.scope + ':';   // caches of the build before the rename
const CACHE = PREFIX + BUILD;
const SCRIPTS = ['stark', 'reactor', 'devkit', 'relay', 'setup_link', 'steady', 'pace', 'vault', 'source', 'turkish', 'facts', 'mic-worklet', 'app', 'dev-common', 'smart', 'site', 'plan', 'dev-phone', 'line', 'laptop', 'roomplan', 'workshop', 'eye', 'jobs', 'panels', 'attach',
                 'dev-tablet', 'dev-tv', 'dev-projector', 'dev-watch', 'android'];
const suffix = BUILD === 'development' ? '' : '?v=' + BUILD;
const SHELL = ['./', 'index.html', 'denetim.html', 'onizleme.html', 'manifest.webmanifest', 'icon.svg', 'icon-192.png',
               'icon-512.png', 'friday-theme.css' + suffix, ...SCRIPTS.map(name => name + '.js' + suffix)];
const urls = new Set(SHELL.map(path => new URL(path, self.registration.scope).href));
self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(
    keys.filter(key => (key.startsWith(PREFIX) && key !== CACHE) || key.startsWith(OLD_PREFIX)).map(key => caches.delete(key))
  )).then(() => self.clients.claim()));
});
/* One bar of signal is worse than none: a server that takes the call and never answers kept the page white for minutes.
 * A file that carries its version in its address never changes, so it comes from the cache. The page itself is asked for, for
 * WAIT ms; a new version is shown only when all its files have arrived — until then the one that is here, whole. */
const WAIT = 3000, FILES = 5000;
// given up after a while: a browser keeps six lines to one place, and dead ones would hold up the next opening too
const ask = (request, ms = 20000) => { const stop = new AbortController(); const t = setTimeout(() => stop.abort(), ms); return fetch(request, { cache: 'no-cache', signal: stop.signal }).finally(() => clearTimeout(t)); };
const later = (ms, value) => new Promise(done => setTimeout(() => done(value), ms));
const ours = async request => (await (await caches.open(CACHE)).match(request)) || caches.match(request);
const buildOf = html => (/app\.js\?v=([\w.-]+)/.exec(html) || [, 'development'])[1];

/** Is every file of this version of the page here? They go into its own cache; the next opening finds what this one began. */
async function gather(html, build) {
  const cache = await caches.open(PREFIX + build), base = self.registration.scope;
  const files = [...html.matchAll(/(?:src|href)="([\w./-]+\.(?:js|css)\?v=[\w.-]+)"/g)].map(m => new URL(m[1], base).href);
  await Promise.all(files.map(async url => {
    if (await cache.match(url)) return;
    const got = await ask(url, 30000).catch(() => later(300).then(() => ask(url, 30000)));      // one broken line is not a missing version
    if (!got.ok) throw new Error(url + ' ' + got.status);
    await cache.put(url, got);
  }));
  await cache.put(new URL('index.html', base).href, new Response(html, { headers: { 'Content-Type': 'text/html; charset=utf-8' } }));
  return true;
}

async function page(event) {
  const saved = async () => (await (await caches.open(CACHE)).match(new URL('index.html', self.registration.scope).href)) || caches.match(new URL('index.html', self.registration.scope).href);
  const asked = ask(event.request).catch(() => null);
  const have = await saved();
  const answer = have ? await Promise.race([asked, later(WAIT, null)]) : await asked;
  if (!answer) {
    // It may still come: then the next opening has the new version.
    event.waitUntil(asked.then(async late => { if (late && late.ok) { const html = await late.text(); if (buildOf(html) !== BUILD) await gather(html, buildOf(html)); } }).catch(() => {}));
    if (have) return have;
    throw new TypeError('offline');
  }
  if (!answer.ok) return have || answer;                    // 404 for a minute while a new version is being put up
  const html = await answer.clone().text(), build = buildOf(html);
  if (!/app\.js/.test(html)) return answer;                 // some other page (a hotel's sign-in): shown, never kept
  const ready = gather(html, build).catch(() => false);
  if (build === BUILD || !have) { event.waitUntil(ready); return answer; }
  event.waitUntil(ready);
  return (await Promise.race([ready, later(FILES, false)])) ? answer : have;
}

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET' || !request.url.startsWith(self.registration.scope)) return;
  if (request.mode === 'navigate') return event.respondWith(page(event));
  const versioned = /\.(?:js|css)\?v=[\w.-]+$/.test(request.url);
  if (!versioned && !urls.has(request.url)) return;
  event.respondWith((async () => {
    const saved = await ours(request);
    if (versioned && saved) return saved;
    const asked = ask(request).then(async response => {
      if (response.ok) try { await (await caches.open(CACHE)).put(request, response.clone()); } catch {}
      return response;
    });
    if (!saved) return asked;
    const response = await Promise.race([asked.catch(() => null), later(WAIT, null)]);
    return response && response.status < 500 ? response : saved;
  })());
});

// Notifications sent by the user's computer while this page is closed
// (core/webpush.py): a reminder, a photo from guard mode, a finished report.
self.addEventListener('push', e => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch { d = { body: e.data ? e.data.text() : '' }; }
  e.waitUntil(self.registration.showNotification(d.title || 'FRIDAY', {
    body: d.body || '', tag: d.tag || 'friday', renotify: true, icon: 'icon-192.png', badge: 'icon-192.png',
    vibrate: d.tag === 'alarm' ? [500, 200, 500, 200, 500] : [200, 100, 200], data: { url: './' } }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(list => {
    for (const c of list) if ('focus' in c) return c.focus();
    return self.clients.openWindow('./');
  }));
});

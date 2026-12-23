// Runs in the background of the browser: shows a notification when the server sends its empty signal.
const SAY = {
  ready: 'Ready|Pronto|Listo',
  failed: 'Did not work|Não deu certo|No funcionó',
  question: 'Skynet needs you|O Skynet precisa de você|Skynet te necesita',
  posted: 'Posted|Publicado|Publicado',
  test: 'Notifications are working|Os avisos estão funcionando|Los avisos funcionan',
  none: 'There is news. Open to see it.|Há novidades. Abra para ver.|Hay novedades. Abre para ver.',
};
const say = (key, lang) => (SAY[key] || SAY.none).split('|')[Math.max(0, ['en', 'pt', 'es'].indexOf(lang))];
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
async function notify() {
  let news = [],
    lang = (self.navigator.language || 'en').slice(0, 2);
  try {
    const r = await fetch('/api/news'); // signed out, or outside the private network: a general notice still shows
    if (r.ok) ({ news, lang } = { lang, ...(await r.json()) });
  } catch {}
  const newest = news.at(-1),
    more = news.length > 1 ? ` (+${news.length - 1})` : '';
  await self.registration.showNotification(newest ? say(newest.kind, lang) + more : 'Skynet', {
    body: newest ? newest.title : say('none', lang),
    icon: 'icon-192.png',
    tag: newest ? `${newest.place}-${newest.at}` : 'news',
    data: newest?.place ?? null,
  });
}
self.addEventListener('push', (e) => e.waitUntil(notify()));
async function open(place) {
  const pages = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
  if (!pages.length) return self.clients.openWindow(place === null ? '/' : '/#go=' + place);
  const page = await pages[0].focus();
  if (place !== null) page.postMessage({ go: place });
}
self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  e.waitUntil(open(e.notification.data));
});

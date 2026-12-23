// The page as an app on the phone, and its notifications (server/push.py, sw.js).
let installer = null, // the browser's own offer to install, when it makes one
  subscription = null,
  worker = null;
const canNotify = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window,
  isApple = /iPhone|iPad/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1),
  installed = matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
if ('serviceWorker' in navigator)
  navigator.serviceWorker.register('sw.js').then(async (r) => {
    worker = r;
    subscription = (await r.pushManager?.getSubscription()) || null;
    if (data) drawPhone();
  }, () => {});
addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  installer = e;
  if (data) drawPhone();
});
addEventListener('appinstalled', () => {
  installer = null;
  if (data) drawPhone();
});
function drawPhone() {
  if (place === 'account' && canNotify) getPushKey().catch(() => {});
  $('phoneHelp').textContent = t(canNotify ? (Notification.permission === 'denied' ? 'ph_denied' : 'ph_help') : isApple && !installed ? 'ph_ios' : 'ph_never');
  $('installApp').hidden = !installer;
  $('notify').hidden = !canNotify || Notification.permission === 'denied';
  $('notify').textContent = t(subscription ? 'ph_off' : 'ph_on');
  $('tryNotify').hidden = !subscription;
}
$('installApp').onclick = async () => {
  await installer.prompt();
  installer = null;
  drawPhone();
};
async function stopNotifying() {
  if (!subscription) return;
  await api('/api/push/remove', { address: subscription.endpoint });
  await subscription.unsubscribe();
  subscription = null;
}
let pushKey; // ready before the tap: iPhone only asks for permission right after one
const getPushKey = async () => (pushKey ||= (await api('/api/about')).push_key);
const phoneTask = (button, work) => {
  $(button).onclick = async () => {
    $(button).disabled = true;
    $('phoneError').textContent = '';
    try {
      await work();
    } catch (e) {
      $('phoneError').textContent = why(e);
    }
    $(button).disabled = false;
    drawPhone();
  };
};
phoneTask('notify', async () => {
  if (subscription) return stopNotifying();
  if ((await Notification.requestPermission()) !== 'granted') return;
  const key = Uint8Array.from(atob((await getPushKey()).replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0)),
    ready = worker || (await navigator.serviceWorker.ready),
    made = await ready.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
  try {
    await api('/api/push/add', { address: made.endpoint });
  } catch (e) {
    await made.unsubscribe();
    throw e;
  }
  subscription = made;
});
phoneTask('tryNotify', () => api('/api/push/test', {}));

// A tap on a notification opens the place it is about.
function openPlace(id) {
  if (typeof id === 'number' ? data.projects.some((p) => p.id === id) : ['chat', 'channels', 'account', ...data.shared.map((s) => 's' + s.id)].includes(id)) go(id);
}
let wanted = new URLSearchParams(location.hash.slice(1)).get('go');
if (wanted) history.replaceState(null, '', '/');
function openWanted() {
  if (!wanted) return;
  const id = Number(wanted) || wanted;
  wanted = null;
  openPlace(id);
}
navigator.serviceWorker?.addEventListener('message', async (e) => {
  await refresh();
  if (data) openPlace(e.data.go);
});

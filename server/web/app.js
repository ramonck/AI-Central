// Refresh loop and forms.
async function load(id) {
  results[id] = t('loading');
  try {
    results[id] = (await api('/api/task/' + id)).result || t('empty');
    draw();
  } catch (e) {
    delete results[id];
    fail(e);
  }
}
async function refresh() {
  clearTimeout(timer);
  try {
    data = await api('/api/state');
    data.got = performance.now();
    show(true);
    await loadPresets();
    $('notice').textContent = '';
    const { now, got, ...rest } = data,
      key = JSON.stringify(rest) + Math.floor(now / 60) + lang;
    if (key !== last && !document.activeElement?.closest('.actions select')) {
      last = key;
      draw();
      await syncTalk();
    }
  } catch (e) {
    if (!$('login').hidden) return;
    fail(e);
  }
  timer = setTimeout(refresh, document.hidden ? 30000 : 3000);
}
const request = () => ({
  edit: $('edit').checked,
  prompt: $('prompt').value,
  project: $('project').value,
  kind: $('kind').value,
  level: $('level').value,
  ai: $('ai').value,
  review: $('review').checked,
  urgent: $('urgent').checked,
  spec: $('respec').checked,
  attached: withNew.now(),
});
let planTimer; // the plan costs nothing: the server decides with fixed rules
function preview() {
  clearTimeout(planTimer);
  planTimer = setTimeout(async () => {
    if (!$('prompt').value.trim()) {
      $('plan').textContent = '';
      return;
    }
    try {
      $('plan').textContent = planText(await api('/api/plan', request()));
    } catch (e) {
      $('plan').textContent = ['no_vision', 'vision_wait'].includes(e.code) ? '' : why(e); // said next to the files
    }
  }, 500);
}
function unfollow() {
  parent = null;
  $('follow').hidden = true;
  withNew.clear();
}
$('new').oninput = () => {
  $('hourBox').hidden = !$('frequency').value;
  $('dayBox').hidden = $('frequency').value !== 'weekly';
  preview();
};
$('new').onsubmit = async (e) => {
  e.preventDefault();
  $('newError').textContent = '';
  try {
    const attached = await withNew.ids();
    const shared = inShared();
    await api(shared ? '/api/shared/ask' : '/api/task', { ...(shared && { id: shared.id }), ...request(), attached, frequency: $('frequency').value, day: $('day').value, hour: $('hour').value, parent });
    $('prompt').value = '';
    withNew.clear();
    $('edit').checked = $('urgent').checked = $('respec').checked = false;
    $('frequency').value = '';
    $('new').oninput();
    unfollow();
    refresh();
  } catch (x) {
    $('newError').textContent = why(x);
  }
};
$('unfollow').onclick = unfollow;
function setLanguage(to) {
  lang = to;
  try {
    localStorage.setItem('lang', lang);
  } catch {}
  translate();
  attachers.forEach((a) => a.label());
  drawTheme();
  drawConnect();
  drawLogin();
  if (data) {
    draw();
    syncTalk();
  }
  preview();
}
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && $('login').hidden) refresh();
});
translate();
drawTheme();
refresh();

// Refresh loop, forms and login.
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
const price = (id) => ($(id).value === '' ? null : Number($(id).value));
const request = () => ({
  edit: $('edit').checked,
  prompt: $('prompt').value,
  project: $('project').value,
  kind: $('kind').value,
  level: $('level').value,
  ai: $('ai').value,
  review: $('review').checked,
  urgent: $('urgent').checked,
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
      $('plan').textContent = why(e);
    }
  }, 500);
}
function unfollow() {
  parent = null;
  $('follow').hidden = true;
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
    await api('/api/task', { ...request(), frequency: $('frequency').value, day: $('day').value, hour: $('hour').value, parent });
    $('prompt').value = '';
    $('edit').checked = $('urgent').checked = false;
    $('frequency').value = '';
    $('new').oninput();
    unfollow();
    refresh();
  } catch (x) {
    $('newError').textContent = why(x);
  }
};
$('unfollow').onclick = unfollow;
$('addAi').onsubmit = async (e) => {
  e.preventDefault();
  $('aiError').textContent = '';
  try {
    await api('/api/ai', {
      name: $('aiName').value.trim(),
      model: $('aiModel').value.trim(),
      level: $('aiLevel').value,
      priority: Number($('aiPriority').value),
      provider: $('aiProvider').value,
      paid: !$('aiFlat').checked,
      price_in: price('aiPriceIn'),
      price_out: price('aiPriceOut'),
      kinds: [...document.querySelectorAll('.kinds:checked')].map((k) => k.value),
    });
    $('addAi').reset();
    refresh();
  } catch (x) {
    $('aiError').textContent = why(x);
  }
};
$('login').onsubmit = async (e) => {
  e.preventDefault();
  $('loginError').textContent = '';
  try {
    await api('/api/login', { password: $('password').value });
    $('password').value = '';
    refresh();
  } catch (x) {
    $('loginError').textContent = why(x);
  }
};
$('logout').onclick = async () => {
  await api('/api/logout', {}).catch(() => {});
  show(false);
};
$('lang').onchange = () => {
  lang = $('lang').value;
  try {
    localStorage.setItem('lang', lang);
  } catch {}
  translate();
  if (data) {
    draw();
    syncTalk();
  }
  preview();
};
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && $('login').hidden) refresh();
});
translate();
refresh();

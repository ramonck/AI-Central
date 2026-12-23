// The sidebar: projects, the other places of the page, theme. One place is open at a time.
let before = null; // where "Back" returns to from a new project
const REQUESTS = ['prompt', 'createPrompt'],
  texts = {}, // a request typed but not sent stays in its own project
  isProject = () => typeof place === 'number',
  view = () => (isProject() || place === 'chat' || inShared() ? 'work' : place);
// a schedule whose project is gone, or that never had one, shows in the chat
const scheduledHere = (s) => (place === 'chat' ? !data.projects.some((p) => p.name === s.project) : s.project === here()?.name);

/** Called before another place opens. False when the owner prefers to stay. */
function leave(to) {
  const typed = ['specText', 'contextText', 'draftText'].filter((id) => $(id).dataset.dirty && !(id === 'draftText' && $('draft').hidden));
  if (typed.length && !confirm(t('sure_leave'))) return false;
  for (const id of typed) delete $(id).dataset.dirty;
  if (place !== 'new') before = place;
  texts[place] = REQUESTS.map((id) => $(id).value);
  REQUESTS.forEach((id, i) => ($(id).value = texts[to]?.[i] || ''));
  watched = open = null;
  $('edit').checked = $('respec').checked = $('urgent').checked = false;
  return true;
}
function placeButton(id, name, note, cls) {
  const b = el('button', 'place');
  b.type = 'button';
  b.dataset.id = 'p' + id;
  b.title = name;
  if (place === id) b.setAttribute('aria-current', 'page');
  b.append(el('span', '', name));
  if (note) b.append(el('small', cls, note));
  b.onclick = () => go(id);
  return b;
}
function drawNav() {
  const of = (list, status) => list.filter((x) => x.status === status).map((x) => x.project_id || 'chat'),
    busy = new Set([...of(data.tasks, 'running'), ...of(data.creations, 'running')]),
    asks = new Set(of(data.creations, 'question')),
    list = data.projects.map((p) =>
      p.draft || asks.has(p.id) ? placeButton(p.id, p.name, t('draft_ready'), 'wait') : placeButton(p.id, p.name, busy.has(p.id) && t('running'), 'running'),
    );
  $('folders').replaceChildren(...(list.length ? list : [el('small', '', t('no_projects_yet'))]), ...sharedPlaces());
  $('places').replaceChildren(
    placeButton('chat', t('chat'), busy.has('chat') && t('running'), 'running'),
    placeButton('channels', t('where_channels')),
    placeButton('team', t('where_team')),
    placeButton('moving', t('where_moving')),
  );
  $('me').textContent = $('me').title = data.me.name;
  for (const [id, at] of [['addProject', 'new'], ['me', 'account']])
    if (place === at) $(id).setAttribute('aria-current', 'page');
    else $(id).removeAttribute('aria-current');
  if (!savingTheme && data.me.theme !== theme) setTheme(data.me.theme); // the person's choice follows them to any device
  $('app').dataset.view = view();
  drawRename();
  $('where').textContent = (here() || inShared())?.name || (place === 'account' ? t('hello', data.me.name) : t({ chat: 'chat', new: 'new_project' }[place] || 'where_' + place));
}
function drawTheme() {
  $('theme').textContent = isLight() ? '☾ ' + t('to_dark') : '☀ ' + t('to_light');
  $('menu').setAttribute('aria-label', t('menu'));
}
let savingTheme = false;
function setTheme(to) {
  theme = to;
  try {
    localStorage.setItem('theme', theme);
  } catch {}
  applyTheme();
  drawTheme();
}
$('theme').onclick = async () => {
  setTheme(isLight() ? 'dark' : 'light');
  savingTheme = true;
  await api('/api/me/prefer', { theme }).catch(fail);
  data.me.theme = theme;
  savingTheme = false;
};
device.onchange = () => {
  applyTheme();
  drawTheme();
};
$('addProject').onclick = () => go('new');
$('me').onclick = () => go('account');

// On a narrow screen the sidebar opens over the page.
function toggleNav(on) {
  $('app').classList.toggle('menu', on);
  $('menu').setAttribute('aria-expanded', on);
}
const closeNav = () => toggleNav(false);
$('menu').onclick = () => {
  toggleNav(true);
  ($('nav').querySelector('[aria-current]') || $('addProject')).focus();
};
$('shade').onclick = closeNav;
addEventListener('keydown', (e) => {
  if (e.key !== 'Escape' || !$('app').classList.contains('menu')) return;
  closeNav();
  $('menu').focus();
});

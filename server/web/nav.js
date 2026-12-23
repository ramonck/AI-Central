// The sidebar: projects, the other places of the page, theme. One place is open at a time.
let before = null; // where "Back" returns to from a new project
const texts = {}, // a request typed but not sent stays in its own project
  isProject = () => typeof place === 'number',
  view = () => (isProject() || place === 'chat' ? 'work' : place);
// a schedule whose project is gone, or that never had one, shows in the chat
const scheduledHere = (s) => (place === 'chat' ? !data.projects.some((p) => p.name === s.project) : s.project === here()?.name);

/** Called before another place opens. False when the owner prefers to stay. */
function leave(to) {
  const typed = ['specText', 'contextText', 'draftText'].filter((id) => $(id).dataset.dirty && !(id === 'draftText' && $('draft').hidden));
  if (typed.length && !confirm(t('sure_leave'))) return false;
  for (const id of typed) delete $(id).dataset.dirty;
  if (place !== 'new') before = place;
  texts[place] = $('prompt').value;
  $('prompt').value = texts[to] || '';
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
  const busy = new Set(data.tasks.filter((k) => k.status === 'running').map((k) => k.project_id || 'chat')),
    list = data.projects.map((p) =>
      p.draft ? placeButton(p.id, p.name, t('draft_ready'), 'wait') : placeButton(p.id, p.name, busy.has(p.id) && t('running'), 'running'),
    );
  $('folders').replaceChildren(...(list.length ? list : [el('small', '', t('no_projects_yet'))]));
  $('places').replaceChildren(
    placeButton('chat', t('chat'), busy.has('chat') && t('running'), 'running'),
    placeButton('channels', t('where_channels')),
    placeButton('team', t('where_team')),
  );
  if (place === 'new') $('addProject').setAttribute('aria-current', 'page');
  else $('addProject').removeAttribute('aria-current');
  $('app').dataset.view = view();
  $('where').textContent = here()?.name || t({ chat: 'chat', new: 'new_project' }[place] || 'where_' + place);
}
function drawTheme() {
  $('theme').textContent = isLight() ? '☾ ' + t('to_dark') : '☀ ' + t('to_light');
  $('menu').setAttribute('aria-label', t('menu'));
}
$('theme').onclick = () => {
  theme = isLight() ? 'dark' : 'light';
  try {
    localStorage.setItem('theme', theme);
  } catch {}
  applyTheme();
  drawTheme();
};
device.onchange = () => {
  applyTheme();
  drawTheme();
};
$('addProject').onclick = () => go('new');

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

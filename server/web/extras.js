// The name of a project, changed next to the title, and its other repositories, only to read.
let renaming = null; // the project whose name is being written
function drawRename() {
  if (renaming !== place) renaming = null;
  $('rename').hidden = !here() || !!renaming;
  $('renameForm').hidden = !renaming;
  $('where').hidden = !!renaming;
  $('newName').setAttribute('aria-label', t('project_name'));
}
$('rename').onclick = () => {
  renaming = place;
  $('newName').value = here().name;
  drawRename();
  $('newName').select();
};
function endRename() {
  renaming = null;
  drawRename();
  $('rename').focus();
}
$('renameNo').onclick = endRename;
$('newName').onkeydown = (e) => e.key === 'Escape' && endRename();
$('renameForm').onsubmit = async (e) => {
  e.preventDefault();
  $('notice').textContent = '';
  try {
    await api('/api/project/rename', { id: renaming, name: $('newName').value });
    await refresh();
    endRename();
  } catch (x) {
    fail(x);
  }
};

function drawMore(p) {
  $('moreRepo').setAttribute('aria-label', t('repo'));
  $('moreCount').textContent = p.more.length ? `(${p.more.length + !!p.repo})` : '';
  const own = p.github || !p.repo, // a connected folder stays where its files are
    key = [p.id, lang, p.repo, p.push, ...p.more].join();
  $('moreNone').hidden = !p.more.length || !!p.repo;
  if ($('moreList').dataset.key === key) return; // a button being pressed stays where it is
  $('moreList').dataset.key = key;
  const main = el('div', 'more');
  if (p.repo) main.append(el('strong', '', p.repo.replace('https://github.com/', '')), el('small', '', t(p.github && !p.push ? 'read_only_tag' : 'saves_here')));
  $('moreList').replaceChildren(
    main,
    ...p.more.map((name) => {
      const row = el('div', 'more'),
        link = el('a', 'link', name),
        actions = el('span', 'actions'),
        save = el('button', '', t('save_here')),
        out = el('button', '', t('remove'));
      link.href = 'https://github.com/' + name;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      out.type = 'button';
      out.setAttribute('aria-label', `${t('remove')} ${name}`);
      out.onclick = () => changeMore({ id: p.id, remove: name });
      save.type = 'button';
      save.setAttribute('aria-label', `${t('save_here')}: ${name}`);
      save.onclick = () => changeMore({ id: p.id, name }, '/api/project/save-in');
      actions.append(...(own ? [save] : []), out);
      row.append(link, actions);
      return row;
    }),
  );
}
async function changeMore(what, address = '/api/project/repos') {
  $('panelError').textContent = '';
  const button = $('moreForm').querySelector('button');
  button.disabled = true;
  try {
    await api(address, what);
    if (what.add) $('moreRepo').value = '';
    await refresh();
  } catch (e) {
    $('panelError').textContent = why(e);
  }
  button.disabled = false;
}
$('moreForm').onsubmit = (e) => {
  e.preventDefault();
  changeMore({ id: place, add: $('moreRepo').value.trim() });
};
$('moreBox').ontoggle = () => $('moreBox').open && githubLogin === undefined && loadGithub(); // the list to choose from

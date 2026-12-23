// Where a creation is kept: what Skynet recommends, and the one click of the owner. Also the copy of the index on GitHub.
function handSteps(make, made) {
  const d = el('div', 'actions');
  d.append(link(t('pl_open'), make), made);
  return [el('p', '', t('pl_hand')), d];
}
function placeBox(c) {
  const { use, also, new: fresh, why: reason, owner } = c.choice,
    box = el('div', 'keep'),
    error = el('p', 'error'),
    bare = (name) => (name.split('/')[0].toLowerCase() === owner.toLowerCase() ? name.split('/')[1] : name);
  error.setAttribute('role', 'alert');
  const pick = (what, by) => async () => {
    error.textContent = '';
    by.disabled = true;
    try {
      const done = await api('/api/creation/repo', { id: c.id, ...what() });
      if (done.make) byHand(done);
      else {
        const stay = place === c.project_id;
        if (stay) place = done.project_id; // the repository may already have a project
        await refresh();
        if (stay) go(done.project_id);
      }
    } catch (e) {
      error.textContent = why(e);
    }
    by.disabled = false;
  };
  const choose = (text, what, main) => {
    const b = el('button', main ? 'main' : '', text);
    b.type = 'button';
    b.onclick = pick(what, b);
    return b;
  };
  const line = (...parts) => {
    const d = el('div', 'actions');
    d.append(...parts);
    return d;
  };
  function byHand({ name, make }) {
    const hand = el('div', 'hand');
    hand.append(...handSteps(make, choose(t('pl_made'), () => ({ use: name }), true)));
    box.querySelector('.hand')?.remove();
    box.querySelector('.make .main')?.classList.remove('main'); // the next step is the one below
    error.before(hand);
  }

  const name = el('input'),
    label = el('label', '', t('pl_name'));
  name.value = fresh;
  name.maxLength = 100;
  name.autocomplete = 'off';
  name.spellcheck = false;
  label.append(name);
  const create = el('div', 'make'),
    other = el('details'),
    which = el('input');
  create.append(label, choose(t('pl_create'), () => ({ new: name.value }), !use));
  which.setAttribute('list', 'repos');
  which.setAttribute('aria-label', t('pl_other'));
  which.autocomplete = 'off';
  other.append(el('summary', '', t('pl_other')), line(which, choose(t('pl_go'), () => ({ use: which.value.trim() || '?' }))));
  other.ontoggle = () => other.open && githubLogin === undefined && loadGithub(); // the names to choose from

  box.append(el('h3', '', t('pl_title')), el('p', 'best', t('pl_best', use ? bare(use) : t('pl_new'))));
  if (reason) box.append(el('p', '', reason));
  if (also.length) box.append(el('small', '', t('pl_also', also.map(bare).join(', '))));
  if (use) box.append(line(choose(t('pl_use', bare(use)), () => ({ use }), true)));
  box.append(create, other, line(choose(t('pl_none'), () => ({}))), error);
  return box;
}

function drawIndex() {
  const x = data.index;
  $('indexBox').hidden = !x;
  if (!x) return;
  $('indexText').textContent = x.repo ? t('ix_on', x.repo) : t('ix_off');
  $('indexGo').textContent = t(x.repo ? 'ix_stop' : 'ix_go');
  $('indexGo').className = x.repo ? '' : 'main';
  $('indexLink').hidden = !x.repo;
  if (x.repo) $('indexLink').href = 'https://github.com/' + x.repo;
  if ($('indexBox').dataset.problem === (x.problem || '')) return;
  $('indexBox').dataset.problem = x.problem || '';
  $('indexError').textContent = x.problem ? t('ix_problem', why({ code: x.problem, message: x.problem })) : '';
}
async function changeIndex(what, by) {
  $('indexError').textContent = '';
  by.disabled = true;
  try {
    const done = await api('/api/index', what);
    $('indexHand').replaceChildren();
    if (done.make) {
      const made = el('button', 'main', t('pl_made'));
      made.type = 'button';
      made.onclick = () => changeIndex({ on: true, name: done.name }, made);
      $('indexHand').append(...handSteps(done.make, made));
      by.className = '';
    } else await refresh();
  } catch (e) {
    $('indexError').textContent = why(e);
  }
  by.disabled = false;
}
$('indexGo').onclick = () => changeIndex({ on: !data.index.repo }, $('indexGo'));

// Project folders, their spec, context and history, and the chat that keeps no history.
let place = null, // an open project's id, 'chat', 'new', 'channels', 'team', 'account', or null
  shown = {}, // what the panel holds: id, the version of the data, history entries
  loadingPanel = false;
try {
  const v = localStorage.getItem('place');
  place = ['chat', 'channels', 'team', 'account', 'moving'].includes(v) || /^s\d+$/.test(v) ? v : Number(v) || null;
} catch {}
const here = () => data.projects.find((p) => p.id === place);
const isHere = (k) => (place === 'chat' ? !k.project_id && !k.shared : inShared() ? k.shared === inShared().id : k.project_id === place);
const isAddress = (repo) => /^(https:|git@)/.test(repo);
let githubLogin; // undefined until the page asks
async function loadGithub() {
  try {
    const g = await api('/api/github');
    githubLogin = g.login || '';
    $('githubLink').href = g.new_token;
    $('repos').replaceChildren(
      ...g.repositories.map((r) => {
        const o = el('option', '', r.name + (r.private ? ", " + t("private") : ""));
        o.value = r.name;
        return o;
      }),
    );
  } catch (e) {
    githubLogin = '';
    $('projectError').textContent = why(e);
  }
  drawGithub();
}
function drawGithub() {
  if (place === 'new') $('createNote').textContent = t(githubLogin ? 'create_place' : 'create_new');
  $('githubState').textContent = githubLogin ? t('github_on', githubLogin) : t('github_off');
  $('githubConnect').hidden = !!githubLogin;
  $('githubForget').hidden = !githubLogin;
}

// a computer may have this repository in a folder it can change
const offered = (p) => data.computers.some((c) => c.projects.some((x) => x.edit && p.repo.toLowerCase() === 'https://github.com/' + x.name));

function go(to) {
  if (to !== place && !leave(to)) return;
  place = to;
  closeNav();
  try {
    localStorage.setItem('place', to);
  } catch {}
  unfollow();
  $('newError').textContent = $('panelError').textContent = '';
  if (to === 'new') {
    $('projectError').textContent = '';
    loadGithub();
  }
  draw();
  syncTalk();
  preview();
  if (to === 'new') $('createPrompt').focus();
}
function drawProjects() {
  const list = data.projects;
  if (typeof place === 'number' && !here()) place = null;
  if (String(place).startsWith('s') && !inShared()) place = null; // no longer shared
  if (place === null) place = list.length ? list[0].id : 'new';
  drawNav();
  const p = here();
  $('chatPanel').hidden = place !== 'chat';
  $('projectPanel').hidden = !p || shown.id !== p.id; // never another project's spec
  $('project').value = p ? p.name : '';
  for (const id of ['editBox', 'respecBox', 'whenBox']) $(id).hidden = !p;
  if (!p) {
    $('edit').checked = $('respec').checked = false;
    $('frequency').value = '';
    $('dayBox').hidden = $('hourBox').hidden = true;
  } else if (!p.connected && !(p.github && p.push) && !offered(p)) {
    $('edit').checked = false;
    $('editBox').hidden = true;
  }
  drawCreations();
  if (place === 'new') githubLogin === undefined ? loadGithub() : drawGithub();
  drawShared();
  if (!p) return;
  $('projectInfo').textContent =
    !p.repo
      ? t('repo_server')
      : p.repo + (p.github ? (p.push || offered(p) ? '' : ` (${t('read_only_tag')})`) : isAddress(p.repo) ? ` (${t('only_address')})` : p.connected ? '' : ` (${t('not_connected')})`);
  $('projectPull').hidden = !(p.github && p.pull);
  if (p.pull) $('projectPull').href = `${p.repo}/pull/${Number(p.pull)}`;
  drawMore(p);
  $('takeProject').href = '/api/take/' + p.id;
  $('historyCount').textContent = `(${p.entries})`;
  const now = [p.id, p.version, p.entries, p.draft, p.prep, p.measured, lang].join();
  if (shown.now !== now) loadPanel(p, now);
}
async function loadPanel(p, now) {
  if (loadingPanel) return; // the next refresh tries again
  loadingPanel = true;
  try {
    const d = await api('/api/project/' + p.id);
    if (p.id !== place) return;
    const other = shown.id !== p.id;
    // never overwrite what the owner is typing
    const put = (id, text) => {
      if (other || !$(id).dataset.dirty) {
        $(id).value = text || '';
        delete $(id).dataset.dirty;
      }
    };
    put('specText', d.spec);
    put('contextText', d.context);
    drawReady(p, d);
    $('specHelp').textContent = d.version ? t('spec_version', d.version) : t('spec_none');
    $('draft').hidden = !d.draft;
    if (d.draft) {
      if (shown.draft !== d.draft.task) delete $('draftText').dataset.dirty;
      const ask = d.draft.question;
      put('draftText', ask ? '' : d.draft.text);
      $('question').hidden = !ask;
      $('question').textContent = ask ? d.draft.text : '';
      $('draftTitle').textContent = ask ? t('question_title', d.draft.ai) : t('draft_title');
      $('draftFor').textContent = t('draft_request', d.draft.prompt.slice(0, 200));
      $('approve').textContent = t(ask ? 'answer' : 'approve');
    }
    shown = { id: p.id, now, draft: d.draft?.task, ask: d.draft?.question, history: d.history };
    drawHistory(d.history.length === 30);
    drawGuests(p.id, d.guests);
    $('projectPanel').hidden = false;
  } catch (e) {
    if (shown.id === p.id) $('panelError').textContent = why(e);
    else fail(e);
  } finally {
    loadingPanel = false;
    if (here() && place !== p.id) drawProjects(); // the owner moved on meanwhile
  }
}
function drawHistory(more) {
  $('older').hidden = !more;
  $('history').replaceChildren(...historyRows(shown.history, '/api/history/', 'panelError'));
}
/** `address` + the id of an entry brings its whole text. */
function historyRows(list, address, error) {
  if (!list.length) return [el('div', 'empty', t('no_history'))];
  return list.map((h) => {
    const x = el('div', 'entry ' + h.kind),
      text = el('pre', '', h.text + (h.more ? '...' : '')),
      mine = ['web', 'connector', 'schedule', 'channel'].includes(h.author) || h.kind === 'spec', // a request shows its author only when it is another person
      when = new Date(h.created * 1000).toLocaleString(lang, { dateStyle: 'short', timeStyle: 'short' });
    x.append(el('small', '', [t('h_' + h.kind), mine ? '' : h.author, when].filter(Boolean).join(', ')), text);
    if (h.more) {
      const b = el('button', '', t('whole'));
      b.type = 'button';
      b.onclick = async () => {
        try {
          Object.assign(h, { text: (await api(address + h.id)).text, more: false });
          text.textContent = h.text;
          b.remove();
        } catch (e) {
          $(error).textContent = why(e);
        }
      };
      x.append(b);
    }
    return x;
  });
}
/** Runs an action of the panel, showing its error in the panel. */
function act(id, work) {
  $(id).onclick = async () => {
    $('panelError').textContent = '';
    $(id).disabled = true;
    try {
      await work();
      await refresh();
    } catch (e) {
      $('panelError').textContent = why(e);
    }
    $(id).disabled = false;
  };
}
const saved = (id) => {
  $(id).textContent = t('saved');
  setTimeout(() => ($(id).textContent = t('save')), 2000);
};
for (const id of ['specText', 'contextText', 'draftText']) $(id).oninput = () => ($(id).dataset.dirty = 1);
act('saveSpec', async () => {
  await api('/api/spec', { id: place, text: $('specText').value });
  delete $('specText').dataset.dirty;
  saved('saveSpec');
});
act('approve', async () => {
  await api(shown.ask ? '/api/spec/answer' : '/api/spec', { id: place, text: $('draftText').value, task: shown.draft });
  delete $('draftText').dataset.dirty;
});
act('discard', () => confirm(t('sure_discard')) && api('/api/spec/discard', { id: place }));
act('saveContext', async () => {
  await api('/api/project/save', { id: place, repo: here().repo, context: $('contextText').value });
  delete $('contextText').dataset.dirty;
  saved('saveContext');
});
act('deleteProject', async () => {
  if (!confirm(t('sure_delete_project', here().name))) return;
  await api('/api/project/delete', { id: place });
  place = null;
  for (const id of ['specText', 'contextText', 'draftText']) delete $(id).dataset.dirty;
  $('prompt').value = '';
});
act('older', async () => {
  const more = (await api(`/api/project/${place}?before=${shown.history.at(-1).id}`)).history;
  shown.history.push(...more);
  drawHistory(more.length === 30);
});
$('newChat').onclick = async () => {
  if (!confirm(t('sure_new_chat'))) return;
  await api('/api/chat/new', {}).then(refresh, fail);
  $('prompt').focus();
};
$('projectRepo').oninput = () => {
  const name = $('projectRepo').value.trim().replace(/(\.git)?\/?$/, '').split('/');
  if (!$('projectName').dataset.dirty) $('projectName').value = name.length > 1 ? name.at(-1).slice(0, 60) : '';
};
$('projectName').oninput = () => ($('projectName').dataset.dirty = 1);
$('githubKey').onkeydown = (e) => {
  if (e.key !== 'Enter') return;
  e.preventDefault(); // Enter here connects, it does not create the project
  $('githubSave').click();
};
$('githubSave').onclick = async () => {
  $('projectError').textContent = '';
  $('githubSave').disabled = true;
  try {
    await api('/api/github', { token: $('githubKey').value });
    $('githubKey').value = '';
    await loadGithub();
  } catch (e) {
    $('projectError').textContent = why(e);
  }
  $('githubSave').disabled = false;
};
$('githubForget').onclick = async () => {
  if (!confirm(t('sure_github'))) return;
  await api('/api/github/forget', {}).then(loadGithub, fail);
};
$('cancelProject').onclick = () => go(before);
$('newProject').onsubmit = async (e) => {
  e.preventDefault();
  $('projectError').textContent = '';
  try {
    const { id } = await api('/api/project', {
      name: $('projectName').value,
      repo: $('projectRepo').value.trim(),
      context: $('projectContext').value,
    });
    $('newProject').reset();
    delete $('projectName').dataset.dirty;
    await refresh();
    go(id);
  } catch (x) {
    $('projectError').textContent = why(x);
  }
};

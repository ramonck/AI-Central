// Projects shared between people: what others shared with me (place 's' + id), and who can open one of mine.
let sharedNow = {}; // the open shared project: key (which version of the data), history
const inShared = () => data.shared.find((s) => 's' + s.id === place);
const sharedPlaces = () => data.shared.map((s) => placeButton('s' + s.id, s.name, t('shared_by', s.owner)));

function drawShared() {
  const s = inShared();
  $('sharedPanel').hidden = !s;
  if (!s) return void (sharedNow = {});
  $('sharedHelp').textContent = t(s.role === 'ask' ? 'guest_ask' : 'guest_see', s.owner);
  const key = [s.id, s.version, s.entries, lang].join();
  if (sharedNow.key !== key) loadShared(s, key);
}
async function loadShared(s, key) {
  sharedNow = { ...sharedNow, key };
  $('sharedError').textContent = '';
  try {
    const d = await api('/api/shared/' + s.id);
    if (sharedNow.key !== key) return; // another project was opened meanwhile
    sharedNow.history = d.history;
    $('sharedInfo').textContent = d.repo;
    $('sharedSpec').textContent = d.spec || t('empty');
    $('sharedContext').textContent = d.context || t('empty');
    drawSharedHistory(d.history.length === 30);
  } catch (e) {
    sharedNow.key = null;
    $('sharedError').textContent = why(e);
  }
}
function drawSharedHistory(more) {
  $('sharedOlder').hidden = !more;
  $('sharedHistory').replaceChildren(...historyRows(sharedNow.history, `/api/shared/${inShared().id}/`, 'sharedError'));
}
$('sharedOlder').onclick = async () => {
  try {
    const more = (await api(`/api/shared/${inShared().id}?before=${sharedNow.history.at(-1).id}`)).history;
    sharedNow.history.push(...more);
    drawSharedHistory(more.length === 30);
  } catch (e) {
    $('sharedError').textContent = why(e);
  }
};
$('leaveProject').onclick = async () => {
  if (!confirm(t('sure_leave_project', inShared().name))) return;
  try {
    await api('/api/shared/leave', { id: inShared().id });
    await refresh();
  } catch (e) {
    $('sharedError').textContent = why(e);
  }
};

/** The owner's side: who can open this project. */
let watchers; // the open project, when others can see it
function drawGuests(project, guests) {
  watchers = guests.length ? project : null;
  $('guests').replaceChildren(
    ...(guests.length
      ? guests.map((g) => {
          const b = el('button', '', t('stop_sharing'));
          b.type = 'button';
          b.onclick = () => changeGuests('/api/share/remove', { id: project, person: g.id });
          return row([el('strong', '', g.name), el('small', '', t(g.role === 'ask' ? 'see_ask' : 'see_only'))], [b]);
        })
      : [el('div', 'empty', t('not_shared'))]),
  );
}
async function changeGuests(path, body) {
  $('panelError').textContent = '';
  try {
    await api(path, body);
    drawGuests(body.id, (await api('/api/project/' + body.id)).guests);
    $('shareName').value = '';
  } catch (e) {
    $('panelError').textContent = why(e);
  }
}
$('shareForm').onsubmit = (e) => {
  e.preventDefault();
  changeGuests('/api/share', { id: place, name: $('shareName').value, role: $('shareRole').value === 'see_ask' ? 'ask' : 'see' });
};

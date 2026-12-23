// Who is here: sign-in, invitation, account, people, computers' tokens and the person's own cap.
let savingLanguage = false,
  first = false,
  inviteCode = new URLSearchParams(location.hash.slice(1)).get('invite'), // after #, so it never reaches the server's logs
  removing = null; // the person about to be removed: {id, name}, or {} for oneself
if (inviteCode) history.replaceState(null, '', '/');

/** Before signing in, the page knows nothing about anyone. */
async function hello() {
  drawLogin();
  try {
    first = (await api('/api/hello')).first;
    drawLogin();
  } catch (e) {
    $('loginError').textContent = why(e);
  }
}
function drawLogin() {
  $('loginHelp').textContent = t(inviteCode ? 'join_help' : first ? 'first_help' : 'login_help');
  $('enter').textContent = t(inviteCode ? 'join' : 'enter');
  $('password').autocomplete = inviteCode ? 'new-password' : 'current-password';
}
/** Another person may be next: start the page from zero, so nothing of the last one stays in memory. */
function startOver() {
  try {
    localStorage.removeItem('place');
  } catch {}
  location.replace('/');
}
$('login').onsubmit = async (e) => {
  e.preventDefault();
  $('loginError').textContent = '';
  const body = { name: $('loginName').value, password: $('password').value, keep: $('keep').checked };
  try {
    await (inviteCode ? api('/api/join', { ...body, code: inviteCode }) : api('/api/login', body));
    startOver();
  } catch (x) {
    $('loginError').textContent = why(x);
    if (x.code === 'bad_invite') {
      inviteCode = null; // they may already have an account
      drawLogin();
    }
  }
};
$('logout').onclick = async () => {
  try {
    await api('/api/logout', {});
  } catch (e) {
    if (e.code !== 'login') return void ($('accountError').textContent = why(e)); // still signed in: say so
  }
  startOver();
};
$('me').onclick = () => {
  $('account').hidden = !$('account').hidden;
  $('me').setAttribute('aria-expanded', !$('account').hidden);
};
function drawPeople() {
  const { me } = data;
  if (!me.lang) savingLanguage || saveLanguage(); // the first time: keep what this browser was using
  else if (me.lang !== lang && !savingLanguage) return setLanguage(me.lang); // the person's choice follows them to any device
  $('me').textContent = me.name;
  $('accountName').textContent = t('hello', me.name);
  $('peopleBox').hidden = !me.people;
  $('removeMe').hidden = me.id === 1;
  if (document.activeElement !== $('cap')) $('cap').value = data.cap;
  if (!me.people) return;
  const day = (s) => new Date(s * 1000).toLocaleDateString(lang);
  $('people').replaceChildren(
    ...me.people.map((p) => {
      const b = el('button', '', t('remove'));
      b.type = 'button';
      b.onclick = () => askRemove(p);
      return row([el('strong', '', p.name), el('small', '', t('last_seen', day(p.seen)))], [b]);
    }),
    ...me.invites.map((i) =>
      row([el('span', '', t('open_invite')), el('small', '', t('expires', day(i.created + 7 * 86400)))], [button(t('cancel_invite'), '/api/invite/cancel', { id: i.id })]),
    ),
  );
  if (!me.people.length && !me.invites.length) $('people').replaceChildren(el('div', 'empty', t('only_you')));
}
function askRemove(p) {
  removing = p;
  $('removeText').textContent = p.id ? t('sure_remove_person', p.name) : t('sure_remove_me');
  $('confirmRemove').hidden = false;
  $('removePassword').focus();
}
$('removeMe').onclick = () => askRemove({});
$('cancelRemove').onclick = () => {
  $('confirmRemove').hidden = true;
  $('removePassword').value = '';
};
$('loginLang').onchange = () => setLanguage($('loginLang').value);
$('lang').onchange = () => {
  data.me.lang = $('lang').value;
  setLanguage($('lang').value);
  saveLanguage();
};
async function saveLanguage() {
  savingLanguage = true;
  try {
    await api('/api/me/prefer', { lang });
  } catch (e) {
    fail(e);
  } finally {
    savingLanguage = false;
  }
}
/** Sends a form of the account and shows its error in place. */
function onSend(form, error, work) {
  $(form).onsubmit = async (e) => {
    e.preventDefault();
    $(error).textContent = '';
    try {
      await work();
    } catch (x) {
      $(error).textContent = why(x);
    }
  };
}
onSend('confirmRemove', 'accountError', async () => {
  const password = $('removePassword').value;
  await (removing.id ? api('/api/person/remove', { id: removing.id, password }) : api('/api/me/remove', { password }));
  $('cancelRemove').onclick();
  if (!removing.id) startOver();
  else await refresh();
});
onSend('changePassword', 'accountError', async () => {
  await api('/api/me/password', { old: $('oldPassword').value, password: $('newPassword').value });
  startOver(); // the new password signs everyone out, here too
});
onSend('newComputer', 'computerError', async () => {
  $('token').value = (await api('/api/computer', { name: $('computerName').value })).token;
  $('tokenBox').hidden = false;
  $('computerName').value = '';
});
onSend('capForm', 'notice', async () => {
  await api('/api/cap', { cap: Number($('cap').value) });
  $('cap').blur();
  await refresh();
});
$('invite').onclick = async () => {
  try {
    $('inviteLink').value = `${location.origin}/#invite=${(await api('/api/invite', {})).code}`;
    $('inviteBox').hidden = false;
    await refresh();
  } catch (e) {
    $('accountError').textContent = why(e);
  }
};
for (const [b, field] of [['copyInvite', 'inviteLink'], ['copyToken', 'token']])
  $(b).onclick = async () => {
    $(field).select();
    await navigator.clipboard?.writeText($(field).value).then(
      () => {
        $(b).textContent = t('copied');
        setTimeout(() => ($(b).textContent = t('copy')), 2000);
      },
      () => {},
    );
  };

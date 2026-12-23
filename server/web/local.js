// Skynet installed on this same computer: opens without a password and calls the installer's window. Also the line that connects another computer.
const INSTALL = 'https://ramonck.github.io/Skynet/install';
const openCode = new URLSearchParams(location.hash.slice(1)).get('open'); // from the icon; it works once
if (openCode) {
  history.replaceState(null, '', '/');
  api('/api/open', { code: openCode }).then(() => location.replace('/'), () => {}); // too old: the page says to use the icon
}
/** There is no password here: whoever has no session comes in by the icon. */
function drawLocalLogin(local) {
  for (const e of $('login').querySelectorAll('label, #enter')) e.hidden = local;
  if (local) $('loginHelp').textContent = t('open_by_icon');
}
function drawLocal() {
  const { local } = data.me;
  document.body.classList.toggle('local', !!local);
  $('ownAis').hidden = $('ownFolders').hidden = !local;
  $('newComputer').hidden = !!local;
  if (!local) return;
  $('connectIntro').textContent = t('connect_intro_local');
}
document.querySelectorAll('[data-window]').forEach((b) => {
  b.onclick = async () => {
    const said = b.parentElement.querySelector('small');
    try {
      await api('/api/window', { what: b.dataset.window });
      said.textContent = t('window_open');
    } catch (e) {
      said.textContent = why(e);
    }
  };
});
function drawCommands() {
  $('macLine').value = `curl -fsSL ${INSTALL}.sh | sh -s -- ${location.origin}`;
  $('windowsLine').value = `$env:SKYNET_SERVER='${location.origin}'; irm ${INSTALL}.ps1 | iex`;
}

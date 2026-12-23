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
  drawPair();
  const { local } = data.me;
  document.body.classList.toggle('local', !!local);
  $('ownAis').hidden = $('ownFolders').hidden = !local;
  $('newLines').hidden = $('byToken').hidden = !!local;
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
$('macLine').value = `curl -fsSL ${INSTALL}.sh | sh -s -- ${location.origin}`;
$('windowsLine').value = `$env:SKYNET_SERVER='${location.origin}'; irm ${INSTALL}.ps1 | iex`;

// A computer that asks to connect: the installer opens this page with its code, which waits here even while the person signs in.
let pairCode = new URLSearchParams(location.hash.slice(1)).get('connect'),
  pairSeen = false,
  pairKnown = false;
try {
  if (pairCode) sessionStorage.setItem('pair', pairCode);
  else pairCode = sessionStorage.getItem('pair');
} catch {}
if (location.hash.includes('connect=')) history.replaceState(null, '', '/');
function endPair() {
  pairCode = null;
  try {
    sessionStorage.removeItem('pair');
  } catch {}
}
async function drawPair() {
  if (!pairCode || pairSeen) return;
  pairSeen = true;
  $('pairCode').textContent = pairCode.replace(/^(.{4})/, '$1-');
  $('pairBox').hidden = false;
  try {
    const { name, known } = await api('/api/pair/see', { code: pairCode });
    pairKnown = known;
    $('pairTitle').textContent = t(known ? 'pair_known' : 'pair_title', name);
    $('pairYes').textContent = t(known ? 'pair_same' : 'pair_yes');
    $('pairOther').hidden = !known;
  } catch (e) {
    $('pairError').textContent = why(e);
    $('pairYes').hidden = $('pairOther').hidden = true;
    endPair();
  }
}
async function approvePair(replace) {
  try {
    await api('/api/pair', { code: pairCode, replace });
    endPair();
    $('pairBox').hidden = true;
    $('notice').textContent = t('pair_done');
  } catch (e) {
    $('pairError').textContent = why(e);
  }
}
$('pairYes').onclick = () => approvePair(pairKnown);
$('pairOther').onclick = () => approvePair(false);
$('pairNo').onclick = () => {
  endPair();
  $('pairBox').hidden = true;
};

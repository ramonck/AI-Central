// Coming from another AI: conversations from its export file, and what it knows about the person.
let chats = [], // of the file that is open now, newest first
  picked = new Set(),
  bringing = false,
  aboutLoaded = false;
const LISTED = 200;
async function drawMoving() {
  if (place !== 'moving') return;
  fill('bringTo', data.projects.map((p) => [p.id, p.name]));
  $('aboutText').setAttribute('aria-label', t('mv_about'));
  drawPick();
  if (aboutLoaded) return;
  aboutLoaded = true;
  try {
    $('aboutText').value = (await api('/api/about')).text;
  } catch (e) {
    aboutLoaded = false;
    $('aboutError').textContent = why(e);
  }
}
const matching = () => {
  const q = $('chatSearch').value.trim().toLowerCase();
  return q ? chats.filter((c) => c.text.toLowerCase().includes(q)) : chats;
};
let drawnPick = '';
function drawPick() {
  $('pick').hidden = !chats.length;
  $('bringGo').textContent = t('mv_bring', picked.size);
  $('bringGo').disabled = bringing || !picked.size || !data.projects.length;
  if (chats.length && !data.projects.length) $('bringError').textContent = t('mv_no_project');
  const key = [chats.length, chats[0]?.title, $('chatSearch').value, lang].join('|');
  if (key === drawnPick) return;
  drawnPick = key;
  const list = matching();
  $('allChats').checked = list.length > 0 && list.every((c) => picked.has(c));
  $('chatList').replaceChildren(
    ...list.slice(0, LISTED).map((c) => {
      const l = el('label', 'check'),
        box = el('input'),
        about = el('span', '', c.title);
      box.type = 'checkbox';
      box.checked = picked.has(c);
      box.onchange = () => {
        box.checked ? picked.add(c) : picked.delete(c);
        $('allChats').checked = matching().every((x) => picked.has(x));
        drawPick();
      };
      about.append(el('small', '', [c.source, c.at && new Date(c.at * 1000).toLocaleDateString(lang), t('mv_messages', c.size), c.cut && t('mv_cut')].filter(Boolean).join(', ')));
      l.append(box, about);
      return l;
    }),
  );
  if (list.length > LISTED) $('chatList').append(el('div', 'empty', t('mv_shown', LISTED)));
}
$('chatSearch').oninput = drawPick;
$('allChats').onchange = () => {
  for (const c of matching()) $('allChats').checked ? picked.add(c) : picked.delete(c);
  drawnPick = '';
  drawPick();
};
$('exportFile').onchange = async () => {
  const files = [...$('exportFile').files]; // a big export may come in several parts
  if (!files.length) return;
  chats = [];
  picked = new Set();
  drawnPick = '';
  $('bringError').textContent = '';
  $('chatSearch').value = '';
  $('readState').textContent = t('mv_reading');
  drawPick();
  try {
    for (const file of files) {
      const isZip = new TextDecoder().decode(await file.slice(0, 2).arrayBuffer()) === 'PK',
        texts = isZip ? await readZip(file, /(^|\/)conversations(-\d+)?\.json$/) : [{ text: await file.text() }];
      for (const { text } of texts) {
        let json;
        try {
          json = JSON.parse(text);
        } catch {
          throw Object.assign(new Error('bad_zip'), { code: 'bad_zip' });
        }
        chats = chats.concat(readChats(json));
      }
    }
    if (!chats.length) throw Object.assign(new Error('no_chats'), { code: 'no_chats' });
    chats.sort((a, b) => b.at - a.at);
    $('readState').textContent = t('mv_found', chats.length);
  } catch (e) {
    chats = [];
    $('readState').textContent = '';
    $('bringError').textContent = why(e);
  }
  drawPick();
};
$('bringForm').onsubmit = async (e) => {
  e.preventDefault();
  if (bringing || !picked.size) return;
  const id = Number($('bringTo').value),
    name = $('bringTo').selectedOptions[0].textContent,
    all = [...picked].sort((a, b) => a.at - b.at); // oldest first, so the newest ends on top of the history
  let sent = 0,
    added = 0,
    repeated = 0;
  bringing = true;
  $('bringError').textContent = '';
  drawPick();
  try {
    for (const source of ['Claude', 'ChatGPT'])
      for (const part of batches(all.filter((c) => c.source === source))) {
        $('readState').textContent = t('mv_sending', sent, all.length);
        const done = await api('/api/bring', { id, source, chats: part });
        sent += part.length;
        added += done.added;
        repeated += done.repeated;
      }
    picked = new Set();
  } catch (x) {
    $('bringError').textContent = why(x);
  }
  $('readState').textContent = [added && t('mv_done', added, name), repeated && t('mv_repeated', repeated)].filter(Boolean).join(' ');
  bringing = false;
  drawnPick = '';
  drawPick();
  refresh();
};
$('copyAsk').onclick = async () => {
  try {
    await navigator.clipboard.writeText(t('mv_ask'));
    $('copyAsk').textContent = t('copied');
    setTimeout(() => ($('copyAsk').textContent = t('mv_copy')), 2000);
  } catch {
    $('aboutText').value ||= t('mv_ask'); // without the clipboard, it can still be copied by hand
    $('aboutText').select();
  }
};
onSend('aboutForm', 'aboutError', async () => {
  $('aboutDone').textContent = '';
  await api('/api/about', { text: $('aboutText').value });
  $('aboutDone').textContent = t('mv_saved');
});
$('aboutText').oninput = () => ($('aboutDone').textContent = '');

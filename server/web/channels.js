// Channels that post by themselves: list, form, studio and network accounts.
const STEPS = ['plan', 'write', 'make', 'publish'],
  PAGES_OF = {
    youtube: 'https://console.cloud.google.com/auth/overview/personal',
    instagram: 'https://developers.facebook.com/apps/',
    tiktok: 'https://developers.tiktok.com/apps/',
  };
let editing = null,
  studioKey = '';
const accountName = (a) => `${{ youtube: 'YouTube', instagram: 'Instagram', tiktok: 'TikTok' }[a.network]} · ${a.name}`,
  chosen = () => [...document.querySelectorAll('#cAccounts input:checked')].map((x) => +x.value),
  clock = (s) => new Date(s * 1000).toLocaleString(lang, { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

function link(text, address) {
  const a = el('a', '', text);
  a.href = address;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  return a;
}
function drawPost(e) {
  const box = el('div', 'post'),
    side = el('div');
  if (e.file) {
    const m = el(e.file.endsWith('.jpg') ? 'img' : 'video');
    m.src = '/api/post/' + e.id;
    if (m.tagName === 'VIDEO') {
      m.controls = true;
      m.preload = 'metadata';
    } else m.alt = e.title?.title || '';
    box.append(m);
  }
  side.append(el('span', 'title', (e.trial ? t('ch_test') : t('ch_post', e.number)) + (e.title ? ': ' + e.title.title : '')));
  side.append(el('small', '', [e.finished && ago(e.finished), e.cost > 0 && 'US$ ' + e.cost.toFixed(2)].filter(Boolean).join(', ')));
  if (e.stage === 'failed') side.append(el('small', 'failed', e.problem === 'paused' ? t('ch_paused') : t('ch_failed', e.problem)));
  if (e.unseen) side.append(el('small', 'off', t('ch_unseen')));
  for (const [id, x] of Object.entries(e.links)) {
    const a = data.channels.accounts.find((a) => a.id === +id),
      line = el('small', { public: 'on', failed: 'failed', unknown: 'off', inbox: 'off' }[x.state] || '');
    const text = `${a ? accountName(a) : ''}: ${t('s_' + x.state)}${x.problem ? ' (' + x.problem + ')' : ''}`;
    line.append(x.link ? link(text, x.link) : text);
    side.append(line);
  }
  if (e.title && e.file) {
    const c = el('button', 'copy', t('ch_copy'));
    c.type = 'button';
    c.onclick = () => navigator.clipboard?.writeText(e.title.text);
    side.append(c);
  }
  box.append(side);
  return box;
}
function drawChannel(c) {
  const box = el('div', 'channel'),
    top = el('div', 'top'),
    names = data.channels.accounts.filter((a) => c.accounts.includes(a.id)).map(accountName),
    act = (text, action, question) => button(text, '/api/channel/action', { id: c.id, action }, question);
  const left = el('span');
  left.append(el('span', 'title', c.name), el('small', '', [t(c.format), ...names].join(', ')));
  if (c.characters.length) left.append(el('small', '', t('ch_cast', c.characters.map((p) => p.name).join(', '))));
  top.append(left, el('span', 'state ' + (c.enabled ? 'on' : 'off'), c.enabled ? t('ch_on', clock(c.next)) : t('ch_off')));
  const change = el('button', '', t('ch_edit'));
  change.type = 'button';
  change.onclick = () => openChannel(c);
  const buttons = el('div', 'actions'),
    busy = c.episodes.find((e) => STEPS.includes(e.stage));
  buttons.append(c.enabled ? act(t('ch_turn_off'), 'pause') : act(t('ch_turn_on'), 'resume', t('ch_on_ask', c.name)));
  if (!busy) buttons.append(act(t('ch_trial'), 'trial'), act(t('ch_now'), 'now', t('ch_now_ask', names.join(', ') || '?')));
  buttons.append(change, act(t('delete'), 'delete', t('ch_delete_ask', c.name)));
  box.append(top, buttons);
  if (busy) {
    const steps = el('ol', 'stages'),
      at = STEPS.indexOf(busy.stage);
    STEPS.slice(0, busy.trial ? 3 : 4).forEach((s, i) => steps.append(el('li', i < at ? 'past' : i === at ? 'here' : '', t('step_' + s))));
    box.append(steps);
  }
  box.append(...c.episodes.filter((e) => e !== busy || Object.keys(e.links).length).map(drawPost));
  return box;
}
function drawChannels() {
  const d = data.channels;
  if (![...document.querySelectorAll('#channels video')].some((v) => !v.paused)) fillList('channels', d.list.map(drawChannel), 'no_channels');
  fillList(
    'accounts',
    d.accounts.map((a) =>
      row(
        [el('span', '', accountName(a)), a.problem ? el('small', 'failed', t('a_reconnect')) : ''],
        [button(t('remove'), '/api/account/remove', { id: a.id }, t('a_remove_ask', accountName(a)))],
      ),
    ),
    'no_accounts',
  );
  const picked = $('channel').hidden ? [] : chosen();
  $('cAccounts').replaceChildren(
    ...(d.accounts.length
      ? d.accounts.map((a) => {
          const l = el('label', 'check'),
            i = el('input');
          i.type = 'checkbox';
          i.value = a.id;
          i.checked = picked.includes(a.id);
          l.append(i, el('span', '', accountName(a)));
          return l;
        })
      : [el('small', '', t('ch_no_accounts'))]),
  );
  $('examples').replaceChildren(
    ...['story', 'drawing'].map((k) => {
      const b = el('button', '', t('ex_' + k));
      b.type = 'button';
      b.onclick = () => {
        $('cIdea').value = t(`ex_${k}_text`);
        $('cFormat').value = k === 'drawing' ? 'drawing' : 'video';
        $('cSerial').checked = k === 'story';
        shape();
      };
      return b;
    }),
  );
  drawStudio();
  drawAccountForm();
  shape();
}
function shape() {
  const s = data?.channels.studio,
    video = $('cFormat').value === 'video',
    scenes = video ? +$('cScenes').value : 1;
  $('cScenesBox').hidden = !video;
  $('cDayBox').hidden = $('cFrequency').value !== 'weekly';
  if (!s?.image_model) return void ($('cCost').textContent = t('e_studio_missing'));
  const post = scenes * s.image_price + (video ? (scenes * 6 * s.voice_price) / 60 : 0),
    month = post * ($('cFrequency').value === 'weekly' ? 4.3 : 30);
  $('cCost').textContent = t('ch_cost', post.toFixed(2), month.toFixed(2)) + (month > data.cap ? t('ch_over_cap', data.cap) : '');
}
function openChannel(c) {
  editing = c?.id ?? null;
  $('cName').value = c?.name || '';
  $('cIdea').value = c?.idea || '';
  $('cFormat').value = c?.format || 'video';
  $('cScenes').value = c?.scenes || 6;
  $('cLanguage').value = c?.language || lang;
  $('cFrequency').value = c?.frequency || 'daily';
  $('cDay').value = c?.day || 'monday';
  $('cHour').value = c?.hour || '18:00';
  $('cSerial').checked = c ? !!c.serial : true;
  $('cKids').checked = !!c?.kids;
  document.querySelectorAll('#cAccounts input').forEach((i) => (i.checked = !!c?.accounts.includes(+i.value)));
  $('channelError').textContent = '';
  $('channel').hidden = false;
  shape();
  $('cName').focus();
}
$('newChannel').onclick = () => openChannel();
$('cClose').onclick = () => ($('channel').hidden = true);
$('channel').oninput = shape;
// Sends a form: shows the error in its place, returns the answer or nothing.
async function submit(error, path, body) {
  $(error).textContent = '';
  try {
    return await api(path, body);
  } catch (x) {
    $(error).textContent = why(x);
  }
}
$('channel').onsubmit = async (e) => {
  e.preventDefault();
  const done = await submit('channelError', '/api/channel', {
    id: editing,
    name: $('cName').value,
    idea: $('cIdea').value,
    format: $('cFormat').value,
    scenes: +$('cScenes').value,
    language: $('cLanguage').value,
    frequency: $('cFrequency').value,
    day: $('cDay').value,
    hour: $('cHour').value,
    serial: $('cSerial').checked,
    kids: $('cKids').checked,
    accounts: chosen(),
  });
  if (!done) return;
  $('channel').hidden = true;
  refresh();
};
function drawStudio() {
  const d = data.channels,
    services = data.providers.map((p) => [p, p]);
  fill('sImageProvider', services.length ? services : [['', t('s_connect')]]);
  fill('sVoiceProvider', [...services, ['', t('s_no_voice')]]);
  fill('sEye', [['', t('s_no_eye')], ...data.ais.filter((a) => a.via === 'api').map((a) => [a.name, a.name])]);
  const key = JSON.stringify([d.studio, data.providers]);
  if (key === studioKey) return;
  studioKey = key;
  const gemini = data.providers.includes('gemini'),
    s = d.studio.image_model ? d.studio : gemini ? d.suggested : {};
  for (const [id, k] of [['sImageProvider', 'image_provider'], ['sImageModel', 'image_model'], ['sImagePrice', 'image_price'], ['sEye', 'eye'],
    ['sVoiceProvider', 'voice_provider'], ['sVoiceModel', 'voice_model'], ['sVoicePrice', 'voice_price'], ['sVoice', 'voice']])
    if (s[k] !== undefined) $(id).value = s[k];
}
$('studio').onsubmit = async (e) => {
  e.preventDefault();
  $('studioDone').textContent = '';
  const done = await submit('studioError', '/api/studio', {
    image_provider: $('sImageProvider').value,
    image_model: $('sImageModel').value.trim(),
    image_price: +$('sImagePrice').value,
    voice_provider: $('sVoiceProvider').value,
    voice_model: $('sVoiceModel').value.trim(),
    voice_price: +$('sVoicePrice').value,
    voice: $('sVoice').value.trim(),
    eye: $('sEye').value,
  });
  if (!done) return;
  $('studioDone').textContent = t('s_saved');
  refresh();
};
function drawAccountForm() {
  const n = $('aNetwork').value,
    insta = n === 'instagram';
  $('aHelp').textContent = t('a_help_' + n);
  $('aPage').href = PAGES_OF[n];
  $('aMediaBox').hidden = !insta || data.channels.media;
  $('aClientBox').hidden = insta;
  $('aSecretLabel').textContent = t(insta ? 'a_token' : 'a_secret');
  $('aStart').textContent = t(insta ? 'a_connect' : 'a_start');
}
$('aNetwork').onchange = () => {
  $('aBackBox').hidden = true;
  $('accountError').textContent = '';
  drawAccountForm();
};
function accountDone() {
  for (const id of ['aClient', 'aSecret', 'aBack', 'aMedia']) $(id).value = '';
  $('aBackBox').hidden = true;
  refresh();
}
$('account').onsubmit = async (e) => {
  e.preventDefault();
  const network = $('aNetwork').value;
  if (network === 'instagram') {
    if (!data.channels.media && !(await submit('accountError', '/api/media', { address: $('aMedia').value }))) return;
    if (await submit('accountError', '/api/account/instagram', { token: $('aSecret').value })) accountDone();
    else refresh();
    return;
  }
  const d = await submit('accountError', '/api/account/start', { network, client: $('aClient').value, secret: $('aSecret').value });
  if (!d) return;
  $('aAllow').href = d.address;
  $('aBackBox').hidden = false;
};
$('aFinish').onclick = async () => {
  if (await submit('accountError', '/api/account/finish', { address: $('aBack').value })) accountDone();
};

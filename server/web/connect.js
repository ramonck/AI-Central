// Connects an AI by API in two steps: check the key, then choose the model and test it.
let presets = [],
  connected = null; // { name, preset } after the key was accepted
const price = (id) => ($(id).value === '' ? null : Number($(id).value));
const OTHER = ' other';
const isReady = () =>
  data.ais.some(
    (a) => a.enabled && (a.via === 'api' ? data.providers.includes(a.provider) : data.computers.some((c) => c.vias.includes(a.via))),
  );
const service = () => presets.find((p) => p.name === $('service').value);

function drawConnect() {
  const others = data ? data.providers.filter((n) => !presets.some((p) => p.name === n)) : [];
  fill('service', [...presets.map((p) => [p.name, p.label]), ...others.map((n) => [n, n]), [OTHER, t('other')]]);
  const p = service(),
    other = $('service').value === OTHER,
    saved = !!data && data.providers.includes($('service').value);
  $('otherBox').hidden = !other;
  $('otherName').required = $('otherUrl').required = other;
  $('keyBox').hidden = !!p?.local;
  $('key').required = !saved && !p?.local;
  $('keyLabel').textContent = t(saved ? 'key_saved' : 'key');
  $('keyHelp').textContent = t(p?.local ? 'local_help' : 'key_help');
  $('keyPage').hidden = !p;
  if (p) $('keyPage').href = p.key_page;
  $('keyPage').textContent = t(p?.local ? 'get_local' : 'get_key');
  $('forget').hidden = !saved;
  if (connected) $('modelHelp').textContent = t(connected.listed ? 'model_pick' : 'model_type', connected.label);
}

// With no AI yet, this is the first thing on the page; later it goes under the team.
function placeConnect() {
  const first = !isReady(),
    box = $('connect');
  $('new').hidden = first || !(here() || place === 'chat');
  box.dataset.in = first ? 'work new team' : 'team';
  $('connectIntro').hidden = !first;
  $('connectTitle').textContent = t(first ? 'connect_first' : 'add_ai');
  if (first && box.nextElementSibling !== $('new')) $('new').before(box);
  if (!first && box.nextElementSibling !== $('computersBox')) $('computersBox').before(box);
  drawConnect();
}

function step(info) {
  connected = info;
  $('provider').hidden = !!info;
  $('addAi').hidden = !info;
  $('providerError').textContent = $('aiError').textContent = '';
  drawConnect();
}

$('service').onchange = () => {
  $('key').value = '';
  $('providerError').textContent = '';
  drawConnect();
};
$('provider').onsubmit = async (e) => {
  e.preventDefault();
  const p = service(),
    name = $('service').value === OTHER ? $('otherName').value.trim() : $('service').value,
    body = { name, key: $('key').value };
  if ($('service').value === OTHER) body.url = $('otherUrl').value.trim();
  $('key').value = ''; // the page keeps no copy of the key
  $('providerError').textContent = '';
  $('next').disabled = true;
  try {
    const { models } = await api('/api/provider', body);
    const label = p ? p.label : name;
    $('addAi').reset();
    $('models').replaceChildren(...(models || []).map((m) => Object.assign(el('option'), { value: m })));
    $('aiModel').value = p && (!models || models.includes(p.model)) ? p.model : models?.length === 1 ? models[0] : '';
    $('aiLevel').value = data.ais.some((a) => a.via === 'api') ? 'medium' : 'hard';
    $('aiName').value = label.replace(/[^A-Za-z0-9._ -]/g, '');
    if (data.ais.some((a) => a.name === $('aiName').value)) $('aiName').value += ' ' + (data.ais.length + 1);
    $('aiFlat').checked = !!p?.local;
    step({ name, label, listed: !!models });
    $('aiModel').focus();
    refresh();
  } catch (x) {
    $('providerError').textContent = why(x);
  }
  $('next').disabled = false;
};
$('back').onclick = () => step(null);
$('forget').onclick = async () => {
  if (!confirm(t('sure_forget', $('service').selectedOptions[0].textContent))) return;
  try {
    await api('/api/provider/remove', { name: $('service').value });
    refresh();
  } catch (x) {
    $('providerError').textContent = why(x);
  }
};
$('addAi').onsubmit = async (e) => {
  e.preventDefault();
  $('aiError').textContent = '';
  $('addButton').disabled = true;
  $('addButton').textContent = t('testing');
  try {
    await api('/api/ai', {
      name: $('aiName').value.trim(),
      model: $('aiModel').value.trim(),
      level: $('aiLevel').value,
      priority: Number($('aiPriority').value),
      provider: connected.name,
      paid: !$('aiFlat').checked,
      price_in: price('aiPriceIn'),
      price_out: price('aiPriceOut'),
      kinds: [...document.querySelectorAll('.kinds:checked')].map((k) => k.value),
    });
    step(null);
    await refresh();
    $('prompt').focus();
  } catch (x) {
    $('aiError').textContent = why(x);
  }
  $('addButton').disabled = false;
  $('addButton').textContent = t('test_add');
};
async function loadPresets() {
  if (presets.length) return;
  presets = (await api('/api/providers')).presets;
  drawConnect();
}

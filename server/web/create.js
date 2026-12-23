// Creations: the request, the progress of each stage, the real test in an isolated frame, the result and how it was proved.
const cards = new Map(), // id: { key, node, detail }
  tests = new Map(); // id: { run, frame, began }
let openCreation = null; // chosen by the owner; otherwise the newest one is open
const ofCreation = (k) => data.creations.find((c) => c.id === k.creation);
const taskTitle = (k) => (k.creation ? `${ofCreation(k)?.title || ofCreation(k)?.request || ''}: ${stageName(k.step, ofCreation(k))}` : k.prompt);
const stageName = (s, c) => t('st_' + (s === 'prototype' && c?.prototype_ask === 'twin' ? 'twin' : s));

function drawCreations() {
  const p = here(),
    list = p ? data.creations.filter((c) => c.project_id === p.id) : [];
  $('create').hidden = place === 'chat' || !!inShared();
  $('creationsBox').hidden = !p;
  $('creationsBox').classList.toggle('first', list.some((c) => c.choice)); // one click is missing: show it at the top
  $('ownProject').hidden = place !== 'new';
  $('quick').hidden = place === 'new' || inShared()?.role === 'see';
  if (place === 'chat' || inShared()) $('quick').open = true;
  $('createPrompt').placeholder = t('create_ph');
  const edits = p && (p.github ? p.push : data.computers.some((c) => c.projects.some((x) => x.name === p.repo && x.edit)));
  $('createNote').textContent = !p ? t(githubLogin ? 'create_place' : 'create_new') : edits ? t(p.github ? 'create_github' : 'create_folder') : '';
  const chosen = list.some((c) => c.id === openCreation) || openCreation === 0 ? openCreation : list[0]?.id;
  const nodes = list.map((c) => card(c, c.id === chosen));
  // moving a frame in the page reloads it, so touch the list only when its members change
  if (nodes.length !== $('creations').children.length || nodes.some((n, i) => n !== $('creations').children[i]))
    $('creations').replaceChildren(...(nodes.length ? nodes : [el('div', 'empty', t('no_creations'))]));
  for (const id of tests.keys()) if (!data.creations.some((c) => c.id === id && waits(c))) tests.delete(id);
}
const waits = (c) => c.status === 'running' && ['trial', 'check'].includes(c.stage);

/** The work ended, but no AI could judge it: different from problems that were found. */
const unproved = (c) => c.status === 'doubt' && !c.verify && c.rounds <= 3;

function card(c, isOpen) {
  const old = cards.get(c.id),
    { cost, tokens, updated, ...same } = c,
    key = JSON.stringify([same, isOpen, lang, isOpen && data.tasks.find((k) => k.id === c.task)?.waiting]);
  const spent = [t(c.type ? 'ct_' + c.type : 'cs_running'), c.rounds && (c.rounds > 1 ? t('corrected', c.rounds) : t('corrected1')), tokens && count(tokens) + ' tokens', cost > 0 && '≈ ' + money(cost), ago(c.created)]
    .filter(Boolean)
    .join(', ');
  if (old?.key === key) {
    old.spent.textContent = spent;
    return old.node;
  }
  const node = el('article', 'creation'),
    head = el('button'),
    left = el('span'),
    line = el('small', '', spent);
  head.type = 'button';
  head.setAttribute('aria-expanded', isOpen);
  left.append(el('span', 'title', c.title || c.request), line);
  head.append(left, el('span', 'state ' + c.status, t(unproved(c) ? 'cs_unchecked' : 'cs_' + c.status)));
  head.onclick = () => {
    openCreation = isOpen ? 0 : c.id;
    drawCreations();
  };
  node.append(head);
  if (isOpen) node.append(stages(c), inside(c));
  cards.set(c.id, { key, node, spent: line });
  return node;
}
function stages(c) {
  const names = [c.stage === 'repo' && 'repo', 'analysis', c.research_ask && 'research', c.prototype_ask && 'prototype', 'spec', c.tested && 'tests', 'build', c.type === 'film' && 'film', c.tested && 'check', 'end'].filter(Boolean),
    now = names.indexOf({ trial: 'prototype', audit: 'tests' }[c.stage] || c.stage),
    steps = el('ol', 'steps');
  names.forEach((n, i) =>
    steps.append(
      el('li', ['failed', 'cancelled'].includes(c.status) && i === now ? 'at bad' : n === 'end' && c.status === 'doubt' ? 'at warn' : i < now || c.stage === 'end' ? 'ok' : i === now ? 'at' : '', stageName(n, c)),
    ),
  );
  return steps;
}
function inside(c) {
  const box = el('div', 'inside');
  if (c.title) box.append(el('small', '', c.request));
  if (c.attached.length) box.append(fileLinks(c.attached));
  if (c.wait) box.append(el('p', 'warning', why({ code: c.wait.code, message: c.wait.error })));
  if (c.status === 'running') {
    const k = c.task && data.tasks.find((x) => x.id === c.task);
    if (k?.waiting) box.append(el('p', 'warning', waitText(k)));
    if (waits(c)) box.append(el('small', '', t('testing_now')), testFrame(c));
  }
  if (c.choice) box.append(placeBox(c));
  else if (c.status === 'question') box.append(el('h3', '', c.question), words(c, 'reply', 'reply'));
  if (c.notes && ['failed', 'doubt'].includes(c.status)) box.append(el('p', 'warning', unproved(c) ? t('check_failed', c.notes) : c.notes));
  const rest = el('div');
  box.append(rest);
  api('/api/creation/' + c.id).then((d) => rest.replaceChildren(...details(c, d)), fail);
  const actions = el('div', 'actions');
  if (['running', 'question'].includes(c.status)) actions.append(button(t('cancel_creation'), '/api/creation/cancel', { id: c.id }));
  if (c.status === 'failed') actions.append(button(t('try_again'), '/api/creation/reply', { id: c.id }));
  if (actions.children.length) box.append(actions);
  if (['done', 'doubt', 'failed'].includes(c.status)) box.append(words(c, 'change_ask', 'change_go'));
  return box;
}
/** A text of the owner for this creation: an answer or a change. */
function words(c, label, go) {
  const f = el('div'),
    l = el('label', '', t(label)),
    a = el('textarea'),
    b = el('button', '', t(go));
  a.maxLength = 5000;
  l.append(a);
  b.type = 'button';
  b.onclick = async () => {
    b.disabled = true;
    await files.ids().then((attached) => api('/api/creation/reply', { id: c.id, text: a.value, attached })).then(refresh, fail);
    b.disabled = false;
  };
  f.append(l, b);
  const files = attacher(a);
  return f;
}
function link(text, href, name) {
  const a = el('a', 'link', text);
  a.href = href;
  if (name) a.download = name;
  else Object.assign(a, { target: '_blank', rel: 'noopener noreferrer' });
  return a;
}
function frame(src, title) {
  const f = el('iframe');
  f.setAttribute('sandbox', 'allow-scripts allow-pointer-lock'); // never same-origin: the page cannot reach Skynet
  f.title = title;
  f.src = src;
  return f;
}
function folded(title, ...content) {
  const d = el('details');
  d.append(el('summary', '', title), ...content);
  return d;
}
function details(c, d) {
  const out = [],
    ended = ['done', 'doubt'].includes(c.status),
    file = (c.title || 'skynet').replace(/[^\p{L}\p{N} _-]/gu, '');
  if (ended && d.film) {
    const v = el('video', 'film'),
      a = el('div', 'actions');
    v.src = `/made/${c.id}/video`;
    v.controls = true;
    v.preload = 'metadata';
    a.append(link(t('download'), v.src, file + '.mp4'));
    out.push(v, a);
  } else if (ended && d.page) {
    const a = el('div', 'actions');
    a.append(link(t('open_full'), `/made/${c.id}/page`), link(t('download'), `/made/${c.id}/page`, file + '.html'));
    out.push(frame(`/made/${c.id}/page`, t('result_of', c.title)), a);
    if (c.type === 'video') out.push(el('small', '', t('film_how')));
  } else if (ended && d.result && c.type !== 'film') {
    out.push(el('pre', '', d.result));
    if (c.type === 'document') out.push(link(t('download'), URL.createObjectURL(new Blob([d.result], { type: 'text/markdown' })), file + '.md'));
  }
  if (ended && d.evals.length) {
    const list = el('ul', 'evals');
    for (const e of d.evals) {
      const li = el('li', e.ok ? 'yes' : e.ok === false ? 'no' : 'none');
      li.append(
        el('b', '', e.ok ? '✓' : e.ok === false ? '✗' : '?'),
        el('span', '', e.id === 'opens' ? (e.ok ? t('opens_ok') : t('opens_bad', e.text)) : e.id === 'film' ? t('film_ok') : e.id === 'pictures' ? (e.ok === false ? t('pictures_bad', e.text) : t('pictures_ok')) : e.text),
        el('small', '', e.ok == null ? t('not_checked') : t('by_' + e.how)),
      );
      list.append(li);
    }
    out.push(el('h3', '', t('evals')), list);
  }
  if (d.analysis) out.push(folded(t('st_analysis'), el('pre', '', d.analysis)));
  if (d.research) out.push(folded(t('st_research'), el('pre', '', d.research)));
  if (c.prototyped) out.push(folded(stageName('prototype', c), ...(d.findings ? [el('small', '', t('prototype_said')), el('pre', '', d.findings)] : []), link(t('see_prototype'), `/made/${c.id}/prototype`)));
  if (d.spec) out.push(folded(t('st_spec'), el('pre', '', d.spec)));
  if (d.tests) out.push(folded(t('st_tests'), el('pre', '', d.tests)));
  return out;
}
/** The page under test, visible so that it draws. The first browser to finish, this one or a computer's, counts. */
function testFrame(c) {
  const f = frame(`/made/${c.id}/run`, t('st_check'));
  tests.set(c.id, { run: c.runs, frame: f, began: Date.now() });
  return f;
}
const ran = (id, run, report) => api('/api/creation/ran', { id, run, report }).then(refresh, fail);
addEventListener('message', (e) => {
  for (const [id, x] of tests)
    if (e.source === x.frame.contentWindow && e.data?.skynet === x.run) {
      if (e.data.report?.stalled) x.began = 0; // hidden: tried again when it is visible
      else {
        tests.delete(id);
        ran(id, x.run, e.data.report);
      }
    }
});
setInterval(() => {
  if (document.hidden) return;
  for (const [id, x] of tests) {
    const place = x.frame.getBoundingClientRect(),
      seen = x.frame.isConnected && place.bottom > 0 && place.top < innerHeight;
    if (!seen) continue;
    if (!x.began) {
      x.began = Date.now();
      x.frame.src = `/made/${id}/run`;
    } else if (Date.now() - x.began > 420000) {
      tests.delete(id);
      ran(id, x.run, { errors: ['the page froze'] });
    }
  }
}, 3000);
$('create').onsubmit = async (e) => {
  e.preventDefault();
  $('createError').textContent = '';
  $('createGo').disabled = true;
  try {
    const { project_id } = await api('/api/creation', { prompt: $('createPrompt').value, project: here()?.name, attached: await withCreate.ids() });
    $('createPrompt').value = '';
    withCreate.clear();
    openCreation = null;
    place = project_id;
    await refresh();
    go(project_id);
  } catch (x) {
    if (x.code === 'github_connect' && place === 'new') {
      $('ownProject').open = true; // the key goes here; the request stays written
      $('githubKey').focus();
    }
    $('createError').textContent = why(x);
  }
  $('createGo').disabled = false;
};

// Live costs and the conversation between the AIs. The server records who said what; '' is the owner and '*' is the orchestrator.
const HUES = ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#eb6263'];
let watched = null,
  talk = { id: null, said: null, messages: [] },
  wide = new Set();
/** Spending is kept in dollars, as providers charge it. The page in Portuguese shows reais, once the rate is known. */
const inReais = () => lang === 'pt' && !!data?.dollar;
const money = (dollars) => {
  const v = inReais() ? dollars * data.dollar.brl : dollars,
    digits = v > 0 && v < 0.01 ? { maximumSignificantDigits: 2 } : { minimumFractionDigits: 2, maximumFractionDigits: v < 1 ? 3 : 2 };
  return (inReais() ? 'R$ ' : 'US$ ') + v.toLocaleString(lang, digits);
};
const count = (n) => n.toLocaleString(lang, { notation: n >= 10000 ? 'compact' : 'standard', maximumFractionDigits: 1 });
const clockTime = (s) =>
  new Date(s * 1000).toLocaleString(lang, {
    ...(Math.abs(s - data.now) > 43200 && { day: '2-digit', month: '2-digit' }),
    hour: '2-digit',
    minute: '2-digit',
  });
const span = (s) => {
  s = Math.max(0, Math.round(s));
  return s < 60 ? s + ' s' : Math.floor(s / 60) + ' min ' + (s % 60) + ' s';
};
const called = (n) => (n === '' ? t('you') : n === '*' ? 'Skynet' : n);
function hue(n) {
  const i = data.ais.findIndex((a) => a.name === n);
  return n === '' ? 'var(--text)' : n === '*' ? '#ff4d4d' : HUES[i] || 'var(--soft)';
}
const paint = (e, n) => {
  e.style.setProperty('--who', hue(n));
  return e;
};
const initials = (n) =>
  n === '*'
    ? 'S'
    : called(n)
        .split(/[ ._-]+/)
        .map((w) => w[0])
        .join('')
        .slice(0, 2)
        .toUpperCase();
/** Money only for pay per use: estimated, exact or unknown. Null for a monthly plan or a free AI, where only tokens matter. */
function costText(name, cost) {
  const a = data.ais.find((x) => x.name === name);
  if (cost == null) return t('no_price');
  return a && !a.paid && !cost ? null : (a?.price_in != null ? '≈ ' : '') + money(cost);
}
function waitText(k) {
  const w = k.waiting;
  if (!w) return t('w_soon');
  if (w.code === 'offline')
    return t('w_offline', w.computers.join(', ')) + (w.then && w.until > data.now ? t('w_then', clockTime(w.until), w.then) : '');
  return t('w_' + w.code, w.ai, w.until && clockTime(w.until));
}
const meter = (part, color) => {
  const m = el('div', 'meter'),
    i = el('i');
  i.style.width = Math.min(100, part * 100) + '%';
  if (color) i.style.background = color;
  m.append(i);
  return m;
};
function drawCosts() {
  $('demo').hidden = !data.demo;
  const { paid, included } = data.costs,
    sum = (list, key) => list.reduce((n, a) => n + a[key], 0),
    live = data.tasks.reduce((n, k) => n + (k.status === 'running' ? k.live || 0 : 0), 0);
  const tile = (label, value, note) => {
    const x = el('div', 'tile');
    x.append(el('small', '', label), el('b', '', value));
    if (note) x.append(note instanceof Node ? note : el('small', '', note));
    return x;
  };
  const month = tile(
      t('this_month'),
      money(data.spent),
      t('of_cap', money(data.cap) + (inReais() ? ` (US$ ${data.cap.toLocaleString(lang)})` : '')),
    ),
    used = data.cap ? data.spent / data.cap : 1,
    bar = meter(used);
  if (used >= 0.8) bar.classList.add('high');
  month.append(bar);
  $('tiles').replaceChildren(
    tile(t('today'), money(sum(paid, 'cost_today')), t('free_calls', sum(paid, 'calls_today'))),
    month,
    tile(
      t('plan_today'),
      count(sum(included, 'tokens_today') + live) + ' tokens',
      live ? '+' + count(live) + ' ' + t('now') : t('already_paid'),
    ),
  );
  const share = (name, part, text) => {
    const x = el('div', 'share'),
      n = el('span');
    n.append(paint(el('i', 'dot'), name), name);
    x.append(n, part == null ? el('span') : meter(part, hue(name)), el('span', '', text));
    return x;
  };
  const rows = [],
    notes = [],
    top = Math.max(1e-9, ...paid.map((a) => a.cost)),
    unpriced = sum(paid, 'unpriced');
  if (paid.length) rows.push(el('div', 'kind', t('by_use')));
  for (const a of paid.slice(0, 8))
    rows.push(share(a.ai, a.cost / top, a.cost || !a.unpriced ? costText(a.ai, a.cost) : `${t('no_price')}, ${count(a.tokens)} tokens`));
  if (unpriced) rows.push(el('div', 'event warn', t('unpriced', unpriced)));
  if (included.length) rows.push(el('div', 'kind', t('by_plan')));
  for (const a of included.slice(0, 8)) {
    rows.push(share(a.ai, a.quota.length ? Math.max(...a.quota.map((q) => q.used)) : null, count(a.tokens) + ' tokens'));
    for (const q of a.quota) {
      const span = t(TEXT['q_' + q.span] ? 'q_' + q.span : 'q_plan');
      rows.push(el('div', 'quota' + (q.used >= 0.8 ? ' warn' : ''), t('quota_used', Math.round(q.used * 100), span, clockTime(q.resets))));
    }
  }
  if (paid.some((a) => a.cost) && data.ais.some((a) => a.paid && a.price_in != null)) notes.push(t('estimate'));
  if (inReais())
    notes.push(t('rate', data.dollar.brl.toLocaleString(lang, { minimumFractionDigits: 2, maximumFractionDigits: 4 }), data.dollar.date));
  else if (lang === 'pt') notes.push(t('no_rate'));
  $('shares').replaceChildren(...rows, ...notes.map((n) => el('div', 'event', n)));
}
function svg(tag, attrs, text) {
  const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (text != null) e.textContent = text;
  return e;
}
/** The map: owner, Skynet and every AI of this conversation, with the line in use animated. */
function drawMap(k, messages, working) {
  const W = Math.max(280, $('talk').clientWidth - 2),
    people = [...new Set(messages.flatMap((m) => [m.sender, m.receiver]))].filter((n) => n !== '' && n !== '*');
  if (working && working !== '*' && !people.includes(working)) people.push(working);
  const H = Math.max(120, people.length * 82 + 16),
    at = { '': [48, H / 2 - 8], '*': [W * 0.4, H / 2 - 8] },
    map = svg('svg', {
      id: 'map',
      viewBox: `0 0 ${W} ${H}`,
      height: H,
      role: 'img',
      'aria-label': [t('you'), 'Skynet', ...people].join(', '),
    });
  people.forEach((n, i) => {
    at[n] = [W - 62, (H - people.length * 82) / 2 + i * 82 + 32];
  });
  const last = messages[messages.length - 1],
    lines = new Map(messages.map((m) => [m.sender + '>' + m.receiver, m]));
  for (const [key, m] of lines) {
    const [a, b] = [at[m.sender], at[m.receiver]],
      active = working && last === m;
    let d = `M${a}C${(a[0] + b[0]) / 2},${a[1]} ${(a[0] + b[0]) / 2},${b[1]} ${b}`;
    if (m.sender && m.receiver === '') {
      const y = a[1] <= H / 2 - 8 ? 2 : H - 4;
      if (m.sender !== '*') d = `M${a}C${W * 0.7},${y} ${W * 0.2},${y} ${b}`;
    }
    if (people.includes(m.sender) && people.includes(m.receiver)) d = `M${a}C${a[0] - 70},${a[1]} ${b[0] - 70},${b[1]} ${b}`;
    map.append(paint(svg('path', { d, class: active ? 'live' : '' }), m.sender));
  }
  for (const n of ['', '*', ...people]) {
    const [x, y] = at[n],
      g = paint(svg('g', {}), n);
    if (n === working) g.append(svg('circle', { cx: x, cy: y, r: 23, class: 'ring' }));
    g.append(
      svg('circle', { cx: x, cy: y, r: 22 }),
      n === '*'
        ? svg('image', { href: 'skynet.svg', x: x - 17, y: y - 17, width: 34, height: 34 })
        : svg('text', { x, y, class: 'in' }, initials(n)),
      svg('text', { x, y: y + 39 }, called(n).length > 14 ? called(n).slice(0, 13) + '…' : called(n)),
    );
    map.append(g);
  }
  return map;
}
function drawTalk() {
  const box = $('talk'),
    k = data.tasks.find((x) => x.id === talk.id);
  if (!k) return box.replaceChildren(el('div', 'empty', t('talk_empty')));
  const old = $('feed'),
    stick = !old || old.dataset.id !== String(k.id) || old.scrollHeight - old.scrollTop - old.clientHeight < 60,
    scroll = old?.scrollTop;
  const messages = talk.messages,
    running = k.status === 'running',
    reviewing = k.stage === 'review',
    working = running ? (reviewing ? k.reviewer : k.stage === 'apply' ? '*' : k.ai) : null;
  const head = el('div', 'head'),
    title = el('span');
  title.append(el('span', 'title', taskTitle(k)));
  head.append(title);
  if (watched !== null && watched !== liveTask()?.id) {
    const b = el('button', '', t('follow_live'));
    b.type = 'button';
    b.onclick = () => {
      watched = null;
      syncTalk();
    };
    head.append(b);
  }
  const ended = !!k.finished,
    bad = ended && !['done', 'question'].includes(k.status),
    names = ['ask', 'pick', 'work', ...(k.review || k.reviewer || (!ended && k.level && k.level !== 'simple') ? ['review'] : []), 'end'];
  const here = ended ? names.length : reviewing ? 3 : running || k.stage === 'apply' ? 2 : 1,
    steps = el('ol', 'steps');
  names.forEach((n, i) =>
    steps.append(
      el(
        'li',
        (bad && i === names.length - 1) || (n === 'review' && unchecked(k)) ? 'at bad' : i < here || (ended && !bad) ? 'ok' : i === here ? 'at' : '',
        bad && i === names.length - 1 ? t(k.status) : t(n === 'review' && unchecked(k) ? 's_unreviewed' : 's_' + n),
      ),
    ),
  );
  const feed = el('div');
  feed.id = 'feed';
  feed.dataset.id = k.id;
  feed.setAttribute('aria-live', 'polite');
  const line = (who, to, kind) => {
    const x = paint(el('div', 'said'), who),
      body = el('div'),
      from = el('div', 'from');
    from.append(el('strong', '', called(who)), el('span', '', to === null ? kind : `→ ${called(to)}, ${kind}`));
    body.append(from);
    x.append(el('div', 'face', initials(who)), body);
    feed.append(x);
    return body;
  };
  messages.forEach((m, i) => {
    if (['ask', 'edits', 'review', 'verdict', 'fix', 'question', 'locate', 'answer', 'failed', 'cancelled'].includes(m.type)) {
      if (m.type === 'failed' && messages[i - 1]?.type === 'unavailable') return; // same words twice
      const body = line(m.sender, m.receiver, t('m_' + m.type)),
        b = el('div', 'bubble'),
        long = m.text.length > 420,
        all = wide.has(m.id);
      b.textContent = long && !all ? m.text.slice(0, 400).trimEnd() + '…' : m.text || t('empty');
      if (long) {
        const more = el('button', '', t(all ? 'less' : 'more'));
        more.type = 'button';
        more.onclick = () => {
          all ? wide.delete(m.id) : wide.add(m.id);
          drawTalk();
        };
        b.append(more);
      }
      body.append(b);
      if (m.sender)
        body.append(
          el(
            'small',
            '',
            [
              m.model,
              m.seconds != null && span(m.seconds),
              m.tokens != null && count(m.tokens) + ' tokens',
              m.tokens != null && costText(m.sender, m.cost),
            ]
              .filter(Boolean)
              .join(', '),
          ),
        );
    } else {
      const extra =
        m.type === 'assign'
          ? t(m.text).toLowerCase()
          : m.type === 'unavailable'
            ? why({
                code: m.text.split('\n')[0],
                message: m.text
                  .split('\n')
                  .pop()
                  .replace(m.sender + ': ', ''),
              })
            : m.type === 'history'
              ? ''
              : m.text;
      feed.append(
        el(
          'div',
          'event' + (['quota', 'unavailable'].includes(m.type) ? ' warn' : ''),
          t('m_' + m.type + (m.type === 'files' && m.text === 'GitHub (server)' ? '_github' : ''), called(m.sender), called(m.receiver) + (m.model && m.receiver !== '*' ? ` (${m.model})` : ''), extra),
        ),
      );
    }
  });
  if (!messages.length) feed.append(el('div', 'event', t('no_talk')));
  if (working) {
    const body = line(
        working,
        null,
        t(reviewing ? 'reviewing_now' : k.stage === 'apply' ? 'applying_now' : k.rounds ? 'fixing_now' : 'working_now', k.executor),
      ),
      b = el('div', 'bubble typing'),
      since = el('span');
    since.dataset.since = k.started;
    b.append(el('i'), el('i'), el('i'), k.action ? k.action + ', ' : '', since);
    body.append(b);
    if (k.live) body.append(el('small', '', count(k.live) + ' tokens'));
  } else if (k.status === 'queued') feed.append(el('div', 'event' + (k.waiting ? ' warn' : ''), waitText(k)));
  const unknown = messages.some((m) => m.tokens > 0 && m.cost == null),
    guess = messages.some((m) => m.cost && data.ais.find((a) => a.name === m.sender)?.price_in != null);
  const parts = [
      count(k.tokens + (running ? k.live || 0 : 0)) + ' tokens',
      k.cost > 0 && (guess ? '≈ ' : '') + money(k.cost),
      unknown && t('no_price'),
    ],
    total = el('div', 'total', t('total') + ': ' + parts.filter(Boolean).join(', '));
  box.replaceChildren(head, drawMap(k, messages, working), steps, feed, total);
  feed.scrollTop = stick ? feed.scrollHeight : scroll;
  tick();
}
const liveTask = () => {
  const mine = data.tasks.filter(isHere);
  return mine.find((k) => k.status === 'running') || mine.find((k) => k.status === 'queued' && !k.waiting) || mine[0];
};
function tick() {
  if (data)
    document.querySelectorAll('[data-since]').forEach((e) => {
      e.textContent = span(data.now + (performance.now() - data.got) / 1000 - e.dataset.since);
    });
}
/** Follow the chosen task, or whatever is happening now, and read its conversation only when something new was said. */
async function syncTalk() {
  const k = data.tasks.find((x) => x.id === watched) || liveTask();
  if (!k) {
    talk = { id: null, messages: [] };
    return drawTalk();
  }
  if (k.id !== talk.id || k.said !== talk.said) {
    try {
      const m = (await api('/api/talk/' + k.id)).messages;
      talk = { id: k.id, said: k.said, messages: m };
    } catch (e) {
      return fail(e);
    }
  }
  drawTalk();
}
setInterval(tick, 1000);
let resizing;
addEventListener('resize', () => {
  clearTimeout(resizing);
  resizing = setTimeout(() => data && !$('app').hidden && drawTalk(), 150);
});

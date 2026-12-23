// Draws the state from the server: tasks, schedules, AI team, computers.
function draw() {
  const d = data,
    focus = document.activeElement?.dataset?.id;
  drawCosts();
  drawBalance();
  drawIndex();
  drawChannels();
  drawProjects();
  carryFiles();
  fillList(
    'tasks',
    d.tasks.filter((k) => isHere(k) && !k.creation).map((k) => {
      const x = el('div', 'task'),
        b = el('button'),
        s = el('span');
      b.dataset.id = k.id;
      b.setAttribute('aria-expanded', open === k.id);
      s.append(
        el('span', 'title', k.prompt),
        el(
          'small',
          '',
          [
            k.ai,
            k.level && t(k.level),
            k.reviewer && t('reviews', k.reviewer),
            k.purpose?.startsWith('spec') && t('spec'),
            ...pieceText(k),
            k.cut && t('cut'),
            k.tokens > 0 && k.tokens.toLocaleString(lang) + ' tokens',
            (k.cost > 0 || k.unpriced) && (k.unpriced ? t('no_price') : costText(k.ai, k.cost)),
            checkCost(k),
            ago(k.created),
          ]
            .filter(Boolean)
            .join(', '),
        ),
      );
      if (checkText(k)) s.append(el('small', k.verify === 'doubt' || unchecked(k) ? 'wait' : 'good', checkText(k)));
      if (k.status === 'running' && k.action) s.append(el('small', 'running', k.action));
      if (k.status === 'queued') s.append(el('small', k.waiting ? 'wait' : '', waitText(k)));
      b.append(s, el('span', 'state ' + k.status, k.cancel && k.status === 'running' ? t('cancelling') : t(k.status)));
      b.onclick = () => {
        watched = open = open === k.id ? null : k.id;
        draw();
        syncTalk();
      };
      x.append(b);
      if (open === k.id) {
        const box = el('div', 'detail');
        box.append(el('small', '', k.prompt));
        if (k.attached.length) box.append(fileLinks(k.attached));
        if (k.finished) {
          box.append(el('pre', '', results[k.id] ?? t('loading')));
          box.append(...checkNotes(k));
          if (k.cut) box.append(el('p', 'warning', t('cut_help')));
          const f = el('button', '', t(k.cut ? 'cut_continue' : k.status === 'question' ? 'reply' : 'follow_up'));
          f.onclick = () => {
            $('quick').open = true;
            parent = k.id;
            $('follow').hidden = false;
            $('followText').textContent = t('following', k.prompt.slice(0, 80));
            $('kind').value = k.kind;
            withNew.carry(k.attached, true);
            if (k.cut) $('prompt').value = t('cut_prompt');
            $('prompt').focus();
            preview();
          };
          box.append(f);
          if (!(k.id in results)) load(k.id);
        } else {
          const c = button(t('cancel'), '/api/cancel', { id: k.id });
          c.disabled = !!k.cancel;
          box.append(c);
        }
        x.append(box);
      }
      return x;
    }),
    'no_tasks',
  );
  if (focus) document.querySelector(`[data-id="${focus}"]`)?.focus();
  const timed = d.schedules.filter(scheduledHere);
  $('schedulesBox').hidden = (place === 'chat' || !!inShared()) && !timed.length;
  fillList(
    'schedules',
    timed.map((s) =>
      row(
        [
          el('span', 'title', s.prompt),
          el('small', '', [t(s.frequency), s.day && t(s.day), s.hour, !s.enabled && t('paused')].filter(Boolean).join(', ')),
          el('small', '', s.plan ? planText(s.plan) : why(Object.assign(new Error(s.problem.error), s.problem))),
        ],
        [
          button(t(s.enabled ? 'pause' : 'resume'), '/api/schedule', { id: s.id, action: s.enabled ? 'pause' : 'resume' }),
          button(t('delete'), '/api/schedule', { id: s.id, action: 'delete' }, t('sure_delete')),
        ],
      ),
    ),
    'no_schedules',
  );
  const rows = d.ais.map((a) => {
    const out = a.paused_until > d.now,
      off = a.via !== 'api' && !d.computers.some((c) => c.vias.includes(a.via)),
      asleep = a.via !== 'api' && !d.computers.some((c) => c.online && c.vias.includes(a.via)),
      actions = [button(t(a.enabled ? 'disable' : 'enable'), '/api/ai/enable', { name: a.name, enabled: !a.enabled })];
    if (a.via === 'api') actions.unshift(...changeButtons(a));
    if (a.via === 'api') actions.push(button(t('remove'), '/api/ai/remove', { name: a.name }, t('sure_remove', a.name)));
    if (a.via === 'claude') {
      const m = el('select');
      m.setAttribute('aria-label', a.name);
      for (const [v, n] of [
        ['', t('auto_model')],
        ['haiku', 'Haiku'],
        ['sonnet', 'Sonnet'],
        ['opus', 'Opus'],
      ]) {
        const o = el('option', '', n);
        o.value = v;
        m.append(o);
      }
      m.value = a.model || '';
      m.onchange = () => api('/api/ai/model', { name: a.name, model: m.value }).then(refresh, fail);
      actions.unshift(m);
    }
    const until =
      out && new Date(a.paused_until * 1000).toLocaleString(lang, { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
    return row(
      [
        el('strong', '', a.name + ' '),
        el(
          'span',
          'state ' + (a.enabled && !out && !asleep ? 'on' : 'off'),
          !a.enabled ? t('disabled') : off ? t('not_connected') : out ? t('no_quota', until) : asleep ? t('waiting_pc') : t('enabled'),
        ),
        el(
          'small',
          '',
          [...a.kinds.map((k) => t(k)), (a.sees || d.computers.some((c) => a.via !== 'muse' && c.vias.includes(a.via) && c.vias.includes('pictures'))) && t('sees'), t(a.paid ? 'paid' : 'subscription'), a.level && t(a.level), a.provider, a.via === 'api' && a.model]
            .filter(Boolean)
            .join(', '),
        ),
        ...(tried[a.name] ? [el('small', tried[a.name].ok ? 'good' : 'failed', tried[a.name].text())] : []),
      ],
      actions,
    );
  });
  $('ais').replaceChildren(
    ...rows,
    el('div', 'empty', t('month', d.month.subscription, d.month.tasks, d.month.tokens.toLocaleString(lang))),
    ...(d.month.check_tokens
      ? [el('div', 'empty', t('c_month', count(d.month.check_tokens), d.month.check_cost > 0 ? ', ' + money(d.month.check_cost) : ''))]
      : []),
  );
  fillList(
    'computers',
    d.computers.map((c) =>
      row([
        el('strong', '', c.name + ' '),
        el('span', 'state ' + (c.online ? 'on' : 'off'), t(c.online ? 'online' : 'offline')),
        el('small', '', c.vias.filter((v) => v !== 'pictures').map((v) => ({ claude: 'Claude', codex: 'ChatGPT', muse: 'Muse Code' })[v] || v).join(', ')),
        el('small', '', c.projects.filter((p) => !p.name.includes('/')).map((p) => p.name + (p.edit ? '' : ` (${t(p.why ? 'lack_' + p.why : 'read_only_tag')})`)).join(', ') || t('no_projects')),
      ], !d.me.local && [button(t('disconnect'), '/api/computer/remove', { name: c.name }, t('sure_disconnect', c.name))]),
    ),
    'no_computers',
  );
  placeConnect();
  drawPeople();
  drawMoving();
  drawPhone();
  openWanted();
  fill('ai', [['', t('auto_ai')], ...d.ais.filter((a) => a.enabled).map((a) => [a.name, a.name])]);
}

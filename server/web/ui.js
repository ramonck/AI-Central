// Shared helpers: translation, elements, API calls, rows and buttons.
const $ = (id) => document.getElementById(id),
  LANGS = ['en', 'pt', 'es'];
let lang = navigator.language?.slice(0, 2);
try {
  lang = localStorage.getItem('lang') || lang;
} catch {}
if (!LANGS.includes(lang)) lang = 'en';
const t = (key, ...args) => (TEXT[key] || key).split('|')[LANGS.indexOf(lang)].replace(/\{(\d)\}/g, (_, i) => args[i]);
let data,
  last = '',
  open = null,
  parent = null,
  results = {},
  timer;
// Content is always inserted as text, never as HTML, so a task cannot run code here.
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
};
const why = (e) => (e.code && TEXT['e_' + e.code] && t('e_' + e.code)) || (e instanceof TypeError ? t('no_connection') : e.message);
async function api(path, body) {
  const r = await fetch(
    path,
    body === undefined
      ? {}
      : { method: 'POST', headers: { 'X-Central': '1', 'Content-Type': 'application/json' }, body: JSON.stringify(body) },
  );
  const d = await r.json();
  if (r.status === 401 && path !== '/api/login' && path !== '/api/me/password') show(false);
  if (!r.ok) throw Object.assign(new Error(d.error), { code: d.code });
  return d;
}
const fail = (e) => {
  $('notice').textContent = why(e);
};
function show(logged) {
  $('login').hidden = logged;
  $('app').hidden = !logged;
  if (!logged) {
    clearTimeout(timer);
    last = '';
    results = {};
    data = undefined;
    hello();
  }
}
function ago(s) {
  const m = Math.floor((data.now - s) / 60);
  return m < 1 ? t('now') : m < 60 ? t('min', m) : m < 1440 ? t('hours', Math.floor(m / 60)) : t('days', Math.floor(m / 1440));
}
function planText(p) {
  const who = (a) => `${a.name} (${a.model ? a.model + ', ' : ''}${t(a.paid ? 'paid' : 'subscription')})`;
  if (p.reviewer) return t('plan2', t(p.level), who(p.ai), who(p.reviewer));
  const plan = t('plan1', t(p.level), who(p.ai));
  return p.check ? t('c_plan', plan) : plan;
}
function fill(id, list) {
  const s = $(id),
    key = JSON.stringify(list),
    v = s.value;
  if (s.dataset.key === key) return;
  s.dataset.key = key;
  s.replaceChildren(
    ...list.map(([a, b]) => {
      const o = el('option', '', b);
      o.value = a;
      return o;
    }),
  );
  if (list.some((x) => x[0] === v)) s.value = v;
}
function translate() {
  document.documentElement.lang = { en: 'en', pt: 'pt-BR', es: 'es' }[lang];
  $('lang').value = $('loginLang').value = lang;
  document.querySelectorAll('[data-t]').forEach((e) => {
    e.textContent = t(e.dataset.t);
  });
  document.querySelectorAll('[data-o]').forEach((e) =>
    fill(
      e.id,
      e.dataset.o.split(' ').map((k) => [['auto_level', 'once'].includes(k) ? '' : k, t(k)]),
    ),
  );
}
function button(text, path, body, question) {
  const b = el('button', '', text);
  b.type = 'button';
  b.onclick = async () => {
    if (question && !confirm(question)) return;
    b.disabled = true;
    try {
      await api(path, body);
      await refresh();
    } catch (e) {
      fail(e);
    }
    b.disabled = false;
  };
  return b;
}
function row(parts, actions) {
  const x = el('div', 'row'),
    s = el('span');
  s.append(...parts);
  x.append(s);
  if (actions) {
    const a = el('span', 'actions');
    a.append(...actions);
    x.append(a);
  }
  return x;
}
function fillList(id, items, empty) {
  $(id).replaceChildren(...(items.length ? items : [el('div', 'empty', t(empty))]));
}

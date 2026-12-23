// Language, the example that goes from request to proof, and the copy buttons.
{
const $ = id => document.getElementById(id), LANGS = ["en", "pt", "es"];
const english = {title: document.title};
for (const e of document.querySelectorAll("[data-t]")) english[e.dataset.t] = e.innerHTML;
for (const e of document.querySelectorAll("[data-alt]")) english[e.dataset.alt] = e.alt;
let lang = "en", stage = 0, timer = 0;
const say = list => list[LANGS.indexOf(lang)];
const make = (tag, text, name) => { const e = document.createElement(tag); if (text) e.textContent = text; if (name) e.className = name; return e; };

function speak(next) {
  lang = LANGS.includes(next) ? next : "en";
  const words = TEXT[lang] || english;
  document.documentElement.lang = lang === "pt" ? "pt-BR" : lang;
  document.title = words.title; $("lang").value = lang;
  for (const e of document.querySelectorAll("[data-t]")) e.innerHTML = words[e.dataset.t]; // our own texts, from text.js
  for (const e of document.querySelectorAll("[data-alt]")) e.alt = words[e.dataset.alt];
  document.querySelector(".os").ariaLabel = words === english ? "Your computer" : words.i2;
  const [guide, install, server] = {en: ["", "#install", "#a-server-that-stays-on-optional"], pt: ["/blob/main/docs/README.pt-BR.md", "#instalação", "#um-servidor-sempre-ligado-opcional"],
    es: ["/blob/main/docs/README.es.md", "#instalación", "#un-servidor-siempre-encendido-opcional"]}[lang];
  for (const a of document.querySelectorAll("[data-guide]")) a.href = "https://github.com/ramonck/Skynet" + guide + (a.dataset.guide === "server" ? server : install);
  $("stages").replaceChildren(...STAGES.map((s, i) => {
    const item = make("li"), button = make("button");
    button.append(make("i"), make("b", say(s.name)), make("span", say(s.about)));
    button.onclick = () => { clearInterval(timer); show(i); };
    item.append(button);
    return item;
  }));
  show(stage);
}

// The small app: the average wait in a line with random arrivals (Erlang C).
const MINUTES = 1.5, MOST = 6, LIMIT = 2;
function wait(customers, people) {
  const load = customers * MINUTES / 60;
  if (load >= people) return Infinity;
  let term = 1, sum = 1;
  for (let k = 1; k < people; k++) sum += term *= load / k;
  const all = term * load / people * people / (people - load);
  return all / (sum + all) * MINUTES / (people - load);
}
function advised(customers) {
  let people = 1;
  while (wait(customers, people) >= LIMIT) people++;
  return people;
}
function check() {
  let count = 0;
  const every = test => { let ok = true; for (let n = 10; n <= 120; n += 5) { count++; ok = test(n) && ok; } return ok; };
  const counter = [1, 2, 3, 4, 5];
  const results = [
    every(n => counter.every(c => wait(n, c) === Infinity || wait(n, c + 1) < wait(n, c))),
    every(n => advised(n + 5) >= advised(n)),
    every(n => wait(n, advised(n)) < LIMIT),
    every(n => { const c = advised(n); draw(n, 1); const warned = $("wait").textContent === say(SAY.endless); draw(n, c); return warned === (n >= 40) && $("wait").textContent !== say(SAY.endless); }),
  ];
  update();
  return {results, count};
}

function draw(n, c) {
  const w = wait(n, c), endless = w === Infinity, line = endless ? 14 : Math.min(14, Math.round(w * n / 60));
  $("nOut").textContent = n; $("cOut").textContent = c;
  $("wait").textContent = endless ? say(SAY.endless) : w.toLocaleString(document.documentElement.lang, {minimumFractionDigits: 1, maximumFractionDigits: 1}) + " " + say(SAY.wait);
  $("advice").textContent = say(SAY.use).replace("#", advised(n));
  const person = (x, y, color) => `<g fill="${color}"><circle cx="${x}" cy="${y}" r="8"/><path d="M${x - 11} ${y + 32}v-12a11 11 0 0 1 22 0v12z"/></g>`;
  let art = '<path d="M0 118h560" stroke="#cdbfae" stroke-width="2"/><path d="M400 70h160v48H400z" fill="#8a4319"/><path d="M394 62h166v10H394z" fill="#b8642f"/>';
  for (let i = 0; i < c; i++) art = person(414 + i * 25, 28, "#2b1c14") + art;
  for (let i = 0; i < line; i++) art += person(372 - i * 27, 84, endless ? "#c22026" : "#d98a4b");
  $("shop").innerHTML = art;
}
const update = () => draw(+$("n").value, +$("c").value);

function mark(states) {
  $("list").replaceChildren(...states.map(([state, ...words]) => make("li", say(words), state)));
}
function prove() {
  const {results, count} = check(), all = results.every(Boolean);
  mark(TESTS.map((words, i) => [results[i] ? "yes" : "no", ...words]));
  $("result").textContent = all ? say(SAY.passed).replace("#", count) : say(SAY.failed);
  $("result").className = all ? "" : "bad";
}
function show(i) {
  const s = STAGES[stage = i];
  [...$("stages").children].forEach((e, k) => {
    e.className = k < i || i === STAGES.length - 1 ? "done" : "";
    if (k === i) e.classList.add("now");
    e.firstChild.setAttribute("aria-current", k === i ? "step" : "false");
  });
  $("who").textContent = s.ai; $("what").textContent = say(s.did);
  $("app").hidden = $("proof").hidden = !s.app;
  if (s.app) prove(); else mark(s.tests ? TESTS.map((words, k) => [s.tests[k], ...words]) : s.list);
}

// The installation for the computer of whoever is looking; the buttons show the others.
function choose(os) {
  for (const b of document.querySelectorAll("[data-pick]")) b.ariaPressed = String(b.dataset.pick === os);
  for (const e of document.querySelectorAll("[data-os]")) e.hidden = !e.dataset.os.split(" ").includes(os);
}
for (const b of document.querySelectorAll("[data-pick]")) b.onclick = () => choose(b.dataset.pick);
const phone = /Android|iPhone|iPad|Mobile/.test(navigator.userAgent);
document.querySelector(".away").hidden = !phone;
choose(!phone && /Windows/.test(navigator.userAgent) ? "windows" : !phone && /Linux|CrOS/.test(navigator.userAgent) ? "linux" : "mac");

$("lang").onchange = e => { speak(e.target.value); try { localStorage.skynetLang = lang; } catch {} };
$("n").oninput = $("c").oninput = update;
$("runtests").onclick = () => { $("result").textContent = ""; setTimeout(prove, 250); };
for (const b of document.querySelectorAll(".code button")) b.onclick = async () => {
  const code = b.parentNode.querySelector("code");
  try { await navigator.clipboard.writeText(code.textContent); b.textContent = say(SAY.copied); }
  catch { getSelection().selectAllChildren(code); }
  setTimeout(() => { b.textContent = (TEXT[lang] || english).copy; }, 1800);
};

let kept; try { kept = localStorage.skynetLang; } catch {}
if (matchMedia("(prefers-reduced-motion:reduce)").matches) stage = STAGES.length - 1;
speak(new URLSearchParams(location.search).get("lang") || kept || (navigator.language || "en").slice(0, 2));
if (!stage) {
  const seen = new IntersectionObserver(([e]) => {
    if (!e.isIntersecting) return;
    seen.disconnect();
    timer = setInterval(() => { show(stage + 1); if (stage === STAGES.length - 1) clearInterval(timer); }, 2600);
  }, {threshold: .5});
  seen.observe($("stages"));
}
}

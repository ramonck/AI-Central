"""The creation shown by demo.py: invented answers, but the pages, the tests and the correction are real."""
REQUEST = "Quero saber quantos atendentes preciso no balcão da cafeteria para ninguém esperar demais"

ANALYSIS = """TITLE: Planejador de fila do balcão
TYPE: app
LEVEL: medium
RESEARCH: none
PROTOTYPE: twin
QUESTION: none
ANALYSIS:
Necessidade: decidir a equipe de cada horário sem contratar demais.
1. Tabela pronta: simples, mas não se adapta ao movimento de cada dia.
2. Fórmula de filas: rápida, mas esconde o que acontece no pico.
3. Simulador interativo: mostra a fila andando e a espera média.
Escolha: 3, com a conta da 2 como conferência.
Suposições: cada café leva 2 minutos e uma boa espera fica abaixo de 3 minutos."""

SIM = """function simulate(perHour, staff, minutes = 600) {
  let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const free = Array(staff).fill(0); let t = 0, waited = 0, n = 0;
  while (t < minutes) { t += -Math.log(1 - rnd()) * 60 / perHour; const i = free.indexOf(Math.min(...free)), start = Math.max(t, free[i]);
    waited += start - t; n++; free[i] = start + 2; }
  return waited / n; }"""

TWIN = f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>Gêmeo digital do balcão</title>
<style>body{{font:16px system-ui;padding:24px}}td,th{{padding:6px 18px;border-bottom:1px solid #ccc}}</style></head>
<body><h1>Gêmeo digital do balcão</h1><table id="t"><tr><th>Clientes por hora</th><th>Atendentes</th><th>Espera média</th></tr></table><script>
{SIM}
window.FINDINGS = [];
for (const [name, rate] of [['normal', 25], ['pico', 55]]) for (const staff of [1, 2, 3]) {{
  const w = simulate(rate, staff).toFixed(1); t.insertRow().innerHTML = `<td>${{rate}} (${{name}})</td><td>${{staff}}</td><td>${{w}} min</td>`;
  FINDINGS.push(`${{name}}, ${{rate}} clientes por hora, ${{staff}} atendente(s): espera média de ${{w}} min`); }}
</script></body></html>"""

SPEC = """# Objetivo
Mostrar quantos atendentes o balcão precisa em cada movimento.

# Para quem
A dona da cafeteria, no celular, sem conhecer estatística.

# Requisitos
- `#rate`: clientes por hora, de 5 a 90
- `#staff`: atendentes, de 1 a 5
- `#wait`: espera média em minutos
- `#advice`: a menor equipe com espera abaixo de 3 minutos
- `#scene`: a fila desenhada e em movimento

# Fora do escopo
Escala semanal e custo da equipe.

# Suposições
Cada café leva 2 minutos, como no gêmeo digital.

EVALS:
E1 [test] Mais atendentes diminuem a espera
E2 [test] O conselho muda quando o movimento aumenta
E3 [test] A fila se move na tela
E4 [review] Os textos são claros para quem não conhece estatística"""

TESTS = """```js
const set = (id, v) => { const e = document.getElementById(id); e.value = v; e.dispatchEvent(new Event('input', { bubbles: true })); };
const shown = (id) => document.getElementById(id).textContent;
check('E1: mais atendentes, menos espera', () => {
  set('rate', 50); set('staff', 1); const one = parseFloat(shown('wait').replace(',', '.'));
  set('staff', 3); const three = parseFloat(shown('wait').replace(',', '.'));
  if (!(three < one)) throw new Error(`espera com 1: ${one}, com 3: ${three}`);
});
check('E2: o conselho acompanha o movimento', () => {
  set('rate', 15); const calm = shown('advice'); set('rate', 85);
  if (shown('advice') === calm) throw new Error('o conselho não mudou de 15 para 85 clientes por hora');
});
check('E3: a fila se move', async () => {
  const c = document.getElementById('scene'), a = c.toDataURL(); await wait(600);
  if (c.toDataURL() === a) throw new Error('o desenho ficou parado');
});
```"""


def app(advice):
    return f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Planejador de fila</title><style>
body{{margin:0;font:16px/1.5 system-ui;background:#fbf6ef;color:#33231a}}main{{max-width:720px;margin:auto;padding:20px}}h1{{font-size:22px;margin:0 0 12px}}
.controls{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}input{{width:100%;accent-color:#a4552a}}canvas{{width:100%;background:#fff;border-radius:12px;margin:12px 0}}
.out{{display:flex;gap:28px;align-items:baseline;flex-wrap:wrap}}#wait{{font-size:36px;font-weight:700}}#advice{{font-size:18px;color:#7a3d1c;font-weight:600}}</style></head><body><main>
<h1>Quantos atendentes no balcão?</h1><div class="controls"><label>Clientes por hora: <b id="r"></b><input id="rate" type="range" min="5" max="90" value="45"></label>
<label>Atendentes: <b id="s"></b><input id="staff" type="range" min="1" max="5" value="2"></label></div>
<canvas id="scene" width="1040" height="300"></canvas><div class="out"><span><span id="wait"></span> min de espera</span><span id="advice"></span></div></main><script>
{SIM}
const $ = (id) => document.getElementById(id), pen = $('scene').getContext('2d'); let wait = 0;
function update() {{ const rate = +$('rate').value, staff = +$('staff').value; $('r').textContent = rate; $('s').textContent = staff;
  wait = simulate(rate, staff); $('wait').textContent = wait.toFixed(1).replace('.', ',');
  {advice} }}
$('rate').oninput = $('staff').oninput = update;
{"" if "best" in advice else "$('advice').textContent = 'Use 2 atendentes neste horário';"}
function draw(now) {{ const staff = +$('staff').value, waiting = Math.min(14, Math.round(wait * $('rate').value / 60)), beat = Math.abs(Math.sin(now / 260));
  pen.clearRect(0, 0, 1040, 300); pen.fillStyle = '#a4552a'; pen.fillRect(790, 40, 26, 230);
  const person = (x, y, c) => {{ pen.fillStyle = c; pen.beginPath(); pen.arc(x, y - 34, 15, 0, 7); pen.fill(); pen.beginPath(); pen.roundRect(x - 18, y - 16, 36, 46, 12); pen.fill(); }};
  for (let i = 0; i < staff; i++) person(880, 78 + i * 46 - beat * 5, '#33231a');
  for (let i = 0; i < waiting; i++) person(745 - i * 52, 172 + (i % 2 ? beat : 1 - beat) * 6, ['#d98b4b', '#5c8a72', '#b8504a'][i % 3]);
  requestAnimationFrame(draw); }}
update(); requestAnimationFrame(draw);
</script></body></html>"""


FIRST = app("")  # a real mistake: the advice never changes, and only running the tests shows it
FIXED = app("let best = 1; while (best < 5 && simulate(rate, best) > 3) best++; $('advice').textContent = 'Use ' + best + (best > 1 ? ' atendentes' : ' atendente') + ' neste horário';")

# (text, input tokens, output tokens, seconds), as in demo.py
SCRIPT = [(ANALYSIS, 1400, 420, 4), (TWIN, 1900, 900, 5), (SPEC, 2600, 640, 5), ("OK", 2100, 12, 2), (TESTS, 1700, 520, 4), (FIRST, 3800, 1900, 6), ("OK", 4100, 12, 2),
          (FIXED, 6200, 1950, 6), ("OK", 4200, 12, 2)]

// How evenly the monthly plans are used. Texts in the same format as text.js.
Object.assign(TEXT, {
balance:'Balance between the AIs|Equilíbrio entre as IAs|Equilibrio entre las IA',
balance_on:'Spread the work so that all plans last|Dividir o trabalho para todas as assinaturas durarem|Repartir el trabajo para que duren todas las suscripciones',
balance_help:'The right AI for each task still comes first. Among those that can do it, the one with most room goes first. Pay per use only starts when no plan can do the task, within your cap.|A IA certa para cada tarefa continua vindo primeiro. Entre as que dão conta, começa a que tem mais folga. O pago por uso só entra quando nenhuma assinatura puder fazer a tarefa, dentro do seu teto.|La IA adecuada para cada tarea sigue siendo lo primero. Entre las que pueden hacerla, empieza la que tiene más margen. El pago por uso solo entra cuando ninguna suscripción puede hacer la tarea, dentro de tu límite.',
b_even:'At an even pace|No ritmo certo|A buen ritmo',
b_ahead:'Used a lot, being spared|Muito usada, sendo poupada|Muy usada, se está reservando',
b_spare:'Has room, goes first|Com folga, usada primeiro|Con margen, va primero',
b_full:'Limit reached until {0}|Limite atingido até {0}|Límite alcanzado hasta {0}',
b_limit:'{0}% of the {1} limit used, resets {2}|{0}% do limite {1} usado, renovação: {2}|{0}% del límite {1} usado, renovación: {2}',
b_pace:'An even pace would be {0}% by now|O ritmo certo seria {0}% até agora|El ritmo justo sería {0}% hasta ahora',
b_seen:'Read {0}|Lido {0}|Leído {0}',
b_guess:'Estimate: this AI has not said how much of its weekly or monthly limit is left. Compared by tokens in 7 days: {0}|Estimativa: esta IA não informou quanto resta do limite semanal ou mensal. Comparada pelos tokens em 7 dias: {0}|Estimación: esta IA no informó cuánto queda del límite semanal o mensual. Comparada por los tokens en 7 días: {0}',
q_month:'monthly|do mês|mensual',
});
function drawBalance() {
  const { on, plans } = data.balance;
  $('balanceOn').checked = on;
  $('balances').replaceChildren(
    ...plans.map((p) => {
      const x = el('div', 'plan-use'),
        head = el('div', 'head-use'),
        name = el('strong');
      name.append(paint(el('i', 'dot'), p.ai), p.ai);
      head.append(name, el('span', 'state ' + { full: 'off', ahead: 'off', spare: 'on', even: '' }[p.state], t('b_' + p.state, p.full && clockTime(p.full))));
      if (!on && p.state !== 'full') head.lastChild.remove();
      x.append(head);
      for (const q of p.limits) {
        const bar = meter(q.used),
          span = t(TEXT['q_' + q.span] ? 'q_' + q.span : 'q_plan');
        if (q.even != null && q.span !== 'five_hour') {
          bar.classList.add('paced');
          bar.style.setProperty('--even', q.even * 100 + '%');
          bar.title = t('b_pace', Math.round(q.even * 100));
        }
        x.append(bar, el('small', '', t('b_limit', Math.round(q.used * 100), span, clockTime(q.resets))));
        if (q.seen && data.now - q.seen > 3600) x.lastChild.textContent += '. ' + t('b_seen', ago(q.seen));
      }
      if (!p.reported) x.append(el('small', '', t('b_guess', count(p.tokens))));
      return x;
    }),
  );
}
$('balanceOn').onchange = async () => {
  $('balanceError').textContent = '';
  try {
    await api('/api/balance', { on: $('balanceOn').checked });
  } catch (e) {
    $('balanceError').textContent = why(e);
  }
  refresh();
};

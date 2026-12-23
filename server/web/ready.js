// Is the project's repository ready for AI? State, before and after, and its buttons.
Object.assign(TEXT, {
r_measure:'Measuring the repository, without using tokens.|Medindo o repositório, sem gastar tokens.|Midiendo el repositorio, sin gastar tokens.',
r_due:'Not ready for AI yet. It will be optimized before the next request.|Ainda não está pronto para IA. Será otimizado antes do próximo pedido.|Aún no está listo para IA. Se optimizará antes del próximo pedido.',
r_tidy:'Optimizing for AI. Your requests start as soon as it ends.|Otimizando para IA. Seus pedidos começam assim que terminar.|Optimizando para IA. Tus pedidos empiezan al terminar.',
r_ok:'Ready for AI|Pronto para IA|Listo para IA',
r_small:'Ready for AI: the project is still small|Pronto para IA: o projeto ainda é pequeno|Listo para IA: el proyecto aún es pequeño',
r_part:'Optimized as far as was safe|Otimizado até onde era seguro|Optimizado hasta donde era seguro',
r_not:'Not optimized for AI|Não está otimizado para IA|No está optimizado para IA',
r_undone:'Optimization undone|Otimização desfeita|Optimización deshecha',
r_undo_failed:'It could not be undone, because the same lines changed later. Nothing was touched.|Não deu para desfazer, porque as mesmas linhas mudaram depois. Nada foi alterado.|No se pudo deshacer, porque las mismas líneas cambiaron después. No se tocó nada.',
r_guide:'Context file for AIs|Arquivo de contexto para IAs|Archivo de contexto para IA',
r_covers:'Code files in the index|Arquivos de código no índice|Archivos de código en el índice',
r_typical:'Typical file an AI opens|Arquivo típico que uma IA abre|Archivo típico que abre una IA',
r_big:'Files too large|Arquivos grandes demais|Archivos demasiado grandes',
r_complex:'Functions too complex|Funções complexas demais|Funciones demasiado complejas',
r_before:'Before|Antes|Antes',
r_after:'Now|Agora|Ahora',
r_none:'none|nenhum|ninguno',
r_tokens:'≈ {0} tokens|≈ {0} tokens|≈ {0} tokens',
r_cost:'The optimization used {0} tokens{1}.|A otimização usou {0} tokens{1}.|La optimización usó {0} tokens{1}.',
r_no_tests:'Large files were not divided, because no tests can prove that nothing would change. Connect the folder and set its test command (check).|Os arquivos grandes não foram divididos, porque não há testes que provem que nada mudaria. Conecte a pasta e configure o comando de testes dela (check).|Los archivos grandes no se dividieron, porque no hay pruebas que demuestren que nada cambiaría. Conecta la carpeta y configura su comando de pruebas (check).',
r_tests_fail:'Large files were not divided, because the project\'s tests already fail.|Os arquivos grandes não foram divididos, porque os testes do projeto já estão falhando.|Los archivos grandes no se dividieron, porque las pruebas del proyecto ya fallan.',
r_needs_claude:'Large files were not divided: this needs Claude Code, which moves code without sending whole files back.|Os arquivos grandes não foram divididos: isso precisa do Claude Code, que move código sem reescrever arquivos inteiros.|Los archivos grandes no se dividieron: eso necesita Claude Code, que mueve código sin reescribir archivos enteros.',
r_read_only:'Skynet can only read this repository, so it does not optimize it.|O Skynet só pode ler este repositório, então não o otimiza.|Skynet solo puede leer este repositorio, así que no lo optimiza.',
r_no_ai:'No AI could do the optimization.|Nenhuma IA pôde fazer a otimização.|Ninguna IA pudo hacer la optimización.',
r_error:'The repository could not be measured.|Não foi possível medir o repositório.|No se pudo medir el repositorio.',
r_skipped:'You skipped the optimization.|Você pulou a otimização.|Omitiste la optimización.',
r_again:'Measure and optimize again|Medir e otimizar de novo|Medir y optimizar de nuevo',
r_skip:'Skip the optimization|Pular a otimização|Omitir la optimización',
r_undo:'Undo the optimization|Desfazer a otimização|Deshacer la optimización',
r_sure_undo:'Undo everything the optimization changed in the files?|Desfazer tudo o que a otimização mudou nos arquivos?|¿Deshacer todo lo que la optimización cambió en los archivos?',
r_task:'optimization|otimização|optimización',
r_piece:'part {0} of {1}|parte {0} de {1}|parte {0} de {1}',
w_tidy:'Waiting for the repository to be optimized for AI.|Esperando o repositório ser otimizado para IA.|Esperando que el repositorio se optimice para IA.',
w_parts:'Waiting for another part of the same request.|Esperando outra parte do mesmo pedido.|Esperando otra parte del mismo pedido.',
});
function drawReady(p, d) {
  let box = $('ready');
  if (!box) {
    box = el('div');
    box.id = 'ready';
    $('draft').before(box);
  }
  const r = JSON.parse(d.ready || '{}'),
    now = r.now,
    busy = p.prep !== 'ok' && p.prep !== 'again';
  box.hidden = !p.prep;
  if (!p.prep) return;
  const state = busy
      ? 'r_' + p.prep
      : r.undone
        ? 'r_undone'
        : now?.ready
          ? now.small ? 'r_small' : 'r_ok'
          : r.done ? 'r_part' : 'r_not',
    good = !busy && now?.ready;
  box.replaceChildren(el('strong', good ? 'good' : 'wait', t(state)));
  if (r.undone === false) box.append(el('p', '', t('r_undo_failed')));
  if (!busy && r.why && !now?.ready) box.append(el('p', '', t('r_' + r.why)));
  if (now && !now.small) {
    const first = r.first,
      changed = r.done && !r.undone && first,
      tokens = (n) => t('r_tokens', count(n)),
      table = el('table');
    const line = (name, value) => {
      const x = el('tr');
      x.append(el('th', '', name), ...(changed ? [el('td', '', value(first))] : []), el('td', '', value(now)));
      table.append(x);
    };
    if (changed) {
      const head = el('tr');
      head.append(el('td'), el('th', '', t('r_before')), el('th', '', t('r_after')));
      table.append(head);
    }
    line(t('r_guide'), (m) => (m.guide ? tokens(m.guide_tokens) : t('r_none')));
    line(t('r_covers'), (m) => m.covers + '%');
    line(t('r_typical'), (m) => tokens(m.typical));
    line(t('r_big'), (m) => m.big_count);
    line(t('r_complex'), (m) => m.complex_count);
    box.append(table);
    if (changed) box.append(el('small', '', t('r_cost', count(r.cost[0]), r.cost[1] ? ', ' + money(r.cost[1]) : '')));
  }
  const act = (what, ask) => button(t('r_' + what), '/api/project/prepare', { id: p.id, what }, ask),
    can = data.computers.some((c) => c.can?.includes('undo') && c.projects.some((x) => p.repo?.toLowerCase().endsWith(x.name.toLowerCase()))),
    actions = el('div', 'actions');
  if (busy) actions.append(act('skip'));
  else if (p.prep === 'ok') {
    if (!now?.ready) actions.append(act('again'));
    if (r.tasks?.length && can) actions.append(act('undo', t('r_sure_undo')));
  }
  if (actions.children.length) box.append(actions);
}
/** Labels of a task that is part of something larger. */
const pieceText = (k) => [k.purpose === 'tidy' && t('r_task'), k.parts > 1 && t('r_piece', k.part, k.parts)];

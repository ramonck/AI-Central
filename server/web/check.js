// The quality check on the page: its texts (same format as text.js), its outcome and its cost.
Object.assign(TEXT, {
question:'Needs you|Precisa de você|Te necesita',
reply:'Answer|Responder|Responder',
c_ok:'Checked: no problem found|Verificada: nenhum problema encontrado|Verificada: ningún problema encontrado',
c_fixed:'Corrected and checked|Corrigida e verificada|Corregida y verificada',
c_auto:'Project tests passed|Testes do projeto passaram|Pruebas del proyecto superadas',
c_doubt:'Delivered with problems|Entregue com problemas|Entregada con problemas',
c_none:'Not checked: no AI managed to check it|Não conferida: nenhuma IA conseguiu conferir|Sin comprobar: ninguna IA pudo comprobarla',
c_why:'Why it was not checked: {0}|Por que não foi conferida: {0}|Por qué no se comprobó: {0}',
c_stopped:'Stopped by the check|Barrada na verificação|Detenida en la verificación',
c_cost:'of which the check: {0}|sendo da verificação: {0}|de ello, la verificación: {0}',
c_found:'What the check said:|O que a verificação disse:|Lo que dijo la verificación:',
c_plan:'{0}, then checked before delivery|{0}, com verificação antes da entrega|{0}, con verificación antes de la entrega',
c_month:'Quality checks this month: {0} tokens{1}.|Verificações de qualidade neste mês: {0} tokens{1}.|Verificaciones de calidad este mes: {0} tokens{1}.',
fixing_now:'correcting|corrigindo|corrigiendo',
m_fix:'problems to correct|problemas para corrigir|problemas por corregir',
m_question:'question|dúvida|duda',
m_history:'looked at past history|consultou o histórico|consultó el historial',
m_locate:'files to look at|arquivos para olhar|archivos para mirar',
});
/** An AI was chosen to check this, and no verdict came. */
const unchecked = (k) => k.status === 'done' && !!k.reviewer && !k.verify;
/** What the check concluded, or null when there was none. */
function checkText(k) {
  if (unchecked(k)) return t('c_none');
  if (!k.finished || !k.verify) return null;
  return t('c_' + (k.verify === 'doubt' && k.status === 'failed' ? 'stopped' : k.verify));
}
/** What checking this task cost, already included in its total. */
function checkCost(k) {
  if (!k.check_tokens) return null;
  return t('c_cost', count(k.check_tokens) + ' tokens' + (k.check_cost > 0 ? ', ' + costText(k.reviewer, k.check_cost) : ''));
}
function checkNotes(k) {
  if (!k.finished || !k.notes || k.review) return []; // a review the owner asked for is already in the result
  if (unchecked(k)) return [el('p', 'warning', t('c_why', k.notes))];
  return [el('p', k.verify === 'doubt' ? 'warning' : '', t('c_found') + ' ' + k.notes)];
}

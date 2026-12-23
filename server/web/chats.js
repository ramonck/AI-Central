// Understands the export files of Claude and ChatGPT. Runs in the browser, so only what the person picks reaches the server.
const MAX_CHAT = 20000,
  joinText = (parts) => parts.filter((p) => typeof p === 'string' && p.trim()).join('\n').trim();
function claudeTurns(c) {
  return c.chat_messages.map((m) => {
    const blocks = Array.isArray(m.content) ? m.content.filter((b) => b?.type === 'text').map((b) => b.text) : [],
      files = [...(m.attachments || []), ...(m.files || [])].map((f) => f?.file_name).filter(Boolean);
    return { who: m.sender === 'human' ? 'Owner' : 'Answer', text: joinText([joinText(blocks) || m.text, files.length && `[${files.join(', ')}]`]) };
  });
}
function chatgptTurns(c) {
  // the conversation is a tree: walk back from the message that was open last
  let id = c.current_node;
  if (!c.mapping[id]) {
    id = Object.keys(c.mapping).find((k) => !c.mapping[k].parent);
    while (c.mapping[id]?.children?.length) id = c.mapping[id].children.at(-1);
  }
  const turns = [],
    seen = new Set();
  for (; c.mapping[id] && !seen.has(id); id = c.mapping[id].parent) {
    seen.add(id);
    const m = c.mapping[id].message,
      role = m?.author?.role;
    if (!['user', 'assistant'].includes(role) || m.metadata?.is_visually_hidden_from_conversation) continue;
    if (!['text', 'multimodal_text'].includes(m.content?.content_type) || (m.recipient && m.recipient !== 'all')) continue;
    turns.unshift({ who: role === 'user' ? 'Owner' : 'Answer', text: joinText(m.content.parts || []) });
  }
  return turns;
}
/** [{ source, title, at (seconds), text, size, cut }], newest first. Conversations without text are left out. */
function readChats(json) {
  const list = Array.isArray(json) ? json : json?.conversations || [json],
    out = [];
  for (const c of list) {
    const claude = Array.isArray(c?.chat_messages);
    if (!claude && !(c?.mapping && typeof c.mapping === 'object')) continue;
    const turns = (claude ? claudeTurns(c) : chatgptTurns(c)).filter((x) => x.text);
    if (!turns.length) continue;
    const title = String((claude ? c.name : c.title) || turns[0].text).replace(/\s+/g, ' ').slice(0, 120),
      at = claude ? Date.parse(c.created_at) / 1000 : Number(c.create_time),
      whole = `${title}\n\n` + turns.map((x) => `${x.who}: ${x.text}`).join('\n\n'),
      cut = whole.length > MAX_CHAT; // the start says what it was about and the end how it ended
    out.push({
      source: claude ? 'Claude' : 'ChatGPT',
      title,
      at: at > 0 ? at : 0,
      size: turns.length,
      cut,
      text: (cut ? whole.slice(0, 6000) + '\n\n[...]\n\n' + whole.slice(-(MAX_CHAT - 6100)) : whole).toWellFormed?.() ?? whole.slice(0, MAX_CHAT),
    });
  }
  return out.sort((a, b) => b.at - a.at);
}
/** Batches that fit in one request each. */
function batches(chats, limit = 80000) {
  const out = [];
  let size = Infinity;
  for (const { at, text } of chats) {
    const more = new TextEncoder().encode(JSON.stringify(text)).length + 50;
    if (size + more > limit || out.at(-1).length >= 50) {
      out.push([]);
      size = 0;
    }
    out.at(-1).push({ at, text });
    size += more;
  }
  return out;
}
if (typeof module !== 'undefined') module.exports = { readChats, batches };

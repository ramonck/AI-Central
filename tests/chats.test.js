// Run by test_moving.py with node, when it is installed.
const assert = require('node:assert'),
  { deflateRawSync, crc32 } = require('node:zlib'),
  { readChats, batches } = require('../server/web/chats.js'),
  { readZip } = require('../server/web/unzip.js');

const claude = [
  { uuid: '1', name: 'Bakery', created_at: '2026-03-01T10:00:00Z', chat_messages: [
    { sender: 'human', text: 'old', content: [{ type: 'text', text: 'Which colour?' }], attachments: [{ file_name: 'logo.txt' }], files: [] },
    { sender: 'assistant', text: 'x', content: [{ type: 'thinking', thinking: 'secret thought' }, { type: 'tool_use', name: 't', input: {} }, { type: 'text', text: 'Terracotta' }] } ] },
  { uuid: '2', name: '', created_at: '2026-02-01T10:00:00Z', chat_messages: [{ sender: 'human', text: 'No title here' }] },
  { uuid: '3', name: 'Empty', created_at: '2026-02-01T10:00:00Z', chat_messages: [] },
];
const say = (id, parent, role, parts, more = {}) => ({ id, parent, children: [], message: { author: { role }, content: { content_type: 'text', parts }, ...more } });
const chatgpt = [{ title: 'Trip', create_time: 1700000000.5, current_node: 'e', mapping: {
  a: { id: 'a', parent: null, children: ['b'], message: null },
  s: say('s', 'a', 'system', ['rules']),
  b: say('b', 's', 'user', ['Where to go?']),
  x: say('x', 'b', 'assistant', ['Abandoned answer']),
  h: say('h', 'b', 'user', ['hidden profile'], { metadata: { is_visually_hidden_from_conversation: true } }),
  c: say('c', 'h', 'assistant', ['search()'], { recipient: 'browser' }),
  e: say('e', 'c', 'assistant', ['Lisbon', { content_type: 'image_asset_pointer' }]) } }];

function zip(files) {
  const parts = [], list = [];
  let at = 0;
  for (const [name, text, method] of files) {
    const n = Buffer.from(name), raw = Buffer.from(text), data = method ? deflateRawSync(raw) : raw,
      head = Buffer.alloc(30), entry = Buffer.alloc(46);
    head.writeUInt32LE(0x04034b50); head.writeUInt16LE(method, 8); head.writeUInt16LE(n.length, 26);
    entry.writeUInt32LE(0x02014b50); entry.writeUInt16LE(method, 10); entry.writeUInt32LE(crc32(raw), 16);
    entry.writeUInt32LE(data.length, 20); entry.writeUInt32LE(raw.length, 24); entry.writeUInt16LE(n.length, 28); entry.writeUInt32LE(at, 42);
    parts.push(head, n, data); list.push(entry, n); at += 30 + n.length + data.length;
  }
  const end = Buffer.alloc(22), names = Buffer.concat(list);
  end.writeUInt32LE(0x06054b50); end.writeUInt16LE(files.length, 10); end.writeUInt32LE(names.length, 12); end.writeUInt32LE(at, 16);
  return new Blob([...parts, names, end]);
}

(async () => {
  const [bakery, untitled, ...none] = readChats(claude);
  assert.equal(none.length, 0);
  assert.equal(bakery.text, 'Bakery\n\nOwner: Which colour?\n[logo.txt]\n\nAnswer: Terracotta');
  assert.equal(untitled.title, 'No title here');
  const [trip] = readChats(chatgpt);
  assert.equal(trip.text, 'Trip\n\nOwner: Where to go?\n\nAnswer: Lisbon');
  assert.equal(trip.at, 1700000000.5);
  delete chatgpt[0].current_node;
  chatgpt[0].mapping.a.children = ['s']; chatgpt[0].mapping.s.children = ['b']; chatgpt[0].mapping.b.children = ['x', 'h'];
  chatgpt[0].mapping.h.children = ['c']; chatgpt[0].mapping.c.children = ['e'];
  assert.equal(readChats(chatgpt)[0].text, trip.text);
  assert.deepEqual(readChats({ hello: 1 }), []);

  const long = readChats([{ name: 'Long', created_at: '2026-01-01T00:00:00Z', chat_messages: [{ sender: 'human', text: 'é'.repeat(50000) + 'THE END' }] }])[0];
  assert.ok(long.cut && long.text.length <= 20000 && long.text.startsWith('Long') && long.text.endsWith('THE END'));
  const sets = batches([long, long, long, bakery]);
  assert.ok(sets.length > 1 && sets.flat().length === 4 && sets.every((b) => Buffer.byteLength(JSON.stringify(b)) < 95000));

  const text = JSON.stringify(claude) + ' '.repeat(100000) + 'ç',
    found = await readZip(zip([['a/readme.txt', 'no', 8], ['a/conversations.json', text, 8], ['conversations-001.json', '[]', 0]]), /(^|\/)conversations(-\d+)?\.json$/);
  assert.deepEqual(found, [{ name: 'a/conversations.json', text }, { name: 'conversations-001.json', text: '[]' }]);
  await assert.rejects(readZip(new Blob(['not a zip at all, only text']), /./), { code: 'bad_zip' });
})().catch((e) => { console.error(e); process.exit(1); });

// Reads text files inside a .zip, in the browser: nothing is sent anywhere. Also opens .docx and .xlsx, which are zips.
const MAX_ENTRY = 500_000_000; // browsers cannot hold a longer text
/** The entries whose name matches, as [{ name, text }]. Throws with code 'bad_zip' or 'too_big'. */
async function readZip(file, matches) {
  const bad = (code) => Object.assign(new Error(code), { code }),
    view = async (from, to) => new DataView(await file.slice(from, to).arrayBuffer());
  // the list of files is at the end, before a comment of up to 64 KB
  const start = Math.max(0, file.size - 65557),
    tail = await view(start, file.size);
  let at = tail.byteLength - 22;
  while (at >= 0 && tail.getUint32(at, true) !== 0x06054b50) at--;
  if (at < 0) throw bad('bad_zip');
  let size = tail.getUint32(at + 12, true),
    from = tail.getUint32(at + 16, true);
  if (from === 0xffffffff || size === 0xffffffff) {
    // very large zips keep the real numbers in another record
    const where = tail.getUint32(at - 20, true) === 0x07064b50 ? Number(tail.getBigUint64(at - 12, true)) : -1;
    if (where < 0) throw bad('bad_zip');
    const big = await view(where, where + 56);
    size = Number(big.getBigUint64(40, true));
    from = Number(big.getBigUint64(48, true));
  }
  const list = await view(from, from + size),
    out = [];
  for (let i = 0; i + 46 <= list.byteLength && list.getUint32(i, true) === 0x02014b50; ) {
    const method = list.getUint16(i + 10, true),
      packed = list.getUint32(i + 20, true),
      full = list.getUint32(i + 24, true),
      nameSize = list.getUint16(i + 28, true),
      place = list.getUint32(i + 42, true),
      name = new TextDecoder().decode(new Uint8Array(list.buffer, i + 46, nameSize));
    i += 46 + nameSize + list.getUint16(i + 30, true) + list.getUint16(i + 32, true);
    if (!matches.test(name)) continue;
    if (full > MAX_ENTRY || place === 0xffffffff) throw bad('too_big');
    if (method !== 0 && method !== 8) throw bad('bad_zip');
    const head = await view(place, place + 30);
    if (head.byteLength < 30 || head.getUint32(0, true) !== 0x04034b50) throw bad('bad_zip');
    const begin = place + 30 + head.getUint16(26, true) + head.getUint16(28, true),
      data = file.slice(begin, begin + packed).stream();
    out.push({ name, text: await new Response(method ? data.pipeThrough(new DecompressionStream('deflate-raw')) : data).text() });
  }
  return out;
}
if (typeof module !== 'undefined') module.exports = { readZip };

// Attaching files to a request: by button, drag or paste. Photos are made smaller here, which saves tokens and removes the place where they were taken.
const MAX_FILE = 25e6,
  SIDE = 2048,
  attachers = [];
const fileLinks = (files) => {
  const box = el('div', 'chips');
  for (const f of files || []) {
    const a = el('a', 'chip');
    a.href = '/api/file/' + f.id;
    if (f.kind === 'image') Object.assign(a, { target: '_blank', rel: 'noopener noreferrer' });
    else a.download = f.name;
    a.append(cover(f), el('span', 'name', f.name));
    box.append(a);
  }
  return box;
};
function cover(f) {
  if (f.kind !== 'image' || !f.id) return el('b', '', t('fk_' + (f.kind || 'text')));
  const i = el('img');
  i.src = '/api/file/' + f.id;
  i.alt = '';
  return i;
}
async function smaller(file) {
  if (!file.type.startsWith('image/') || file.type === 'image/svg+xml') return file;
  try {
    const picture = await createImageBitmap(file, { imageOrientation: 'from-image' }),
      by = Math.min(1, SIDE / Math.max(picture.width, picture.height)),
      canvas = el('canvas');
    canvas.width = Math.max(1, Math.round(picture.width * by));
    canvas.height = Math.max(1, Math.round(picture.height * by));
    const c = canvas.getContext('2d');
    c.fillStyle = '#fff'; // a transparent background would turn black
    c.fillRect(0, 0, canvas.width, canvas.height);
    c.drawImage(picture, 0, 0, canvas.width, canvas.height);
    picture.close();
    return (await new Promise((done) => canvas.toBlob(done, 'image/jpeg', 0.88))) || file;
  } catch {
    return file; // the server says if it cannot read this format
  }
}
function upload(body, name, progress) {
  return new Promise((done, failed) => {
    const x = new XMLHttpRequest();
    x.open('POST', '/api/file');
    x.setRequestHeader('X-Central', '1');
    x.setRequestHeader('X-Name', encodeURIComponent(name));
    x.setRequestHeader('Content-Type', 'application/octet-stream');
    x.upload.onprogress = (e) => progress(e.loaded / e.total);
    x.onload = () => {
      let d = {};
      try {
        d = JSON.parse(x.response);
      } catch {}
      x.status === 200 ? done(d) : failed(Object.assign(new Error(d.error || t('file_failed')), { code: d.code }));
    };
    x.onerror = () => failed(new Error(t('file_failed')));
    x.send(body);
  });
}
/** Adds the button and the list of files below a text box. `changed` runs when the files change. */
function attacher(area, changed = () => {}) {
  const box = el('div', 'attach'),
    chips = el('div', 'chips'),
    add = el('button', 'clip'),
    input = el('input'),
    note = el('p', 'warning');
  let files = [],
    chosen = false, // the person changed the list, so the files of the chat no longer enter by themselves
    looking;
  const me = {
    area,
    form: area.closest('form') || area.parentElement,
    /** The ids to send, once every upload has ended. */
    async ids() {
      await Promise.all(files.map((f) => f.sending));
      if (files.some((f) => f.error)) throw new Error(t('file_remove_bad'));
      return me.now();
    },
    now: () => files.filter((f) => f.id).map((f) => f.id),
    take(list) {
      for (const file of list) {
        const f = { name: file.name || t('fk_image'), at: 0 };
        files.push(f);
        f.sending = send(f, file);
      }
      chosen = true;
      draw();
    },
    /** Files of the request or chat this one goes on from. */
    carry(list, force) {
      if (!force && (chosen || files.map((f) => f.id).join() === list.map((f) => f.id).join())) return;
      files = list.map((f) => ({ ...f, kept: true }));
      draw();
      eyes();
    },
    clear() {
      files = [];
      chosen = false;
      draw();
      eyes();
    },
    label() {
      add.textContent = '📎 ' + t('attach');
      draw();
    },
  };
  async function send(f, file) {
    try {
      const body = file.size > MAX_FILE && !file.type.startsWith('image/') ? file : await smaller(file);
      if (body.size > MAX_FILE) throw Object.assign(new Error(), { code: 'file_big' });
      Object.assign(f, await upload(body, f.name, (at) => ((f.at = at), draw())));
      if (!files.includes(f)) api('/api/file/remove', { id: f.id }).catch(() => {});
    } catch (e) {
      f.error = why(e);
    }
    draw();
    eyes();
    changed();
  }
  function draw() {
    chips.replaceChildren(
      ...files.map((f) => {
        const c = el('span', 'chip' + (f.error ? ' bad' : '')),
          text = el('span', 'name', f.name),
          x = el('button', '', '✕');
        const state = f.error || (!f.id ? (f.at < 1 ? Math.floor(f.at * 100) + '%' : t('file_reading')) : f.part ? t('file_part') : f.kind !== 'image' && f.pictures ? t('file_scan', f.pictures) : '');
        if (state) text.append(el('small', '', state));
        x.type = 'button';
        x.setAttribute('aria-label', t('file_remove', f.name));
        x.onclick = () => {
          files = files.filter((o) => o !== f);
          chosen = true;
          if (f.id && !f.kept) api('/api/file/remove', { id: f.id }).catch(() => {});
          draw();
          eyes();
          changed();
        };
        c.append(cover(f), text, x);
        return c;
      }),
    );
  }
  /** Says at once when no connected AI can see the pictures. */
  async function eyes() {
    clearTimeout(looking);
    note.textContent = '';
    if (files.length && (inShared() || (here() && watchers === place))) note.textContent = t('file_shared'); // the answer goes to a history others see
    if (!files.some((f) => f.pictures)) return;
    try {
      await api('/api/plan', { prompt: '-', attached: me.now() });
    } catch (e) {
      if (!files.some((f) => f.pictures)) return;
      if (['no_vision', 'vision_wait', 'too_many_files'].includes(e.code)) note.textContent = why(e);
      if (e.code === 'vision_wait') looking = setTimeout(() => box.isConnected && eyes().then(changed), 3000);
    }
  }
  add.type = 'button';
  input.type = 'file';
  input.multiple = true;
  input.hidden = true;
  add.onclick = () => input.click();
  input.onchange = () => {
    me.take([...input.files]);
    input.value = '';
  };
  area.addEventListener('paste', (e) => {
    const d = e.clipboardData;
    if (!d.files.length || d.types.includes('text/plain')) return; // cells copied from a spreadsheet also come as a picture
    e.preventDefault();
    me.take([...d.files]);
  });
  box.append(chips, note, add, input);
  (area.closest('label') || area).after(box);
  me.label();
  attachers.push(me);
  return me;
}
// A file dropped anywhere goes to the request on the screen
const dropTarget = (e) => {
  for (let i = attachers.length; i--; ) if (!attachers[i].area.isConnected) attachers.splice(i, 1);
  const seen = attachers.filter((a) => a.area.offsetParent);
  return seen.find((a) => a.form.contains(e.target)) || seen[0];
};
const holdsFiles = (e) => e.dataTransfer?.types.includes('Files');
let dropping;
addEventListener('dragover', (e) => {
  if (!holdsFiles(e)) return;
  e.preventDefault(); // otherwise the browser would leave this page to open the file
  const to = dropTarget(e);
  e.dataTransfer.dropEffect = to ? 'copy' : 'none';
  document.querySelector('.dropping')?.classList.remove('dropping');
  to?.form.classList.add('dropping');
  clearTimeout(dropping);
  dropping = setTimeout(() => to?.form.classList.remove('dropping'), 300);
});
addEventListener('drop', (e) => {
  if (!holdsFiles(e)) return;
  e.preventDefault();
  dropTarget(e)?.take([...e.dataTransfer.files]);
});
const withNew = attacher($('prompt'), () => preview()),
  withCreate = attacher($('createPrompt'));
/** In the chat, the files already sent go along with the next message, in sight and removable. */
function carryFiles() {
  if (parent) return;
  const before = place === 'chat' && data.tasks.find((k) => k.chat && isHere(k) && k.attached.length);
  withNew.carry(before ? before.attached : []);
}

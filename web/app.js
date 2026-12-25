const $ = id => document.getElementById(id);
const state = { status: null, books: [], book: null, picked: new Set(), history: [], thread: [], view: null, busy: null, cite: null };

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(c => c != null));
  return node;
}
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
  use.setAttribute('href', `#i-${name}`);
  svg.append(use);
  return svg;
}
async function api(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new Error('连不上本机服务，请确认启动窗口没有关闭。');
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === 'string' ? body.detail : `请求失败（${response.status}）`);
  }
  return response;
}
const get = async path => (await api(path)).json();
const go = tab => {
  document.body.dataset.tab = tab;
  document.querySelectorAll('.tabs button').forEach(b => b.toggleAttribute('aria-current', b.dataset.go === tab));
};

/* 删除需要点两次，避免误删 */
function deleteButton(label, action) {
  const button = el('button', { type: 'button', className: 'del', title: `删除${label}`, ariaLabel: `删除${label}` }, icon('trash'));
  button.onclick = async () => {
    if (!button.classList.contains('sure')) {
      button.classList.add('sure');
      button.textContent = '确认删除';
      setTimeout(() => { button.classList.remove('sure'); button.replaceChildren(icon('trash')); }, 3000);
      return;
    }
    button.disabled = true;
    try { await action(); } catch (error) { note(error.message, true); }
  };
  return button;
}

/* 教材 */
function note(text, bad = false) {
  $('shelf-note').textContent = text;
  $('shelf-note').hidden = !text;
  $('shelf-note').classList.toggle('bad', bad);
}
async function loadBooks(select) {
  state.books = await get('/api/books');
  const wanted = select ?? state.book?.id;
  const next = state.books.find(b => b.id === wanted) ?? state.books[0] ?? null;
  if (next?.id !== state.book?.id) state.picked.clear();
  state.book = next;
  renderBooks();
  renderThread();
}
function chooseBook(book) {
  if (book.id === state.book?.id) return;
  state.book = book;
  state.picked.clear();
  state.thread = state.busy ? state.thread : [];
  if (!state.busy) state.view = null;
  renderBooks();
  renderThread();
  renderDesk();
}
function renderBooks() {
  $('books').replaceChildren(...state.books.map(book => {
    const on = book.id === state.book?.id;
    const row = el('div', { className: `row${on ? ' on' : ''}` },
      el('button', { type: 'button', className: 'main', title: book.title, onclick: () => chooseBook(book) }, book.title),
      deleteButton(`教材《${book.title}》`, async () => { await api(`/api/books/${book.id}`, { method: 'DELETE' }); await loadBooks(); }));
    row.firstChild.setAttribute('aria-pressed', on);
    if (!on) return row;
    return el('div', {}, row, el('div', { className: 'chapters' }, ...book.chapters.map(chapter => {
      const box = el('input', { type: 'checkbox', checked: state.picked.has(chapter.id) });
      box.onchange = () => { state.picked[box.checked ? 'add' : 'delete'](chapter.id); renderScope(); };
      return el('label', {}, box, chapter.title);
    })));
  }));
  if (!state.books.length) {
    const sample = el('button', { type: 'button', textContent: '载入示例教材' });
    sample.onclick = () => addBook('/api/books/sample', { method: 'POST' }, '示例教材', sample);
    $('books').append(el('div', { className: 'empty-shelf' }, '支持 PDF、Word、Markdown 和 TXT。还没有教材时，可以先用示例试一试。', sample));
  }
  renderScope();
}
function renderScope() {
  const chapters = state.book?.chapters.filter(c => state.picked.has(c.id)) ?? [];
  $('scope').textContent = !state.book ? '先在左侧添加教材'
    : `《${state.book.title}》${chapters.length ? chapters.map(c => c.title).join('、') : '，范围由需求决定'}`;
  $('scope').title = $('scope').textContent;
  $('send').disabled = !state.busy && (!state.book || state.status?.missing.length > 0);
}
async function addBook(path, options, name, button) {
  button.disabled = $('upload').disabled = true;
  note(`正在入库「${name}」，教材较大时需要一两分钟…`);
  try {
    const { id } = await (await api(path, options)).json();
    note('');
    await loadBooks(id);
  } catch (error) {
    note(error.message, true);
  }
  button.disabled = $('upload').disabled = false;
}
$('upload').onclick = () => $('file').click();
$('file').onchange = async () => {
  const file = $('file').files[0];
  if (!file) return;
  const body = new FormData();
  body.append('file', file);
  $('file').value = '';
  $('upload').disabled = true;
  note(`正在上传「${file.name}」…`);
  try {
    const { id } = await (await api('/api/drafts', { method: 'POST', body })).json();
    note('');
    openDraft(id);
  } catch (error) { note(error.message, true); }
  $('upload').disabled = false;
};

/* 上传后核对章节：改名、并入上一章、跳过，确认后才入库 */
const json = (method, data) => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
let draft = null;
function openDraft(id) {
  draft = { id, rows: null };
  renderDraft({ status: 'reading', done: 0, total: 0, title: '' });
  $('draft').showModal();
  watchDraft();
}
async function watchDraft() {
  const mine = draft;
  try {
    for (;;) {
      const view = await get(`/api/drafts/${mine.id}`);
      if (draft !== mine) return;
      if (view.status === 'ready') draft.rows = view.chapters.map((c, i) => ({ ...c, parts: [i], skip: false }));
      renderDraft(view);
      if (view.status === 'ready' || view.status === 'failed') return;
      await new Promise(done => setTimeout(done, 700));
    }
  } catch (error) {
    if (draft === mine) renderDraft({ status: 'failed', error: error.message, title: '' });
  }
}
function closeDraft() {
  if (!draft) return;
  api(`/api/drafts/${draft.id}`, { method: 'DELETE' }).catch(() => {});
  draft = null;
  $('draft').close();
}
async function recognize() {
  try {
    await api(`/api/drafts/${draft.id}/ocr`, { method: 'POST' });
    watchDraft();
  } catch (error) { draftError(error.message); }
}
function draftError(text) {
  const box = $('draft').querySelector('.draft-error');
  box.textContent = text;
  box.hidden = !text;
}
function renderDraft(view) {
  const working = view.status === 'reading' || view.status === 'ocr';
  const button = (label, onclick, className = 'plain') => el('button', { type: 'button', className, onclick }, label);
  const body = el('div', { className: 'draft-body' });
  const foot = el('footer', {}, button('取消', closeDraft));
  const error = el('p', { className: 'draft-error', role: 'alert', textContent: view.error ?? '', hidden: !view.error });
  if (working) {
    const known = view.total > 0;
    const bar = el('progress', { max: view.total || 1, ariaLabel: '进度' });
    if (known && view.done) bar.value = view.done;
    body.append(el('p', { textContent: view.status === 'ocr' ? '正在用本机的 MinerU 识别，首次加载模型需要十几秒。' : '正在读取教材。' }), bar,
      el('p', { className: 'soft', textContent: known ? `已完成 ${view.done} / ${view.total} 页` : '' }));
  } else if (view.status === 'ready') {
    if (view.missing) body.append(el('div', { className: 'draft-tip' },
      el('p', { textContent: `有 ${view.missing} 页是扫描图片，${view.ocr_ready ? '还没有识别。' : '需要先安装 MinerU 才能识别。在项目目录运行下面的命令，装好后回到这里点「识别扫描页」：'}` }),
      view.ocr_ready ? null : el('code', { textContent: view.ocr_command }),
      button('识别扫描页', recognize)));
    if (view.chapters.length) {
      const title = el('input', { type: 'text', value: draft.title ?? view.title, maxLength: 80, id: 'draft-title' });
      title.oninput = () => { draft.title = title.value; };
      const list = el('ol', { className: 'draft-list' });
      body.append(el('label', { className: 'draft-name' }, '教材名称', title),
        el('p', { className: 'soft', textContent: '核对章节：可以改名，也可以把分错的并入上一章，或跳过不需要的内容。' }), list);
      drawRows(list);
      foot.append(button('入库', event => saveDraft(event.currentTarget, title), 'send'));
      if (view.pdf_pages && view.ocr_ready && !view.missing && !view.fine) foot.firstChild.after(button('公式或表格乱码？用 MinerU 重读', recognize));
    }
  }
  const heads = { reading: '正在读取', ocr: '正在识别', ready: view.chapters?.length ? `识别出 ${view.chapters.length} 章` : '这是扫描版教材', failed: '没有读取成功' };
  $('draft').replaceChildren(el('h2', { id: 'draft-head', textContent: heads[view.status] }), body, error, foot);
}
function drawRows(list) {
  const { rows } = draft;
  list.replaceChildren(...rows.map((row, i) => {
    const name = el('input', { type: 'text', value: row.title, maxLength: 80, ariaLabel: `第 ${i + 1} 项标题`, disabled: row.skip });
    name.oninput = () => { row.title = name.value; };
    const merge = el('button', { type: 'button', className: 'plain', disabled: !i || row.skip || rows[i - 1].skip, onclick: () => {
      rows[i - 1].parts.push(...row.parts);
      rows[i - 1].chars += row.chars;
      rows.splice(i, 1);
      drawRows(list);
    } }, '并入上一章');
    const skip = el('button', { type: 'button', className: 'plain', onclick: () => { row.skip = !row.skip; drawRows(list); } }, row.skip ? '恢复' : '跳过');
    return el('li', { className: row.skip ? 'skipped' : '' }, name, merge, skip,
      el('small', { textContent: [row.page && `第 ${row.page} 页起`, `${row.chars} 字`, row.start].filter(Boolean).join('　') }));
  }));
}
async function saveDraft(button, title) {
  const chapters = draft.rows.filter(r => !r.skip).map(r => ({ title: r.title.trim(), parts: r.parts }));
  if (!title.value.trim() || chapters.some(c => !c.title)) return draftError('教材名称和章节标题不能为空。');
  if (!chapters.length) return draftError('至少保留一章。');
  const buttons = $('draft').querySelectorAll('button');
  buttons.forEach(b => { b.disabled = true; });
  button.textContent = '正在入库…';
  draftError('');
  try {
    const { id } = await (await api(`/api/drafts/${draft.id}/save`, json('POST', { title: title.value.trim(), chapters }))).json();
    draft = null;
    $('draft').close();
    await loadBooks(id);
  } catch (error) {
    draftError(error.message);
    button.textContent = '入库';
    buttons.forEach(b => { b.disabled = false; });
    drawRows($('draft').querySelector('.draft-list'));
  }
}
$('draft').oncancel = event => { event.preventDefault(); if (!$('draft').querySelector('footer button').disabled) closeDraft(); };

/* 历史记录 */
async function loadHistory() {
  state.history = await get('/api/runs');
  const names = { failed: '失败', cancelled: '已停止', running: '进行中' };
  $('history').replaceChildren(...state.history.map(run => {
    const row = el('li', { className: `row${run.id === state.view?.id ? ' on' : ''}` },
      el('button', { type: 'button', className: 'main', title: run.request, onclick: () => openRun(run.id) },
        run.title || run.request, el('small', {}, [names[run.status], run.created_at.slice(5, 16), run.book_title].filter(Boolean).join('　'))));
    if (run.status !== 'running') row.append(deleteButton('这条记录', async () => {
      await api(`/api/runs/${run.id}`, { method: 'DELETE' });
      state.thread = state.thread.filter(t => t.id !== run.id);
      if (state.view?.id === run.id) state.view = null;
      renderThread(); renderDesk(); await loadHistory();
    }));
    return row;
  }));
}
async function openRun(id) {
  const known = state.thread.find(t => t.id === id);
  if (known) return show(known);
  try {
    const run = turnFrom(await get(`/api/runs/${id}`));
    if (state.busy) state.thread.push(run); else state.thread = [run];
    const book = state.books.find(b => b.id === run.book_id);
    if (book && !state.busy && book.id !== state.book?.id) { state.book = book; state.picked.clear(); renderBooks(); }
    show(run);
  } catch (error) { note(error.message, true); }
}
function turnFrom(run) {
  return { id: run.id, book_id: run.book_id, request: run.request, steps: run.steps, status: run.status, error: run.error,
    kind: run.document?.kind, title: run.document?.title, text: run.document?.markdown ?? '', document_id: run.document?.id, citations: run.citations ?? [] };
}
function show(turn) {
  state.view = turn;
  state.cite = null;
  renderThread();
  renderDesk();
  $('papers').scrollTop = 0;
  loadHistory();
  if (turn.text) go('desk');
}

/* 对话 */
function renderThread() {
  const thread = $('thread');
  const stick = thread.scrollHeight - thread.scrollTop - thread.clientHeight < 80;
  if (!state.thread.length) {
    thread.replaceChildren(el('div', { className: 'intro' },
      el('h2', { textContent: '想备哪一课？' }),
      el('p', { textContent: '说出需求，成果会依据教材生成，并标出每处内容的来源。' }),
      el('ul', {}, ...(state.status?.skills ?? []).map(skill => el('li', {}, el('button', {
        type: 'button', onclick: () => { $('request').value = skill.example; $('request').focus(); },
      }, el('b', { textContent: skill.title }), el('span', { textContent: skill.example })))))));
    return;
  }
  thread.replaceChildren(...state.thread.map(turn => {
    const running = turn.status === 'running';
    const steps = el('ul', { className: 'steps' }, ...turn.steps.map((step, i) => {
      const now = running && i === turn.steps.length - 1;
      return el('li', { className: now ? 'now' : '' }, now ? null : icon('check'),
        el('div', {}, step.title, step.detail ? el('small', { textContent: step.detail }) : null));
    }));
    if (running && !turn.steps.length) steps.append(el('li', { className: 'now' }, el('div', { textContent: '正在理解需求' })));
    const node = el('article', { className: 'turn' }, el('p', { className: 'ask', textContent: turn.request }), steps);
    if (turn.status === 'failed') node.append(el('p', { className: 'fail', role: 'alert' }, icon('alert'), el('span', { textContent: turn.error })));
    if (turn.status === 'cancelled') node.append(el('p', { className: 'stopped', textContent: '已停止，未保存成果。' }));
    if (turn.status === 'done' || running && turn.text) node.append(el('button', {
      type: 'button', className: `result${turn === state.view ? ' on' : ''}`, onclick: () => show(turn),
    }, icon('doc'), running ? '正在生成，查看' : turn.title));
    return node;
  }));
  if (stick) thread.scrollTop = thread.scrollHeight;
}
function setBusy(controller) {
  state.busy = controller;
  $('send').replaceChildren(icon(controller ? 'stop' : 'up'), el('span', { textContent: controller ? '停止' : '发送' }));
  renderScope();
}
async function send() {
  const request = $('request').value.trim();
  if (!request || !state.book || $('send').disabled) return;
  const previous = state.thread.findLast(t => t.status === 'done' && t.book_id === state.book.id);
  const turn = { book_id: state.book.id, request, steps: [], status: 'running', text: '', citations: [] };
  state.thread.push(turn);
  state.view = turn;
  state.cite = null;
  $('request').value = '';
  const controller = new AbortController();
  setBusy(controller);
  renderThread();
  renderDesk();
  $('thread').scrollTop = $('thread').scrollHeight;
  try {
    const response = await api('/api/runs', {
      method: 'POST', signal: controller.signal, headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ book_id: turn.book_id, request, skill: $('skill').value || null, chapter_ids: [...state.picked], previous_id: previous?.id ?? null }),
    });
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value;
      const parts = buffer.split('\n\n');
      buffer = parts.pop();
      for (const part of parts) await handle(turn, JSON.parse(part.slice(6)));
    }
    if (turn.status === 'running') throw new Error('连接中断，成果没有生成完。');
  } catch (error) {
    turn.status = controller.signal.aborted ? 'cancelled' : 'failed';
    turn.error = error.message;
  }
  setBusy(null);
  renderThread();
  if (turn === state.view) renderDesk();
  loadHistory().catch(() => {});
}
async function handle(turn, event) {
  if (event.type === 'start') { turn.id = event.run_id; loadHistory(); }
  else if (event.type === 'skill') turn.kind = event.kind;
  else if (event.type === 'step') { turn.steps.push(event); renderThread(); }
  else if (event.type === 'reset') { turn.text = ''; queueDesk(turn); }
  else if (event.type === 'text') { const first = !turn.text; turn.text += event.text; if (first) renderThread(); queueDesk(turn); }
  else if (event.type === 'error') { turn.status = 'failed'; turn.error = event.message; }
  else if (event.type === 'done') Object.assign(turn, turnFrom(await get(`/api/runs/${event.run_id}`)));
}

/* 成果 */
let queued = 0;
function queueDesk(turn) {
  if (turn !== state.view || queued) return;
  queued = setTimeout(() => {
    queued = 0;
    if (turn !== state.view) return;
    const box = $('papers');
    const stick = box.scrollHeight - box.scrollTop - box.clientHeight < 120;
    renderDesk();
    if (stick) box.scrollTop = box.scrollHeight;
  }, 100);
}
function sheet(markdown, turn) {
  const paper = el('article', { className: `paper ${turn.kind ?? ''}` });
  paper.innerHTML = DOMPurify.sanitize(marked.parse(markdown, { gfm: true }), { FORBID_TAGS: ['img', 'style', 'form', 'input', 'button', 'iframe'], FORBID_ATTR: ['style', 'id', 'class'] });
  const walker = document.createTreeWalker(paper, NodeFilter.SHOW_TEXT);
  const texts = [];
  while (walker.nextNode()) if (!walker.currentNode.parentElement.closest('pre, code') && /\[\d+\]/.test(walker.currentNode.data)) texts.push(walker.currentNode);
  for (const text of texts) text.replaceWith(...text.data.split(/(\[\d+\])/).filter(Boolean).map(part => {
    const num = Number(/^\[(\d+)\]$/.exec(part)?.[1]);
    const found = num && turn.citations.find(c => c.num === num);
    if (!num) return part;
    if (!found) return el('span', { className: 'cite', textContent: num });
    const button = el('button', { type: 'button', className: 'cite', textContent: num, title: found.location, ariaLabel: `出处 ${num}：${found.location}` });
    button.dataset.num = num;
    button.onclick = () => openCite(num);
    return button;
  }));
  return paper;
}
function renderDesk() {
  const turn = state.view;
  const ready = turn?.status === 'done';
  $('desk-bar').hidden = !ready;
  $('source').hidden = true;
  if (ready) {
    $('doc-title').textContent = turn.title;
    const link = (label, query = '') => el('a', { href: `/api/documents/${turn.document_id}/export${query}`, download: '' }, icon('down'), label);
    $('exports').replaceChildren(...(turn.kind === 'exam' ? [link('学生卷 Word', '?answers=false'), link('含答案 Word')] : [link('导出 Word')]));
  }
  if (!turn || !turn.text && turn.status !== 'running') {
    $('papers').replaceChildren(el('div', { className: 'blank' }, el('b', { textContent: '成果会显示在这里' }), '点击黄色编号，可以查看对应的教材原文'));
  } else if (!turn.text) {
    $('papers').replaceChildren(el('div', { className: 'paper skeleton', ariaLabel: '正在准备' }, ...Array.from({ length: 9 }, () => el('i'))));
  } else {
    const [body, key] = turn.kind === 'exam' ? turn.text.split('\n## 参考答案') : [turn.text];
    $('papers').replaceChildren(sheet(body, turn), ...(key ? [sheet(`## 参考答案${key}`, turn)] : []));
  }
}
function openCite(num) {
  const cite = state.view.citations.find(c => c.num === num);
  const same = state.cite === num;
  state.cite = same ? null : num;
  document.querySelectorAll('.cite').forEach(b => b.classList.toggle('on', Number(b.dataset.num) === state.cite));
  $('source').hidden = same;
  if (same) return;
  const close = el('button', { type: 'button', ariaLabel: '关闭出处', onclick: () => openCite(num) }, icon('close'));
  $('source').replaceChildren(el('header', {}, el('h3', { textContent: `出处 ${num}` }), close),
    el('p', { className: 'where', textContent: cite.location }),
    el('p', { className: 'quote' }, el('mark', { textContent: cite.text.replace(/^```.*\n?/gm, '').replace(/^#+\s*/gm, '') })));
  $('source').scrollTop = 0;
}

$('fresh').onclick = () => {
  state.thread = state.thread.filter(t => t.status === 'running');
  state.view = state.thread[0] ?? null;
  renderThread(); renderDesk(); loadHistory(); go('chat');
  $('request').focus();
};
$('composer').onsubmit = event => { event.preventDefault(); state.busy ? state.busy.abort() : send(); };
$('request').onkeydown = event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); if (!state.busy) send(); }
};
document.onkeydown = event => { if (event.key === 'Escape' && state.cite) openCite(state.cite); };
document.querySelectorAll('.tabs button').forEach(b => { b.onclick = () => go(b.dataset.go); });

go('chat');
renderDesk();
try {
  state.status = await get('/api/status');
  $('skill').append(...state.status.skills.map(s => el('option', { value: s.name, textContent: s.title })));
  $('engine').textContent = `${state.status.model || '未配置模型'}，${state.status.vector_store}`;
  if (state.status.missing.length) {
    $('notice').textContent = `还没有配置大模型。请在项目目录的 .env 文件里填写 ${state.status.missing.join('、')}，保存后重新启动。`;
    $('notice').hidden = false;
  }
  await Promise.all([loadBooks(), loadHistory()]);
} catch (error) {
  $('notice').textContent = error.message;
  $('notice').hidden = false;
}

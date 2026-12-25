const $ = id => document.getElementById(id);
const state = { status: null, books: [], book: null, picked: new Set(), history: [], thread: [], view: null, busy: null, cite: null, skill: 'exam' };

/* 文件夹：标签名、可直接点的示例需求、这类成果包含的部分 */
const folders = {
  exam: { name: '试卷', asks: ['第二章出 10 道单选，附解析', '出一份全书测验，5 道单选、3 道多选、2 道简答'], parts: [
    ['单选题', '四个选项，干扰项与正确项同属一类'], ['多选题', '两个及以上正确选项'], ['判断题', '对错数量大致相当'],
    ['简答题', '按教材要点作答'], ['参考答案', '每题附答案、解析和教材出处，可单独导出学生卷']] },
  lecture: { name: '讲义', asks: ['把第一章写成给初学者看的讲义', '用第一章和第二章的内容写一份导论讲义'], parts: [
    ['学习目标与引入', '这一讲要学会什么，从哪里讲起'], ['各节讲解', '先给定义，再解释含义，配教材里的例子'], ['小结与思考题', '只问本讲讲过的内容']] },
  'lesson-plan': { name: '教案', asks: ['为第一章写一课时的教案', '为第二章写两课时的教案，安排一次小组讨论'], parts: [
    ['教学目标', '分知识、能力、素养三方面，写成可以检查的行为'], ['教学重点与难点', '说明重点、难点和处理办法'], ['教学准备与方法', '课前准备和采用的教学方法'],
    ['教学过程', '表格列出环节、时间、教师活动、学生活动和设计意图'], ['板书设计', '用层级列表排出板书'], ['作业与课后反思', '布置作业，反思留给教师填写']] },
  'key-points': { name: '知识点', asks: ['整理全书的重点概念', '列出第三章容易混淆的内容'], parts: [
    ['核心概念', '表格列出名称、含义和重要程度'], ['重要方法与过程', '每条不超过两句话'], ['易混淆内容对比', '相近的概念放在一张表里比较']] },
  reorganize: { name: '重排教材', asks: ['把全书按由易到难重新组织', '把前两章改成问题驱动的顺序'], parts: [
    ['新的各节', '按新主线合并不同章节的内容，不改变教材的定义和结论'], ['新旧对照表', '每一节对应教材原来的哪一章']] },
  qa: { name: '问答', asks: ['第二章主要讲了什么？', '第一章有哪些重要概念？'], parts: [
    ['结论', '先直接回答问题'], ['解释', '每个关键说法都标出教材出处'], ['没有讲到时', '教材里找不到就直接说明，不自行补充']] },
};
const label = name => folders[name]?.name ?? state.status?.skills.find(s => s.name === name)?.title ?? '成果';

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
  document.querySelectorAll('.switch button').forEach(b => b.setAttribute('aria-pressed', b.dataset.go === tab));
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
  if (text && !$('draft').open) $('shelf').showPopover();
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
  renderBooks();
  if (!state.busy) openFolder(state.skill);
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
  $('book-name').textContent = state.book?.title ?? '添加教材';
  renderScope();
}
function renderScope() {
  const chapters = state.book?.chapters.filter(c => state.picked.has(c.id)) ?? [];
  $('scope').textContent = !state.book ? '先添加一本教材'
    : chapters.length ? `范围：${chapters.map(c => c.title).join('、')}` : '范围：由需求决定，点此指定章节';
  $('scope').title = $('scope').textContent;
  $('send').disabled = !state.busy && (!state.book || state.status?.missing.length > 0);
}
async function addBook(path, options, name, button) {
  button.disabled = $('upload').disabled = true;
  note(`正在入库「${name}」，教材较大时需要一两分钟…`);
  try {
    const { id } = await (await api(path, options)).json();
    note('');
    $('shelf').hidePopover();
    await loadBooks(id);
    openFolder(state.skill);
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
    if (!state.busy) openFolder(state.skill);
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
      el('button', { type: 'button', className: 'main', title: run.request, onclick: () => { $('past').hidePopover(); openRun(run.id); } },
        el('span', { className: 'tag', textContent: run.skill ? label(run.skill) : '未分类' }), el('b', { textContent: run.title || run.request }), el('small', {}, [names[run.status], run.created_at.slice(5, 16), run.book_title].filter(Boolean).join('　'))));
    row.querySelector('.tag').dataset.skill = run.skill;
    if (run.status !== 'running') row.append(deleteButton('这条记录', async () => {
      await api(`/api/runs/${run.id}`, { method: 'DELETE' });
      state.thread = state.thread.filter(t => t.id !== run.id);
      const open = state.view?.id === run.id;
      await loadHistory();
      if (open) await openFolder(state.skill); else renderThread();
    }));
    return row;
  }));
  if (!state.history.length) $('history').append(el('li', { className: 'none', textContent: '生成过的成果会保存在这里。' }));
  renderTabs();
}
async function openRun(id, folder) {
  const known = state.thread.find(t => t.id === id);
  if (known) return show(known);
  try {
    const run = turnFrom(await get(`/api/runs/${id}`));
    if (folder && folder !== state.skill) return;
    if (state.busy) state.thread.push(run); else state.thread = [run];
    const book = state.books.find(b => b.id === run.book_id);
    if (book && !state.busy && book.id !== state.book?.id) { state.book = book; state.picked.clear(); renderBooks(); }
    show(run);
  } catch (error) { note(error.message, true); }
}
function turnFrom(run) {
  return { id: run.id, skill: run.skill, book_id: run.book_id, request: run.request, steps: run.steps, status: run.status, error: run.error,
    kind: run.document?.kind, title: run.document?.title, text: run.document?.markdown ?? '', document_id: run.document?.id, citations: run.citations ?? [] };
}
function show(turn) {
  state.view = turn;
  state.cite = null;
  if (turn?.skill) state.skill = turn.skill;
  renderThread();
  renderDesk();
  slideIn();
  markHistory();
  if (turn?.text) go('desk');
}
function markHistory() {
  [...$('history').querySelectorAll('.row')].forEach((row, i) => row.classList.toggle('on', state.history[i].id === state.view?.id));
}
function slideIn() {
  const box = $('papers');
  box.scrollTop = 0;
  box.classList.remove('enter');
  void box.offsetWidth;
  box.classList.add('enter');
}
/* 打开一只文件夹：有成果就显示最近一份，没有就说明能得到什么 */
async function openFolder(name) {
  state.skill = name;
  renderTabs();
  const live = state.thread.find(t => t.status === 'running' && t.skill === name);
  const last = state.history.find(r => r.skill === name && r.status === 'done' && r.book_id === state.book?.id);
  if (live) return show(live);
  if (last) return openRun(last.id, name);
  if (!state.busy) state.thread = [];
  show(null);
}
function renderTabs() {
  document.body.dataset.skill = state.skill;
  const names = [...Object.keys(folders), ...(state.status?.skills ?? []).map(s => s.name).filter(n => !folders[n])];
  if ($('tabs').children.length !== names.length) {
    $('tabs').replaceChildren(...names.map(name => {
      const tab = el('button', { type: 'button', role: 'tab', id: `tab-${name}`, onclick: () => openFolder(name) });
      tab.dataset.skill = name;
      tab.setAttribute('aria-controls', 'folder');
      return tab;
    }));
  }
  for (const tab of $('tabs').children) {
    const on = tab.dataset.skill === state.skill;
    const count = state.history.filter(r => r.skill === tab.dataset.skill && r.status === 'done' && r.book_id === state.book?.id).length;
    tab.setAttribute('aria-selected', on);
    tab.tabIndex = on ? 0 : -1;
    tab.replaceChildren(label(tab.dataset.skill), ...(count ? [el('small', { textContent: count, title: `已有 ${count} 份` })] : []));
  }
  $('folder').setAttribute('aria-labelledby', `tab-${state.skill}`);
}
$('tabs').onkeydown = event => {
  const move = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
  if (!move) return;
  const tabs = [...$('tabs').children];
  const next = tabs[(tabs.indexOf(document.activeElement) + move + tabs.length) % tabs.length];
  next.focus();
  next.click();
};

/* 对话 */
function renderThread() {
  const thread = $('thread');
  const stick = thread.scrollHeight - thread.scrollTop - thread.clientHeight < 80;
  if (!state.thread.length) {
    const skill = state.status?.skills.find(s => s.name === state.skill);
    thread.replaceChildren(el('div', { className: 'intro' },
      el('h2', { textContent: '想备哪一课？' }),
      el('p', { textContent: '用一句话说明需求。成果依据教材生成，每处内容都标出来源。' }),
      ...(skill && state.book ? [el('h3', { textContent: '可以这样说' }), ...(folders[state.skill]?.asks ?? [skill.example]).map(text =>
        el('button', { type: 'button', className: 'example', onclick: () => fill(text) }, text))] : [])));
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
    if (turn.skill) node.dataset.skill = turn.skill;
    if (turn.status === 'failed') node.append(el('p', { className: 'fail', role: 'alert' }, icon('alert'), el('span', { textContent: turn.error })));
    if (turn.status === 'cancelled') node.append(el('p', { className: 'stopped', textContent: '已停止，未保存成果。' }));
    if (turn.status === 'done' || running && turn.text) node.append(el('button', {
      type: 'button', className: `result${turn === state.view ? ' on' : ''}`, onclick: () => show(turn),
    }, icon('doc'), running ? '正在生成，查看' : turn.title));
    return node;
  }));
  if (stick) thread.scrollTop = thread.scrollHeight;
}
const useExample = () => fill(state.status.skills.find(s => s.name === state.skill).example);
function fill(text) {
  $('request').value = text;
  document.body.classList.remove('wide');
  go('chat');
  $('request').focus();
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
  const turn = { book_id: state.book.id, skill: $('skill').value || null, request, steps: [], status: 'running', text: '', citations: [] };
  state.thread.push(turn);
  state.view = turn;
  state.cite = null;
  if (turn.skill) state.skill = turn.skill;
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
  loadHistory().then(markHistory).catch(() => {});
}
async function handle(turn, event) {
  if (event.type === 'start') { turn.id = event.run_id; loadHistory(); }
  else if (event.type === 'skill') {
    turn.kind = event.kind;
    turn.skill = event.name;
    if (turn === state.view) { state.skill = event.name; renderDesk(); slideIn(); }
  }
  else if (event.type === 'step') { turn.steps.push(event); renderThread(); if (turn === state.view) renderHead(); }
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
  const head = paper.querySelector('h1');
  if (head) head.remove();
  for (const table of paper.querySelectorAll('table')) {
    const box = el('div', { className: 'table', tabIndex: 0, role: 'group', ariaLabel: '表格' });
    table.replaceWith(box);
    box.append(table);
  }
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
  /* 编号后面的标点不单独换到下一行 */
  for (const cite of paper.querySelectorAll('.cite')) {
    const mark = cite.nextSibling?.nodeType === 3 && /^[，。；：、！？）」』,.;:)]+/.exec(cite.nextSibling.data)?.[0];
    if (!mark) continue;
    cite.nextSibling.data = cite.nextSibling.data.slice(mark.length);
    const pair = el('span', { className: 'pair' });
    cite.replaceWith(pair);
    pair.append(cite, mark);
  }
  return paper;
}
/* 试卷正文不含出处（学生卷要干净），预览时把答案里的编号标到对应题目后面 */
function markQuestions(paper, key) {
  const numberOf = node => node.tagName === 'P' && /^(\d+)\.$/.exec(node.firstElementChild?.tagName === 'STRONG' ? node.firstElementChild.textContent.trim() : '')?.[1];
  const found = {};
  let now = null;
  for (const node of key.children) {
    if (/^H\d$/.test(node.tagName)) now = null;
    now = numberOf(node) || now;
    if (now) (found[now] ??= new Set(), node.querySelectorAll('button.cite').forEach(b => found[now].add(Number(b.dataset.num))));
  }
  for (const node of paper.children) for (const num of found[numberOf(node)] ?? []) {
    const from = key.querySelector(`.cite[data-num="${num}"]`);
    const chip = from.cloneNode(true);
    chip.onclick = () => openCite(num);
    node.append(chip);
  }
}
function renderHead() {
  const turn = state.view;
  const running = turn?.status === 'running';
  $('doc-title').textContent = running ? `正在生成${turn.skill ? label(turn.skill) : ''}` : turn?.status === 'done' ? turn.title : label(state.skill);
  $('doc-now').textContent = running ? turn.steps.at(-1)?.title ?? '正在理解需求' : '';
}
function renderDesk() {
  const turn = state.view;
  const done = turn?.status === 'done';
  renderTabs();
  renderHead();
  const link = (text, query = '') => el('a', { className: 'export', href: `/api/documents/${turn.document_id}/export${query}`, download: '' }, icon('down'), text);
  const wide = document.body.classList.contains('wide');
  $('exports').replaceChildren(
    el('button', { type: 'button', className: 'ghost widen', onclick: () => { document.body.classList.toggle('wide'); renderDesk(); } }, icon('wide'), wide ? '显示需求' : '只看成果'),
    ...(done && turn.citations.length ? [el('button', { type: 'button', className: 'ghost src-btn', onclick: () => $('folder').classList.contains('show-src') ? closeSources() : $('folder').classList.add('show-src') }, `出处 ${turn.citations.length}`)] : []),
    ...(!done ? [] : turn.kind === 'exam' ? [link('学生卷 Word', '?answers=false'), link('含答案 Word')] : [link('导出 Word')]));
  if (turn?.text && (done || turn.status === 'running')) {
    const [body, key] = turn.kind === 'exam' ? turn.text.split('\n## 参考答案') : [turn.text];
    const sheets = [sheet(body, turn), ...(key ? [sheet(`## 参考答案${key}`, turn)] : [])];
    if (key) markQuestions(...sheets);
    $('papers').replaceChildren(...sheets);
  } else if (turn?.status === 'running') {
    $('papers').replaceChildren(el('div', { className: 'paper skeleton', ariaLabel: '正在准备' }, ...Array.from({ length: 12 }, () => el('i'))));
  } else $('papers').replaceChildren(guide(turn));
  renderSources();
}
/* 没有成果时，白纸上写清这类成果包含什么 */
function guide(turn) {
  const skill = state.status?.skills.find(s => s.name === state.skill);
  const failed = turn?.status === 'failed' ? '这次没有生成成功' : turn?.status === 'cancelled' ? '这次生成已停止' : '';
  const paper = el('div', { className: 'paper guide' }, el('h2', { textContent: failed || `生成一份${label(state.skill)}` }),
    el('p', { textContent: failed ? `${turn.status === 'failed' ? '原因写在需求栏里。' : ''}没有保存成果，可以直接重发，也可以改一改再发。` : skill?.description ?? '' }));
  if (!state.books.length) {
    const sample = el('button', { type: 'button', className: 'send', textContent: '载入示例教材' });
    sample.onclick = () => addBook('/api/books/sample', { method: 'POST' }, '示例教材', sample);
    paper.append(el('p', { className: 'start' }, sample, '先有一本教材才能生成。可以上传自己的，也可以用示例试一试。'));
  } else if (failed) paper.append(el('p', { className: 'start' }, el('button', { type: 'button', className: 'send', onclick: () => fill(turn.request) }, '填回这条需求'), turn.request));
  else if (skill) paper.append(el('p', { className: 'start' }, el('button', { type: 'button', className: 'send', onclick: useExample }, '填入示例需求'), skill.example));
  const parts = folders[state.skill]?.parts ?? [];
  if (parts.length) paper.append(el('h3', { textContent: '会包含这些部分' }), el('dl', { className: 'parts' }, ...parts.flatMap(([name, what]) => [el('dt', { textContent: name }), el('dd', { textContent: what })])));
  return paper;
}
function renderSources() {
  const turn = state.view;
  const list = turn?.status === 'done' ? turn.citations : [];
  $('folder').classList.remove('show-src');
  $('folder').classList.toggle('no-src', !list.length);
  $('sources').replaceChildren(
    el('div', { className: 'src-head' }, el('h3', { textContent: `教材出处${list.length ? ` ${list.length} 处` : ''}` }),
      el('button', { type: 'button', className: 'ghost src-close', ariaLabel: '收起出处', onclick: closeSources }, icon('close'))),
    el('ol', {}, ...list.map(cite => {
      const text = cite.text.replace(/^```.*\n?/gm, '').replace(/^#+\s*/gm, '').replace(/\*\*/g, '').replace(/\n\s*\n/g, '\n').trim();
      const place = cite.location.replace(`《${state.books.find(b => b.id === turn.book_id)?.title}》`, '').replace(/第 (\d+) 页/, '第\u00a0$1\u00a0页');
      const first = text.split('\n', 1)[0];
      const item = el('li', {}, el('button', { type: 'button', onclick: () => openCite(cite.num, true) },
        el('span', { className: 'num', textContent: cite.num }), el('b', { textContent: place })),
        el('p', { className: 'quote' }, first && place.includes(first) && text !== first ? text.slice(first.length).trim() : text));
      item.dataset.num = cite.num;
      item.firstChild.setAttribute('aria-expanded', false);
      return item;
    })));
  $('sources').scrollTop = 0;
}
function closeSources() {
  if (state.cite != null) openCite(state.cite);
  $('folder').classList.remove('show-src');
}
function openCite(num, fromList = false) {
  state.cite = state.cite === num ? null : num;
  document.querySelectorAll('.cite').forEach(b => b.classList.toggle('on', Number(b.dataset.num) === state.cite));
  for (const item of $('sources').querySelectorAll('li')) {
    const on = Number(item.dataset.num) === state.cite;
    item.classList.toggle('on', on);
    item.firstChild.setAttribute('aria-expanded', on);
  }
  if (state.cite == null) return;
  const behavior = matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
  if (fromList) $('papers').querySelector(`.cite[data-num="${num}"]`)?.scrollIntoView({ behavior, block: 'center' });
  else {
    $('folder').classList.add('show-src');
    $('sources').querySelector('.on').scrollIntoView({ behavior, block: 'start' });
  }
}

$('fresh').onclick = () => {
  state.thread = state.thread.filter(t => t.status === 'running');
  state.view = state.thread[0] ?? null;
  document.body.classList.remove('wide');
  show(state.view); go('chat');
  $('request').focus();
};
$('composer').onsubmit = event => { event.preventDefault(); state.busy ? state.busy.abort() : send(); };
$('request').onkeydown = event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); if (!state.busy) send(); }
};
document.onkeydown = event => { if (event.key === 'Escape' && state.cite != null && !$('draft').open) closeSources(); };
document.querySelectorAll('.switch button').forEach(b => { b.onclick = () => go(b.dataset.go); });

/* 弹出面板贴着各自的按钮 */
for (const [pop, button] of [['shelf', 'book-btn'], ['past', 'past-btn']]) {
  $(pop).addEventListener('beforetoggle', event => {
    if (event.newState !== 'open') return;
    const box = $(button).getBoundingClientRect();
    const width = Math.min(400, innerWidth - 24);
    $(pop).style.width = `${width}px`;
    $(pop).style.left = `${Math.max(12, Math.min(box.left, innerWidth - width - 12))}px`;
    $(pop).style.top = `${box.bottom + 8}px`;
  });
}

go('desk');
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
  const ready = state.history.filter(r => r.status === 'done' && r.book_id === state.book?.id);
  const last = ready.find(r => r.skill !== 'qa') ?? ready[0];
  await openFolder(last?.skill ?? 'exam');
} catch (error) {
  $('notice').textContent = error.message;
  $('notice').hidden = false;
}

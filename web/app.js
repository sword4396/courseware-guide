/* 交互逻辑全在这里。index.html 只留页面结构。 */
const $ = s => document.querySelector(s);
const views = { upload: $('#viewUpload'), loading: $('#viewLoading'),
                result: $('#viewResult'), error: $('#viewError'),
                history: $('#viewHistory'), about: $('#viewAbout') };
const body = document.body;

function show(name){
  for (const [k, el] of Object.entries(views)) el.hidden = (k !== name);
  $('#resetBtn').hidden = (name !== 'result');
  $('#resultTab').hidden = !lastData;
  document.querySelectorAll('.tab').forEach(t =>
    t.classList.toggle('on', t.dataset.view === name));
  const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  window.scrollTo({ top: 0, behavior: calm ? 'auto' : 'smooth' });
  if (name === 'history') renderHistory();
}

$('#tabs').addEventListener('click', e => {
  const b = e.target.closest('.tab');
  if (b) show(b.dataset.view);
});

/* ---------- 历史记录（只存浏览器本地） ---------- */
const HKEY = 'guide-history';

function getHistory(){
  try { return JSON.parse(localStorage.getItem(HKEY) || '[]'); } catch(e){ return []; }
}

function saveHistory(entry){
  const list = getHistory().filter(x => x.key !== entry.key);
  list.unshift(entry);
  try { localStorage.setItem(HKEY, JSON.stringify(list.slice(0, 12))); } catch(e){}
}

function renderHistory(){
  const box = $('#historyList');
  const list = getHistory();
  if (!list.length) {
    box.innerHTML = (typeof OFFLINE !== 'undefined' && OFFLINE)
      ? '<div class="hist-empty">在线预览没有历史记录。本地运行（run.cmd）时，处理过的课件会留在这里。</div>'
      : '<div class="hist-empty">还没有记录。传一份课件，这里就会留下它。</div>';
    return;
  }
  box.innerHTML = list.map(h => `
    <button class="hist-card" data-key="${esc(h.key)}">
      <div class="hist-main">
        <p class="hist-name">${esc(h.course)}</p>
        <p class="hist-meta">${safeCount(h.pages)} 页 · ${safeCount(h.sections)} 节 · ${safeCount(h.kp)} 条要点 · ${esc(h.when)}</p>
      </div>
      <span class="hist-go">›</span>
    </button>`).join('');
}

$('#historyList').addEventListener('click', async e => {
  const card = e.target.closest('[data-key]');
  if (!card) return;
  try {
    const res = await fetch('/api/deck?key=' + encodeURIComponent(card.dataset.key));
    const j = await res.json();
    if (!j.ok) { alert(j.error || '打不开了'); return; }
    render(j.data);
    show('result');
  } catch (err) {
    alert('读取失败：' + err.message);
  }
});

function esc(s){
  // 五个字符都转：课件里的文字是不可信输入，进 innerHTML 前必须过一遍
  return String(s).replace(/[&<>"']/g,
    c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function safeCount(v){
  const n = Number(v);
  return Number.isFinite(n) && n >= 0 ? Math.round(n) : 0;
}
function clip(s, n){
  if (s.length <= n) return s;
  const head = s.slice(0, n);
  // 优先断在句号/问号/分号，其次逗号，实在没有才硬切
  let cut = Math.max(head.lastIndexOf("。"), head.lastIndexOf("！"), head.lastIndexOf("？"));
  if (cut < n * 0.5) cut = Math.max(cut, head.lastIndexOf("；"), head.lastIndexOf("，"));
  if (cut < n * 0.5) cut = n - 1;
  return head.slice(0, cut + 1).replace(/[，,；;]$/, "") + "…";
}

/* ---------- 档位 ---------- */
const seg = $('#seg');
function setTier(t){
  t = ['0', '1', '2'].includes(String(t)) ? String(t) : '1';
  body.dataset.tier = t;
  seg.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.tier === t));
  try { localStorage.setItem('guide-tier', t); } catch(e){}
}
seg.addEventListener('click', e => {
  const b = e.target.closest('button');
  if (b) setTier(b.dataset.tier);
});
let startTier = new URLSearchParams(location.search).get('tier') || '0';
try { startTier = new URLSearchParams(location.search).get('tier') || localStorage.getItem('guide-tier') || '1'; } catch(e){}
setTier(startTier);

/* 直接双击 html 打开时没有后端，先说清楚 */
if (location.protocol === 'file:') {
  const hint = document.querySelector('.drop-sub');
  if (hint) {
    hint.innerHTML = '这个页面需要本地服务才能上传。关掉它，双击 <b>run.cmd</b>，浏览器会自动打开。';
    hint.style.color = '#a33a2a';
  }
}

/* ---------- 上传 ---------- */
const drop = $('#drop');
let overCount = 0;
document.addEventListener('dragenter', e => {
  e.preventDefault(); overCount++; drop.classList.add('over');
});
document.addEventListener('dragleave', () => {
  overCount = Math.max(0, overCount - 1);
  if (!overCount) drop.classList.remove('over');
});
document.addEventListener('dragover', e => e.preventDefault());
document.addEventListener('drop', e => {
  e.preventDefault(); overCount = 0; drop.classList.remove('over');
  const files = e.dataTransfer.files;
  if (files && files.length) analyzeMany(files);
});
$('#file').addEventListener('change', e => {
  const files = e.target.files;
  if (files && files.length) analyzeMany(files);
  // 清掉选择值：同一份文件再拖一次也要能重新解析
  e.target.value = '';
});

/* 一次请求：把文件发给本地服务，拿回结构化结果 */
async function runOne(file){
  const t0 = performance.now();
  // 在线版没有本地服务：直接在浏览器里解 pptx
  if (typeof OFFLINE !== 'undefined' && OFFLINE && window.webAnalyze) {
    const data = await window.webAnalyze(file);
    data.ms = Math.round(performance.now() - t0);
    return data;
  }
  const res = await fetch('/api/analyze', {
    method: 'POST',
    headers: { 'X-Filename': encodeURIComponent(file.name || '') },
    body: file,
  });
  const data = await res.json();
  if (!data.ok) throw new Error(data.error || '解析失败');
  data.ms = Math.round(performance.now() - t0);
  return data;
}

function remember(data){
  if (!data.key) return;
  saveHistory({
    key: data.key,
    course: data.course,
    pages: data.stats.pages,
    sections: data.stats.sections,
    kp: data.stats.kp,
    when: new Date().toLocaleString('zh-CN',
      { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }),
  });
}

async function analyze(file){
  const name = file.name || '';
  const offline = (typeof OFFLINE !== 'undefined' && OFFLINE);
  if (offline && !/\.pptx$/i.test(name)) {
    showError('网页版只认 .pptx（.ppt 和 .pdf 需要在本地运行，见 README）。');
    return;
  }
  if (!offline && !/\.(pptx|ppt|pdf)$/i.test(name)) {
    showError('只支持 .ppt / .pptx / .pdf，这个文件是「' + (name.split('.').pop() || '未知') + '」。');
    return;
  }
  $('#loadingName').textContent = name;
  $('#loadingHint').textContent = /\.pdf$/i.test(name)
    ? 'PDF 要一页页渲染成图，大约 20 秒，别关窗口'
    : '正在整理，可能需要一点时间';
  show('loading');
  try {
    const data = await runOne(file);
    render(data);
    show('result');
    remember(data);
    if (data.web) {
      const note = $('#note');
      note.hidden = false;
      note.textContent = '网页版：只有文字、章节和要点，没有原页图（浏览器渲染不了 PPT）。'
        + '装 Python 在本地跑，每条都能点开原页核对。';
    }
  } catch (err) {
    showError(err.message && err.message !== 'Failed to fetch'
      ? err.message
      : '本地服务断开了。双击项目里的 run.cmd 重新启动，再刷新这一页就好。');
  }
}

/* 一次拖好几份：逐份处理，最后一份出结果，全部进历史 */
let busy = false;
async function analyzeMany(files){
  const offline = (typeof OFFLINE !== 'undefined' && OFFLINE);
  const all = [...files];
  const ok = all.filter(f => (offline ? /\.pptx$/i : /\.(pptx|ppt|pdf)$/i).test(f.name || ''));
  const skipped = all.length - ok.length;
  if (!ok.length) {
    showError(offline
      ? '在线版只认 .pptx（.ppt 和 .pdf 需要在本地运行，见 README）。'
      : '拖进来的文件里没有 .ppt / .pptx / .pdf。');
    return;
  }
  // 两份文件同时解析会争用界面和解压额度；上一份结束前直接拒绝下一次
  if (busy) {
    showError('正在处理上一份，请等它完成后再拖。');
    return;
  }

  busy = true;
  try {
    if (ok.length === 1) {
      await analyze(ok[0]);
      if (skipped && !$('#viewResult').hidden) {
        $('#note').hidden = false;
        $('#note').textContent = `另有 ${skipped} 个不支持的格式已跳过。`;
      }
      return;
    }

    let last = null, done = 0, failed = 0;
    for (let i = 0; i < ok.length; i++) {
      $('#loadingName').textContent = `${ok[i].name}（${i + 1} / ${ok.length}）`;
      $('#loadingHint').textContent = '一份一份来，全部处理完会显示最后一份';
      show('loading');
      try {
        const data = await runOne(ok[i]);
        remember(data);
        last = data;
        done++;
      } catch (e) {
        failed++;
      }
    }
    if (last) {
      render(last);
      show('result');
      const notes = [];
      if (failed) notes.push(`成功 ${done} 份，失败 ${failed} 份；失败的通常是扫描版或文件损坏。`);
      if (skipped) notes.push(`另有 ${skipped} 个不支持的格式已跳过。`);
      if (notes.length) {
        $('#note').hidden = false;
        $('#note').textContent = '批量处理完成：' + notes.join(' ');
      }
    } else {
      showError('这几份都没读出来。');
    }
  } finally {
    busy = false;
  }
}

function showError(msg){
  $('#errMsg').textContent = msg;
  show('error');
}

/* ---------- 渲染 ---------- */
/* 依据标签：内部叫法翻成人话，没意义的直接不显示 */
function whyLabel(w){
  if (w === '完整句' || w === '小结页') return '';
  if (/^“.+”$/.test(w)) return '';          // 单纯的关键词命中，不用给用户看
  if (w === '定义句') return '定义';
  if (w === '术语释义') return '释义';
  if (w === '无强调信号，取最长句') return '补充';
  if (w === '字号大') return '大字';
  if (w === '强调语气') return '强调';
  const m = w.match(/^术语“(.+)”$/);
  if (m) return '涉及「' + m[1] + '」';
  return w;
}

/* 搜索命中高亮：只标第一处，够用 */
function hl(text, q){
  const safe = esc(text);
  if (!q) return safe;
  const qq = esc(q.trim());
  if (!qq) return safe;
  // 英文不区分大小写；中文不受影响
  const i = safe.toLowerCase().indexOf(qq.toLowerCase());
  if (i < 0) return safe;
  return safe.slice(0, i) + '<mark>' + safe.slice(i, i + qq.length) +
         '</mark>' + safe.slice(i + qq.length);
}

function sectionHTML(s){
  const cnNum = s.num && /^[一二三四五六七八九十]+$/.test(s.num);
  const num = (s.num && !cnNum) ? `<span class="sec-num">${esc(s.num)}</span>` : '';
  const title = cnNum ? `${esc(s.num)}、${esc(s.title)}` : esc(s.title);
  const range = s.from === s.to ? `P${s.from}` : `P${s.from}–${s.to}`;

  const hasKp = s.kps.length > 0;
  // 没单独存每节图片时（示例数据为了省体积会这样），按页范围从整份里取
  const secImgs = (s.imgs && s.imgs.length)
    ? s.imgs
    : deck.filter(d => d.page >= s.from && d.page <= s.to);
  const pageCount = secImgs.length;

  let head = '';
  if (hasKp) {
    head = '<ul class="kp">' + s.kps.map(k => {
      const reasons = k.why.map(whyLabel).filter(Boolean).slice(0, 2);
      // 只剩"补充"这一条依据时，等于没有依据，不如不显示
      const showWhy = !(reasons.length === 1 && reasons[0] === '补充');
      const why = showWhy
        ? `<p class="why lvl-1">${reasons.map(esc).join(' · ')}</p>` : '';
      const exam = k.exam ? `<span class="exam">真题命中 ${k.exam}</span>` : '';
      const pageEl = secImgs.length
        ? `<button class="page" data-page="${k.page}" title="看原页">P${k.page}</button>`
        : `<span class="page">P${k.page}</span>`;
      return `<li><i class="dot" aria-hidden="true"></i><div class="kp-body"><p class="kp-text">${hl(clip(k.text, 108), Q)}${exam}</p>${why}</div>`
           + `${pageEl}</li>`;
    }).join('') + '</ul>';
  } else if (pageCount) {
    head = `<p class="lead-note">本节 ${s.from}–${s.to} 共 ${pageCount} 页，主要是推导，没有成句的重点。` +
           `<button class="linkbtn" data-page="${s.from}">打开原页</button></p>`;
  } else {
    const nLines = (s.lines || []).length;
    head = '<p class="empty">这一节没有成句的文字——公式和图都在原页上。'
      + (nLines ? `（有 ${nLines} 段公式碎片，切「详细」能看）` : '')
      + '</p>';
  }

  const exRow = (s.examples && s.examples.length)
    ? `<div class="ex-row"><span class="ex-tag">例题</span>` +
      s.examples.map(e => secImgs.length
        ? `<button class="ex" data-page="${e.page}" title="看原页">${esc(e.label)}<em>P${e.page}</em></button>`
        : `<span class="ex">${esc(e.label)}<em>P${e.page}</em></span>`).join('') +
      `</div>`
    : '';

  const strip = pageCount
    ? `<div class="strip-wrap lvl-2"><div class="strip">` +
      secImgs.map(i =>
        `<button class="strip-item" data-page="${i.page}" title="P${i.page}">` +
        `<img src="${esc(i.src)}" alt="P${i.page}" loading="lazy"><span>P${i.page}</span></button>`
      ).join('') + `</div></div>`
    : '';

  // 同一页的公式行合成一组，页码只标一次，行与行连起来读
  const groups = [];
  for (const l of s.lines) {
    const g = groups[groups.length - 1];
    if (g && g.page === l.page) g.items.push(l.text);
    else groups.push({ page: l.page, items: [l.text] });
  }
  const frag = s.lines.length
    ? `<div class="lineblock lvl-2"><p class="linehead">公式和推导的原始摘录（被文本框切碎，仅供参考）</p>` +
      groups.map(g =>
        `<div class="ln"><span class="page">P${g.page}</span>` +
        `<span>${g.items.map(t => hl(t, Q)).join(' ')}</span></div>`).join('') +
      '</div>'
    : '';

  // 原文由原页图承载，「本节涉及」与顶部核心概念重复：两者都不再重复输出。
  return `<section class="sec">
    <div class="sec-head">
      <div class="sec-title">${num}<h2>${title}</h2></div>
      <div class="sec-meta">
        <button class="donebtn${isDone(s) ? ' on' : ''}" data-done="${esc(doneKey(s))}">${isDone(s) ? '✓ 已复习' : '标记已复习'}</button>
        <span class="range">${range}</span>
      </div>
    </div>
    ${exRow}${head}${strip}${frag}
  </section>`;
}

function render(data){
  lastData = data;
  Q = '';
  const qEl = $('#q');
  if (qEl) qEl.value = '';
  if ($('#qcount')) $('#qcount').textContent = '';
  const st = data.stats;
  deck = data.imgs || [];
  deckKey = data.key || '';
  $('#paperBtn').hidden = !deckKey || OFFLINE;   // 在线版没有本地服务，永远不显示
  $('#note').hidden = true;
  $('#course').textContent = data.course;

  const terms = data.terms || [];
  $('#terms').hidden = !terms.length;
  $('#terms').innerHTML = terms.length
    ? `<span class="label">核心概念</span>` +
      terms.map(t => `<button class="term" data-term="${esc(t.word)}">${esc(t.word)}<b>${t.pages}</b></button>`).join('')
    : '';

  const sectionTotal = data.sections.length;
  const kpTotal = data.sections.reduce((n, s) => n + (s.kps || []).length, 0);
  const lineTotal = data.sections.reduce((n, s) => n + (s.lines || []).length, 0);
  const chips = [
    { t: `${st.pages} 页` },
    { t: `${sectionTotal} 节` },
    { t: `${kpTotal} 条要点` },
    { t: `${lineTotal} 行公式` },
  ];
  if (st.ocr) chips.push({ t: `${st.ocr} 页 OCR`, hi: true });
  if (data.exam && data.exam.pages) chips.push({ t: `真题命中 ${data.exam.pages} 页`, hi: true });
  // 毫秒数太小就没意义（局域网 2 秒也显示成 0.0 秒），小于 5 毫秒的不显示
  if (data.ms && data.ms >= 50) {
    // 不到 1 秒就按毫秒说，别显示成"0.0 秒"
    chips.push({ t: data.ms < 1000 ? `${data.ms} 毫秒` : `${(data.ms / 1000).toFixed(1)} 秒` });
  }
  $('#chips').innerHTML = chips
    .map(c => `<span class="chip${c.hi ? ' hi' : ''}">${esc(c.t)}</span>`).join('');

  paintSections();
  setTier(body.dataset.tier || '0');

  // 支持 ?q=关键词 直接带着搜索词打开
  const iq = new URLSearchParams(location.search).get('q');
  if (iq) { Q = iq; $('#q').value = iq; paintSections(); }
}

/* ---------- 搜索 ---------- */
let lastData = null;
let Q = '';

function filterSections(secs, q){
  if (!q) return { list: secs, hits: 0 };
  const needle = q.toLowerCase();
  let hits = 0;
  const list = [];
  for (const s of secs) {
    const kps = s.kps.filter(k => k.text.toLowerCase().includes(needle));
    const lines = (s.lines || []).filter(l => l.text.toLowerCase().includes(needle));
    const examples = (s.examples || []).filter(e => e.label.toLowerCase().includes(needle));
    const titleHit = `${s.num || ''} ${s.title || ''}`.toLowerCase().includes(needle);
    if (!kps.length && !lines.length && !examples.length && !titleHit) continue;
    hits += kps.length + lines.length + examples.length + (titleHit ? 1 : 0);
    list.push({ ...s, kps, lines, examples });
  }
  return { list, hits };
}

function paintSections(){
  if (!lastData) return;
  const q = Q.trim();
  const { list, hits } = filterSections(lastData.sections, q);
  $('#sections').innerHTML = list.length
    ? list.map(sectionHTML).join('')
    : (q ? '<p class="no-results">没有匹配的章节、要点、例题或公式</p>' : '');
  buildToc(list);

  const badge = $('#qcount');
  if (badge) {
    badge.textContent = !q ? '' : (list.length ? `找到 ${hits} 条` : '没有匹配');
    badge.classList.toggle('is-empty', !!(q && !list.length));
  }
}

$('#q').addEventListener('input', e => {
  Q = e.target.value;
  paintSections();
});

/* ---------- 目录 / 滚动高亮 / 进度 ---------- */
function buildToc(secs){
  $('#tocbar').hidden = !secs.length;
  $('#tocIn').innerHTML = secs.map((s, i) => {
    const label = (s.num ? s.num + ' ' : '') + s.title;
    return `<button class="tocchip${isDone(s) ? ' done' : ''}" data-toc="${i}">${esc(label.slice(0, 16))}</button>`;
  }).join('');
}

$('#tocIn').addEventListener('click', e => {
  const b = e.target.closest('[data-toc]');
  if (!b) return;
  const el = document.querySelectorAll('#sections .sec')[Number(b.dataset.toc)];
  if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
});

let tocTicking = false;
function onScroll(){
  if (tocTicking) return;
  tocTicking = true;
  requestAnimationFrame(() => {
    tocTicking = false;
    const secs = document.querySelectorAll('#sections .sec');
    let idx = 0;
    secs.forEach((s, i) => { if (s.getBoundingClientRect().top <= 150) idx = i; });
    document.querySelectorAll('.tocchip').forEach((c, i) => c.classList.toggle('on', i === idx));
    const h = document.documentElement;
    const p = h.scrollTop / Math.max(1, h.scrollHeight - h.clientHeight);
    $('#progress').style.width = Math.min(100, p * 100) + '%';
  });
}
window.addEventListener('scroll', onScroll, { passive: true });

/* ---------- 已复习标记（存浏览器本地） ---------- */
let DONE = new Set();

function loadDone(){
  try { DONE = new Set(JSON.parse(localStorage.getItem('guide-done') || '[]')); }
  catch (e) { DONE = new Set(); }
}

loadDone();

function saveDone(){
  try { localStorage.setItem('guide-done', JSON.stringify([...DONE])); } catch (e) {}
}

function doneKey(s){
  // 章节 anchor 在不同课件里会重复，必须带上课件身份，不能只存 "sec-p0"
  const scope = deckKey || (lastData && lastData.course) || '';
  return scope + '::' + ((s && s.anchor) || '');
}

function isDone(s){
  return !!(s && s.anchor && DONE.has(doneKey(s)));
}

$('#sections').addEventListener('click', e => {
  const b = e.target.closest('[data-done]');
  if (!b) return;
  const a = b.dataset.done;
  if (DONE.has(a)) DONE.delete(a); else DONE.add(a);
  saveDone();
  b.classList.toggle('on', DONE.has(a));
  b.textContent = DONE.has(a) ? '✓ 已复习' : '标记已复习';
  const idx = [...document.querySelectorAll('#sections .sec')].indexOf(b.closest('.sec'));
  const chip = document.querySelectorAll('.tocchip')[idx];
  if (chip) chip.classList.toggle('done', DONE.has(a));
});

/* ---------- 点概念当搜索词 ---------- */
$('#terms').addEventListener('click', e => {
  const b = e.target.closest('[data-term]');
  if (!b) return;
  Q = b.dataset.term;
  $('#q').value = Q;
  paintSections();
});

/* ---------- 复制成提示词 ---------- */
function toPrompt(d){
  const out = [
    `我在复习《${d.course}》，下面是从课件里整理出来的要点（括号里是原课件页码）：`, ''];
  let n = 0;
  for (const s of d.sections) {
    if (!s.kps.length) continue;
    out.push(`【${s.num ? s.num + ' ' : ''}${s.title}】`);
    for (const k of s.kps) {
      out.push(`- ${k.text}（P${k.page}）`);
      if (++n >= 40) break;
    }
    out.push('');
    if (n >= 40) break;
  }
  out.push('请帮我：',
           '1. 整理成一份能背的复习提纲，保留页码；',
           '2. 判断每条最可能以什么形式考（选择 / 计算 / 简答）；',
           '3. 只用手上这些内容，不要补充课件里没有的知识点。');
  return out.join('\n');
}

async function copyText(t){
  try { await navigator.clipboard.writeText(t); return true; } catch (e) {}
  const ta = document.createElement('textarea');
  ta.value = t;
  ta.style.cssText = 'position:fixed;top:0;left:0;opacity:0';
  document.body.appendChild(ta);
  ta.select();
  let ok = false;
  try { ok = document.execCommand('copy'); } catch (e) {}
  ta.remove();
  return ok;
}

$('#aiBtn').addEventListener('click', async () => {
  if (!lastData) return;
  const btn = $('#aiBtn');
  const ok = await copyText(toPrompt(lastData));
  btn.textContent = ok ? '已复制，去粘给 AI' : '复制失败，手动选';
  setTimeout(() => { btn.textContent = '复制给 AI'; }, 2200);
});

/* ---------- 导出 Markdown ---------- */
function toMarkdown(d){
  const sectionTotal = d.sections.length;
  const kpTotal = d.sections.reduce((n, s) => n + (s.kps || []).length, 0);
  const out = [`# ${d.course}`, '',
    `> 由课件自动整理，每条标注页码。共 ${sectionTotal} 节、${kpTotal} 条要点。`, ''];
  for (const s of d.sections) {
    const range = s.from === s.to ? `P${s.from}` : `P${s.from}–${s.to}`;
    out.push(`## ${s.num ? s.num + ' ' : ''}${s.title}（${range}）`, '');
    if (s.examples && s.examples.length) {
      out.push('例题：' + s.examples.map(e => `${e.label} P${e.page}`).join(' · '), '');
    }
    for (const k of s.kps) out.push(`- ${k.text}（P${k.page}）`);
    if (s.kps.length) out.push('');
  }
  return out.join('\n');
}

$('#exportBtn').addEventListener('click', () => {
  if (!lastData) return;
  const blob = new Blob([toMarkdown(lastData)], { type: 'text/markdown;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = (lastData.course || '复习指南').replace(/[\\/:*?"<>|]/g, '_') + '.md';
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
});

/* "/" 聚焦搜索 */
document.addEventListener('keydown', e => {
  if (e.key !== '/' || e.ctrlKey || e.metaKey) return;
  const t = document.activeElement;
  if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA')) return;
  const q = $('#q');
  if (!q || q.offsetParent === null) return;
  e.preventDefault();
  q.focus();
});

/* ---------- 复位 ---------- */
function reset(){
  $('#file').value = '';
  $('#sections').innerHTML = '';
  deckKey = '';
  $('#paperBtn').hidden = true;
  show('upload');
}
$('#resetBtn').addEventListener('click', reset);
$('#retryBtn').addEventListener('click', reset);

/* ---------- 真题：按考过的内容重排 ---------- */
$('#paperBtn').addEventListener('click', () => $('#paperFile').click());

$('#paperFile').addEventListener('change', async e => {
  const f = e.target.files[0];
  if (!f || !deckKey) return;
  const btn = $('#paperBtn');
  btn.textContent = '匹配中…';
  btn.disabled = true;
  try {
    const res = await fetch('/api/paper', {
      method: 'POST',
      headers: { 'X-Filename': encodeURIComponent(f.name), 'X-Key': deckKey },
      body: f,
    });
    const j = await res.json();
    if (!j.ok) { $('#note').hidden = false; $('#note').textContent = j.error || '匹配失败'; return; }
    if (j.data) { render(j.data); show('result'); }
    const pages = j.exam ? j.exam.pages : 0;
    $('#note').hidden = false;
    $('#note').textContent = pages
      ? `真题命中 ${pages} 页，标红的是考过的内容，已按命中重排。命中的词：${(j.exam.terms || []).join('、')}`
      : (j.note || '真题里没匹配到这份课件的任何一页。');
  } catch (err) {
    $('#note').hidden = false;
    $('#note').textContent = '匹配失败：' + err.message;
  } finally {
    btn.textContent = '加一份真题';
    btn.disabled = false;
    $('#paperFile').value = '';
  }
});

/* 看图器：能左右翻整份课件 */
const modal = $('#modal');
const modalShell = [document.querySelector('.bar'), document.querySelector('main')];
let deck = [], at = 0, deckKey = '', modalOpener = null;

function paintPage(){
  const d = deck[at];
  if (!d) return;
  $('#modalImg').src = d.src;
  $('#modalPage').textContent = `P${d.page} · ${at + 1}/${deck.length}`;
}
function openPage(page){
  if (!deck.length) return;
  const i = deck.findIndex(d => d.page === page);
  at = i < 0 ? 0 : i;
  paintPage();
  modalOpener = document.activeElement;
  modal.hidden = false;
  body.classList.add('modal-open');
  // 背景既不能滚动，也不能被 Tab 聚焦；关闭时再恢复
  modalShell.forEach(el => { if (el) el.inert = true; });
  modal.focus();
}
function closePage(){
  if (modal.hidden) return;
  modal.hidden = true;
  body.classList.remove('modal-open');
  modalShell.forEach(el => { if (el) el.inert = false; });
  if (modalOpener && document.contains(modalOpener)) modalOpener.focus();
  modalOpener = null;
}
function step(n){
  if (!deck.length) return;
  at = (at + n + deck.length) % deck.length;
  paintPage();
}

document.addEventListener('click', e => {
  const btn = e.target.closest('[data-page]');
  if (btn) { openPage(Number(btn.dataset.page)); }
});
$('#prevBtn').addEventListener('click', e => { e.stopPropagation(); step(-1); });
$('#nextBtn').addEventListener('click', e => { e.stopPropagation(); step(1); });
modal.addEventListener('click', e => {
  if (e.target === modal || e.target.id === 'modalImg') closePage();
});
document.addEventListener('keydown', e => {
  if (modal.hidden) return;
  if (e.key === 'Escape') closePage();
  if (e.key === 'ArrowLeft') step(-1);
  if (e.key === 'ArrowRight') step(1);
});

/* 免服务预览：?demo=xxx.json 直接渲染一份存好的结果 */
// 先判断运行形态：本地服务 / 纯静态（file:// 或 GitHub Pages）
const LOCAL = /^(127\.0\.0\.1|localhost|\[::1\])$/.test(location.hostname);
const FORCE_OFFLINE = new URLSearchParams(location.search).get('offline') === '1';
const OFFLINE = location.protocol === 'file:' || !LOCAL || FORCE_OFFLINE;

const demoName = new URLSearchParams(location.search).get('demo');
if (demoName) {
  // 在线版没有 /demo/ 这个路径，数据都在 demos.js 里
  const packKey = demoName.replace(/\.json$/, '');
  if (OFFLINE && window.__DEMOS && window.__DEMOS[packKey]) {
    // 在线版没有 /demo/ 路径，数据都在 demos.js 里
    render(window.__DEMOS[packKey]);
    show('result');
  } else {
    fetch('/demo/' + encodeURIComponent(demoName))
      .then(r => r.json())
      .then(d => { render(d); show('result'); })
      .catch(() => {});
  }
}

/* 首页那三个成品，点了也是走同一条渲染路径 */
function openDemo(name){
  const key = String(name).replace(/\.json$/, '');
  const pack = window.__DEMOS || {};
  if (pack[key]) { render(pack[key]); show('result'); return true; }
  location.search = '?demo=' + encodeURIComponent(name);
  return false;
}

document.querySelectorAll('[data-demo]').forEach(a => {
  a.addEventListener('click', e => {
    e.preventDefault();
    openDemo(a.dataset.demo);
  });
});

/* 没有后端时（双击打开、或托管在 GitHub Pages）：只做示例浏览 */

if (OFFLINE) {
  // 在线版：拖 .pptx 进来也能直接出结果（浏览器里解压 + 分析），只是没有原页图
  const hero = document.querySelector('.hero p');
  if (hero) {
    hero.textContent = '在线版可以直接拖一个 .pptx 进来试——不用装任何东西。'
      + '（没有原页图，点页码看原图要在本地跑）';
  }
  const title = document.querySelector('.drop-title');
  if (title) title.textContent = '拖一个 .pptx 到这里';
  const sub = document.querySelector('.drop-sub');
  if (sub) {
    sub.textContent = '在线版只认 .pptx · .ppt 和 .pdf 需要在本地运行';
    sub.style.color = '';
  }
  const fileInput = $('#file');
  if (fileInput) fileInput.setAttribute('accept', '.pptx');
  const label = document.querySelector('.examples-label');
  if (label) label.textContent = '或者先看三份成品';
  const paper = $('#paperBtn');
  if (paper) paper.hidden = true;   // 没有本地服务，这里点了只会失败
  if (!window.__DEMOS) {
    const row = document.querySelector('.example-row');
    if (row) row.innerHTML = '<span style="color:#a33a2a">示例数据没打包进来，先跑 tools/build_demo_js.py</span>';
  }
  // 支持 index.html#demo=xxx 直接打开某一份
  let want = '';
  try { want = decodeURIComponent(location.hash.replace(/^#demo=/, '')); }
  catch (e) { /* 损坏的 URL 编码不应让整个页面脚本中断 */ }
  if (want && window.__DEMOS && window.__DEMOS[want]) {
    render(window.__DEMOS[want]);
    show('result');
  }
} else {
  const h = location.hash.replace('#', '');
  if (h === 'about' || h === 'history') show(h);
}

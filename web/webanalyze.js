/* 纯浏览器版：拖一个 .pptx 进来，不装任何东西就能出结果。
 *
 * 和 Python 版的关系：规则是同一套（从 src/config.py 生成到 web/rules.js），
 * 差别只有两处，而且都是浏览器做不到的：
 *   ① 没有原页图（浏览器渲染不了 PPT）
 *   ② 不做"核心概念"（那要中文分词，网页版不引 3MB 的词典）
 * 所以网页版的结果会比本地版略少，但结构、要点、依据是同一套判断。
 */
(function () {
  const R = window.__RULES || {};

  /* ---------------- zip ---------------- */
  function parseZip(buf) {
    const dv = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
    let eocd = -1;
    for (let i = buf.length - 22; i >= Math.max(0, buf.length - 65558); i--) {
      if (dv.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
    }
    if (eocd < 0) throw new Error("这不是一个正常的 .pptx 文件（zip 结构找不到）");
    const count = dv.getUint16(eocd + 10, true);
    let off = dv.getUint32(eocd + 16, true);
    const entries = new Map();
    for (let i = 0; i < count; i++) {
      if (dv.getUint32(off, true) !== 0x02014b50) throw new Error("zip 目录损坏");
      const method = dv.getUint16(off + 10, true);
      const compSize = dv.getUint32(off + 20, true);
      const nameLen = dv.getUint16(off + 28, true);
      const extraLen = dv.getUint16(off + 30, true);
      const commentLen = dv.getUint16(off + 32, true);
      const localOff = dv.getUint32(off + 42, true);
      const name = new TextDecoder().decode(buf.subarray(off + 46, off + 46 + nameLen));
      entries.set(name, { method, compSize, localOff });
      off += 46 + nameLen + extraLen + commentLen;
    }
    return entries;
  }

  const MAX_TOTAL = 60 * 1024 * 1024;   // 解压后总量上限，防 zip 炸弹
  const MAX_ENTRY = 20 * 1024 * 1024;   // 单个条目上限
  let totalOut = 0;

  async function readEntry(buf, e) {
    const dv = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
    const nameLen = dv.getUint16(e.localOff + 26, true);
    const extraLen = dv.getUint16(e.localOff + 28, true);
    const start = e.localOff + 30 + nameLen + extraLen;
    const data = buf.subarray(start, start + e.compSize);
    if (e.method === 0) return data;
    if (e.compSize > MAX_ENTRY) throw new Error("这个文件太大了，网页版处理不了");
    const ds = new DecompressionStream("deflate-raw");
    const stream = new Blob([data]).stream().pipeThrough(ds);
    const out = new Uint8Array(await new Response(stream).arrayBuffer());
    totalOut += out.length;
    if (totalOut > MAX_TOTAL) throw new Error("这份课件解压后太大，换本地版跑吧");
    return out;
  }

  /* ---------------- 读幻灯片 ---------------- */
  async function readSlides(file) {
    const buf = new Uint8Array(await file.arrayBuffer());
    if (!(buf[0] === 0x50 && buf[1] === 0x4b)) throw new Error("这不是 .pptx（不是 zip）");
    const entries = parseZip(buf);

    // slideN.xml，按数字排序（别按字符串，否则 slide10 会排在 slide2 前面）
    const names = [...entries.keys()]
      .filter(n => /^ppt\/slides\/slide\d+\.xml$/.test(n))
      .sort((a, b) => (+a.match(/\d+/)[0]) - (+b.match(/\d+/)[0]));
    if (!names.length) throw new Error("这个文件里没有幻灯片");

    const pages = [];
    for (let i = 0; i < names.length; i++) {
      const xml = new TextDecoder().decode(await readEntry(buf, entries.get(names[i])));
      pages.push(parseSlide(xml, i + 1));
    }
    return pages;
  }

  function parseSlide(xml, pageNo) {
    const doc = new DOMParser().parseFromString(xml, "application/xml");
    const paras = [];

    // 每个 <a:p> 是一段；它的 <a:pPr>/<a:rPr> 带加粗、字号、颜色
    for (const p of doc.getElementsByTagName("a:p")) {
      const texts = [];
      let bold = false, size = 0, colored = false, warn = false;
      for (const r of p.getElementsByTagName("a:r")) {
        const t = r.getElementsByTagName("a:t")[0];
        if (!t) continue;
        texts.push(t.textContent);
        const rPr = r.getElementsByTagName("a:rPr")[0];
        if (rPr) {
          if (rPr.getAttribute("b") === "1") bold = true;
          const sz = +(rPr.getAttribute("sz") || 0);
          if (sz) size = Math.max(size, sz / 100);
          const clr = rPr.getElementsByTagName("a:srgbClr")[0];
          if (clr) {
            const v = (clr.getAttribute("val") || "").toUpperCase();
            const r8 = parseInt(v.slice(0, 2), 16), g8 = parseInt(v.slice(2, 4), 16);
            const b8 = parseInt(v.slice(4, 6), 16);
            if (v.length === 6) {
              colored = true;
              if (r8 > 140 && r8 > g8 + 45 && r8 > b8 + 45) warn = true;
            }
          }
        }
      }
      const text = texts.join("").trim();
      if (!text) continue;
      paras.push({ text, bold, size: size || null, colored, warn });
    }

    const title = paras.length ? paras[0].text : "";
    return { page: pageNo, title, paras: paras.slice(1), ocr: false };
  }

  /* ---------------- 清洗 ---------------- */
  // 注意：带 /g 的正则 test() 会记住 lastIndex，连续调用时真时假。
  // 判断用不带 g 的，计数才用带 g 的。这个坑让章节切分时好时坏。
  const CJK = /[\u4e00-\u9fff]/g;
  const CJK_ONE = /[\u4e00-\u9fff]/;
  const JUNK_ONLY = /^(解|证|证明|得证|原式|另解|注|说明|例\s*\d*|分析|提示|练|习题?)\s*[:：]?$/;
  const JUNK_PREFIX = /^(解|证|证明|提示|说明|注|分析)\s*[:：]\s*\S{0,3}$/;
  const DEF_RE = /叫做|称为|是指|即为|定义为|表示.{0,20}的方程|定理|性质|推论|法则|公式/;
  const TEXT_ONLY = /^[\u4e00-\u9fff（）()、·]+$/;
  const STOP_CHARS = new Set("要不必须应该有无可能会让使把被对于和与或及".split(""));

  const BULLET = /^\s*(?:[·•‣▪]\s*|[–—]\s+)/;   // 和 Python 的 strip_bullet 保持一致

  // PPT 里的数学符号是 Symbol 字体的私有区字符（0xF0xx），不翻译就是一个个方框。
  // 映射表和 Python 共用同一份，从 src/config.py 生成到 rules.js。
  const SYM = (R.symbolMap || {});

  function cleanSymbols(t) {
    let out = "";
    for (const ch of t) {
      const c = ch.codePointAt(0);
      if (c >= 0xf000 && c <= 0xf0ff) {
        const m = SYM[c];
        if (m) out += m;
      } else if (c === 0xfffd) {
        // 替换字符，直接丢掉
      } else {
        out += ch;
      }
    }
    return out;
  }

  function cleanPages(pages) {
    for (const pg of pages) {
      pg.title = cleanSymbols((pg.title || "").replace(BULLET, "")).trim();
      for (const p of pg.paras) p.text = cleanSymbols(p.text.replace(BULLET, "")).trim();
      pg.paras = pg.paras.filter(p => p.text);
    }
    // 页眉页脚：短句在多页重复就不是内容
    const seen = new Map();
    for (const pg of pages) for (const p of pg.paras) {
      if (p.text.length <= 24) seen.set(p.text, (seen.get(p.text) || 0) + 1);
    }
    const limit = Math.max(3, Math.round(pages.length * 0.5));
    const boiler = new Set([...seen].filter(([, n]) => n >= limit).map(([t]) => t));
    for (const pg of pages) pg.paras = pg.paras.filter(p => !boiler.has(p.text));

    /* 续行合并暂时关闭（会吃掉要点，实测 12→5） */
    return pages;
  }

  // 公式行能不能拿给人看：方程被文本框切碎后，抽出来是 "=f(x0)" 这种残片，
  // 摆出来只会更难看。规则和 Python 的 usable_line 一致。
  function usableLine(t) {
    const s = t.trim();
    if (s.length < 6 || s.length > 100) return false;
    if (/\s{3,}/.test(s)) return false;
    if ("=⇒⇐→←∴∵故即则得解证注".includes(s[0])) return false;
    const cjk = (s.match(CJK) || []).length;
    if (cjk < 2 && !s.includes("=")) return false;
    if (cjk / s.length < 0.12) return false;
    return true;
  }

  function cjkRatio(s) {
    const c = (s.match(CJK) || []).length;
    return c / Math.max(1, s.length);
  }

  function readable(t) {
    const s = t.trim();
    if (s.length < 5) return false;
    if (JUNK_ONLY.test(s) || JUNK_PREFIX.test(s)) return false;
    if (s.length < 18 && /(利用|如下|可得|则有|即|得|是|为|有|：|:)$/.test(s)) return false;
    if (cjkRatio(s) < 0.25) return false;
    if (/《[^》]{2,40}》/.test(s) && /出版社|年版|译|主编|著/.test(s)) return false;
    return true;
  }

  function isTerm(s) {
    if (s.length < 2 || s.length > 8) return false;
    if (!TEXT_ONLY.test(s)) return false;
    if (DEF_RE.test(s)) return false;
    return ![...s].some(ch => STOP_CHARS.has(ch));
  }

  function isHeadingLine(t) {
    const s = t.trim();
    if (s.length < 2 || s.length > 18) return false;
    if (/[。！？，；．.]$/.test(s)) return false;
    if (s.includes("：") || s.includes(":")) return false;
    return /^(第[一二三四五六七八九十百\d]+\s*[章节讲]|[一二三四五六七八九十]+\s*[、.．]|\d+(?:\.\d+)*\s*[、.．]|(?:定理|定义|性质|推论|引理|公式|例)\s*\d*)\s*\S{0,12}$/.test(s);
  }

  /* ---------------- 核心概念（轻量版） ----------------
     Python 版用 jieba 词性标注；网页版不想为了这个引 3MB 词典，
     就用 2-4 字滑窗 + 跨页频次近似：一个说法在很多页反复出现，多半就是这门课的关键词。
     */
  function coreTerms(pages) {
    const stop = new Set("的了和与及或是为在有不能可会让把被对于而其之也就都还要将会可以的这那一个什么怎么".split(""));
    const freq = new Map();
    for (const pg of pages) {
      const seenHere = new Set();
      for (const p of pg.paras) {
        const runs = p.text.match(/[\u4e00-\u9fff]{2,12}/g) || [];
        for (const run of runs) {
          for (let n = 2; n <= 4; n++) {
            for (let i = 0; i + n <= run.length; i++) {
              const w = run.slice(i, i + n);
              if ([...w].some(c => stop.has(c))) continue;
              if (seenHere.has(w)) continue;   // 同一页只算一次
              seenHere.add(w);
              freq.set(w, (freq.get(w) || 0) + 1);
            }
          }
        }
      }
    }
    // 按"出现在多少页"排序，去掉被更长词包含的短词
    const sorted = [...freq].filter(([, n]) => n >= 2).sort((a, b) => b[1] - a[1]);
    const picked = [];
    for (const [w, n] of sorted) {
      if (picked.some(p => p.includes(w))) continue;
      picked.push(w);
      if (picked.length >= 10) break;
    }
    return { set: new Set(picked), list: picked.map(w => ({ word: w, pages: freq.get(w) || 0 })) };
  }

  /* ---------------- 打分 ---------------- */
  function score(p, base, pageTitle, flags, core) {
    const W = R.weights || {};
    const text = p.text;
    let s = 0;
    const why = [];
    if (core) for (const w of core) if (text.includes(w)) { s += W.core_term || 2; why.push(`术语“${w}”`); break; }
    if (DEF_RE.test(text) && text.length >= 12) { s += W.definition || 5; why.push("定义句"); }
    else if (/^(——|—|–)/.test(text) && text.length >= 10) { s += W.dash_def || 4; why.push("释义"); }
    if (R.emphasis && new RegExp(R.emphasis).test(text)) { s += W.emphasis || 2; why.push("强调语气"); }
    if (flags.bold && p.bold) { s += W.bold || 2; why.push("加粗"); }
    if (flags.warn && p.warn) { s += W.red || 2; why.push("标红"); }
    if (flags.size && base && p.size && p.size > base * (R.bigSizeRatio || 1.15)) { s += W.big || 2; why.push("字号大"); }
    if (text.length >= (R.sentenceMinLen || 14) && /[，。；]/.test(text)) { s += W.sentence || 1; why.push("完整句"); }
    if ((R.summaryWords || []).some(k => (pageTitle || "").includes(k))) { s += W.summary_page || 2; why.push("小结页"); }
    return [s, why];
  }

  function styleFlags(pages) {
    const all = pages.flatMap(pg => pg.paras);
    const boldRatio = all.length ? all.filter(p => p.bold).length / all.length : 0;
    const sizes = new Set(all.map(p => p.size).filter(Boolean));
    return {
      bold: boldRatio > 0.06 && boldRatio < 0.6,
      warn: all.some(p => p.warn),
      size: sizes.size > 1,
      boldRatio,
    };
  }

  function bodySize(pages) {
    const sizes = pages.slice(1).flatMap(pg => pg.paras.map(p => p.size)).filter(Boolean).sort((a, b) => a - b);
    return sizes.length ? sizes[Math.floor(sizes.length / 2)] : null;
  }

  /* ---------------- 切章节 ---------------- */
  const MAJOR_HEAD = /^(第[一二三四五六七八九十]+[节章讲]|[一二三四五六七八九十]+\s*、)/;
  const NUM_HEAD = /^\s*(\d+(?:\.\d+)*)\s*[\.、．]?\s*/;

  function tidyTitle(t) {
    let s = t.replace(/(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])/g, "")
             .replace(/\s*([、，。；：])\s*/g, "$1").trim();
    if ((s.match(/（/g) || []).length > (s.match(/）/g) || []).length) s = s.slice(0, s.lastIndexOf("（")).trim();
    if ((s.match(/\(/g) || []).length > (s.match(/\)/g) || []).length) s = s.slice(0, s.lastIndexOf("(")).trim();
    return s || t.trim();
  }

  function splitSections(pages) {
    let list = pages.slice();
    if (list.length > 3) {
      const first = list[0], t = (first.title || "").trim();
      const divider = /^第[一二三四五六七八九十百\d]+[节章](.{0,14})$/.test(t);
      if (divider || !(MAJOR_HEAD.test(t) || NUM_HEAD.test(t))) list = list.slice(1);
    }

    const sections = [];
    let cur = null;
    for (const pg of list) {
      let title = (pg.title || "").trim();
      let headFromBody = false;
      if (!(MAJOR_HEAD.test(title) || NUM_HEAD.test(title))) {
        for (const p of pg.paras.slice(0, 1)) {
          const t = p.text.trim();
          if (t.length <= 34 && (MAJOR_HEAD.test(t) || NUM_HEAD.test(t))) { title = t; headFromBody = true; break; }
        }
      }

      let num = "", rest = title;
      const mCn = title.match(MAJOR_HEAD);
      const mNum = title.match(NUM_HEAD);
      if (mCn) {
        num = mCn[1].replace(/\s/g, "");
        rest = title.slice(mCn[0].length).replace(/^[\s）)】\]、。．.:：]+/, "");
      } else if (mNum) {
        const cand = mNum[1];
        const tail = title.slice(mNum[0].length).replace(/^[\s）)】\]、。．.:：~～\-—]+/, "").trim();
        const digits = cand.replace(/[.．]/g, "");
        const quantity = /^[年月日号%％℃个元米克秒分时度余位倍种类页条次]/.test(tail);
        const citation = ["[", "《", "（", "("].includes(tail.slice(0, 1));
        if (!quantity && !citation && digits.length <= 2 && tail.length >= 2 && tail.length <= 30 && CJK_ONE.test(tail)) {
          num = cand; rest = tail;
        }
      }

      let major = !!num || (R.sectionWords || []).some(k => title.includes(k));
      if (major && cur && (R.practiceWords || []).some(k => title.includes(k))) major = false;
      if (major && num && cur && cur.num === num) major = false;

      if (major || !cur) {
        cur = { num, title: tidyTitle(rest || title), pages: [], anchor: "" };
        if (headFromBody) pg._headBody = title;
        if (!CJK_ONE.test(cur.title)) cur.title = `第 ${pg.page} 页`;
        if (cur.title.length > 34) cur.title = sections.length ? `第 ${pg.page} 页` : "导语";
        const mm = cur.title.match(/(?<=[\u4e00-\u9fff])[一二三四五六七八九十]+、/);
        if (mm && mm.index >= 4) cur.title = cur.title.slice(0, mm.index).trim();
        sections.push(cur);
      }
      cur.pages.push(pg);
    }

    if (sections.length <= 1 && list.length > 10) {
      sections.length = 0;
      for (let i = 0; i < list.length; i += 10) {
        const chunk = list.slice(i, i + 10);
        let label = tidyTitle(chunk[0].title || "");
        if (!(label.length >= 2 && label.length <= 30 && CJK_ONE.test(label))) label = `第 ${i / 10 + 1} 部分`;
        sections.push({ num: String(i / 10 + 1), title: label, pages: chunk, anchor: "" });
      }
    }
    sections.forEach((s, i) => { if (!s.anchor) s.anchor = "sec-w" + i; });
    return sections;
  }

  /* ---------------- 要点 ---------------- */
  function keyPoints(pages, base, flags, core) {
    const out = [];
    const thr0 = R.threshold || 4;
    for (const pg of pages.slice(pages.length > 3 ? 1 : 0)) {
      const isSummary = (R.summaryWords || []).some(k => (pg.title || "").includes(k));
      if ((R.tocTitles || []).some(t => (pg.title || "").includes(t))) continue;
      const thr = isSummary ? (R.summaryThreshold || 2) : thr0;
      const scored = [];
      const pageTitle = (pg.title || "").trim();
      for (const p of pg.paras) {
        if (p.text.trim() === pageTitle) continue;
        if (p.text.trim() === pg._headBody) continue;
        if (isHeadingLine(p.text)) continue;
        if (!isSummary && isTerm(p.text)) continue;
        if (!readable(p.text)) continue;
        if (/^[的了和与及并且而且但是所以因此，。、；：）】]/.test(p.text.trim())) continue;
        const [s, why] = score(p, base, pageTitle, flags, core);
        if (s >= thr) scored.push({ page: pg.page, text: p.text, score: s, why });
      }
      scored.sort((a, b) => b.score - a.score);
      out.push(...scored.slice(0, R.perPage || 3));
    }
    return out;
  }

  /* ---------------- 组装 ---------------- */
  async function analyze(file) {
    const pages = cleanPages(await readSlides(file));

    // 整份几乎没有文字 = 扫描版，浏览器做不了 OCR
    const chars = pages.reduce((n, pg) =>
      n + (pg.title || "").length + pg.paras.reduce((m, p) => m + p.text.length, 0), 0);
    if (chars < 30 * Math.max(1, pages.length)) {
      throw new Error("这份课件的页面基本是图片，浏览器认不出文字（要 OCR）。"
        + "装 Python 在本机跑，它会自动走 Windows 的 OCR。");
    }
    const base = bodySize(pages);
    const flags = styleFlags(pages);
    const sections = splitSections(pages);
    const core = coreTerms(pages);
    const kps = keyPoints(pages, base, flags, core.set);

    const result = {
      course: guessCourse(file.name, pages),
      stats: { pages: pages.length, sections: sections.length, kp: 0, lines: 0 },
      terms: core.list.slice(0, 8),
      sections: [],
      web: true,
      has_media: false,
    };

    let total = 0;
    for (const sec of sections) {
      const pagesOfSec = new Set(sec.pages.map(p => p.page));
      let list = kps.filter(k => pagesOfSec.has(k.page));
      list.sort((a, b) => b.score - a.score);
      const cap = Math.max(R.capMin || 3, Math.min(R.capMax || 12,
        Math.round(sec.pages.length / (R.pagesPerKeypoint || 5))));
      const seen = [];
      const uniq = [];
      for (const k of list) {
        const head = k.text.trim().slice(0, 16);
        if (seen.some(s => head.includes(s) || s.includes(head))) continue;
        seen.push(head);
        uniq.push(k);
      }
      list = uniq.slice(0, cap);

      // 公式行
      const lines = [];
      for (const pg of sec.pages) {
        for (const p of pg.paras) {
          if (p.text.length >= 6 && p.text.length <= 110 && /[=＝∫Σ∑√≠≤≥≈→⇒⇔±×÷∂∞π∆Δλθ]|->|=>|::|！=/.test(p.text)
              && usableLine(p.text) && !list.some(k => k.text === p.text)) {
            lines.push({ page: pg.page, text: p.text });
          }
        }
      }

      total += list.length;
      result.sections.push({
        num: sec.num, title: sec.title, anchor: sec.anchor,
        from: sec.pages[0].page, to: sec.pages[sec.pages.length - 1].page,
        pageList: sec.pages.map(p => p.page),
        kps: list.map(k => ({ page: k.page, text: k.text, score: k.score, why: k.why })),
        lines: lines.slice(0, 12),
        examples: [],
        imgs: [],
      });
    }
    result.stats.kp = total;
    result.stats.lines = result.sections.reduce((n, s) => n + s.lines.length, 0);
    return result;
  }

  function guessCourse(name, pages) {
    // 优先用封面标题（那才是人写的课程名），文件名只用来兜底
    const cover = ((pages[0] && pages[0].title) || "").trim();
    if (cover.length >= 4 && cover.length <= 30 && CJK_ONE.test(cover)) return cover;
    const stem = (name || "").replace(/\.pptx$/i, "").replace(/^[A-Za-z0-9_\-. ]+/, "").trim();
    return stem || cover || "未命名课程";
  }

  window.webAnalyze = analyze;
})();

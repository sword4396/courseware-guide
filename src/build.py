"""课件 → 复习指南（v2：任何科目都能跑）。

v1 用的是"公式查表"，只能覆盖预置过的科目（高数一章）。
v2 不再依赖任何知识库，改用课件自带的信号：

    ① 结构   标题、编号、目录、小结页
    ② 强调   加粗、字号偏大、带颜色（PPT 有这些信息，PDF 也能读到字号）
    ③ 提示词 定义 / 定理 / 注意 / 易错 / 考点 / 例 ...
    ④ 符号行 含 = ∫ Σ √ ≠ 这类符号的行，原样摘出来当"公式区"

所以线代、大物、C 语言、思修都能出东西，不用为每门课写一个库。

用法：
    python src/build.py 课件/xxx.pptx
    python src/build.py 课件/xxx.pdf
"""

from __future__ import annotations

import html
import json
import re
import statistics
import sys
from datetime import datetime
from pathlib import Path

import config

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build"
DEMO = ROOT / "demo"
sys.path.insert(0, str(ROOT / "vendor"))   # pypdf 装在 vendor/，不污染系统
sys.path.insert(0, str(Path(__file__).resolve().parent))  # 同目录的 ocr.py

try:
    import ocr  # Windows 自带 OCR 的封装
except Exception:  # 没有 OCR 也能跑，只是读不了扫描件
    ocr = None

try:
    import terms as terms_mod  # 术语显著性（需要 jieba，可缺）
except Exception:
    terms_mod = None

# 老师写课件时的强调词，任何科目通用
EMPHASIS = ("定义", "定理", "性质", "公式", "结论", "注意", "易错", "考点",
            "重点", "要点", "方法", "步骤", "小结", "提示", "记住", "必考")
# 章节标题：中文第 X 章 / 数字编号 / 字母编号
HEAD_RE = re.compile(
    r"^\s*(第\s*[一二三四五六七八九十百\d]+\s*[章讲节部篇]"
    r"|\d+(?:\.\d+)*\s*[\.、．\s]"
    r"|[A-Z]\d*\s*[\.、．])"
)
# 这些词出现在页标题里，就另起一节（"注意" 不算，它常是页内小标题）
SECTION_WORDS = config.SECTION_WORDS
# 目录页上的条目是导航，不是内容
TOC_TITLES = config.TOC_TITLES
# 一行里出现这些，就当成"公式 / 代码"行，原样摘录
SYMBOL_RE = re.compile(r"[=＝∫Σ∑√≠≤≥≈→⇒⇔±×÷∂∞π∆Δλθ]|->|=>|::|！=")


# ------------------------------------------------------------------ 抽取

def _run_style(run) -> tuple[bool, float | None, bool, bool]:
    """返回 (加粗, 字号, 有颜色, 标红)。"""
    bold = bool(run.font.bold)
    size = None
    if run.font.size is not None:
        size = round(run.font.size.pt, 1)
    colored = warn = False
    try:
        rgb = run.font.color.rgb
        if rgb is not None:
            r, g, b = rgb[0], rgb[1], rgb[2]
            colored = not (max(r, g, b) < 70 or min(r, g, b) > 235)
            # 红/橙系：老师划重点最常用的颜色
            warn = colored and r > 120 and r > g + 40 and r > b + 40
    except Exception:
        pass
    return bold, size, colored, warn


DIGIT_DOT = re.compile(r"(?<=\d)\s*[·•．。]\s*(?=\d)")
BULLET = re.compile(r"^\s*(?:[·•‣▪]\s*|[–—]\s+)")

# PPT 里从公式编辑器导出的符号会落在这个私用区（Symbol 字体），
# 不处理的话界面上就是一堆方块。常见的映射回来，剩下的一律丢掉。
PUA_MAP = {
    "\uf022": '∀',
    "\uf024": '∃',
    "\uf027": '∋',
    "\uf02a": '∗',
    "\uf02d": '−',
    "\uf040": '≅',
    "\uf044": 'Δ',
    "\uf046": 'Φ',
    "\uf047": 'Γ',
    "\uf04c": 'Λ',
    "\uf050": 'Π',
    "\uf051": 'Θ',
    "\uf053": 'Σ',
    "\uf055": 'Υ',
    "\uf057": 'Ω',
    "\uf058": 'Ξ',
    "\uf059": 'Ψ',
    "\uf05a": 'Ζ',
    "\uf05c": '∴',
    "\uf05e": '⊥',
    "\uf061": 'α',
    "\uf062": 'β',
    "\uf063": 'χ',
    "\uf064": 'δ',
    "\uf065": 'ε',
    "\uf066": 'φ',
    "\uf067": 'γ',
    "\uf068": 'η',
    "\uf069": 'ι',
    "\uf06a": 'ϕ',
    "\uf06b": 'κ',
    "\uf06c": 'λ',
    "\uf06d": 'μ',
    "\uf06e": 'ν',
    "\uf06f": 'ο',
    "\uf070": 'π',
    "\uf071": 'θ',
    "\uf072": 'ρ',
    "\uf073": 'σ',
    "\uf074": 'τ',
    "\uf075": 'υ',
    "\uf076": 'ϖ',
    "\uf077": 'ω',
    "\uf078": 'ξ',
    "\uf079": 'ψ',
    "\uf07a": 'ζ',
    "\uf07e": '∼',
    "\uf0a2": '′',
    "\uf0a3": '≤',
    "\uf0a4": '/',
    "\uf0a5": '∞',
    "\uf0a6": 'ƒ',
    "\uf0ab": '↔',
    "\uf0ac": '←',
    "\uf0ad": '↑',
    "\uf0ae": '→',
    "\uf0af": '↓',
    "\uf0b0": '°',
    "\uf0b1": '±',
    "\uf0b2": '″',
    "\uf0b3": '≥',
    "\uf0b4": '×',
    "\uf0b5": '∝',
    "\uf0b6": '∂',
    "\uf0b7": '•',
    "\uf0b8": '÷',
    "\uf0b9": '≠',
    "\uf0ba": '≡',
    "\uf0bb": '≈',
    "\uf0bc": '…',
    "\uf0bf": '↵',
    "\uf0c4": '⊗',
    "\uf0c5": '⊕',
    "\uf0c6": '∅',
    "\uf0c7": '∩',
    "\uf0c8": '∪',
    "\uf0c9": '⊃',
    "\uf0ca": '⊇',
    "\uf0cb": '⊄',
    "\uf0cc": '⊂',
    "\uf0cd": '⊆',
    "\uf0ce": '∈',
    "\uf0cf": '∉',
    "\uf0d0": '∠',
    "\uf0d1": '∇',
    "\uf0d2": '®',
    "\uf0d3": '©',
    "\uf0d4": '™',
    "\uf0d5": '∏',
    "\uf0d6": '√',
    "\uf0d7": '⋅',
    "\uf0d8": '¬',
    "\uf0d9": '∧',
    "\uf0da": '∨',
    "\uf0db": '⇔',
    "\uf0dc": '⇐',
    "\uf0dd": '⇑',
    "\uf0de": '⇒',
    "\uf0df": '⇓',
    "\uf0e0": '◊',
    "\uf0e5": '∑',
}


def clean_pua(t: str) -> str:
    out = []
    for ch in t:
        if "\uf020" <= ch <= "\uf0ff":
            mapped = PUA_MAP.get(ch)
            if mapped:
                out.append(mapped)
            elif ch == "\uf020":
                out.append(" ")
        else:
            out.append(ch)
    return "".join(out)


# 注意：不要写"删掉汉字之间单个字母"的清洗规则——会把 "第i行第j列" 毁成 "第行第列"。
# PDF 上标脚注混进来的字母，宁可留着，也不能误伤正文。


def strip_stray(t: str) -> str:
    return t


def normalize_text(t: str) -> str:
    """OCR 常把 "4.1" 认成 "4·1"，把数字之间的小点统一回句点。"""
    return DIGIT_DOT.sub(".", t)


def strip_bullet(t: str) -> str:
    """课件里的项目符号会跟着文字一起被抽出来，去掉再显示。"""
    return BULLET.sub("", t).strip()


def clean_pages(pages: list[dict]) -> list[dict]:
    """两件清理：数字小点修正、页眉页脚剔除。

    页眉页脚是 OCR 的一个大坑：每一页都有"扫描示例""第 3 页"这种东西，
    被当成正文就会污染重点。规则很简单——短句在多页重复出现，就不是内容。
    """
    from collections import Counter

    for pg in pages:
        pg["title"] = strip_stray(strip_bullet(clean_pua(normalize_text(pg["title"])))).strip()
        for p in pg["paras"]:
            p["text"] = strip_stray(strip_bullet(clean_pua(normalize_text(p["text"])))).strip()
        pg["paras"] = [p for p in pg["paras"] if p["text"]]

    seen = Counter()
    for pg in pages:
        seen.update({p["text"] for p in pg["paras"] if len(p["text"]) <= 24})

    limit = max(3, round(len(pages) * 0.5))
    boiler = {t for t, n in seen.items() if n >= limit}
    if boiler:
        for pg in pages:
            pg["paras"] = [p for p in pg["paras"] if p["text"] not in boiler]

    return pages


def _ocr_pictures(slide, page_no: int) -> list[str]:
    """扫描版课件：整页就是一张图，文字层是空的，只能识别。"""
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    if ocr is None:
        return []
    # PowerPoint 里的图可能是 EMF/WMF 矢量图，Windows OCR 解码不了，
    # 只处理真正的位图，跳过的不要报错刷屏
    raster = {"png", "jpg", "jpeg", "bmp", "gif", "tif", "tiff", "webp"}
    lines: list[str] = []
    for shape in slide.shapes:
        if shape.shape_type != MSO_SHAPE_TYPE.PICTURE:
            continue
        try:
            blob, ext = shape.image.blob, shape.image.ext.lower().lstrip(".")
        except Exception:
            continue
        if ext not in raster:
            continue
        try:
            lines.extend(ocr.ocr_bytes(blob, "." + ext))
        except Exception as exc:
            print(f"  [OCR 失败] 第 {page_no} 页：{str(exc)[:80]}")
    return lines


def extract_pptx(path: Path) -> list[dict]:
    try:
        from pptx import Presentation
    except ImportError:
        raise SystemExit(dep_hint([("pptx", "python-pptx")]))

    prs = Presentation(str(path))
    pages = []
    for i, slide in enumerate(prs.slides, 1):
        paras = []
        for shape in slide.shapes:
            if not getattr(shape, "has_text_frame", False):
                continue
            for para in shape.text_frame.paragraphs:
                text = "".join(r.text for r in para.runs).strip()
                # 页脚页码（"08"、"12"）会被当成正文，滤掉
                if not text or re.fullmatch(r"\d{1,3}", text):
                    continue
                styles = [_run_style(r) for r in para.runs]
                sizes = [s[1] for s in styles if s[1]]
                paras.append({
                    "text": text,
                    "bold": any(s[0] for s in styles),
                    "size": max(sizes) if sizes else None,
                    "colored": any(s[2] for s in styles),
                    "warn": any(s[3] for s in styles),
                    # 位置信息：用来把"术语"和"——定义"这两个文本框拼回去
                    "top": int(shape.top or 0),
                    "left": int(shape.left or 0),
                })

        used_ocr = False
        if not paras:
            ocr_lines = _ocr_pictures(slide, i)
            if ocr_lines:
                used_ocr = True
                paras = [{"text": t, "bold": False, "size": None,
                          "colored": False, "warn": False} for t in ocr_lines]

        if paras:
            pages.append({"page": i, "title": paras[0]["text"],
                          "paras": paras[1:], "ocr": used_ocr})
    return pages


def _ocr_pdf(path: Path, page_count: int) -> list[dict]:
    """扫描版 PDF：没有文字层，只能把页面渲成图再认。"""
    try:
        import shutil

        import ocr as ocr_mod
        import slides
    except Exception:
        return []

    if ocr_mod is None or not ocr_mod.available():
        return []

    tmp = ROOT / "build" / "_pdfocr" / (path.stem[:24] or "doc")
    if tmp.exists():
        shutil.rmtree(tmp, ignore_errors=True)
    tmp.parent.mkdir(parents=True, exist_ok=True)   # kit 只建最后一级
    if not slides._render_pdf(path, tmp):
        return []

    pngs = sorted(tmp.glob("*.png"))
    pages = []
    for i, img in enumerate(pngs, 1):
        try:
            lines = ocr_mod.ocr_lines(img)
        except Exception:
            continue
        if not lines:
            continue
        pages.append({
            "page": i,
            "title": lines[0],
            "paras": [{"text": t, "bold": False, "size": None,
                       "colored": False, "warn": False} for t in lines[1:]],
            "ocr": True,
        })
    return pages


def extract_pdf(path: Path) -> list[dict]:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise SystemExit(dep_hint([("pypdf", "pypdf")]))

    reader = PdfReader(str(path))
    pages = []
    for i, page in enumerate(reader.pages, 1):
        lines: list[dict] = []
        state = {"text": "", "size": 0.0, "bold": False}

        def flush() -> None:
            t = state["text"].strip()
            if t:
                lines.append({"text": t, "bold": state["bold"],
                              "size": round(state["size"], 1) or None,
                              "colored": False, "warn": False})
            state["text"] = ""
            state["size"] = 0.0
            state["bold"] = False

        def visitor(text, cm, tm, font_dict, font_size):
            if not text:
                return
            if font_size:
                state["size"] = max(state["size"], float(font_size))
            try:
                if "Bold" in str(font_dict.get("/BaseFont", "")):
                    state["bold"] = True
            except Exception:
                pass
            for ch in text:
                if ch in "\r\n":
                    flush()
                else:
                    state["text"] += ch

        try:
            page.extract_text(visitor_text=visitor)
        except Exception:
            for line in (page.extract_text() or "").splitlines():
                if line.strip():
                    lines.append({"text": line.strip(), "bold": False,
                                  "size": None, "colored": False, "warn": False})
        flush()

        # PDF 抽出来的是"行"不是"段"：一句话常被折成两三行，
        # 上一行没句末标点、下一行又不像标题，就拼回去。
        merged: list[dict] = []
        for ln in lines:
            t = ln["text"]
            prev = merged[-1] if merged else None
            if (prev and len(prev["text"]) < 90
                    and not re.search(r"[。！？；：!?;:]\s*$", prev["text"])
                    and not re.match(r"^[一二三四五六七八九十\d]+\s*[\.、．]|^第[一二三四五六七八九十]+[章节]|^（?\d+[）)]", t)):
                prev["text"] += t
                prev["bold"] = prev["bold"] or ln["bold"]
                sizes2 = [x for x in (prev.get("size"), ln.get("size")) if x]
                prev["size"] = max(sizes2) if sizes2 else None
            else:
                merged.append(dict(ln))
        lines = merged

        if lines:
            pages.append({"page": i, "title": lines[0]["text"], "paras": lines[1:]})

    # 整份文字少得可怜 = 扫描件，转成图再 OCR
    total = sum(len(p["title"]) + sum(len(x["text"]) for x in p["paras"]) for p in pages)
    if len(reader.pages) and total < 50 * len(reader.pages):
        alt = _ocr_pdf(path, len(reader.pages))
        if alt:
            return alt
    return pages


# ------------------------------------------------------------------ 打分

def body_size(pages: list[dict]) -> float | None:
    sizes = [p["size"] for pg in pages[1:] for p in pg["paras"] if p.get("size")]
    return statistics.median(sizes) if sizes else None


def style_flags(pages: list[dict]) -> dict:
    """自适应：如果整份课件每行都加粗、全篇只用了一个字号，

    那"加粗""字号大"就不是强调，是排版习惯——这些信号必须作废，
    否则数学课件里每一行都会被判成重点（第一版就栽在这里）。
    """
    body = [p for pg in pages[1:] for p in pg["paras"]]
    n = max(1, len(body))
    bold_ratio = sum(1 for p in body if p["bold"]) / n
    warn_ratio = sum(1 for p in body if p.get("warn")) / n
    sizes = {p["size"] for p in body if p.get("size")}
    return {
        "bold": bold_ratio < 0.6,
        "warn": warn_ratio < 0.5,
        "size": len(sizes) > 1,
        "bold_ratio": round(bold_ratio, 2),
    }


CJK = re.compile(r"[\u4e00-\u9fff]")
JUNK_ONLY = re.compile(r"^(解|证|证明|得证|原式|另解|注|说明|例\s*\d*|分析|提示|练|习题?)\s*[:：]?$")
# "提示: 令" 这种：引导词 + 一两个字的残片，也是垃圾
JUNK_PREFIX = re.compile(r"^(解|证|证明|提示|说明|注|分析)\s*[:：]\s*\S{0,3}$")
# 定义句的典型写法。这类句子才是"重点"，不是被标红的词。
DEF_RE = re.compile(r"叫做|称为|是指|即为|定义为|表示.{0,20}的方程|定理|性质|推论|法则|公式")
TEXT_ONLY = re.compile(r"^[\u4e00-\u9fff（）()、·]+$")
# 带这些字的短句是在讲一件事（"换元要换限"），不是术语（"特解"）
STOP_CHARS = set("要不必须应该有无可能会让使把被对于和与或及")


def is_term(text: str) -> bool:
    """是不是一个光秃秃的术语（"特解""初始条件"）。

    这类词经常被老师标红加粗，但它只是名词，本身不含信息；
    真正的重点是解释它的那句话。
    """
    s = text.strip(" 　.。,，:：")
    if not (2 <= len(s) <= 8) or not TEXT_ONLY.match(s) or DEF_RE.search(s):
        return False
    return not (STOP_CHARS & set(s))
EX_HEAD = re.compile(r"^例\s*\d+")
MAJOR_HEAD = re.compile(r"^(第[一二三四五六七八九十]+[节章讲]|[一二三四五六七八九十]+\s*、)")
# "7.1指针概述" 这种数字后面直接跟汉字的，也要能整段取到编号
NUM_HEAD = re.compile(r"^\s*(\d+(?:\.\d+)*)\s*[\.、．]?\s*")


def readable(text: str) -> bool:
    """能不能当一句人话读。公式碎片、占位词、纯符号都不算。"""
    s = text.strip()
    if len(s) < 5:
        return False
    if JUNK_ONLY.match(s) or JUNK_PREFIX.match(s):
        return False
    # 短句 + 悬空结尾：后面本来接的是公式/图，抽出来就是断的
    if len(s) < 18 and re.search(r"(利用|如下|可见|则有|即|得|是|为|有|：|:)$", s):
        return False
    # 参考文献条目不是要点
    if re.search(r"《[^》]{2,40}》", s) and re.search(r"出版社|年版|译|主编|著", s):
        return False
    cjk = len(CJK.findall(s))
    if cjk / len(s) < 0.25:  # 中文太少，多半是公式片段
        return False
    return True


def score(para: dict, base: float | None, page_title: str, flags: dict,
          core: set[str] | None = None) -> tuple[int, list[str]]:
    s, why = 0, []
    text = para["text"]
    head = text[:12]

    # 命中这门课的核心概念，比排版痕迹可靠得多
    if core:
        hit = [w for w in core if w in text]
        if hit:
            s += config.WEIGHTS["core_term"]
            why.append(f"术语“{hit[0]}”")

    # 定义句 / 释义句：这类句子信息量最大，优先
    if para.get("term_def"):
        s += config.WEIGHTS["term_def"]
        why.append("术语释义")
    elif DEF_RE.search(text) and len(text) >= 12:
        s += config.WEIGHTS["definition"]
        why.append("定义句")
    elif text.startswith(("——", "—", "–")) and len(text) >= 10:
        s += config.WEIGHTS["dash_def"]
        why.append("释义")

    for kw in EMPHASIS:
        if kw in head:
            if kw == "定义" and "未定义" in head:
                continue
            s += config.WEIGHTS["keyword"]
            why.append(f"“{kw}”")
            break

    if flags["bold"] and para["bold"]:
        s += config.WEIGHTS["bold"]
        why.append("加粗")
    if flags["warn"] and para.get("warn"):
        s += config.WEIGHTS["red"]
        why.append("标红")
    if flags["size"] and base and para.get("size") and para["size"] > base * config.BIG_SIZE_RATIO:
        s += config.WEIGHTS["big"]
        why.append("字号大")

    if re.search(config.EMPHASIS_RE, text):
        s += config.WEIGHTS["emphasis"]
        why.append("强调语气")
    if len(text) >= config.SENTENCE_MIN_LEN and re.search(r"[，。；]", text):
        s += config.WEIGHTS["sentence"]
        why.append("完整句")
    if any(k in page_title for k in ("小结", "总结", "考点", "复习")):
        s += config.WEIGHTS["summary_page"]
        why.append("小结页")

    return s, why


HEAD_LINE = re.compile(
    r"^(第[一二三四五六七八九十百\d]+\s*[章节讲]"
    r"|[一二三四五六七八九十]+\s*[、.．]"
    r"|\d+(?:\.\d+)*\s*[、.．]"
    r"|(?:定理|定义|性质|推论|引理|公式|例)\s*\d*"
    r")\s*\S{0,12}$")


def is_heading_line(t: str) -> bool:
    """光有编号/名字、没有内容的一行（"一、罗尔定理" "定理2"），不是要点。

    注意别太贪：小结页上的"1．定积分的实质：特殊和式的极限"是内容，
    早先这条规则把它当标题吃了，导致整节 0 条要点。
    """
    s = t.strip()
    if not (2 <= len(s) <= 18):
        return False
    if s.endswith(("。", "！", "？", "，", "；", "．", ".")):
        return False
    if "：" in s or ":" in s:
        return False
    return bool(HEAD_LINE.match(s))


def is_toc_page(pg: dict) -> bool:
    """整页都是"4.1 xxx / 4.2 xxx"这种条目的，是目录页，不是内容。"""
    texts = [p["text"].strip() for p in pg["paras"]]
    if len(texts) < 3:
        return False
    heads = sum(1 for t in texts
                if len(t) <= 24 and re.match(r"^[0-9一二三四五六七八九十]+\s*[\.、．]\s*\S", t))
    return heads >= 3 and heads >= len(texts) * 0.6


def key_points(pages: list[dict], base: float | None, flags: dict,
               per_page: int | None = None,
               threshold: int | None = None,
               core: set[str] | None = None) -> list[dict]:
    # 阈值在调用时才读，改 config.py 立刻生效（写进默认参数会被"冻"在导入那一刻）
    threshold = config.KEYPOINT_THRESHOLD if threshold is None else threshold
    per_page = config.PER_PAGE if per_page is None else per_page
    out = []
    for pg in pages[1:] if len(pages) > 3 else pages:
        # 小结页上列出来的东西，本身就是老师挑过的重点，不用再过阈值
        is_summary = any(k in pg["title"] for k in ("小结", "总结", "考点", "复习"))
        # 目录页整页跳过（标题里带这些词的，基本都是导航页）
        if any(t in pg["title"] for t in TOC_TITLES) or is_toc_page(pg):
            continue
        thr = config.SUMMARY_THRESHOLD if is_summary else threshold
        scored = []
        page_title = pg["title"].strip()
        for p in pg["paras"]:
            # 页标题本身不是内容（"鸿蒙操作系统的前世今生"这种），不要当要点
            if p["text"].strip() == page_title:
                continue
            if p["text"].strip() == pg.get("_head_body"):
                continue  # 从正文里认出来的标题行
            if is_heading_line(p["text"]):
                continue  # "一、罗尔定理" "定理2" 这种光有名字没有内容
            if not is_summary and is_term(p["text"]):
                continue  # 术语本身不是重点，解释它的话才是
            if not readable(p["text"]):
                continue
            # 从句中间被切出来的碎片，开头会是个虚词或标点
            if re.match(r"^[的了和与及并且而且但是所以因此，。、；：）】]", p["text"].strip()):
                continue
            s, why = score(p, base, pg["title"], flags, core)
            if s >= thr:
                scored.append((s, p, why))
        scored.sort(key=lambda t: -t[0])
        cap = 6 if is_summary else per_page   # 小结页本该多给几条
        seen = set()
        for s, p, why in scored:
            key = p["text"].strip(" 　.。,")
            if key in seen:
                continue
            seen.add(key)
            out.append({"page": pg["page"], "text": p["text"], "score": s,
                        "why": why, "section_title": pg["title"]})
            if len(seen) >= cap:
                break
    return out


def usable_line(t: str) -> bool:
    """公式行能不能拿给人看。

    数学课件里一页公式常被拆成七八个文本框，抽出来是这种：
        "=f(x0)"  "=0由无穷小与无穷大的关系，得"  "⇒ −1−a=0"
    这种碎片摆出来只会更难看，宁可不显示。
    """
    s = t.strip()
    if len(s) < 6 or len(s) > 100:
        return False
    if re.search(r"\s{3,}", s):          # 公式被抠走后留下的空洞
        return False
    if s[0] in "=⇒⇐→←∴∵故即则得解证注":
        return False
    cjk = len(CJK.findall(s))
    if cjk < 2 and "=" not in s:          # 纯符号行
        return False
    if cjk / len(s) < 0.12:
        return False
    return True


def symbol_lines(pages: list[dict]) -> list[dict]:
    out = []
    for pg in pages:
        for p in pg["paras"]:
            t = p["text"]
            if len(t) <= 110 and SYMBOL_RE.search(t) and len(t) >= 6 and usable_line(t):
                out.append({"page": pg["page"], "text": t})
    return out


# ------------------------------------------------------------------ 切章

def tidy_title(t: str) -> str:
    """标题收拾干净：去掉汉字之间的装饰性空格、标点旁边多余空格、没闭合的括号尾巴。"""
    s = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", t).strip()
    s = re.sub(r"\s*([、，。；：])\s*", r"\1", s)
    if s.count("（") > s.count("）"):
        s = s[: s.rfind("（")].strip()
    if s.count("(") > s.count(")"):
        s = s[: s.rfind("(")].strip()
    return s or t.strip()


def split_sections(pages: list[dict]) -> list[dict]:
    if len(pages) > 3:
        first = pages[0]
        t = first["title"].strip()
        # 章首分隔页（"第三章  中值定理"、几乎没有正文）当封面处理；
        # 但如果第一页本身就是正文章节标题（合并/乱序的讲义），要保留
        divider = bool(re.fullmatch(r"第[一二三四五六七八九十百\d]+[节章](.{0,14})", t))
        if divider or not (MAJOR_HEAD.match(t) or NUM_HEAD.match(t)):
            pages = pages[1:]
    sections: list[dict] = []
    cur = None
    for pg in pages:
        # 标题经常不在"页标题"里，而是正文的第一行（尤其是从 Word 转的 PPT）
        title = pg["title"].strip()
        head_from_body = False
        if not (MAJOR_HEAD.match(title) or NUM_HEAD.match(title)):
            for p in pg["paras"][:1]:
                t = p["text"].strip()
                if len(t) <= 34 and (MAJOR_HEAD.match(t) or NUM_HEAD.match(t)):
                    title, head_from_body = t, True
                    break
        m_cn = MAJOR_HEAD.match(title)
        m_num = NUM_HEAD.match(title)

        num, rest = "", title
        if m_cn:
            num = m_cn.group(1).strip(" 　")
            rest = title[m_cn.end():].strip(" 　）)】]、。．.:：")
        elif m_num:
            cand = m_num.group(1)
            # 编号后面可能跟着 "）"、"、" 、空格、波浪号，全部当作分隔符剥掉
            tail = re.sub(r"^[\s）)】\]、。．.:：~～\-—]+", "",
                          title[m_num.end():]).strip()
            digits = cand.replace(".", "").replace("．", "")
            quantity = bool(re.match(r"^[年月日号%％℃个元米克秒分时度余位倍种类页条次]", tail))
            citation = tail[:1] in ("[", "《", "（", "(")
            # 章节编号最多两位；标题要短；别把 "1944年9月6日…"、"《书名》" 当章节
            if (not quantity and not citation and len(digits) <= 2
                    and 2 <= len(tail) <= 30 and re.search(r"[\u4e00-\u9fff]", tail)):
                num, rest = cand, tail

        major = bool(num) or any(k in title for k in SECTION_WORDS)
        # 练习/习题页几乎抽不出要点，单独成节只会多一个空节，并回上一节
        if major and cur is not None and any(k in title for k in config.PRACTICE_WORDS):
            major = False
        # 只挡"连续几页都在重复同一个标题"（版式重复）。
        # 早先写成"同一编号全局只认一次"，结果乱序讲义里第二节把后面 30 页全吞了。
        if major and num and cur is not None and cur.get("num") == num:
            major = False

        if major or cur is None:
            cur = {"num": num.replace(" ", ""), "title": tidy_title(rest or title),
                   "pages": [], "anchor": ""}
            if head_from_body:
                pg["_head_body"] = title   # 这行是标题，别再当要点
            # 纯数字/符号的垃圾标题（OCR 出来的 "。25" "1.75"）不要
            if not re.search(r"[\u4e00-\u9fff]", cur["title"]):
                cur["title"] = f"第 {pg['page']} 页"
            # 标题位置放了一整段正文的：这不是标题，给个人能看懂的名字
            if len(cur["title"]) > 34:
                cur["title"] = "导语" if not sections else f"第 {pg['page']} 页"
            # "第五章 全面深化改革一、为什么要…" 两级标题粘在一起了
            mm = re.search(r"(?<=[\u4e00-\u9fff])[一二三四五六七八九十]+、", cur["title"])
            if mm and mm.start() >= 4:
                cur["title"] = cur["title"][:mm.start()].strip()
            # "第一节" 这种光有编号没内容的标题，用下一行当标题
            if re.fullmatch(r"第[一二三四五六七八九十百\d]+[节章讲]", cur["title"]) and pg["paras"]:
                nxt = pg["paras"][0]["text"].strip()
                if 4 <= len(nxt) <= 30:
                    cur["title"] = nxt
            sections.append(cur)
        cur["pages"].append(pg)

    # 还是切不出来，就每 10 页兜底成一部分
    if len(sections) <= 1 and len(pages) > 10:
        sections = []
        for i, start in enumerate(range(0, len(pages), 10), 1):
            chunk = pages[start:start + 10]
            label = tidy_title(chunk[0]["title"])
            if not (2 <= len(label) <= 30 and re.search(r"[\u4e00-\u9fff]", label)):
                label = f"第 {i} 部分"
            sections.append({
                "num": str(i), "title": label,
                "pages": chunk, "anchor": f"sec-fallback-{start}",
            })

    for i, s in enumerate(sections):
        if not s["anchor"]:
            s["anchor"] = f"sec-p{i}"
        s["range"] = (s["pages"][0]["page"], s["pages"][-1]["page"])
    return sections


# ------------------------------------------------------------------ 渲染


def merge_terms(pages: list[dict]) -> None:
    """把 "术语" 和它右边那行 "——解释" 拼成一条。

    课件里这两个往往是两个独立的文本框，抽出来就断了：
        "特解" + "——不含任意常数的解,"
    拼回去才能读："特解 ——不含任意常数的解,"

    靠位置判断：同一个高度（纵向差 < 0.55 英寸）、术语在左边。
    """
    for pg in pages:
        paras = pg["paras"]
        consume: set[int] = set()
        merged: dict[int, str] = {}

        for i, p in enumerate(paras):
            t = p["text"].strip()
            if not t.startswith(("——", "—", "–")) or len(t) < 8:
                continue
            best, best_d = None, None
            for j, q in enumerate(paras):
                if j == i or j in consume or not is_term(q["text"]):
                    continue
                if q.get("left", 0) >= p.get("left", 0):
                    continue
                d = abs(q.get("top", 0) - p.get("top", 0))
                if d < 500000 and (best_d is None or d < best_d):
                    best, best_d = j, d
            if best is not None:
                consume.add(best)
                merged[i] = paras[best]["text"].strip() + " " + t

        if consume:
            out = []
            for i, p in enumerate(paras):
                if i in consume:
                    continue
                if i in merged:
                    out.append({**p, "text": merged[i], "term_def": True})
                else:
                    out.append(p)
            pg["paras"] = out


def analyze_pages(pages: list[dict], source: str = "") -> dict:
    """把页面数据算成前端要的结构：章节 + 重点 + 公式行 + 原文。"""
    if not pages:
        raise ValueError("没抽到文字。这份可能是纯图片，或者页面是空的。")

    base = body_size(pages)
    flags = style_flags(pages)
    merge_terms(pages)

    all_terms = terms_mod.key_terms(pages) if terms_mod else []
    core = terms_mod.core_set(all_terms) if terms_mod else set()

    kps = key_points(pages, base, flags, core=core,
                     threshold=config.KEYPOINT_THRESHOLD,
                     per_page=config.PER_PAGE)
    lines = symbol_lines(pages)
    sections = split_sections(pages)

    page2anchor = {pg["page"]: s["anchor"] for s in sections for pg in s["pages"]}
    for sec in sections:
        sec["kps"] = [k for k in kps if page2anchor.get(k["page"]) == sec["anchor"]]
        # 去重之后按"每 5 页一条"给配额：长章节多几条，短章节少几条。
        # 不这么限的话，文科课件几乎每一句都能过阈值，整本都成了"要点"。
        # "小结/考点"那一页，老师已经把重点挑出来了：别按页数配额砍它，
        # 否则 1 页的小结只能留 3 条，覆盖率被人为压死。
        is_recap = any(k in sec["title"] for k in ("小结", "总结", "考点", "复习"))
        cap = (config.RECAP_CAP if is_recap else
               max(config.SECTION_CAP_MIN,
                   min(config.SECTION_CAP_MAX,
                       round(len(sec["pages"]) / config.PAGES_PER_KEYPOINT))))
        seen: list[str] = []
        uniq = []
        for k in sorted(sec["kps"], key=lambda x: -x["score"]):
            head = k["text"].strip()[:16]
            if any(head and (head in s or s in head) for s in seen):
                continue
            seen.append(head)
            uniq.append(k)
        sec["kps"] = uniq[:cap]
        sec["lines"] = [ln for ln in lines if page2anchor.get(ln["page"]) == sec["anchor"]]
        # 已经作为重点显示过的句子，不要在公式区再出现一次
        shown = {k["text"].strip() for k in sec["kps"]}
        sec["lines"] = [ln for ln in sec["lines"]
                        if ln["text"].strip() not in shown and usable_line(ln["text"])]
        # 例题索引：数学课件里这比"重点句"有用得多
        sec["examples"] = [
            {"label": EX_HEAD.match(pg["title"]).group(0).replace(" ", ""),
             "page": pg["page"]}
            for pg in sec["pages"] if EX_HEAD.match(pg["title"])
        ]

        # 兜底：这一节一个重点都没抓到，说明整份课件的强调信号失效了
        # （全是加粗、没有标红、也没有"定义/定理"这种词）。
        # 这时候不能交白卷，退化成"取最长的可读句"——信息量最大的那几句。
        if not sec["kps"]:
            cands = []
            for pg in sec["pages"]:
                # 目录页上的条目不是内容，兜底也不能从那儿抓
                if any(t in pg["title"] for t in TOC_TITLES) or is_toc_page(pg):
                    continue
                for p in pg["paras"]:
                    t = p["text"].strip()
                    if t == pg["title"].strip() or is_heading_line(t):
                        continue
                    if len(t) >= 14 and readable(t) and not is_term(t):
                        hit = 1 if any(w in t for w in core) else 0
                        cands.append((hit, len(t), pg["page"], t))
            cands.sort(key=lambda x: (-x[0], -x[1]))
            sec["kps"] = [
                {"page": page, "text": text, "score": 1,
                 "why": ["无强调信号，取最长句"], "section_title": sec["title"]}
                for _, _, page, text in cands[:2]
            ]
        sec["raw"] = [p["text"] for pg in sec["pages"] for p in pg["paras"]][:40]
        sec["pageList"] = [pg["page"] for pg in sec["pages"]]
        # 这一节里出现了哪些核心概念
        sec_text = " ".join(p["text"] for pg in sec["pages"] for p in pg["paras"])
        sec["terms"] = [w for w in core if w in sec_text][:6]
        sec["from"], sec["to"] = sec["range"]
        sec.pop("pages", None)

    cover = (pages[0]["title"] or "").strip()
    # 封面页常常是一堆文本框，抽出来的"标题"根本不是课程名（比如把某个小节标题
    # 当成了课程名）；"第四章 矩阵的秩"这种倒是正经标题，要留着。
    if len(cover) < 4 or len(cover) > 40 or re.match(r"^[一二三四五六七八九十]+\s*、", cover):
        stem = Path(source).stem if source else ""
        cover = re.sub(r"^[A-Za-z0-9_\-. ]+", "", stem) or stem or "未命名课程"

    # 统计要在兜底之后算，否则界面上会显示"0 条重点"却列着几条
    total_kp = sum(len(s["kps"]) for s in sections)

    return {
        "course": cover,
        "stats": {
            "pages": len(pages),
            "sections": len(sections),
            "kp": total_kp,
            "lines": len(lines),
            "examples": sum(len(s["examples"]) for s in sections),
            "ocr": sum(1 for p in pages if p.get("ocr")),
            "source": source,
            "flags": flags,
        },
        "terms": all_terms,
        "sections": sections,
        # 给服务端做真题匹配用：每页的纯文本（不进前端）
        "_page_texts": [[pg["page"], " ".join(p["text"] for p in pg["paras"])]
                        for pg in pages],
    }


def attach_media(data: dict, src: Path) -> dict:
    """给每条重点挂上它所在页的图片，界面上点页码就能看原页。"""
    try:
        import slides

        # 老的 .ppt 要先转成 .pptx，导出图片才有东西可导
        target = convert_ppt(src) if src.suffix.lower() == ".ppt" else src
        mapping, key = slides.export(target, ROOT / "build" / "media")
    except Exception:
        mapping, key = None, ""

    if key:
        data["key"] = key
    if mapping:
        data["has_media"] = True
        data["imgs"] = [{"page": p, "src": s} for p, s in sorted(mapping.items())]
        for sec in data["sections"]:
            for k in sec["kps"]:
                k["img"] = mapping.get(k["page"])
            for e in sec["examples"]:
                e["img"] = mapping.get(e["page"])
            sec["imgs"] = [
                {"page": p, "src": mapping[p]}
                for p in sec.get("pageList", []) if p in mapping
            ]
    return data


def analyze(src: Path, display_name: str | None = None) -> dict:
    data = analyze_pages(clean_pages(load(src)), display_name or src.name)
    return attach_media(data, src)


def missing_deps() -> list[tuple[str, str]]:
    """返回 [(模块名, pip 包名)]。装没装，决定能不能读 pptx / pdf。"""
    need = [("pptx", "python-pptx"), ("pypdf", "pypdf")]
    out = []
    for mod, pkg in need:
        try:
            __import__(mod)
        except Exception:
            out.append((mod, pkg))
    return out


def dep_hint(missing: list[tuple[str, str]]) -> str:
    pkgs = " ".join(pkg for _, pkg in missing)
    pure = [pkg for mod, pkg in missing if mod in ("pypdf", "jieba")]
    lines = [f"缺少依赖：{'、'.join(pkg for _, pkg in missing)}", "  装一下（任选一种）：",
             f"    pip install {pkgs}"]
    if pure:
        lines.append(f"    python tools/fetch_vendor.py {' '.join(pure)}"
                     "     ← 纯 Python 的包可以这样下到 vendor/")
    lines.append("  （不装也能用：双击 web/index.html 看三份成品示例，不需要任何依赖）")
    return "\n".join(lines)


def convert_ppt(path: Path) -> Path:
    """老格式 .ppt → .pptx。老师给的课件里这种很多，python-pptx 只认后者。

    用本机 PowerPoint 转，转好的存到 build/_converted/ 复用，不碰原文件。
    """
    import hashlib
    import subprocess

    stamp = hashlib.sha1(f"{path}|{path.stat().st_mtime_ns}".encode()).hexdigest()[:12]
    out = ROOT / "build" / "_converted" / f"{path.stem[:24]}-{stamp}.pptx"
    if out.exists() and out.stat().st_size > 0:
        return out
    out.parent.mkdir(parents=True, exist_ok=True)

    script = ROOT / "tools" / "convert_ppt.ps1"
    ps = Path(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe")
    if not script.exists() or not ps.exists():
        raise SystemExit("这份是老的 .ppt 格式，需要本机装 PowerPoint 才能转。"
                         "可以先另存为 .pptx 再拖进来。")
    r = subprocess.run([str(ps), "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-File", str(script), "-Path", str(path), "-Out", str(out)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if not out.exists() or out.stat().st_size == 0:
        raise SystemExit("这份 .ppt 转不动（PowerPoint 可能没装或被占用）。"
                         "可以先另存为 .pptx 再拖进来。")
    # 转换结果只留最近 20 份，别越攒越多
    try:
        olds = sorted(out.parent.glob("*.pptx"), key=lambda p: p.stat().st_mtime)
        for f in olds[:-20]:
            f.unlink(missing_ok=True)
    except OSError:
        pass
    return out


def load(path: Path) -> list[dict]:
    suffix = path.suffix.lower()
    if suffix == ".ppt":
        # 老格式先转成 .pptx 再走同一条路
        path = convert_ppt(path)
        suffix = ".pptx"
    if suffix == ".pptx":
        return extract_pptx(path)
    if suffix == ".pdf":
        return extract_pdf(path)
    raise SystemExit(f"只认 .ppt / .pptx / .pdf（收到 {suffix}）")


def build_one(src: Path) -> None:
    pages = clean_pages(load(src))
    try:
        data = analyze_pages(pages, src.name)
    except ValueError as exc:
        print(f"[跳过] {src.name}：{exc}")
        return

    OUT.mkdir(exist_ok=True)
    DEMO.mkdir(exist_ok=True)
    (OUT / f"{src.stem}.pages.json").write_text(
        json.dumps(pages, ensure_ascii=False, indent=2), encoding="utf-8")

    stats = data["stats"]
    data = attach_media(data, src)
    # 只写 JSON：前端用 ?demo=xxx.json 直接渲染，静态 HTML 那套已经废弃了
    out = DEMO / f"{src.stem}.json"
    out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    print(f"课件    : {src.name}")
    print(f"页数    : {stats['pages']}　章节 : {stats['sections']}")
    print(f"要点    : {stats['kp']} 条　公式行 : {stats['lines']} 行"
          + (f"　OCR 页 : {stats['ocr']}" if stats["ocr"] else ""))
    print(f"产物    : {out}")


def main() -> None:
    missing = missing_deps()
    if missing:
        # 只提醒，不拦路：读 .pptx 不需要 pypdf，读 .pdf 才需要
        names = "、".join(pkg for _, pkg in missing)
        print(f"提示：没装 {names}，对应的文件格式暂时读不了（其他格式不受影响）。\n"
              f"      装一下：pip install {names}\n", file=sys.stderr)

    if len(sys.argv) < 2:
        raise SystemExit("用法：python src/build.py <课件.pptx|.pdf>   或   --all")

    arg = sys.argv[1]
    if arg == "--all":
        folder = ROOT / "课件"
        targets = sorted(list(folder.glob("*.pptx")) + list(folder.glob("*.pdf")))
        if not targets:
            print("课件/ 文件夹里没有 .pptx 或 .pdf")
            return
    else:
        src = Path(arg).resolve()
        if not src.exists():
            raise SystemExit(f"找不到文件：{src}")
        targets = [src]

    for target in targets:
        build_one(target)


if __name__ == "__main__":
    main()






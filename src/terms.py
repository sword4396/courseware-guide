"""术语显著性：从整份课件里找出"这门课的核心概念"。

思路跟 GitHub 上 TextRank4ZH、keyword-extraction 那几个项目是一路的
（分词 + 统计），但这里只用最朴素也最可解释的部分：

    · jieba 分词 + 词性标注，**只留名词**（n/nz/vn/eng）
    · 看一个词出现在多少页 —— 跨页越广，越像骨架
    · 词频只作次要参考

为什么"跨页广度"比"词频"更适合：
    一个词在同一页出现十次，可能只是那页的术语；
    在二十页各出现一次，才说明它是整门课的主线。

没装 jieba 时 key_terms 返回空列表，其余功能照常。
"""

from __future__ import annotations

import logging
import re
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vendor"))

warnings.filterwarnings("ignore", category=SyntaxWarning)
warnings.filterwarnings("ignore", category=DeprecationWarning)

try:
    import jieba

    jieba.setLogLevel(logging.ERROR)
    import jieba.posseg as pseg

    HAS_JIEBA = True
except Exception:  # 没装就退化成"没有术语层"
    HAS_JIEBA = False

WORD_RE = re.compile(r"^[\u4e00-\u9fff]{2,8}$")
# 到处都有、但不构成"概念"的词
STOP = set("""
我们 你们 他们 这个 那个 这些 那些 一个 一些 可以 所以 因为 但是 如果 就是
不是 没有 由于 因此 其中 从而 并且 而且 或者 以及 对于 关于 通过 根据 按照
利用 得到 如下 如图 如表 上述 下列 注意 说明 定义 定理 性质 公式 结论 方法
步骤 例题 习题 练习 小结 总结 复习 考点 重点 要点 提示 分析 解答 求解 证明
第一 第二 第三 一半 之间 之后 之前 时候 情况 问题 结果 关系 所求 引例 任意
至少 存在 满足 条件 一点 原式 显然 此时 于是 假设 已知 下列 下列 如下 类似
""".split())


def _page_text(pg: dict) -> str:
    """把一页的标题和正文拼成一段，喂给分词。"""
    return pg["title"] + " " + " ".join(p["text"] for p in pg["paras"])


def key_terms(pages: list[dict], topk: int = 12) -> list[dict]:
    """返回 [{"word","pages"}]，按"覆盖页数"排序。"""
    if not HAS_JIEBA or not pages:
        return []

    texts = [_page_text(pg) for pg in pages[1:]] or [_page_text(pg) for pg in pages]

    spread: dict[str, set[int]] = {}
    for i, text in enumerate(texts):
        try:
            pairs = list(pseg.cut(text))
        except Exception:
            continue
        for word, flag in pairs:
            w = word.strip()
            if len(w) < 2 or w in STOP or not WORD_RE.match(w):
                continue
            if not (flag.startswith("n") or flag in ("vn", "eng", "nz")):
                continue
            spread.setdefault(w, set()).add(i)

    out = [{"word": w, "pages": len(idx)} for w, idx in spread.items() if len(idx) >= 2]
    out.sort(key=lambda x: (-x["pages"], -len(x["word"])))
    return out[:topk]


def core_set(terms: list[dict], n: int = 8) -> set[str]:
    """从排序好的词表里取前 n 个，当作这门课的「核心概念」。"""
    return {t["word"] for t in terms[:n]}


def text_terms(text: str, topk: int = 60) -> list[str]:
    """从一段纯文本里抽名词（真题用）。"""
    if not HAS_JIEBA or not text.strip():
        return []
    seen: dict[str, int] = {}
    try:
        for word, flag in pseg.cut(text):
            w = word.strip()
            if len(w) < 2 or w in STOP or not WORD_RE.match(w):
                continue
            if not (flag.startswith("n") or flag in ("vn", "eng", "nz")):
                continue
            seen[w] = seen.get(w, 0) + 1
    except Exception:
        return []
    return [w for w, _ in sorted(seen.items(), key=lambda kv: -kv[1])][:topk]

"""把 src/config.py 里的规则导出成 web/rules.js，给浏览器版用。

一处定义，两边共用：改 config.py 之后跑一次（release.py 会自动跑），
网页版的判断跟着变，不会出现"本地一套、网页另一套"。

    python tools/gen_web_rules.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import build  # noqa: E402
import config  # noqa: E402


def symbol_map() -> dict:
    """把 build.PUA_MAP（字符 -> 符号）转成 {码位: 符号}，方便 JS 查表。"""
    return {ord(k): v for k, v in build.PUA_MAP.items()}


def main() -> None:
    rules = {
        "threshold": config.KEYPOINT_THRESHOLD,
        "summaryThreshold": config.SUMMARY_THRESHOLD,
        "perPage": config.PER_PAGE,
        "capMin": config.SECTION_CAP_MIN,
        "capMax": config.SECTION_CAP_MAX,
        "pagesPerKeypoint": config.PAGES_PER_KEYPOINT,
        "weights": config.WEIGHTS,
        "sentenceMinLen": config.SENTENCE_MIN_LEN,
        "bigSizeRatio": config.BIG_SIZE_RATIO,
        "sectionWords": list(config.SECTION_WORDS),
        "tocTitles": list(config.TOC_TITLES),
        "practiceWords": list(config.PRACTICE_WORDS),
        "emphasis": config.EMPHASIS_RE,
        "summaryWords": ["小结", "总结", "考点", "复习"],
        # Symbol 字体插进来的数学符号在 PPT 里是私有区字符，网页版也要能翻译
        "symbolMap": symbol_map(),
    }
    out = ROOT / "web" / "rules.js"
    body = json.dumps(rules, ensure_ascii=False, separators=(",", ":"))
    out.write_text(
        "/* 由 tools/gen_web_rules.py 从 src/config.py 生成，别手改 */\n"
        f"window.__RULES = {body};\n",
        encoding="utf-8")
    print(f"规则已导出 -> {out}  ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()

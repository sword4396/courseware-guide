"""课件体检报告：给一份课件出一份"人该看一眼"的诊断，供人工/子智能体复核。

    python tools/qa.py "课件\\xxx.pptx"

只读，不写任何文件。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "vendor"))

import build  # noqa: E402

SUSPECT_TAIL = ("利用", "如下", "可得", "则有", "即", "得", "是", "为", "有",
                "：", ":", "的", "和", "与", "及", "或")


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("用法：python tools/qa.py <课件>")
    src = Path(sys.argv[1])
    if not src.exists():
        raise SystemExit(f"找不到 {src}")

    pages = build.clean_pages(build.load(src))
    if not pages:
        print("[空] 没抽到文字（可能是纯图片且 OCR 不可用）")
        return

    data = build.analyze_pages(pages, src.name)
    st = data["stats"]
    print(f"课件   {src.name}")
    print(f"页数   {st['pages']}   章节 {st['sections']}   要点 {st['kp']}"
          f"   公式行 {st['lines']}   OCR 页 {st['ocr']}")
    print(f"概念   {'、'.join(t['word'] for t in data['terms'][:8]) or '（无）'}")

    issues: list[str] = []

    for s in data["sections"]:
        title = s["title"]
        flag = ""
        if not s["kps"]:
            flag = "  ← 空节"
            issues.append(f"空节：{s['num'] or '-'} {title[:24]}")
        if len(title) < 2:
            issues.append(f"标题过短：{title!r}")
        if len(title) > 34:
            issues.append(f"标题过长（{len(title)}）：{title[:30]}…")
        if title[:1] in ")]}）】、，。":
            issues.append(f"标题以标点开头：{title[:20]}")
        print(f"\n[{s['num'] or '-'}] {title[:40]}   P{s['from']}-{s['to']}"
              f"   要点{len(s['kps'])}{flag}")
        for k in s["kps"][:4]:
            t = k["text"]
            mark = ""
            if t.endswith(SUSPECT_TAIL):
                mark = "  ← 疑似截断"
                issues.append(f"疑似截断：{t[:26]}")
            print(f"    P{k['page']}  {t[:60]}{mark}")

    if issues:
        print("\n—— 可疑项 ——")
        for i in issues[:20]:
            print("  ·", i)
    else:
        print("\n—— 没有发现明显可疑项 ——")


if __name__ == "__main__":
    main()

"""自动评测：没有人工标注，就用课件自己的"小结页"当参照。

为什么这么设计：
    老师说"这章重点是这些"的地方，就在课件最后那页「内容小结」里。
    那页上的名词，是老师亲手挑过的。我们的"要点"如果连这些都没覆盖到，
    那基本可以判定漏了。

三个指标：
    recall  —— 小结页上的概念，有多少出现在我们抽的要点里（越高越好）
    noise   —— 要点里"只有弱证据"的比例（越高越差）
    empty   —— 一个要点都没有的节占比（越低越好）
    struct  —— 章节数 / 课件的真实标题数（应该在 1 附近）

    python tools/eval.py            # 跑 课件目录 里的全部
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import build  # noqa: E402
import terms as terms_mod  # noqa: E402

WEAK = {"完整句", "小结页", "无强调信号，取最长句"}


def summary_pages(pages: list[dict]) -> list[dict]:
    return [pg for pg in pages
            if any(k in pg["title"] for k in ("小结", "总结", "复习"))]


def evaluate(path: Path) -> dict | None:
    pages = build.clean_pages(build.load(path))
    if not pages:
        return None
    data = build.analyze_pages(pages, path.name)

    # ---- recall：小结页的概念，被要点覆盖了多少
    sums = summary_pages(pages)
    stext = " ".join(pg["title"] + " " + " ".join(p["text"] for p in pg["paras"])
                     for pg in sums)
    ref = terms_mod.text_terms(stext, 25) if sums else []
    kp_text = " ".join(k["text"] for s in data["sections"] for k in s["kps"])
    recall = (sum(1 for t in ref if t in kp_text) / len(ref)) if ref else None

    # ---- noise：只有弱证据的要点比例
    all_kps = [k for s in data["sections"] for k in s["kps"]]
    weak = sum(1 for k in all_kps if set(k["why"]) <= WEAK)
    noise = (weak / len(all_kps)) if all_kps else None

    # ---- empty：空节比例
    empty = sum(1 for s in data["sections"] if not s["kps"])
    strs = set()
    for pg in pages[1:]:
        t = pg["title"]
        if build.HEAD_RE.match(t) or build.MAJOR_HEAD.match(t):
            strs.add(t[:6])
    struct = (len(strs) / len(data["sections"])) if data["sections"] and strs else None

    return {
        "name": path.stem[:22],
        "pages": len(pages),
        "sec": len(data["sections"]),
        "kp": len(all_kps),
        "recall": recall,
        "noise": noise,
        "empty": empty / max(1, len(data["sections"])),
        "struct": struct,
    }


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "sample"
    files = sorted(list(folder.rglob("*.pptx")) + list(folder.rglob("*.pdf")))
    rows = []
    for f in files:
        try:
            r = evaluate(f)
        except Exception as exc:
            print(f"[崩] {f.name}: {exc}")
            continue
        if r:
            r["group"] = f.parent.name[:10]
            rows.append(r)

    def avg(key):
        vals = [r[key] for r in rows if r[key] is not None]
        return sum(vals) / len(vals) if vals else 0

    print(f"\n{len(rows)} 份课件\n")
    print(f"{'课件':<24}{'页':>4}{'节':>4}{'要点':>5}{'召回':>7}{'噪声':>7}{'空节':>7}")
    for r in sorted(rows, key=lambda x: (x["recall"] is not None, x["recall"] or 0)):
        rc = f"{r['recall']:.0%}" if r["recall"] is not None else "  -"
        nz = f"{r['noise']:.0%}" if r["noise"] is not None else "  -"
        print(f"{r['name']:<24}{r['pages']:>4}{r['sec']:>4}{r['kp']:>5}{rc:>7}{nz:>7}{r['empty']:>7.0%}")

    print(f"\n{'平均':<24}{'':>4}{'':>4}{sum(r['kp'] for r in rows):>5}"
          f"{avg('recall'):>7.0%}{avg('noise'):>7.0%}{avg('empty'):>7.0%}")

    # 按目录分组，看是不是某个科目整体崩了
    groups: dict[str, list[dict]] = {}
    for r in rows:
        groups.setdefault(r["group"], []).append(r)
    print("\n按科目：")
    for name, rs in sorted(groups.items()):
        rc = [r["recall"] for r in rs if r["recall"] is not None]
        nz = [r["noise"] for r in rs if r["noise"] is not None]
        rec = f"{sum(rc)/len(rc):.0%}" if rc else "  -"
        noi = f"{sum(nz)/len(nz):.0%}" if nz else "  -"
        print(f"  {name:<12}{len(rs):>4} 份   召回 {rec:>4}   噪声 {noi:>4}")


if __name__ == "__main__":
    main()

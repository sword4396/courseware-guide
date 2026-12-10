"""批量体检：把一堆课件全跑一遍，看规则在哪一类上失效。

    python tools/batch.py "课件\\高数"
"""

import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import build  # noqa: E402


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "sample"
    files = sorted(list(folder.glob("*.pptx")) + list(folder.glob("*.pdf")))
    print(f"共 {len(files)} 份\n")

    rows = []
    for f in files:
        try:
            pages = build.clean_pages(build.load(f))
            data = build.analyze_pages(pages, f.name)
        except Exception as exc:
            print(f"[崩] {f.name}: {exc}")
            traceback.print_exc()
            continue
        st = data["stats"]
        empty = sum(1 for s in data["sections"] if not s["kps"])
        rows.append({
            "name": f.stem, "pages": st["pages"], "sec": st["sections"],
            "kp": st["kp"], "empty": empty,
            "avg": round(st["kp"] / max(1, st["sections"]), 1),
        })

    print(f"{'课件':<28}{'页':>4}{'节':>4}{'重点':>5}{'空节':>5}{'节均':>6}")
    for r in sorted(rows, key=lambda x: x["avg"]):
        flag = "  ←" if r["avg"] < 1.0 or r["empty"] >= r["sec"] else ""
        print(f"{r['name'][:26]:<28}{r['pages']:>4}{r['sec']:>4}{r['kp']:>5}"
              f"{r['empty']:>5}{r['avg']:>6}{flag}")

    n = len(rows)
    if n:
        print(f"\n平均每节重点 {sum(r['avg'] for r in rows)/n:.2f} 条")
        print(f"全空节的比例 {sum(r['empty'] for r in rows)/max(1,sum(r['sec'] for r in rows)):.0%}")
        print(f"一个重点都没出的课件 {sum(1 for r in rows if r['kp'] == 0)} 份")


if __name__ == "__main__":
    main()

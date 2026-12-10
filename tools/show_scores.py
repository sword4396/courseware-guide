"""调参用：把每一页的打分明细打出来，看重点选得对不对。

    python tools/inspect.py build/xxx.pages.json
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import build  # noqa: E402


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("用法：python tools/inspect.py build/<课件>.pages.json")
    pages = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    base = build.body_size(pages)
    print(f"正文字号中位数: {base}\n")

    for pg in pages:
        print(f"── P{pg['page']}  {pg['title'][:40]}")
        for p in pg["paras"]:
            s, why = build.score(p, base, pg["title"])
            mark = "★" if s >= 2 else " "
            flags = f" [{','.join(why)}]" if why else ""
            print(f"  {mark} {s:>2} {p['text'][:60]}{flags}")


if __name__ == "__main__":
    main()

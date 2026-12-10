"""把 demo/*.json 打成一个 demos.js，让页面在 file:// 和 GitHub Pages 下都能跑。

两件事：
1. 数据塞进 JS（file:// 下 fetch 会被浏览器拦掉）
2. 原页图转成内嵌的 base64 JPEG —— 在线演示时点页码才真能看到原图

    python tools/build_demo_js.py
"""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo"
MEDIA = ROOT / "build" / "media"

MAX_PAGES = 12          # 只嵌小幅示例，避免 demos.js 太大
MAX_WIDTH = 900
QUALITY = 68
BUDGET_KB = 700         # 全部内嵌图的上限


def embed_images(data: dict) -> int:
    """把 /media/<key>/pNN.png 换成内嵌 JPEG，返回嵌进去的张数。"""
    from PIL import Image

    key = data.get("key")
    if not key:
        return 0
    folder = MEDIA / key
    if not folder.exists():
        return 0

    cache: dict[str, str] = {}
    count = 0

    # 每节的缩略图不再单独存：前端会按页范围从顶层 imgs 里取，
    # 否则同一张图在 JSON 里重复好几遍，demos.js 直接翻倍。
    for sec in data.get("sections") or []:
        sec.pop("imgs", None)

    for item in (data.get("imgs") or []):
        src = item.get("src", "")
        name = Path(src).name
        if name in cache:
            item["src"] = cache[name]
            continue
        f = folder / name
        if not f.exists():
            continue
        try:
            img = Image.open(f).convert("RGB")
        except Exception:
            continue
        if img.width > MAX_WIDTH:
            img = img.resize((MAX_WIDTH, round(img.height * MAX_WIDTH / img.width)))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=QUALITY, optimize=True)
        uri = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        cache[name] = uri
        item["src"] = uri
        count += 1
    return count


def allowed_sources() -> set[str]:
    """只认 sample/ 里那几份自制课件的产物。

    这条是血泪教训：有一次我用真实课件跑冒烟测试，产物落进了 demo/，
    被一起打包进 demos.js，直接传到了公开仓库——老师的 73 页课件就这么泄出去了。
    """
    return {p.name for p in (ROOT / "sample").glob("*.pptx")}


def main() -> None:
    demos = {}
    embedded = 0
    ok = allowed_sources()
    for p in sorted(DEMO.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"[跳过] {p.name}: {exc}")
            continue
        src = ((data.get("stats") or {}).get("source") or "").strip()
        if src not in ok:
            print(f"[拒绝] {p.name}：来源 {src!r} 不在 sample/ 白名单里，"
                  f"可能是真实课件，不能打包")
            continue
        n = len(data.get("imgs") or [])
        # 全量页文本是调试用的，不进网页版（体积大，也没人看）
        data.pop("_page_texts", None)
        if n and n <= MAX_PAGES and embedded < BUDGET_KB:
            got = embed_images(data)
            size_kb = sum(len(s) for s in (i.get("src", "") for i in data.get("imgs") or [])) // 1024
            if got and embedded + size_kb <= BUDGET_KB:
                embedded += size_kb
                print(f"  {p.stem}：内嵌 {got} 张原页图（约 {size_kb} KB）")
            else:
                # 超预算就退回本地路径（在线会是坏图，但不影响文字）
                data = json.loads(p.read_text(encoding="utf-8"))
        demos[p.stem] = data

    if not demos:
        raise SystemExit("demo/ 里没有 json，先跑 src/build.py")

    body = json.dumps(demos, ensure_ascii=False, separators=(",", ":"))
    out = DEMO / "demos.js"
    out.write_text(
        "/* 由 tools/build_demo_js.py 生成，双击 web/index.html 就能看 */\n"
        f"window.__DEMOS = {body};\n",
        encoding="utf-8")
    print(f"{len(demos)} 份示例 -> {out}  ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()

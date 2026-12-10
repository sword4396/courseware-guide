"""一条命令出交付包：重建示例 → 冒烟测试 → 打包 → 打印清单。

    python tools/release.py

只在项目根目录下写 dist/，不会碰 src/ 和课件。
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "vendor"))

DIST = ROOT / "dist" / "ncuai"
SAMPLES = sorted((ROOT / "sample").glob("*.pptx"))
COPY = ["README.md", "PROCESS.md", "LICENSE", "run.cmd", "start.ps1",
        "使用说明.txt", ".gitignore", ".nojekyll",
        "src", "web", "tools", "tests", "sample", "assets", "index.html"]
SKIP_DIRS = {"__pycache__", "build", "dist"}
SKIP_FILES = {"fetch_github.py"}


def step(msg: str) -> None:
    print(f"\n▸ {msg}")


def run_tests() -> None:
    """回归测试不过，就别出包。"""
    import unittest

    suite = unittest.TestLoader().discover(str(ROOT / "tests"))
    result = unittest.TextTestRunner(verbosity=1, stream=sys.stdout).run(suite)
    if not result.wasSuccessful():
        raise SystemExit("测试没通过，先修再出包")
    print(f"  {result.testsRun} 条测试通过")


def smoke() -> list[str]:
    """不开 PowerPoint、不调 OCR，只验核心链路通不通。"""
    import build

    report = []
    for f in SAMPLES:
        try:
            pages = build.clean_pages(build.load(f))
            data = build.analyze_pages(pages, f.name)
            st = data["stats"]
            ok = st["sections"] > 0 and st["pages"] > 0
            report.append(f"{'✓' if ok else '✗'} {f.name[:34]:<36}"
                          f"{st['pages']:>3} 页 / {st['sections']:>2} 节 / {st['kp']:>3} 条")
            if not ok:
                raise SystemExit(f"冒烟测试失败：{f.name}")
        except SystemExit:
            raise
        except Exception as exc:
            report.append(f"✗ {f.name[:34]:<36} {exc}")
            raise SystemExit(f"冒烟测试失败：{f.name} — {exc}")
    return report


def build_demos() -> None:
    py = sys.executable
    for f in SAMPLES:
        args = [py, str(ROOT / "src" / "build.py"), str(f)]
        r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            # PowerPoint 偶尔会被占住，重试一次基本都能过
            r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise SystemExit(f"重建示例失败：{f.name}\n{(r.stderr or '')[-600:]}")

    r = subprocess.run([py, str(ROOT / "tools" / "gen_web_rules.py")],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit(f"生成网页版规则失败\n{(r.stderr or '')[-600:]}")

    r = subprocess.run([py, str(ROOT / "tools" / "build_demo_js.py")],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit(f"打包示例失败\n{(r.stderr or '')[-600:]}")


def check_demos() -> None:
    """demo/ 里只能有 sample/ 自制课件的产物。真实课件一律不许进包。"""
    import json

    ok = {p.name for p in (ROOT / "sample").glob("*.pptx")}
    bad = []
    for p in sorted((ROOT / "demo").glob("*.json")):
        try:
            src = (json.loads(p.read_text(encoding="utf-8")).get("stats") or {}).get("source", "")
        except Exception:
            src = "?"
        if src not in ok:
            bad.append(f"{p.name}（来源：{src or '未知'}）")
    if bad:
        raise SystemExit("demo/ 里有不是 sample/ 生成的文件，可能含真实课件：\n  "
                         + "\n  ".join(bad)
                         + "\n先删掉再出包。")


def copy_tree() -> list[Path]:
    if (DIST / ".git").exists():
        raise SystemExit(f"{DIST} 是个 git 仓库，删掉会连提交历史一起没了。先确认再跑。")
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)

    for name in COPY:
        src = ROOT / name
        if not src.exists():
            print(f"  ! 缺少 {name}")
            continue
        dst = DIST / name
        if src.is_dir():
            shutil.copytree(src, dst,
                            ignore=shutil.ignore_patterns(*SKIP_DIRS, *SKIP_FILES))
        else:
            shutil.copy2(src, dst)
    return sorted(p for p in DIST.rglob("*") if p.is_file())


def make_zip() -> Path:
    out = ROOT / "dist" / "ncuai.zip"
    if out.exists():
        out.unlink()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(DIST.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(DIST))
    return out


def main() -> None:
    print(f"出包 {datetime.now():%Y-%m-%d %H:%M}")

    step("冒烟测试三份样例")
    for line in smoke():
        print("  " + line)

    step("回归测试")
    run_tests()

    step("重建示例数据")
    print("  跳过示例打包（页面已不展示成品，demo/ 不进仓库）")

    step("拷贝到 dist/ncuai")
    files = copy_tree()
    print(f"  {len(files)} 个文件")

    step("打 zip")
    z = make_zip()
    raw = sum(p.stat().st_size for p in files) / 1024
    print(f"  {z.name}：{z.stat().st_size / 1024:.0f} KB"
          f"（解压后 {raw:.0f} KB）")

    step("提交前自查")
    names = {p.relative_to(DIST).as_posix() for p in files}
    checks = [
        ("README.md 在根目录", "README.md" in names),
        ("PROCESS.md 在根目录", "PROCESS.md" in names),
        ("web/ 五个前端文件在", all(f"web/{n}" in names for n in ["index.html", "style.css", "app.js", "webanalyze.js", "rules.js"])),
        ("README 里的截图没丢", "assets/result.png" in names),
        ("没有课件/卷子进包",
         not any(n.startswith(("课件/", "卷子/")) for n in names)),
        ("没有 build/ 缓存", not any(n.startswith("build/") for n in names)),
        ("没有 __pycache__", not any("__pycache__" in n for n in names)),
    ]
    for label, ok in checks:
        print(f"  {'✓' if ok else '✗'} {label}")
    if not all(ok for _, ok in checks):
        raise SystemExit("自查没通过，先修")

    print("\n可以提交了。")


if __name__ == "__main__":
    main()

"""把 PPT 每页导出成图片，供"看原页"用。

用本机 PowerPoint（COM），只在本地服务有权限的环境下工作；
没有 PowerPoint 就返回 None，界面自动退化成不带缩略图的样子。
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PS1 = ROOT / "tools" / "export_slides.ps1"
POWERSHELL = Path(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe")

# PDF 的逐页渲染走 LibreOffice Kit（dsh 自带）。
# 这里不写死任何绝对路径——那会把开发者的磁盘结构带进仓库。
# 依次尝试：环境变量 → 从 DSH_INSTALL_DIR 推 → 没有（只是 PDF 少个缩略图）。
def _guess_kit() -> tuple[Path, Path] | None:
    """从 DSH 暴露的安装目录推出 node 和 LibreOffice Kit 的位置。"""
    install = os.environ.get("DSH_INSTALL_DIR") or ""
    p = Path(install) if install else None
    while p and p.parent != p:
        if p.name == "resources":
            node = (p / "runtime" / "primary-runtime" / "dependencies"
                    / "node" / "bin" / "node.exe")
            cli = (p / "app.asar.unpacked" / "dsh" / "node_modules" / "@deepseek-ai"
                   / "libreoffice-kit" / "lib" / "cli.js")
            if node.exists() and cli.exists():
                return node, cli
            return None
        p = p.parent
    return None


def kit_paths() -> tuple[Path, Path] | None:
    """找 LibreOffice Kit 的位置。找不到就返回 None——那只是没有 PDF 缩略图，不影响主流程。"""
    node = os.environ.get("LO_KIT_NODE")
    cli = os.environ.get("LO_KIT_CLI")
    if node and cli and Path(node).exists() and Path(cli).exists():
        return Path(node), Path(cli)
    return _guess_kit()


def _render_pdf(src: Path, out: Path) -> bool:
    """把 PDF 每一页渲成 PNG。慢（60 页约 20 秒），但之后点页码就能看原页。"""
    paths = kit_paths()
    if not paths:
        return False
    try:
        r = subprocess.run([str(paths[0]), str(paths[1]), "render",
                            "--input", str(src), "--output-dir", str(out)],
                           capture_output=True, timeout=600,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print(f"  [PDF 渲染失败] {str(r.stderr or r.stdout)[:150]}")
            return False
        return any(out.glob("*.png"))
    except Exception as exc:
        print(f"  [PDF 渲染异常] {str(exc)[:150]}")
        return False


def _run(args: list[str], timeout: int = 240) -> subprocess.CompletedProcess:
    """调 PowerShell 脚本。走子进程是为了不把 COM 对象带进主进程。"""
    return subprocess.run(
        [str(POWERSHELL), "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", str(PS1), *args],
        capture_output=True, timeout=timeout, encoding="utf-8", errors="replace",
    )


def export(src: Path, media_root: Path) -> tuple[dict[int, str] | None, str]:
    """返回 ({页码: 图片 URL}, 内容哈希)。导出不了就返回 (None, 哈希)。"""
    suffix = src.suffix.lower()
    if suffix not in (".pptx", ".pdf"):
        return None, ""

    key = hashlib.sha1(src.read_bytes()).hexdigest()[:12]
    out = media_root / key

    if not (out / "p01.png").exists():
        media_root.mkdir(parents=True, exist_ok=True)
        if suffix == ".pdf":
            # kit 要求 --output-dir 是个还不存在的目录；之前失败留下的空目录要先清掉
            if out.exists() and not any(out.iterdir()):
                out.rmdir()
            if not _render_pdf(src, out):
                return None, key
            pngs = sorted(out.glob("*.png"))
        else:
            out.mkdir(parents=True, exist_ok=True)
            if not POWERSHELL.exists() or not PS1.exists():
                return None, key
            try:
                r = _run(["-Path", str(src), "-OutDir", str(out)])
            except Exception:
                return None, key
            if r.returncode != 0:
                return None, key
            pngs = sorted(out.glob("*.PNG"),
                          key=lambda p: int(re.sub(r"\D", "", p.stem) or 0))

        if not pngs:
            return None, key
        for i, f in enumerate(pngs, 1):
            f.rename(out / f"p{i:02d}.png")

    count = len(list(out.glob("p*.png")))
    if not count:
        return None, key
    return {i: f"/media/{key}/p{i:02d}.png" for i in range(1, count + 1)}, key


def cleanup(media_root: Path, keep: int = 12) -> None:
    """缓存别无限长，只留最近几次。"""
    dirs = [d for d in media_root.iterdir() if d.is_dir()] if media_root.exists() else []
    dirs.sort(key=lambda d: d.stat().st_mtime, reverse=True)
    for d in dirs[keep:]:
        for f in d.glob("*"):
            f.unlink(missing_ok=True)
        try:
            d.rmdir()
        except OSError:
            pass

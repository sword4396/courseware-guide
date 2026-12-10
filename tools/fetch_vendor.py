"""把纯 Python 依赖下载到 vendor/，不动系统环境。

为什么不用 pip：这个环境的临时目录会被拦，pip 解包到最后一步失败。
wheel 就是 zip，源码包就是 tar.gz，自己下自己解更稳。

    python tools/fetch_vendor.py pypdf
    python tools/fetch_vendor.py jieba
"""

from __future__ import annotations

import json
import platform
import shutil
import re
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "vendor"
CACHE = ROOT / "build" / "_sdist"


def check_pkg(pkg: str) -> None:
    """pkg 只能是个包名。放任它等于放任 rmtree(VENDOR / "..") 删项目根。"""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,60}", pkg) or ".." in pkg:
        raise SystemExit(f"包名不合法：{pkg!r}")


def pick_wheel(urls: list[dict]) -> dict | None:
    """在同一个版本的所有文件里，挑出本机 python 能装的那个。"""
    tag = f"cp{sys.version_info.major}{sys.version_info.minor}"
    machine = platform.machine().lower()
    plat = "win_amd64" if sys.platform == "win32" else (
        "manylinux" if machine in ("x86_64", "amd64") else machine)

    def score(u: dict) -> int:
        n = u["filename"].lower()
        if not n.endswith(".whl"):
            return -1
        s = 0
        if "win_amd64" in n:
            s += 8
        elif "none-any" in n:
            s += 7
        elif plat in n:
            s += 5
        else:
            return -1
        if tag in n:
            s += 4
        elif "abi3" in n:
            s += 3
        if "musllinux" in n:
            s -= 6
        return s

    ranked = sorted(urls, key=score, reverse=True)
    if not ranked or score(ranked[0]) < 0:
        return None
    return ranked[0]


def install_wheel(url: str, filename: str) -> None:
    tmp = CACHE.parent / filename
    tmp.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(url, tmp)
    with zipfile.ZipFile(tmp) as zf:
        zf.extractall(VENDOR)
    tmp.unlink(missing_ok=True)


def install_sdist(pkg: str, url: str, filename: str) -> None:
    """源码包：解开后把里面的包目录整个拷进 vendor/。"""
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = CACHE / filename
    urllib.request.urlretrieve(url, tmp)

    if filename.endswith(".zip"):
        with zipfile.ZipFile(tmp) as zf:
            zf.extractall(CACHE)
    else:
        with tarfile.open(tmp) as tf:
            tf.extractall(CACHE)

    roots = [p for p in CACHE.iterdir() if p.is_dir()]
    roots.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    if not roots:
        raise SystemExit(f"{pkg}: 解压后没有目录")

    for root in roots:
        for cand in (root, root / "src"):
            target_pkg = cand / pkg
            if target_pkg.is_dir():
                dest = VENDOR / pkg
                if dest.exists():
                    shutil.rmtree(dest)
                shutil.copytree(target_pkg, dest)
                print(f"  -> {dest}")
                shutil.rmtree(root, ignore_errors=True)
                return
    raise SystemExit(f"{pkg}: 源码包里没找到包目录 {pkg}/")


def main() -> None:
    for name in sys.argv[1:]:
        check_pkg(name)
    pkg = sys.argv[1] if len(sys.argv) > 1 else "pypdf"
    meta = json.load(urllib.request.urlopen(f"https://pypi.org/pypi/{pkg}/json", timeout=30))
    version = meta["info"]["version"]
    VENDOR.mkdir(exist_ok=True)

    wheel = pick_wheel(meta["urls"])
    if wheel is not None:
        print(f"{pkg} {version} -> {wheel['filename']}")
        install_wheel(wheel["url"], wheel["filename"])
        print(f"解压到 {VENDOR}")
        return

    sdists = [u for u in meta["urls"] if u["filename"].endswith((".tar.gz", ".zip"))]
    if not sdists:
        raise SystemExit(f"{pkg}: 既没有 wheel 也没有源码包")
    s = sdists[0]
    print(f"{pkg} {version} 只发了源码包，用 {s['filename']}")
    install_sdist(pkg, s["url"], s["filename"])


if __name__ == "__main__":
    main()

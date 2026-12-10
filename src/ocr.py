"""文字 OCR：调 Windows 自带的识别引擎（Windows.Media.Ocr），零安装。

为什么走 PowerShell：Windows 的 OCR 是 WinRT 组件，Python 直接调要装 winrt 包；
用系统自带的 Windows PowerShell 5.1 中转一下，什么依赖都不用装。

对外只有两个函数：
    available()          -> 这台机器能不能用
    ocr_lines(path)      -> 图片里的文字，按行返回
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PS1 = ROOT / "tools" / "win_ocr.ps1"
POWERSHELL = Path(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe")

_cache: dict[str, object] = {}


def _run(args: list[str], timeout: int = 90) -> subprocess.CompletedProcess:
    """调 PowerShell 里的 OCR 桥。超时就当这一页没认出来，不中断整份。"""
    return subprocess.run(
        [str(POWERSHELL), "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", str(PS1), *args],
        capture_output=True, timeout=timeout,
        encoding="utf-8", errors="replace",
    )


def available() -> bool:
    """系统有没有 Windows.Media.Ocr。有的机器（精简版系统）没有，那就跳过 OCR。"""
    if "ok" in _cache:
        return bool(_cache["ok"])
    ok = False
    try:
        r = _run(["-List"], timeout=30)
        ok = r.returncode == 0 and "zh" in (r.stdout or "") + (r.stderr or "")
    except Exception:
        ok = False
    _cache["ok"] = ok
    return ok


def ocr_words(image_path: str | Path) -> dict:
    """返回 {"width", "height", "words": [{t,x,y,w,h}]}。"""
    r = _run(["-Path", str(image_path)])
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "ocr failed").strip()[:300])
    out = (r.stdout or "").strip()
    start = out.find("{")
    if start < 0:
        raise RuntimeError("OCR 没有返回 JSON")
    return json.loads(out[start:])


def words_to_lines(words: list[dict]) -> list[str]:
    """按 y 坐标归行，再按 x 排序拼起来。中文不加空格，英文加。"""
    if not words:
        return []

    rows: list[dict] = []
    for w in sorted(words, key=lambda w: (w["y"], w["x"])):
        cy = w["y"] + w["h"] / 2
        for row in rows:
            # 用中心线比较，别用顶边——标点符号很矮，顶边会飘出这一行
            if abs(cy - row["cy"]) <= max(9, 0.6 * max(row["h"], w["h"])):
                row["cy"] = (row["cy"] * len(row["items"]) + cy) / (len(row["items"]) + 1)
                row["h"] = max(row["h"], w["h"])
                row["items"].append(w)
                break
        else:
            rows.append({"cy": cy, "h": w["h"], "items": [w]})

    lines = []
    for row in sorted(rows, key=lambda r: r["cy"]):
        items = sorted(row["items"], key=lambda w: w["x"])
        buf, prev_end = "", None
        for it in items:
            t = it["t"]
            if buf and prev_end is not None:
                need = (t[:1].isascii() and t[:1].isalnum()) or \
                       (buf[-1:].isascii() and buf[-1:].isalnum())
                if need and it["x"] - prev_end > 4:
                    buf += " "
            buf += t
            prev_end = it["x"] + it["w"]
        line = buf.strip()
        if line:
            lines.append(line)
    return lines


def ocr_lines(image_path: str | Path) -> list[str]:
    """认一页图，返回若干行文字。行序按坐标从上到下排过。"""
    return words_to_lines(ocr_words(image_path).get("words", []))


def ocr_bytes(blob: bytes, suffix: str = ".png") -> list[str]:
    """给一段图片字节（比如 PPT 里内嵌的图片）。"""
    # 系统临时目录不一定可写，放工作区里更稳
    cache = ROOT / "build" / "_ocr"
    cache.mkdir(parents=True, exist_ok=True)
    tmp = cache / f"blob_{abs(hash(blob)) % 10**8}{suffix}"
    tmp.write_bytes(blob)
    try:
        return ocr_lines(tmp)
    finally:
        tmp.unlink(missing_ok=True)


def _self_test() -> None:
    """手动跑一下：python src/ocr.py <某张图>，用来确认 OCR 桥是通的。"""
    if not available():
        print("Windows OCR 不可用")
        return
    r = _run(["-List"], timeout=30)
    print("可用的识别语言:", r.stdout.strip())


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        _self_test()
    else:
        for line in ocr_lines(sys.argv[1]):
            print(line)

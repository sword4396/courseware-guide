"""把 dist/ncuai 发布成一个 GitHub 仓库（走 api.github.com，不需要 git）。

为什么不用 git：这台机器上 github.com 的 DNS 被污染，git push 走不通，
但 api.github.com 是通的。

**全部文件一次提交**（走 Git Data API 的 blob/tree/commit）：
早期版本是一个文件一个 PUT，40 个文件就是 40 次提交——GitHub Pages 会被触发
40 次构建，互相撞车，页面直接挂掉。现在只有一个 commit、一次构建。

    set GITHUB_TOKEN=github_pat_xxx
    python tools/publish.py            # 默认仓库名 courseware-guide

需要 token 的权限（fine-grained）：
    Contents        Read and write
    Administration  Read and write
"""

from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "dist" / "ncuai"
API = "https://api.github.com"
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()

# 把 --fresh 这类开关挑出去，别让它被当成仓库名（踩过：建出一个叫 "--fresh" 的仓库）
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
FRESH = "--fresh" in sys.argv
REPO = ARGS[0] if ARGS else "courseware-guide"
BRANCH = "main"
DESC = "把课件变成能跳回原页的复习材料：本地运行，不要 API key"


def call(method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        API + path, data=data, method=method,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "guide-publisher",
            **({"Content-Type": "application/json"} if data else {}),
        })
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(body)
        except Exception:
            return e.code, {"message": body[:300]}


# 绝不能进公开仓库的东西（.gitignore 只管 git，不管这个脚本）
SKIP_PARTS = {"__pycache__", "build", "课件", "卷子", "vendor", "dist", ".git"}
SKIP_SUFFIX = {".pyc", ".env", ".log"}


def files() -> list[Path]:
    out = []
    for p in sorted(SRC.rglob("*")):
        if not p.is_file():
            continue
        # 按"相对 SRC"的路径判断，否则 dist/ 这一层会把所有文件都排掉
        rel_parts = set(p.relative_to(SRC).parts[:-1])
        if SKIP_PARTS & rel_parts or p.suffix.lower() in SKIP_SUFFIX:
            print(f"  [跳过] {p.relative_to(SRC)}")
            continue
        out.append(p)
    return out


def ensure_repo(owner: str) -> None:
    code, _ = call("GET", f"/repos/{owner}/{REPO}")
    if code == 200:
        print(f"仓库已存在：{owner}/{REPO}")
        return
    code, repo = call("POST", "/user/repos", {
        "name": REPO, "description": DESC, "private": False,
        "has_issues": True, "has_wiki": False,
    })
    if code == 201:
        print(f"新建仓库：{repo['full_name']}")
    elif code == 422:
        print(f"仓库已存在：{owner}/{REPO}")
    else:
        raise SystemExit(f"建仓库失败（{code}）：{repo.get('message')}")


def head_sha(owner: str) -> str | None:
    """当前分支的最新提交；空仓库返回 None。"""
    code, data = call("GET", f"/repos/{owner}/{REPO}/git/ref/heads/{BRANCH}")
    if code == 200:
        return data["object"]["sha"]
    return None


def push_one_commit(owner: str, paths: list[Path], fresh: bool = False) -> str:
    """所有文件一次提交。返回新 commit 的 sha。

    fresh=True 时创建一个"孤儿提交"（没有父提交），用于把历史清成一条。
    """
    head = None if fresh else head_sha(owner)

    # 1) 每个文件先变成 blob
    entries = []
    for p in paths:
        rel = p.relative_to(SRC).as_posix()
        code, blob = call("POST", f"/repos/{owner}/{REPO}/git/blobs", {
            "content": base64.b64encode(p.read_bytes()).decode(),
            "encoding": "base64",
        })
        if code not in (200, 201):
            raise SystemExit(f"上传 {rel} 失败：{blob.get('message')}")
        entries.append({"path": rel, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        print(f"  ✓ {rel}")

    # 2) 一次性组成树
    tree_payload: dict = {"tree": entries}
    if head:
        code, commit = call("GET", f"/repos/{owner}/{REPO}/git/commits/{head}")
        if code == 200:
            tree_payload["base_tree"] = commit["tree"]["sha"]
    code, tree = call("POST", f"/repos/{owner}/{REPO}/git/trees", tree_payload)
    if code not in (200, 201):
        raise SystemExit(f"建树失败：{tree.get('message')}")

    # 3) 一个提交
    payload: dict = {
        "message": "publish: 更新课件复习指南",
        "tree": tree["sha"],
        # 不写这两行，GitHub 会用账号主邮箱（会暴露 QQ 邮箱）。
        # noreply 地址是 GitHub 官方给的替身，不泄露真实邮箱。
        "author": {"name": "sword4396", "email": "sword4396@users.noreply.github.com"},
        "committer": {"name": "sword4396", "email": "sword4396@users.noreply.github.com"},
    }
    if head:
        payload["parents"] = [head]
    code, new_commit = call("POST", f"/repos/{owner}/{REPO}/git/commits", payload)
    if code not in (200, 201):
        raise SystemExit(f"提交失败：{new_commit.get('message')}")

    # 4) 移动分支指针
    if head or fresh:
        code, _ = call("PATCH", f"/repos/{owner}/{REPO}/git/refs/heads/{BRANCH}",
                       {"sha": new_commit["sha"], "force": True})
    else:
        code, _ = call("POST", f"/repos/{owner}/{REPO}/git/refs",
                       {"ref": f"refs/heads/{BRANCH}", "sha": new_commit["sha"]})
    if code not in (200, 201):
        raise SystemExit("更新分支失败")
    return new_commit["sha"]


def main() -> None:
    if not TOKEN:
        raise SystemExit("先设置环境变量 GITHUB_TOKEN（见文件头注释）")
    if not SRC.is_dir():
        raise SystemExit(f"找不到 {SRC}，先跑 python tools/release.py")

    code, me = call("GET", "/user")
    if code != 200:
        raise SystemExit(f"token 无效（{code}）：{me.get('message')}")
    owner = me["login"]
    print(f"账号：{owner}")

    ensure_repo(owner)

    paths = files()
    fresh = FRESH
    if fresh:
        print("清空历史：这次会建一个没有父提交的初始提交")
    print(f"准备提交 {len(paths)} 个文件（一个 commit）……")
    sha = push_one_commit(owner, paths, fresh=fresh)

    url = f"https://github.com/{owner}/{REPO}"
    print(f"\n完成：一个提交（{sha[:8]}）推送了 {len(paths)} 个文件")
    print(f"仓库地址：{url}")
    print(f"在线演示：https://{owner}.github.io/{REPO}/web/")


if __name__ == "__main__":
    main()

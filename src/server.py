"""本地服务：在浏览器里上传课件 → 直接出摘要。

只用标准库，不装 Flask 之类的东西。
    python src/server.py

地址固定在本机 127.0.0.1，外部访问不到；文件上传后只在本进程里解析，落盘在临时目录，用完即删。
"""

from __future__ import annotations

import json
import re
import mimetypes
import sys
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
DEMO = ROOT / "demo"
sys.path.insert(0, str(ROOT / "vendor"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build import analyze  # noqa: E402

try:
    import terms as terms_mod
except Exception:
    terms_mod = None

MAX_BYTES = 120 * 1024 * 1024  # 课件再大也就几十兆

# 内存里存最近几份解析结果，真题匹配要用
DECKS: dict[str, dict] = {}
MAX_DECKS = 4
# 历史记录的 key 只可能是 hash 前缀，形如 "a1b2c3d4e5f6"；
# 不加这条，?key=../../demo/xxx 能读到任意 .json
KEY_RE = re.compile(r"^[0-9a-f]{8,40}$")


def _keep(key: str, data: dict) -> None:
    """放进内存缓存，同时落盘一份。最近处理的几份留在 DECKS 里，重启也能从磁盘捞回来。"""
    if len(DECKS) >= MAX_DECKS and key not in DECKS:
        DECKS.pop(next(iter(DECKS)))
    DECKS[key] = data
    _save(key, data)


# 历史记录落盘：服务重启后，"最近处理的"还能点开
DECKS_DIR = ROOT / "build" / "decks"
MAX_SAVED = 30


def _save(key: str, data: dict) -> None:
    """把结果写到 build/decks/<key>.json。只留最近 30 份，避免越攒越多。"""
    try:
        DECKS_DIR.mkdir(parents=True, exist_ok=True)
        (DECKS_DIR / f"{key}.json").write_text(
            json.dumps(_public(data), ensure_ascii=False), encoding="utf-8")
        old = sorted(DECKS_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime)
        for p in old[:-MAX_SAVED]:
            p.unlink(missing_ok=True)
    except Exception:
        pass


def _load(key: str) -> dict | None:
    """从磁盘读回一份旧结果。服务重启后「历史」还能点开，靠的就是它。"""
    f = DECKS_DIR / f"{key}.json"
    if not key or not f.exists():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return None


def _public(data: dict) -> dict:
    """把只在服务端用的字段剔掉再发给前端。"""
    return {k: v for k, v in data.items() if not k.startswith("_")}


def _read_any(path: Path) -> str:
    """读素材（真题）里的纯文字。只要文字，不关心排版。"""
    suf = path.suffix.lower()
    if suf == ".pdf":
        from pypdf import PdfReader

        return "\n".join((pg.extract_text() or "") for pg in PdfReader(str(path)).pages)
    if suf == ".pptx":
        from pptx import Presentation

        out = []
        for slide in Presentation(str(path)).slides:
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False):
                    out.append(shape.text_frame.text)
        return "\n".join(out)
    return path.read_text(encoding="utf-8", errors="replace")


def match_paper(paper_text: str, page_texts: list[list]) -> dict[int, list[str]]:
    """真题里出现的名词，落在课件哪几页。"""
    if terms_mod is None:
        return {}
    toks = terms_mod.text_terms(paper_text, 80)
    hits: dict[int, list[str]] = {}
    for page, text in page_texts:
        got = [t for t in toks if t in text]
        if got:
            hits[int(page)] = got
    return hits


class LocalServer(ThreadingHTTPServer):
    # Windows 上 SO_REUSEADDR 会让同一个端口被重复绑定，
    # 于是"端口被占用就换一个"的逻辑根本不触发，三个实例都报同一个地址。
    allow_reuse_address = False


class Handler(BaseHTTPRequestHandler):
    server_version = "Guide/1.0"
    protocol_version = "HTTP/1.1"

    # ---------------------------------------------------------- 工具
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        """发原始字节。图片、HTML、JSON 都走这里，差别只在 Content-Type。"""
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj: dict, code: int = 200) -> None:
        """发 JSON。前端所有接口的返回都是这一种格式：{ok: true/false, ...}。"""
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def log_message(self, fmt: str, *args) -> None:
        """默认实现会往 stderr 刷每一行请求，太吵，这里只记错误。"""
        sys.stderr.write("  %s\n" % (fmt % args))

    # ---------------------------------------------------------- GET
    def do_GET(self) -> None:
        """所有读操作：页面、静态资源、历史记录取回。"""
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        # 历史记录点回来时，从内存缓存里取（不过期、不重算）
        if path == "/api/deck":
            from urllib.parse import parse_qs

            key = parse_qs(parsed.query).get("key", [""])[0]
            if not KEY_RE.match(key):
                self._json({"ok": False, "error": "记录编号不对"}, 404)
                return
            data = DECKS.get(key) or _load(key)
            if data:
                if key not in DECKS:
                    DECKS[key] = data
                self._json({"ok": True, "data": _public(data)})
            else:
                self._json({"ok": False,
                            "error": "这份记录找不到了，重新上传一次就好"}, 404)
            return

        if path == "/":
            path = "/index.html"

        base = DEMO if path.startswith("/demo/") else (
            ROOT / "build" / "media" if path.startswith("/media/") else WEB)
        if path.startswith("/demo/"):
            name = path[len("/demo/"):]
        elif path.startswith("/media/"):
            name = path[len("/media/"):]
        else:
            name = path.lstrip("/")
        target = (base / name).resolve()

        if base not in target.parents and target != base:
            self._send(403, b"forbidden", "text/plain; charset=utf-8")
            return
        if not target.is_file():
            self._send(404, "找不到这个文件".encode(), "text/plain; charset=utf-8")
            return

        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        self._send(200, target.read_bytes(), ctype)

    # ---------------------------------------------------------- POST
    def do_POST(self) -> None:
        """两个写操作：分析课件、匹配真题。失败原因原样返回给前端。"""
        route = urlparse(self.path).path
        try:
            if route == "/api/analyze":
                self._analyze()
            elif route == "/api/paper":
                self._paper()
            else:
                self._json({"ok": False, "error": "未知接口"}, 404)
        except SystemExit as exc:  # build.load 缺依赖时抛的是 SystemExit
            self._json({"ok": False, "error": str(exc)[:400]})
        except Exception as exc:  # 失败原因原样交给前端，别吞掉
            msg = str(exc)
            if "No module named" in msg:
                # 缺依赖时别让用户对着英文报错发愣
                mod = msg.split("No module named")[-1].strip().strip("'\"")
                pkg = {"pptx": "python-pptx", "pypdf": "pypdf", "jieba": "jieba"}.get(mod, mod)
                msg = (f"这台机器还没装 {pkg}，读不了这种文件。\n"
                       f"在项目目录里运行：pip install {pkg}")
            self._json({"ok": False, "error": msg[:400]})

    def _read_upload(self, allowed: tuple[str, ...]) -> tuple[Path, str] | None:
        """把请求体落到临时文件。名字用 uuid，用完就删，不会和你的文件混。"""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            self._json({"ok": False, "error": "没有收到文件"}, 400)
            return None
        if length > MAX_BYTES:
            self._json({"ok": False, "error": "文件太大（上限 120 MB）"}, 413)
            return None

        name = unquote(self.headers.get("X-Filename") or "")
        suffix = Path(name).suffix.lower()
        if suffix not in allowed:
            self._json({"ok": False,
                        "error": f"只支持 {' / '.join(allowed)}（收到 {suffix or '未知格式'}）"})
            return None

        uploads = ROOT / "build" / "_uploads"
        uploads.mkdir(parents=True, exist_ok=True)
        tmp = uploads / f"upload-{uuid.uuid4().hex[:10]}{suffix}"
        tmp.write_bytes(self.rfile.read(length))
        return tmp, name

    def _analyze(self) -> None:
        """分析一份课件：解析 → 打分 → 挂原页图 → 存缓存。"""
        got = self._read_upload((".pptx", ".ppt", ".pdf"))
        if got is None:
            return
        tmp, name = got
        try:
            data = analyze(tmp, name)
            key = data.get("key") or uuid.uuid4().hex[:12]
            data["key"] = key
            _keep(key, data)
            out = _public(data)
            out.update(ok=True, filename=name)
            self._json(out)
        finally:
            tmp.unlink(missing_ok=True)

    def _paper(self) -> None:
        """把一份真题里的名词，和课件每一页对上，返回每页命中了哪些词。"""
        key = self.headers.get("X-Key") or ""
        if key not in DECKS:
            self._json({"ok": False, "error": "课件已过期，请重新上传课件"}, 409)
            return
        got = self._read_upload((".pdf", ".pptx", ".ppt", ".txt"))
        if got is None:
            return
        tmp, _ = got
        try:
            text = _read_any(tmp)
        finally:
            tmp.unlink(missing_ok=True)

        deck = DECKS[key]
        hits = match_paper(text, deck.get("_page_texts", []))
        if not hits:
            self._json({"ok": True, "exam": {"pages": 0, "terms": []},
                        "data": _public(deck), "note": "真题里没匹配到这份课件的任何一页"})
            return

        hit_terms = sorted({t for v in hits.values() for t in v})
        for sec in deck["sections"]:
            pages = set(sec.get("pageList", []))
            sec["exam_pages"] = len(pages & set(hits))
            for k in sec["kps"]:
                k["exam"] = len(hits.get(k["page"], []))
            # 靠真题命中重排：考过的往后考前
            sec["kps"].sort(key=lambda k: (-k.get("exam", 0), -k.get("score", 0)))
        deck["exam"] = {"pages": len(hits), "terms": hit_terms[:12]}

        self._json({"ok": True, "exam": deck["exam"], "data": _public(deck)})


def main() -> None:
    """起服务。端口 8765 起试，被占用就往后挪一个，最多试到 8789。"""
    # 先把"能不能读文件"这件事说清楚，别等用户传上来才报错
    try:
        missing = analyze.__globals__["missing_deps"]()
    except Exception:
        missing = []
    if missing:
        pkgs = " ".join(pkg for _, pkg in missing)
        print(f"\n  [!] 这台机器还缺依赖：{'、'.join(pkg for _, pkg in missing)}")
        print(f"      受影响的是：{' / '.join('.' + m for m, _ in missing)} 格式，其它格式照常")
        print(f"      装一下：pip install {pkgs}")
        print("      （页面照样能开，三份成品示例不需要任何依赖）\n")

    # 上次异常退出可能留下临时上传文件，启动时先清掉
    stale = ROOT / "build" / "_uploads"
    if stale.exists():
        for f in stale.glob("upload-*"):
            try:
                f.unlink()
            except OSError:
                pass

    server = None
    port = 0
    for candidate in range(8765, 8790):
        try:
            server = LocalServer(("127.0.0.1", candidate), Handler)
            port = candidate
            break
        except OSError:
            continue
    if server is None:
        raise SystemExit("8765-8789 都被占用了")

    url = f"http://127.0.0.1:{port}/"
    print(f"\n  已启动：{url}\n  按 Ctrl+C 停止\n")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  已停止。")


if __name__ == "__main__":
    main()

#
# Proot-Distro - manage proot containers.
#
# Created by Sylirre <sylirre@termux.dev> for Termux project.
# Development assisted by Claude Code (https://claude.ai/code).
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.
#

# Architecture: `pd web` — the local management panel, in-process.
#
# The panel is a stdlib ThreadingHTTPServer inside the pd process. It
# never re-spawns pd with argv: fast reads call the non-printing data
# layer directly (paths.installed_container_names, settings.list_settings,
# i18n.get_language, mirrors.*), and long or chatty operations run the
# very command entry points the CLI dispatches to (command_install,
# command_update, command_mirror, command_remove) through a fabricated
# argparse.Namespace — the same code paths `pd install` takes, minus the
# process boundary.
#
# Output capture: msg()/log_info() print to sys.stderr and plain print()
# to sys.stdout, both resolved at call time. A job swaps the two streams
# for thread-fed _LiveCapture sinks, so the panel console streams live.
# redirect_stdout/redirect_stderr are process-global, so exactly one job
# may run at a time (_JOB_GATE): a second POST gets a clear "busy"
# answer instead of interleaved captures. Sync handlers never print, so
# a running job cannot swallow their output.
#
# Exit codes: command modules report failure by sys.exit(rc) after
# crit_error(); inside a worker thread SystemExit only ends that thread,
# and the runner records the code. stdin is swapped for an empty buffer
# for the same reason — a stray input() raises EOFError (caught and
# reported) instead of hanging the job forever. ANSI color sequences
# are stripped per chunk: the panel process may run on a TTY where
# message.py initialized colors at import time.
#
# Security: binds 127.0.0.1 by default (--listen to override, with loud
# warnings); a random bearer token is created on first run and stored
# beside config.json (pd-web.json, 0600, directory 0700); every /api/*
# route except /api/login requires it (constant-time compare). Removals
# echo the container name and must name an installed container. No CORS
# headers are ever sent; the page is same-origin only.

"""``pd web`` — 本地 Web 管理面板（进程内 API，无子进程）。"""

from __future__ import annotations

import contextlib
import hmac
import io
import json
import os
import re
import secrets
import subprocess  # noqa: F401 — 仅文档需要；面板不再生成子进程
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

from proot_distro.constants import PROGRAM_NAME
from proot_distro.i18n import (
    _,
    AVAILABLE_LANGUAGES,
    SOURCE_CONFIG,
    get_language,
    get_language_source,
    normalize_locale,
    set_language,
)
from proot_distro.mirrors import (
    get_all_mirrors,
    load_active_mirror,
    resolve_registry_url,
)
from proot_distro.paths import installed_container_names
from proot_distro.settings import (
    SettingError,
    list_settings,
    reset_settings,
    set_setting,
)
from proot_distro.webui_page import HTML_PAGE, PANEL_VERSION

from proot_distro.commands.install import command_install
from proot_distro.commands.mirror import command_mirror
from proot_distro.commands.remove import command_remove
from proot_distro.commands.update import command_update
from proot_distro.commands.version import command_version

PD_WEB_VERSION = PANEL_VERSION
DEFAULT_PORT = 8799
DEFAULT_LISTEN = "127.0.0.1"
MAX_BODY = 65536          # 请求体上限（字节）
JOB_OUTPUT_CAP = 400_000  # 单个任务控制台最多保留的字符数
JOB_KEEP = 20             # 内存里最多保留多少个已结束任务
LOOPBACK = ("127.0.0.1", "::1", "localhost")

# 页面参数白名单（宽松但够用：真正的校验在各个命令/数据层里）。
_SAFE_ITEM = re.compile(r"^[a-z_]{1,32}$")
_SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]{1,64}$")     # 容器名
_SAFE_TARGET = re.compile(r"^[A-Za-z0-9._:/@+-]{1,256}$")  # 镜像引用 / 镜像源
_SAFE_LANG = re.compile(r"^[A-Za-z_@.]{2,32}$")
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def _strip_ansi(text: str) -> str:
    return _ANSI.sub("", text)


# ---------------------------------------------------------------------------
# token
# ---------------------------------------------------------------------------

def _token_path() -> str:
    """pd-web.json 放在 config.json 旁边，随用户配置一起备份。"""
    from proot_distro.config import CONFIG_FILE
    return os.path.join(os.path.dirname(CONFIG_FILE), "pd-web.json")


def _load_or_create_token(explicit=None):
    """返回 (token, 保存路径或 None)。--token 优先，其次文件，最后新建。"""
    if explicit:
        return explicit, None
    path = _token_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            tok = (json.load(f) or {}).get("token") or ""
        if len(tok) >= 16:
            return tok, path
    except (OSError, ValueError):
        pass
    tok = secrets.token_urlsafe(24)
    try:
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"token": tok}, f)
        os.chmod(path, 0o600)
    except OSError as e:
        print(f"[!] token 文件写不进去（{path}）：{e}", file=sys.stderr)
    return tok, path


# ---------------------------------------------------------------------------
# 任务：进程内执行 + 实时捕获
# ---------------------------------------------------------------------------

class _LiveCapture(io.TextIOBase):
    """一个喂给 redirect_stdout/stderr 的接收器，写入即进任务缓冲。"""

    def __init__(self, job):
        self._job = job

    def write(self, s):
        if not s:
            return 0
        clean = _ANSI.sub("", s)
        with self._job.lock:
            self._job.chunks.append(clean)
            self._job.size += len(clean)
            while (self._job.size > JOB_OUTPUT_CAP
                   and len(self._job.chunks) > 1):
                self._job.size -= len(self._job.chunks.pop(0))
                self._job.truncated = True
        return len(s)

    def flush(self):
        pass

    def isatty(self):
        return False


class _Job:
    """一个进程内任务：标题 + 可调用 + 捕获到的输出。"""

    def __init__(self, title, fn, args=()):
        self.id = secrets.token_hex(4)
        self.title = title
        self.fn = fn
        self.fn_args = args
        self.chunks = []
        self.size = 0
        self.truncated = False
        self.lock = threading.Lock()
        self.started = time.time()
        self.ended = None
        self.exit_code = None

    def text(self):
        with self.lock:
            return "".join(self.chunks)

    def snapshot(self):
        return {
            "id": self.id,
            "title": self.title,
            "running": self.exit_code is None,
            "exit_code": self.exit_code,
            "started": round(self.started, 1),
            "elapsed": round((self.ended or time.time()) - self.started, 1),
            "truncated": self.truncated,
            "output": self.text(),
        }


_JOB_GATE = threading.Lock()   # redirect_* 是进程级的：一次只跑一个任务
_JOBS: dict = {}
_JOBS_LOCK = threading.Lock()


def _start_job(title, fn, args=()):
    """启动一个任务；已有任务在跑时返回 None（调用方回 busy）。"""
    if not _JOB_GATE.acquire(blocking=False):
        return None
    job = _Job(title, fn, args)
    with _JOBS_LOCK:
        _JOBS[job.id] = job
    threading.Thread(target=_run_job, args=(job,), daemon=True).start()
    return job


def _run_job(job):
    out_cap = err_cap = _LiveCapture(job)
    old_stdin = sys.stdin
    try:
        # 换掉 stdin：万一命令里藏着 input()，EOFError 好过永远挂住。
        sys.stdin = io.StringIO("")
        with contextlib.redirect_stdout(out_cap), \
                contextlib.redirect_stderr(err_cap):
            job.fn(*job.fn_args)
        rc = 0
    except SystemExit as exc:
        rc = exc.code if isinstance(exc.code, int) else (1 if exc.code else 0)
    except EOFError:
        with job.lock:
            job.chunks.append("命令需要交互输入（stdin），Web 面板无法代劳。\n")
        rc = 1
    except KeyboardInterrupt:
        rc = 130
    except BaseException as exc:  # noqa: BLE001 — 面板进程不能因单条命令崩溃
        with job.lock:
            job.chunks.append("内部错误：%r\n" % (exc,))
        rc = 1
    finally:
        sys.stdin = old_stdin
        job.exit_code = rc
        job.ended = time.time()
        _JOB_GATE.release()
        with _JOBS_LOCK:
            done = [k for k, v in _JOBS.items() if v.exit_code is not None]
            for k in sorted(done, key=lambda k: _JOBS[k].ended)[:-JOB_KEEP]:
                del _JOBS[k]


def _capture_now(fn, *args):
    """在面板启动时（无任务并发）捕获一次函数的全部打印输出。"""
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            fn(*args)
    except SystemExit:
        pass
    return _strip_ansi((out.getvalue() + "\n" + err.getvalue()).strip())


# ---------------------------------------------------------------------------
# 各操作的进程内实现
# ---------------------------------------------------------------------------

def _job_install(target: str) -> _Job:
    ns = SimpleNamespace(image_ref=target, custom_container_name=None,
                         override_arch=None)
    return _start_job(f"创建容器 {target}", command_install, (ns,))


def _job_remove(name: str) -> _Job:
    ns = SimpleNamespace(target=name, image=False, override_arch=None,
                         verbose=False)
    return _start_job(f"删除容器 {name}", command_remove, (ns,))


def _job_update(check: bool, force: bool, scope: str) -> _Job:
    ns = SimpleNamespace(check=check, allow_insecure=False, force=force,
                         pd_only=scope == "pd", runtime_only=scope == "runtime")
    title = "检查更新" if check else "更新（%s）" % {
        "pd": "pd 本体", "runtime": "nproot 运行时", "all": "全部"}[scope]
    return _start_job(title, command_update, (ns,))


def _job_mirror(action: str, target=None, use_best=False) -> _Job:
    ns = SimpleNamespace(
        mirror_action=action, target=target, timeout=6.0,
        use_best=use_best, no_use=not use_best, json_output=False,
        reachable_only=False, quiet=False, allow_insecure=False,
        revert=False, mirror_provider=None,
    )
    if action == "test":
        return _start_job("镜像源测速", command_mirror, (ns,))
    if action == "use":
        return _start_job(f"切换镜像源 {target}", command_mirror, (ns,))
    return _start_job("清除镜像源配置", command_mirror, (ns,))


def _api_overview() -> dict:
    active = load_active_mirror() or {}
    return {
        "pd_web_version": PD_WEB_VERSION,
        "program": PROGRAM_NAME,
        "version_text": _PANEL_STATE["version_text"],
        "containers": installed_container_names(),
        "settings": [
            {"name": n, "value": v, "default": d,
             "is_default": is_def, "doc": _(doc)}
            for (n, v, d, is_def, doc) in list_settings()
        ],
        "languages": [
            {"code": c, "name": info.get("name", c)}
            for c, info in AVAILABLE_LANGUAGES.items()
        ],
        "lang": get_language(),
        "lang_source": get_language_source(),
        "mirrors": get_all_mirrors(),
        "mirror": {
            "id": active.get("id"),
            "url": resolve_registry_url(),
            "from_env": bool(os.environ.get("PD_REGISTRY_URL")),
        },
        "listen": _PANEL_STATE["listen"],
        "port": _PANEL_STATE["port"],
        "loopback": _PANEL_STATE["listen"] in LOOPBACK,
        "busy": _JOB_GATE.locked(),
    }


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

_PANEL_STATE = {
    "token": None, "listen": DEFAULT_LISTEN, "port": DEFAULT_PORT,
    "version_text": "",
}


class _PanelHandler(BaseHTTPRequestHandler):
    server_version = "pd-web/" + PD_WEB_VERSION

    # ---- 基础设施
    def log_message(self, fmt, *args):  # 成功请求不打访问日志
        pass

    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self):
        header = self.headers.get("Authorization", "")
        want = "Bearer " + _PANEL_STATE["token"]
        return hmac.compare_digest(header.encode(), want.encode())

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if n <= 0 or n > MAX_BODY:
            return None
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except (OSError, ValueError):
            return None

    def _api(self, fn):
        if not self._authorized():
            self._json({"error": "unauthorized"}, 401)
            return
        try:
            fn()
        except Exception as e:  # noqa: BLE001 —— 面板不能因单请求崩溃
            self._json({"error": "internal: %r" % e}, 500)

    # ---- 路由
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        elif path == "/api/overview":
            self._api(lambda: self._json(_api_overview()))
        elif path == "/api/jobs":
            def fn():
                with _JOBS_LOCK:
                    jobs = [j.snapshot() for j in _JOBS.values()]
                jobs.sort(key=lambda j: j["elapsed"] + j["started"],
                          reverse=True)
                self._json({"jobs": jobs[:12]})
            self._api(fn)
        else:
            m = re.fullmatch(r"/api/job/([0-9a-f]{8})", path)
            if m:
                def fn():
                    with _JOBS_LOCK:
                        job = _JOBS.get(m.group(1))
                    if not job:
                        self._json({"error": "no such job"}, 404)
                    else:
                        self._json(job.snapshot())
                self._api(fn)
            else:
                self._json({"error": "not found"}, 404)

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/login":
            data = self._body() or {}
            given = str(data.get("token", ""))
            if hmac.compare_digest(given.encode(),
                                    _PANEL_STATE["token"].encode()):
                self._json({"ok": True})
            else:
                self._json({"ok": False}, 401)
            return

        routes = {
            "/api/setting/put": self._r_setting_put,
            "/api/setting/reset": self._r_setting_reset,
            "/api/lang/use": self._r_lang_use,
            "/api/mirror/use": self._r_mirror_use,
            "/api/mirror/unset": self._r_mirror_unset,
            "/api/mirror/test": self._r_mirror_test,
            "/api/update": self._r_update,
            "/api/install": self._r_install,
            "/api/remove": self._r_remove,
        }
        if path in routes:
            self._api(routes[path])
            return
        self._json({"error": "not found"}, 404)

    # ---- POST 处理器
    def _job_answer(self, job):
        if job is None:
            self._json({"ok": False, "error": "已有一个任务在运行，等它结束再来"}, 409)
        else:
            self._json({"ok": True, "job": job.snapshot()}, 202)

    def _r_setting_put(self):
        d = self._body() or {}
        item, value = str(d.get("item", "")), str(d.get("value", ""))
        if not _SAFE_ITEM.match(item) or not value or len(value) > 256:
            self._json({"ok": False, "error": "item/value 不合法"}, 400)
            return
        try:
            stored = set_setting(item, value)
        except SettingError as e:
            self._json({"ok": False, "error": str(e)}, 400)
            return
        self._json({"ok": True, "value": stored})

    def _r_setting_reset(self):
        d = self._body() or {}
        item = str(d.get("item", "") or "")
        if item and not _SAFE_ITEM.match(item):
            self._json({"ok": False, "error": "item 不合法"}, 400)
            return
        try:
            removed = reset_settings(item or None)
        except SettingError as e:
            self._json({"ok": False, "error": str(e)}, 400)
            return
        self._json({"ok": True, "removed": removed})

    def _r_lang_use(self):
        d = self._body() or {}
        lang = normalize_locale(str(d.get("lang", "")))
        if lang is None:
            self._json({"ok": False,
                        "error": "不支持的 locale，可选项: %s"
                                 % ", ".join(sorted(AVAILABLE_LANGUAGES))},
                       400)
            return
        from proot_distro.config import save_user_config
        save_user_config({"language": lang})
        set_language(lang, SOURCE_CONFIG)
        self._json({"ok": True, "lang": get_language(),
                    "source": get_language_source()})

    def _r_mirror_use(self):
        d = self._body() or {}
        target = str(d.get("target", "")).strip()
        if not _SAFE_TARGET.match(target):
            self._json({"ok": False, "error": "镜像源标识不合法"}, 400)
            return
        self._job_answer(_job_mirror("use", target=target))

    def _r_mirror_unset(self):
        self._job_answer(_job_mirror("unset"))

    def _r_mirror_test(self):
        d = self._body() or {}
        self._job_answer(_job_mirror("test", use_best=bool(d.get("use_best"))))

    def _r_update(self):
        d = self._body() or {}
        scope = d.get("scope", "all")
        if scope not in ("all", "pd", "runtime"):
            self._json({"ok": False, "error": "scope 不合法"}, 400)
            return
        self._job_answer(_job_update(bool(d.get("check")),
                                      bool(d.get("force")), scope))

    def _r_install(self):
        d = self._body() or {}
        target = str(d.get("target", "")).strip()
        if not _SAFE_TARGET.match(target):
            self._json({"ok": False,
                        "error": "目标不合法：应形如 ubuntu:24.04 / alpine / "
                                 "docker.io/library/debian"}, 400)
            return
        self._job_answer(_job_install(target))

    def _r_remove(self):
        d = self._body() or {}
        name, confirm = str(d.get("name", "")), str(d.get("confirm", ""))
        if not _SAFE_NAME.match(name):
            self._json({"ok": False, "error": "容器名不合法"}, 400)
            return
        if name != confirm:
            self._json({"ok": False, "error": "确认失败：必须原样输入容器名"},
                       400)
            return
        if name not in installed_container_names():
            self._json({"ok": False, "error": "容器不存在"}, 404)
            return
        self._job_answer(_job_remove(name))


class _PanelServer(ThreadingHTTPServer):
    daemon_threads = True


def make_server(listen: str, port: int, token: str, version_text: str = ""):
    """构建面板服务器（port=0 时随机分配，便于测试）。"""
    _PANEL_STATE.update(token=token, listen=listen, port=port,
                        version_text=version_text)
    return _PanelServer((listen, port), _PanelHandler)


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------

def command_web(args) -> None:
    """``pd web`` dispatcher: 在本地起一个 Web 管理面板。"""
    listen = (getattr(args, "listen", None)
              or os.environ.get("PD_WEB_LISTEN") or DEFAULT_LISTEN)
    try:
        port = int(getattr(args, "port", None)
                   or os.environ.get("PD_WEB_PORT") or DEFAULT_PORT)
    except ValueError:
        port = DEFAULT_PORT
    token, token_path = _load_or_create_token(
        getattr(args, "token", None) or os.environ.get("PD_WEB_TOKEN"))

    # 版本块在启动时捕获一次：面板运行中不会再变（pd update 换的是磁盘上的
    # wheel，运行中的进程仍是旧代码，重启 pd web 才会换版本）。
    version_text = _capture_now(command_version)
    first_line = version_text.splitlines()[0] if version_text \
        else f"{PROGRAM_NAME} web panel"

    try:
        server = make_server(listen, port, token, version_text)
    except OSError as e:
        print(f"[!] 监听 {listen}:{port} 失败：{e}", file=sys.stderr)
        sys.exit(1)
    real_port = server.server_address[1]

    print("─" * 62)
    print(f"  pd-web v{PD_WEB_VERSION} — {PROGRAM_NAME} 管理面板（进程内 API）")
    print(f"  地址:  http://{listen}:{real_port}")
    shown = token[:6] + "…" + token[-4:] if len(token) > 16 else token
    src = f"（完整值见 {token_path}）" if token_path else "（来自 --token）"
    print(f"  token: {shown} {src}")
    print(f"  pd:    {first_line}")
    if listen not in LOOPBACK:
        print()
        print(f"  [!] 警告：正在监听非回环地址 {listen}。")
        print("      同一网络里的任何设备都能打开这个面板（token 之外再无防线），")
        print("      确认你知道自己在做什么。")
    print("─" * 62, flush=True)

    if getattr(args, "open", False):
        url = f"http://{'127.0.0.1' if listen == '0.0.0.0' else listen}:{real_port}"
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[i] 收到 Ctrl-C，关闭面板。")
    finally:
        server.server_close()

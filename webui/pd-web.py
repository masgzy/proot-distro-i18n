#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pd-web — proot-distro-i18n 的本地 Web 管理面板（单文件，仅标准库）。

用法
----
    python3 pd-web.py [--port 8799] [--listen 127.0.0.1]
                      [--token TOKEN] [--pd /path/to/pd] [--open]

环境变量: PD_WEB_PORT / PD_WEB_LISTEN / PD_WEB_TOKEN / PD_WEB_PD

安全模型
--------
- 默认只监听 127.0.0.1；改用 --listen 绑到别的地址时，终端与页面都会
  给出醒目警告（任何能访问该地址的人都能操作你的容器）。
- 除 /api/login 外所有 /api/* 都要求 Authorization: Bearer <token>。
- token 首次启动时随机生成，保存在
  Termux:  $PREFIX/etc/proot-distro/pd-web.json
  桌面:    ~/.config/proot-distro/pd-web.json   （文件 0600，目录 0700）
- 命令一律走 argv 列表（不经 shell），来自页面的参数先做白名单校验；
  删除容器必须回显容器名确认，且名字必须出现在 `pd list -q` 的结果里。
- 本面板只是薄封装：取值校验、原子写入、镜像源锁定都在 pd 本体里，
  页面上看到的原始输出就是 pd 的真实输出。
"""

from __future__ import annotations

import argparse
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PD_WEB_VERSION = "1.0.0"
DEFAULT_PORT = 8799
DEFAULT_LISTEN = "127.0.0.1"
MAX_BODY = 65536          # 请求体上限（字节）
JOB_OUTPUT_CAP = 400_000  # 单个任务控制台最多保留的字符数
JOB_KEEP = 20             # 内存里最多保留多少个已结束任务

PD_BIN = None
TOKEN = None
LISTEN = DEFAULT_LISTEN
PORT = DEFAULT_PORT
LOOPBACK = ("127.0.0.1", "::1", "localhost")

# 来自页面的参数白名单（宽松但够用：pd 本体还有第二层校验）
SAFE_ITEM = re.compile(r"^[a-z_]{1,32}$")
SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]{1,64}$")                     # 容器名
SAFE_VALUE = re.compile(r"^[\x20-\x7e]{1,256}$")            # ASCII 可见字符
SAFE_TARGET = re.compile(r"^[A-Za-z0-9._:/@+-]{1,256}$")    # 发行版名/镜像引用/镜像源 ID
SAFE_LANG = re.compile(r"^[A-Za-z_@.]{2,32}$")


# ---------------------------------------------------------------- pd 本体

def find_pd(explicit=None):
    """按优先级找到 pd 可执行文件。"""
    cands = []
    for hint in (explicit, os.environ.get("PD_WEB_PD")):
        if hint:
            cands.append(hint)
    prefix = os.environ.get("PREFIX", "")
    if prefix:
        cands.append(os.path.join(prefix, "bin", "pd"))
    cands += [shutil.which("pd"), shutil.which("proot-distro"),
              shutil.which("pdi18n")]
    cands.append(os.path.expanduser("~/.local/bin/pd"))
    for c in cands:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def pd_env():
    """子进程环境：关掉颜色/进度条动画，限制表格宽度，输出适合网页展示。"""
    env = dict(os.environ)
    env["PD_FORCE_NO_COLORS"] = "true"
    env["NO_COLOR"] = "1"
    env["COLUMNS"] = "100"
    env.pop("FORCE_COLOR", None)
    env.pop("PD_FORCE_COLORS", None)
    env.pop("CLICOLOR_FORCE", None)
    return env


def pd_run(args, timeout=60):
    """同步跑一条 pd 命令，返回 (exit_code, 合并后的输出文本)。"""
    try:
        cp = subprocess.run([PD_BIN] + args, capture_output=True, text=True,
                            timeout=timeout, env=pd_env())
    except subprocess.TimeoutExpired:
        return 124, "命令超时（%ds）：%s" % (timeout, " ".join(args))
    except OSError as e:
        return 127, "无法执行 %s：%s" % (PD_BIN, e)
    out = cp.stdout or ""
    err = cp.stderr or ""
    if err.strip():
        out = (out + "\n" + err) if out.strip() else err
    return cp.returncode, out.strip()


# ---------------------------------------------------------------- token

def config_dir():
    """pd-web 自己的配置目录（与 pd 的 config.json 同一处，便于一起备份）。"""
    prefix = os.environ.get("PREFIX")
    if prefix:
        return os.path.join(prefix, "etc", "proot-distro")
    xdg = os.environ.get("XDG_CONFIG_HOME") or os.path.join(
        os.path.expanduser("~"), ".config")
    return os.path.join(xdg, "proot-distro")


def load_or_create_token(explicit):
    """返回 (token, 保存路径或 None)。explicit 优先，其次文件，最后新建。"""
    if explicit:
        return explicit, None
    path = os.path.join(config_dir(), "pd-web.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            tok = (json.load(f) or {}).get("token") or ""
        if len(tok) >= 16:
            return tok, path
    except (OSError, ValueError):
        pass
    tok = secrets.token_urlsafe(24)
    try:
        os.makedirs(config_dir(), mode=0o700, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"token": tok}, f)
        os.chmod(path, 0o600)
    except OSError as e:
        print("[!] token 文件写不进去（%s）：%s" % (path, e), file=sys.stderr)
    return tok, path


# ---------------------------------------------------------------- 任务

class Job:
    def __init__(self, title, argv):
        self.id = secrets.token_hex(4)
        self.title = title
        self.argv = argv
        self.proc = None
        self.out = []
        self.size = 0
        self.truncated = False
        self.lock = threading.Lock()
        self.started = time.time()
        self.ended = None
        self.exit_code = None
        self.cancelled = False

    def append(self, line):
        with self.lock:
            self.out.append(line)
            self.size += len(line)
            while self.size > JOB_OUTPUT_CAP and len(self.out) > 1:
                self.size -= len(self.out.pop(0))
                self.truncated = True

    def snapshot(self):
        with self.lock:
            text = "".join(self.out)
            truncated = self.truncated
        running = self.exit_code is None
        return {
            "id": self.id, "title": self.title,
            "argv": self.argv, "running": running,
            "exit_code": self.exit_code, "cancelled": self.cancelled,
            "started": round(self.started, 1),
            "elapsed": round((self.ended or time.time()) - self.started, 1),
            "truncated": truncated, "output": text,
        }


JOBS = {}
JOBS_LOCK = threading.Lock()


def _job_reader(job):
    try:
        for line in job.proc.stdout:
            job.append(line)
    except (OSError, ValueError):
        pass
    finally:
        try:
            job.exit_code = job.proc.wait()
        except OSError:
            job.exit_code = -1
        job.ended = time.time()
        with JOBS_LOCK:
            # 只保留最近的 JOB_KEEP 个已结束任务
            done = [k for k, v in JOBS.items() if v.exit_code is not None]
            for k in sorted(done, key=lambda k: JOBS[k].ended or 0)[:-JOB_KEEP]:
                del JOBS[k]


def start_job(title, argv):
    proc = subprocess.Popen([PD_BIN] + argv, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True,
                            env=pd_env())
    job = Job(title, argv)
    job.proc = proc
    with JOBS_LOCK:
        JOBS[job.id] = job
    threading.Thread(target=_job_reader, args=(job,), daemon=True).start()
    return job


def cancel_job(job):
    if job.exit_code is not None:
        return False
    job.cancelled = True
    try:
        job.proc.terminate()
    except OSError:
        pass
    return True


# ---------------------------------------------------------------- 解析

_SETTING_LINE = re.compile(
    r"^\s{2}([a-z_]{1,32})\s+(\S+)\s+\(默认[:：]\s*(.*?)\)\s*(←.*)?$")


def parse_setting_ls(text):
    """把 `pd setting ls` 解析成 [{name, value, default, changed, doc}]。

    值非默认时 pd 会在行尾加「← 与默认值不同」，正则里放行这个尾巴并
    解析成 changed 标记。
    """
    items, cur = [], None
    for line in text.splitlines():
        m = _SETTING_LINE.match(line)
        if m:
            cur = {"name": m.group(1), "value": m.group(2),
                   "default": m.group(3),
                   "changed": bool(m.group(4) or ""),
                   "doc": ""}
            items.append(cur)
        elif cur is not None and line.strip() and line.startswith("    "):
            cur["doc"] = (cur["doc"] + " " + line.strip()).strip()
    return items


def parse_lang(text):
    m = re.search(r"\(([A-Za-z_@.]+)\)", text or "")
    return m.group(1) if m else ""


def current_containers():
    rc, out = pd_run(["list", "-q"], timeout=30)
    if rc != 0:
        return []
    return [l.strip() for l in out.splitlines() if l.strip()]


# ---------------------------------------------------------------- API 组装

def api_overview():
    rc_v, version_text = pd_run(["version"], timeout=30)
    rc_q, quiet = pd_run(["list", "-q"], timeout=30)
    containers = [l for l in quiet.splitlines() if l.strip()] if rc_q == 0 else []
    rc_l, list_text = pd_run(["list"], timeout=30)
    rc_s, settings_text = pd_run(["setting", "ls"], timeout=30)
    rc_g, lang_text = pd_run(["lang", "get"], timeout=30)
    rc_m, mirror_text = pd_run(["mirror", "show"], timeout=30)
    return {
        "pd_web_version": PD_WEB_VERSION,
        "pd": PD_BIN,
        "version_text": version_text, "version_rc": rc_v,
        "containers": containers, "list_text": list_text, "list_rc": rc_l,
        "settings": parse_setting_ls(settings_text),
        "settings_text": settings_text, "settings_rc": rc_s,
        "lang": parse_lang(lang_text), "lang_text": lang_text,
        "mirror": mirror_text.strip(), "mirror_rc": rc_m,
        "listen": LISTEN, "port": PORT,
        "loopback": LISTEN in LOOPBACK,
    }


# ---------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    server_version = "pd-web/" + PD_WEB_VERSION

    # ---- 基础设施
    def log_message(self, fmt, *args):  # 安静模式：成功请求不打访问日志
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
        want = "Bearer " + TOKEN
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
        except Exception as e:  # noqa: BLE001 —— 面板进程不能因单请求崩溃
            self._json({"error": "internal: %r" % e}, 500)

    # ---- 路由
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/" or path == "/index.html":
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
            self._api(lambda: self._json(api_overview()))
        elif path == "/api/mirror/ls":
            def fn():
                rc, out = pd_run(["mirror", "ls"], timeout=60)
                self._json({"ok": rc == 0, "exit_code": rc, "output": out})
            self._api(fn)
        elif path == "/api/jobs":
            def fn():
                with JOBS_LOCK:
                    jobs = [JOBS[k].snapshot() for k in JOBS]
                jobs.sort(key=lambda j: j["started"], reverse=True)
                self._json({"jobs": jobs[:12]})
            self._api(fn)
        else:
            m = re.fullmatch(r"/api/job/([0-9a-f]{8})", path)
            if m:
                def fn():
                    with JOBS_LOCK:
                        job = JOBS.get(m.group(1))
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
            if hmac.compare_digest(given.encode(), TOKEN.encode()):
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
        m = re.fullmatch(r"/api/job/([0-9a-f]{8})/cancel", path)
        if m:
            def fn():
                with JOBS_LOCK:
                    job = JOBS.get(m.group(1))
                if not job:
                    self._json({"error": "no such job"}, 404)
                else:
                    self._json({"ok": cancel_job(job)})
            self._api(fn)
            return
        self._json({"error": "not found"}, 404)

    # ---- POST 处理器
    def _run_sync(self, args, timeout=120):
        rc, out = pd_run(args, timeout=timeout)
        self._json({"ok": rc == 0, "exit_code": rc, "output": out})

    def _r_setting_put(self):
        d = self._body() or {}
        item, value = str(d.get("item", "")), str(d.get("value", ""))
        if not SAFE_ITEM.match(item) or not SAFE_VALUE.match(value):
            self._json({"ok": False, "exit_code": 2,
                        "output": "参数不合法（item/value 校验未通过）"})
            return
        self._run_sync(["setting", "put", item, value])

    def _r_setting_reset(self):
        d = self._body() or {}
        item = str(d.get("item", ""))
        args = ["setting", "reset"] + ([item] if item else [])
        if item and not SAFE_ITEM.match(item):
            self._json({"ok": False, "exit_code": 2, "output": "item 不合法"})
            return
        self._run_sync(args)

    def _r_lang_use(self):
        d = self._body() or {}
        lang = str(d.get("lang", ""))
        if not SAFE_LANG.match(lang):
            self._json({"ok": False, "exit_code": 2, "output": "lang 不合法"})
            return
        self._run_sync(["lang", "use", lang])

    def _r_mirror_use(self):
        d = self._body() or {}
        target = str(d.get("target", ""))
        if not SAFE_TARGET.match(target):
            self._json({"ok": False, "exit_code": 2, "output": "镜像源标识不合法"})
            return
        self._run_sync(["mirror", "use", target])

    def _r_mirror_unset(self):
        self._run_sync(["mirror", "unset"])

    def _r_mirror_test(self):
        d = self._body() or {}
        argv = ["mirror", "test"]
        if d.get("use_best"):
            argv.append("--use-best")
        job = start_job("镜像源测速", argv)
        self._json({"ok": True, "job": job.snapshot()}, 202)

    def _r_update(self):
        d = self._body() or {}
        scope = d.get("scope", "all")
        argv = ["update"]
        if d.get("check"):
            argv.append("--check")
        if d.get("force"):
            argv.append("--force")
        if scope == "pd":
            argv.append("--pd-only")
        elif scope == "runtime":
            argv.append("--runtime-only")
        title = "检查更新" if d.get("check") else "更新（%s）" % {
            "pd": "pd 本体", "runtime": "nproot 运行时", "all": "全部"}[scope]
        job = start_job(title, argv)
        self._json({"ok": True, "job": job.snapshot()}, 202)

    def _r_install(self):
        d = self._body() or {}
        target = str(d.get("target", "")).strip()
        if not SAFE_TARGET.match(target):
            self._json({"ok": False, "exit_code": 2,
                        "output": "目标不合法：应形如 ubuntu:24.04 / alpine / "
                                  "docker.io/library/debian"})
            return
        job = start_job("创建容器 %s" % target, ["install", target])
        self._json({"ok": True, "job": job.snapshot()}, 202)

    def _r_remove(self):
        d = self._body() or {}
        name, confirm = str(d.get("name", "")), str(d.get("confirm", ""))
        if not SAFE_NAME.match(name):
            self._json({"ok": False, "exit_code": 2, "output": "容器名不合法"})
            return
        if name != confirm:
            self._json({"ok": False, "exit_code": 2,
                        "output": "确认失败：必须原样输入容器名"})
            return
        if name not in current_containers():
            self._json({"ok": False, "exit_code": 2,
                        "output": "容器不存在（或 pd list -q 现在拿不到名单）"})
            return
        job = start_job("删除容器 %s" % name, ["remove", name])
        self._json({"ok": True, "job": job.snapshot()}, 202)


# ---------------------------------------------------------------- 入口

def main():
    global PD_BIN, TOKEN, LISTEN, PORT
    ap = argparse.ArgumentParser(
        description="proot-distro-i18n 的本地 Web 管理面板")
    ap.add_argument("--port", type=int,
                    default=int(os.environ.get("PD_WEB_PORT", DEFAULT_PORT)))
    ap.add_argument("--listen",
                    default=os.environ.get("PD_WEB_LISTEN", DEFAULT_LISTEN))
    ap.add_argument("--token", default=os.environ.get("PD_WEB_TOKEN"))
    ap.add_argument("--pd", default=None, help="pd 可执行文件路径")
    ap.add_argument("--open", action="store_true",
                    help="启动后尝试用系统浏览器打开面板")
    args = ap.parse_args()

    PD_BIN = find_pd(args.pd)
    if not PD_BIN:
        print("[!] 找不到 pd / proot-distro / pdi18n 可执行文件。\n"
              "    先安装 proot-distro-i18n（pip install "
              "git+https://github.com/masgzy/proot-distro-i18n.git），\n"
              "    或用 --pd / PD_WEB_PD 显式指定路径。", file=sys.stderr)
        sys.exit(1)

    TOKEN, token_path = load_or_create_token(args.token)
    LISTEN, PORT = args.listen, args.port

    rc, ver = pd_run(["version"], timeout=30)
    first = ver.splitlines()[0] if ver else "(pd version 无输出)"

    print("─" * 62)
    print("  pd-web v%s — proot-distro-i18n 管理面板" % PD_WEB_VERSION)
    print("  地址:  http://%s:%d" % (LISTEN, PORT))
    print("  token: %s%s" % (TOKEN[:6] + "…" + TOKEN[-4:] if len(TOKEN) > 16
                             else TOKEN,
                             "（完整值见 " + token_path + "）" if token_path
                             else "（来自 --token/PD_WEB_TOKEN）"))
    print("  pd:    %s — %s" % (PD_BIN, first))
    if LISTEN not in LOOPBACK:
        print()
        print("  [!] 警告：正在监听非回环地址 %s。" % LISTEN)
        print("      同一网络里的任何设备都能打开这个面板（token 之外再无防线），")
        print("      确认你知道自己在做什么。")
    print("─" * 62)

    if args.open:
        threading.Timer(0.5, lambda: webbrowser.open(
            "http://%s:%d" % (LISTEN if LISTEN != "0.0.0.0" else "127.0.0.1",
                             PORT))).start()

    try:
        server = ThreadingHTTPServer((LISTEN, PORT), Handler)
    except OSError as e:
        print("[!] 监听 %s:%d 失败：%s" % (LISTEN, PORT, e), file=sys.stderr)
        sys.exit(1)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[i] 收到 Ctrl-C，关闭面板。")


# 面板页面（登录 + 概览/容器/设置/更新/镜像源 + 任务控制台）
HTML_PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>pd-web · proot-distro 管理面板</title>
<style>
:root{
  --base:#1e1e2e; --mantle:#181825; --crust:#11111b; --text:#cdd6f4;
  --sub:#a6adc8; --dim:#6c7086; --s0:#313244; --s1:#45475a;
  --mauve:#cba6f7; --green:#a6e3a1; --red:#f38ba8; --yellow:#f9e2af;
  --blue:#89b4fa; --peach:#fab387; --radius:12px;
}
@media (prefers-color-scheme: light){
  :root{
    --base:#eff1f5; --mantle:#e6e9ef; --crust:#dce0e8; --text:#4c4f69;
    --sub:#6c6f85; --dim:#9ca0b0; --s0:#ccd0da; --s1:#bcc0cc;
    --mauve:#8839ef; --green:#40a02b; --red:#d20f39; --yellow:#df8e1d;
    --blue:#1e66f5; --peach:#fe640b;
  }
}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{
  background:var(--base);color:var(--text);
  font:15px/1.65 system-ui,-apple-system,"Segoe UI","Noto Sans SC",sans-serif;
}
header{
  position:sticky;top:0;z-index:20;background:color-mix(in srgb,var(--mantle) 88%,transparent);
  backdrop-filter:blur(8px);border-bottom:1px solid var(--s0);
}
.hwrap{max-width:980px;margin:0 auto;padding:.7rem 1rem;display:flex;align-items:center;gap:.8rem;flex-wrap:wrap}
.hwrap h1{font-size:clamp(1.05rem,3vw,1.3rem);margin:0;font-weight:700;letter-spacing:.02em}
.hwrap h1 b{color:var(--mauve)}
.chip{font-size:.78rem;color:var(--sub);background:var(--s0);border-radius:99px;padding:.15rem .7rem;white-space:nowrap}
.chip.warn{color:var(--red);cursor:pointer}
.spacer{flex:1}
nav{max-width:980px;margin:0 auto;padding:0 1rem;display:flex;gap:.25rem;overflow-x:auto}
nav button{
  border:0;background:transparent;color:var(--sub);font:inherit;font-size:.92rem;
  padding:.55rem .9rem;border-radius:10px 10px 0 0;cursor:pointer;white-space:nowrap;
}
nav button.on{color:var(--text);background:var(--base);font-weight:600}
nav button:hover{color:var(--text)}
main{max-width:980px;margin:0 auto;padding:1rem 1rem 7rem}
section{display:none}
section.on{display:block;animation:fade .18s ease-out}
@keyframes fade{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:none}}
h2{font-size:1.05rem;margin:1.2rem 0 .5rem}
h2:first-child{margin-top:0}
p.hint{color:var(--sub);font-size:.88rem;margin:.3rem 0 .8rem}
p.hint code, table code, .dialog p code{
  background:var(--s0);border-radius:6px;padding:.05rem .4rem;font-size:.85em;
}
.card{background:var(--mantle);border:1px solid var(--s0);border-radius:var(--radius);padding:1rem 1.1rem;margin:.6rem 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:.6rem}
.kv{display:flex;gap:.6rem;align-items:baseline}
.kv .k{color:var(--dim);font-size:.8rem;min-width:4.5em}
pre{
  background:var(--crust);border:1px solid var(--s0);border-radius:10px;
  padding:.8rem 1rem;overflow:auto;font-size:.84rem;line-height:1.5;
  margin:.4rem 0;white-space:pre-wrap;word-break:break-all;max-height:60vh;
}
pre.slim{max-height:12em}
.tblwrap{overflow-x:auto;border:1px solid var(--s0);border-radius:10px}
table{border-collapse:collapse;width:100%;font-size:.9rem}
th,td{text-align:left;padding:.55rem .8rem;border-bottom:1px solid var(--s0);white-space:nowrap}
th{color:var(--sub);font-weight:600;font-size:.82rem}
tr:last-child td{border-bottom:0}
.row{display:flex;gap:.6rem;flex-wrap:wrap;align-items:center}
input[type=text],select{
  background:var(--crust);color:var(--text);border:1px solid var(--s1);
  border-radius:9px;padding:.5rem .7rem;font:inherit;min-width:12em;flex:1;
}
input[type=text]:focus{outline:2px solid var(--mauve);outline-offset:-1px}
button.act{
  background:var(--mauve);color:var(--crust);border:0;border-radius:9px;
  padding:.5rem 1rem;font:inherit;font-weight:600;cursor:pointer;flex:none;
}
button.act:hover{filter:brightness(1.08)}
button.act:disabled{opacity:.5;cursor:default}
button.ghost{
  background:transparent;color:var(--sub);border:1px solid var(--s1);
  border-radius:9px;padding:.4rem .8rem;font:inherit;font-size:.88rem;cursor:pointer;
}
button.ghost:hover{color:var(--text)}
button.danger{background:var(--red);color:var(--crust)}
label.chk{display:inline-flex;gap:.4rem;align-items:center;color:var(--sub);font-size:.9rem;cursor:pointer}
.switch{position:relative;display:inline-block;width:46px;height:26px;flex:none}
.switch input{opacity:0;width:0;height:0}
.switch span{
  position:absolute;inset:0;background:var(--s1);border-radius:99px;transition:.15s;cursor:pointer;
}
.switch span::before{
  content:"";position:absolute;width:20px;height:20px;border-radius:50%;
  left:3px;top:3px;background:var(--sub);transition:.15s;
}
.switch input:checked + span{background:var(--green)}
.switch input:checked + span::before{transform:translateX(20px);background:var(--crust)}
.setrow{display:flex;gap:1rem;align-items:flex-start;flex-wrap:wrap;padding:.85rem 0;border-bottom:1px solid var(--s0)}
.setrow:last-child{border-bottom:0}
.setrow .name{font-weight:700;min-width:10em}
.setrow .name small{display:block;color:var(--dim);font-weight:400;font-size:.8rem}
.setrow .doc{color:var(--sub);font-size:.85rem;flex:1;min-width:14em}
.setrow .ctl{display:flex;gap:.5rem;align-items:center;flex-wrap:wrap}
.badge{font-size:.75rem;border-radius:99px;padding:.1rem .6rem}
.badge.ok{color:var(--green);border:1px solid var(--green)}
.badge.err{color:var(--red);border:1px solid var(--red)}
.badge.run{color:var(--yellow);border:1px solid var(--yellow)}
.warnbar{
  background:color-mix(in srgb,var(--red) 12%,var(--mantle));
  border:1px solid var(--red);border-radius:10px;color:var(--text);
  padding:.7rem 1rem;font-size:.88rem;margin:.6rem 0;
}
#login{
  position:fixed;inset:0;background:var(--crust);z-index:50;
  display:flex;align-items:center;justify-content:center;padding:1rem;
}
#login .card{max-width:26rem;width:100%;text-align:center}
#login input{text-align:center}
#toast{
  position:fixed;left:50%;bottom:5.5rem;transform:translateX(-50%);z-index:60;
  display:flex;flex-direction:column;gap:.4rem;align-items:center;pointer-events:none;
}
#toast div{
  background:var(--s1);color:var(--text);border-radius:99px;font-size:.85rem;
  padding:.4rem 1rem;box-shadow:0 4px 18px rgba(0,0,0,.25);max-width:90vw;
}
#toast div.ok{border:1px solid var(--green)}
#toast div.err{border:1px solid var(--red)}
#console{
  position:fixed;left:0;right:0;bottom:0;z-index:30;background:var(--mantle);
  border-top:1px solid var(--s1);display:none;flex-direction:column;
  max-height:45vh;
}
#console.open{display:flex}
#console .chead{
  display:flex;gap:.7rem;align-items:center;padding:.5rem 1rem;
  border-bottom:1px solid var(--s0);flex-wrap:wrap;
}
#console .chead b{font-size:.92rem}
#console pre{margin:0;border:0;border-radius:0;max-height:32vh;flex:1}
#dialog{
  position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:55;display:none;
  align-items:center;justify-content:center;padding:1rem;
}
#dialog.open{display:flex}
#dialog .card{max-width:24rem;width:100%}
#dialog .card p{color:var(--sub);font-size:.9rem}
.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
details summary{cursor:pointer;color:var(--sub);font-size:.88rem;margin:.4rem 0}
@media (max-width:640px){
  .hwrap{padding:.6rem .8rem}
  main{padding:.8rem .8rem 7rem}
  nav{padding:0 .5rem}
  .setrow .name{min-width:100%}
  #console{max-height:55vh}
  #console pre{max-height:40vh}
}
</style>
</head>
<body>

<div id="login">
  <div class="card">
    <h2 style="margin:0 0 .3rem">pd-web</h2>
    <p class="hint" style="margin:0 0 1rem">输入面板 token 登录<br>
      （首次启动 pd-web 时终端里打印，或见 pd-web.json）</p>
    <div class="row">
      <input type="text" id="token" placeholder="token" autocomplete="off">
      <button class="act" id="loginBtn">登录</button>
    </div>
    <p class="hint" id="loginErr" style="color:var(--red);margin:.6rem 0 0;min-height:1.4em"></p>
  </div>
</div>

<header>
  <div class="hwrap">
    <h1>pd<b>-web</b></h1>
    <span class="chip" id="pdchip">…</span>
    <span class="spacer"></span>
    <span class="chip warn" id="jobchip" style="display:none" title="点击查看任务">任务</span>
    <button class="ghost" id="logout">登出</button>
  </div>
  <nav id="tabs">
    <button data-t="overview" class="on">概览</button>
    <button data-t="containers">容器</button>
    <button data-t="settings">设置</button>
    <button data-t="update">更新</button>
    <button data-t="mirror">镜像源</button>
  </nav>
</header>

<main>

  <section id="tab-overview" class="on">
    <div id="ovWarn"></div>
    <h2>版本信息</h2>
    <pre id="ovVersion">加载中…</pre>
    <h2>已安装的容器</h2>
    <div id="ovContainers"></div>
  </section>

  <section id="tab-containers">
    <h2>创建容器</h2>
    <p class="hint">目标写发行版名（<code>ubuntu:24.04</code>、<code>alpine</code>、
      <code>debian</code>…）或 OCI 镜像引用（<code>docker.io/library/alpine</code>），
      等价于 <code>pd install &lt;目标&gt;</code>。</p>
    <div class="card">
      <div class="row">
        <input type="text" id="instTarget" placeholder="ubuntu:24.04" autocomplete="off">
        <button class="act" id="instBtn">创建</button>
      </div>
    </div>
    <h2>已有容器</h2>
    <p class="hint">登录是交互式会话，Web 面板代不了劳；点命令复制后在 Termux 里执行。
      <code>pd list -q</code> 拿不到名单时多半是还没装 nproot/proot。</p>
    <div id="ctList"></div>
  </section>

  <section id="tab-settings">
    <h2>用户设置</h2>
    <p class="hint">等价于 <code>pd setting put / reset</code>。修改立即持久化，
      对<b>新会话</b>生效——正在运行的容器不受影响。</p>
    <div class="card" id="setList">加载中…</div>
    <div class="row">
      <button class="ghost" id="setResetAll">全部恢复默认</button>
      <button class="ghost" id="setRefresh">刷新</button>
    </div>
    <h2>界面语言</h2>
    <div class="card">
      <div class="row">
        <span class="chip" id="langNow">…</span>
        <button class="ghost langBtn" data-lang="zh_CN">简体中文 (zh_CN)</button>
        <button class="ghost langBtn" data-lang="en">English (en)</button>
      </div>
      <p class="hint" style="margin:.6rem 0 0">等价于 <code>pd lang use &lt;locale&gt;</code>。</p>
    </div>
    <details><summary>查看 pd setting ls 原始输出</summary><pre id="setRaw"></pre></details>
  </section>

  <section id="tab-update">
    <h2>检查 / 执行更新</h2>
    <p class="hint">
      更新取自 <b>GitHub Releases</b>（pd 本体与 nproot 运行时各自的仓库），
      所以只有发了新 tag 才有得更新；CI 构建产物不经 nightly.link 分发。
      源码方式安装的升级请自行
      <code>pip install --upgrade git+https://github.com/masgzy/proot-distro-i18n.git</code>。
    </p>
    <div class="card">
      <div class="row" style="margin-bottom:.6rem">
        <label class="chk"><input type="radio" name="scope" value="all" checked> 全部</label>
        <label class="chk"><input type="radio" name="scope" value="pd"> 仅 pd 本体</label>
        <label class="chk"><input type="radio" name="scope" value="runtime"> 仅 nproot 运行时</label>
      </div>
      <div class="row" style="margin-bottom:.6rem">
        <label class="chk"><input type="checkbox" id="updCheck"> 只检查，不改动（--check）</label>
        <label class="chk"><input type="checkbox" id="updForce"> 已是最新也重装（--force）</label>
      </div>
      <button class="act" id="updBtn">开始</button>
    </div>
    <p class="hint">pd 本体更新的是预编译 wheel（不现场构建）；nproot 更新按本机架构
      校验压缩包成员后原子替换，正在运行的会话继续用旧版。</p>
  </section>

  <section id="tab-mirror">
    <h2>当前生效镜像源</h2>
    <pre class="slim mono" id="mirShow">加载中…</pre>
    <div class="row" style="margin-bottom:1rem">
      <button class="ghost" id="mirRefresh">刷新</button>
      <button class="ghost" id="mirUnset">清除（回默认 DaoCloud）</button>
    </div>
    <h2>切换镜像源</h2>
    <p class="hint">按 ID（<code>daocloud</code>、<code>1panel-live</code>…）或完整 URL；
      等价于 <code>pd mirror use &lt;ID|URL&gt;</code>。环境变量
      <code>PD_REGISTRY_URL</code> 优先级最高，会压住这里的配置。</p>
    <div class="card">
      <div class="row">
        <input type="text" id="mirTarget" placeholder="1panel-live 或 https://…" autocomplete="off">
        <button class="act" id="mirUseBtn">切换</button>
      </div>
    </div>
    <h2>测速</h2>
    <p class="hint">并发探测全部内置源；勾选后测完自动切到最快源（--use-best）。</p>
    <div class="card">
      <div class="row">
        <label class="chk"><input type="checkbox" id="mirBest"> 自动切换到最快源</label>
        <button class="act" id="mirTestBtn">开始测速</button>
      </div>
    </div>
    <details open><summary>镜像源列表</summary><pre id="mirList"></pre></details>
  </section>

</main>

<div id="console">
  <div class="chead">
    <b id="jobTitle">任务</b>
    <span class="badge run" id="jobBadge">…</span>
    <span class="chip mono" id="jobElapsed"></span>
    <span class="spacer"></span>
    <button class="ghost" id="jobCancel">取消</button>
    <button class="ghost" id="jobClose">收起</button>
  </div>
  <pre id="jobOut" class="mono"></pre>
</div>

<div id="dialog">
  <div class="card">
    <h2 style="margin-top:0">删除容器</h2>
    <p>将执行 <code id="dlgCmd">pd remove …</code>。容器内的所有数据会被删除，
      请输入容器名 <b id="dlgName"></b> 确认：</p>
    <div class="row">
      <input type="text" id="dlgInput" autocomplete="off">
      <button class="act danger" id="dlgOk">删除</button>
    </div>
    <p class="hint" id="dlgErr" style="color:var(--red);min-height:1.4em;margin-bottom:0"></p>
  </div>
</div>

<div id="toast"></div>

<script>
"use strict";
const $ = s => document.querySelector(s);
const $$ = s => Array.from(document.querySelectorAll(s));
let TOKEN = localStorage.getItem("pdweb.token") || "";
let OV = null;
let jobId = null, jobTimer = null, runningJobs = 0;

function esc(s){
  return String(s == null ? "" : s).replace(/[&<>"']/g,
    c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}

function toast(msg, cls){
  const d = document.createElement("div");
  d.className = cls || "";
  d.textContent = msg;
  $("#toast").appendChild(d);
  setTimeout(() => d.remove(), 3200);
}

async function api(path, body){
  const headers = {};
  if (TOKEN) headers["Authorization"] = "Bearer " + TOKEN;
  let method = "GET";
  if (body !== undefined){
    method = "POST";
    headers["Content-Type"] = "application/json";
  }
  const res = await fetch(path, {
    method, headers, body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (res.status === 401 && path !== "/api/login"){
    showLogin();
    throw new Error("未授权");
  }
  return res.json();
}

function showLogin(){
  localStorage.removeItem("pdweb.token");
  TOKEN = "";
  $("#login").style.display = "flex";
}
function hideLogin(){ $("#login").style.display = "none"; }

/* ---------------- 登录 ---------------- */
$("#loginBtn").addEventListener("click", doLogin);
$("#token").addEventListener("keydown", e => { if (e.key === "Enter") doLogin(); });
async function doLogin(){
  const t = $("#token").value.trim();
  if (!t) return;
  try{
    const r = await fetch("/api/login", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({token: t}),
    }).then(x => x.json());
    if (r.ok){
      TOKEN = t;
      localStorage.setItem("pdweb.token", t);
      $("#loginErr").textContent = "";
      hideLogin();
      init();
    } else {
      $("#loginErr").textContent = "token 不对，再核对一下终端里打印的那个。";
    }
  }catch(e){
    $("#loginErr").textContent = "请求失败：" + e;
  }
}
$("#logout").addEventListener("click", () => {
  localStorage.removeItem("pdweb.token");
  location.reload();
});

/* ---------------- 标签页 ---------------- */
$("#tabs").addEventListener("click", e => {
  const b = e.target.closest("button");
  if (!b) return;
  $$("nav button").forEach(x => x.classList.toggle("on", x === b));
  $$("main section").forEach(s => s.classList.toggle("on", s.id === "tab-" + b.dataset.t));
});

/* ---------------- 概览 ---------------- */
async function loadOverview(){
  OV = await api("/api/overview");
  const v = OV.version_text || "(pd version 无输出)";
  $("#ovVersion").textContent = v;
  $("#pdchip").textContent = ((OV.version_text || "").split("\n")[0]) || "";

  let w = "";
  if (!OV.loopback)
    w += `<div class="warnbar"><b>面板正监听非回环地址 ${esc(OV.listen)}。</b>
      同一网络里的任何设备都能打开本页（token 之外再无防线），建议改回
      127.0.0.1。</div>`;
  if (OV.list_rc !== 0)
    w += `<div class="warnbar">容器列表获取失败（多半是没装 nproot/proot，
      在 Termux 里 <code>pkg install proot</code> 或安装 nproot 后重试）：
      <pre class="slim">${esc(OV.list_text)}</pre></div>`;
  $("#ovWarn").innerHTML = w;

  renderContainers(OV.containers, OV.list_text);
  renderSettings();
  $("#mirShow").textContent = OV.mirror || "(无)";
}

function containerRows(names){
  if (!names || !names.length)
    return `<p class="hint" style="margin:.4rem 0">还没有容器。去“容器”页创建一个。</p>`;
  const rows = names.map(n =>
    `<tr><td>${esc(n)}</td><td><code>pd login ${esc(n)}</code></td>
     <td><button class="ghost" onclick="copyCmd('pd login ${esc(n)}')">复制</button></td>
     <td><button class="ghost" onclick="askRemove('${esc(n)}')">删除…</button></td></tr>`
  ).join("");
  return `<div class="tblwrap"><table>
    <tr><th>容器</th><th>登录命令</th><th></th><th></th></tr>${rows}</table></div>`;
}
function renderContainers(names, listText){
  $("#ovContainers").innerHTML = containerRows(names);
  $("#ctList").innerHTML = containerRows(names) +
    (listText ? `<details><summary>查看 pd list 原始输出</summary>
      <pre>${esc(listText)}</pre></details>` : "");
}
function copyCmd(cmd){
  navigator.clipboard.writeText(cmd)
    .then(() => toast("已复制：" + cmd, "ok"))
    .catch(() => toast("复制失败，请手动选择", "err"));
}

/* ---------------- 设置 ---------------- */
function renderSettings(){
  const box = $("#setList");
  if (!OV || OV.settings_rc !== 0 || !OV.settings.length){
    box.innerHTML = `<p class="hint">解析不到设置项（原始输出见下）</p>`;
    if (OV) $("#setRaw").textContent = OV.settings_text || "";
    return;
  }
  $("#setRaw").textContent = OV.settings_text || "";
  box.innerHTML = OV.settings.map(s => {
    const isBool = s.value === "true" || s.value === "false";
    const isDefault = !s.changed && s.value === s.default;
    let ctl;
    if (isBool){
      ctl = `<label class="switch">
        <input type="checkbox" data-item="${esc(s.name)}" ${s.value === "true" ? "checked" : ""}>
        <span></span></label>`;
    } else {
      ctl = `<input type="text" data-item="${esc(s.name)}" value="${esc(s.value)}"
        placeholder="${esc(s.default)}">`;
    }
    return `<div class="setrow">
      <div class="name">${esc(s.name)}
        <small>默认：${esc(s.default)}${isDefault ? "" : "（已改）"}</small></div>
      <div class="doc">${esc(s.doc)}</div>
      <div class="ctl">${ctl}
        ${isBool ? "" : `<button class="ghost" data-save="${esc(s.name)}">保存</button>`}
        <button class="ghost" data-reset="${esc(s.name)}">恢复默认</button>
      </div></div>`;
  }).join("");
  $("#langNow").textContent = "当前语言：" + (OV.lang || "未知");
}

$("#setList").addEventListener("change", async e => {
  const item = e.target.dataset.item;
  if (!item) return;
  const value = e.target.checked ? "true" : "false";
  const r = await api("/api/setting/put", {item, value});
  if (r.ok){ toast(`已设置 ${item} = ${value}`, "ok"); loadOverview(); }
  else { toast(`设置失败（exit ${r.exit_code}）`, "err"); consoleShowText(r.output); }
});
$("#setList").addEventListener("click", async e => {
  const save = e.target.dataset.save;
  if (save){
    const input = $(`#setList input[data-item="${save}"]`);
    const r = await api("/api/setting/put", {item: save, value: input.value.trim()});
    if (r.ok){ toast(`已设置 ${save} = ${input.value.trim()}`, "ok"); loadOverview(); }
    else { toast(`设置失败（exit ${r.exit_code}）`, "err"); consoleShowText(r.output); }
    return;
  }
  const reset = e.target.dataset.reset;
  if (reset){
    const r = await api("/api/setting/reset", {item: reset});
    if (r.ok){ toast(`已恢复默认：${reset}`, "ok"); loadOverview(); }
    else toast(`恢复失败（exit ${r.exit_code}）`, "err");
  }
});
$("#setResetAll").addEventListener("click", async () => {
  const r = await api("/api/setting/reset", {});
  if (r.ok){ toast("全部设置已恢复默认", "ok"); loadOverview(); }
  else toast(`恢复失败（exit ${r.exit_code}）`, "err");
});
$("#setRefresh").addEventListener("click", () => loadOverview());
$$(".langBtn").forEach(b => b.addEventListener("click", async () => {
  const r = await api("/api/lang/use", {lang: b.dataset.lang});
  if (r.ok){ toast("语言已切换：" + b.dataset.lang, "ok"); loadOverview(); }
  else { toast("切换失败", "err"); consoleShowText(r.output); }
}));

/* ---------------- 容器：创建 / 删除 ---------------- */
$("#instBtn").addEventListener("click", async () => {
  const target = $("#instTarget").value.trim();
  if (!target){ toast("先填目标，比如 ubuntu:24.04", "err"); return; }
  const r = await api("/api/install", {target});
  if (r.ok){ attachJob(r.job); $("#instTarget").value = ""; }
  else consoleShowText(r.output || "创建请求被拒绝");
});

let removeName = "";
window.askRemove = function(name){
  removeName = name;
  $("#dlgName").textContent = name;
  $("#dlgCmd").textContent = `pd remove ${name}`;
  $("#dlgInput").value = "";
  $("#dlgErr").textContent = "";
  $("#dialog").classList.add("open");
  $("#dlgInput").focus();
};
$("#dlgOk").addEventListener("click", async () => {
  const confirm = $("#dlgInput").value.trim();
  const r = await api("/api/remove", {name: removeName, confirm});
  if (r.ok){
    $("#dialog").classList.remove("open");
    attachJob(r.job);
  } else {
    $("#dlgErr").textContent = r.output || "删除请求被拒绝";
  }
});

/* ---------------- 更新 ---------------- */
$("#updBtn").addEventListener("click", async () => {
  const scope = ($$('input[name=scope]').find(x => x.checked) || {}).value || "all";
  const body = {
    scope,
    check: $("#updCheck").checked,
    force: $("#updForce").checked,
  };
  const r = await api("/api/update", body);
  if (r.ok) attachJob(r.job);
  else consoleShowText(r.output || "更新请求被拒绝");
});

/* ---------------- 镜像源 ---------------- */
$("#mirRefresh").addEventListener("click", async () => {
  const r = await api("/api/mirror/ls");
  $("#mirList").textContent = r.output || "(无输出)";
  toast("镜像源列表已刷新", "ok");
});
$("#mirUseBtn").addEventListener("click", async () => {
  const target = $("#mirTarget").value.trim();
  if (!target){ toast("先填 ID 或 URL", "err"); return; }
  const r = await api("/api/mirror/use", {target});
  if (r.ok){ toast("已切换：" + target, "ok"); loadOverview(); }
  else consoleShowText(r.output || "切换被拒绝");
});
$("#mirUnset").addEventListener("click", async () => {
  const r = await api("/api/mirror/unset", {});
  if (r.ok){ toast("已清除，回到默认", "ok"); loadOverview(); }
  else consoleShowText(r.output || "清除被拒绝");
});
$("#mirTestBtn").addEventListener("click", async () => {
  const r = await api("/api/mirror/test", {use_best: $("#mirBest").checked});
  if (r.ok) attachJob(r.job);
});

/* ---------------- 任务控制台 ---------------- */
function consoleShow(){
  $("#console").classList.add("open");
}
function consoleShowText(text){
  $("#jobTitle").textContent = "输出";
  $("#jobBadge").textContent = "";
  $("#jobBadge").className = "badge";
  $("#jobElapsed").textContent = "";
  $("#jobOut").textContent = text || "(无输出)";
  consoleShow();
}
function attachJob(job){
  jobId = job.id;
  $("#jobTitle").textContent = job.title;
  consoleShow();
  if (jobTimer) clearTimeout(jobTimer);
  pollJob();
}
async function pollJob(){
  if (!jobId) return;
  let j = null;
  try{ j = await api("/api/job/" + jobId); }
  catch(e){ return; }
  if (j.error){ toast(j.error, "err"); return; }
  $("#jobOut").textContent = j.output || "…";
  $("#jobOut").scrollTop = $("#jobOut").scrollHeight;
  const badge = $("#jobBadge");
  if (j.running){
    badge.textContent = "运行中";
    badge.className = "badge run";
    $("#jobElapsed").textContent = j.elapsed + "s";
    $("#jobCancel").style.display = "";
    jobTimer = setTimeout(pollJob, 800);
  } else {
    badge.textContent = j.cancelled ? "已取消" : ("退出码 " + j.exit_code);
    badge.className = "badge " + (j.exit_code === 0 && !j.cancelled ? "ok" : "err");
    $("#jobElapsed").textContent = "耗时 " + j.elapsed + "s";
    $("#jobCancel").style.display = "none";
    jobTimer = null;
    refreshJobChip();
  }
}
$("#jobCancel").addEventListener("click", async () => {
  if (!jobId) return;
  await api("/api/job/" + jobId + "/cancel", {});
  toast("已发送终止信号", "ok");
  setTimeout(pollJob, 400);
});
$("#jobClose").addEventListener("click", () => $("#console").classList.remove("open"));
$("#jobchip").addEventListener("click", consoleShow);

async function refreshJobChip(){
  try{
    const r = await api("/api/jobs");
    runningJobs = (r.jobs || []).filter(x => x.running).length;
    const chip = $("#jobchip");
    chip.style.display = runningJobs ? "" : "none";
    if (runningJobs){
      chip.textContent = runningJobs + " 个任务运行中";
    }
  }catch(e){ /* 静默 */ }
}

/* ---------------- 启动 ---------------- */
async function init(){
  try{
    await loadOverview();
  }catch(e){
    if (String(e.message) !== "未授权") toast("加载失败：" + e.message, "err");
    return;
  }
  const r = await api("/api/mirror/ls").catch(() => null);
  if (r) $("#mirList").textContent = r.output || "(无输出)";
  refreshJobChip();
  setInterval(refreshJobChip, 4000);
}
if (TOKEN){ hideLogin(); init(); } else { showLogin(); }
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()

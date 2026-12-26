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

"""The `pd web` panel page, as a plain module-level string.

The page lives in a .py module (like commands/help/pages.py) instead of
package data on purpose: a wheel or a checkout always has it, no
MANIFEST/package-data entry can forget it, and importlib.resources
juggling for 3.9-3.13+ is skipped entirely. Keep it self-contained:
inline CSS and JS, one string, no external asset.
"""

PANEL_VERSION = "1.1.0"

HTML_PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>pd web · proot-distro 管理面板</title>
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
.kv{display:flex;gap:.6rem;align-items:baseline}
.kv .k{color:var(--dim);font-size:.8rem;min-width:4.5em}
pre{
  background:var(--crust);border:1px solid var(--s0);border-radius:10px;
  padding:.8rem 1rem;overflow:auto;font-size:.84rem;line-height:1.5;
  margin:.4rem 0;white-space:pre-wrap;word-break:break-all;max-height:60vh;
}
.tblwrap{overflow-x:auto;border:1px solid var(--s0);border-radius:10px}
table{border-collapse:collapse;width:100%;font-size:.9rem}
th,td{text-align:left;padding:.55rem .8rem;border-bottom:1px solid var(--s0);white-space:nowrap}
th{color:var(--sub);font-weight:600;font-size:.82rem}
tr:last-child td{border-bottom:0}
.row{display:flex;gap:.6rem;flex-wrap:wrap;align-items:center}
input[type=text]{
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
    <h2 style="margin:0 0 .3rem">pd web</h2>
    <p class="hint" style="margin:0 0 1rem">输入面板 token 登录<br>
      （首次运行 <code>pd web</code> 时终端里打印，或见 pd-web.json）</p>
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
      等价于 <code>pd install &lt;目标&gt;</code>。任务在 pd 进程内运行，无法中断。</p>
    <div class="card">
      <div class="row">
        <input type="text" id="instTarget" placeholder="ubuntu:24.04" autocomplete="off">
        <button class="act" id="instBtn">创建</button>
      </div>
    </div>
    <h2>已有容器</h2>
    <p class="hint">登录是交互式会话，Web 面板代不了劳；点命令复制后在 Termux 里执行。</p>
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
      <div class="row" id="langRow">
        <span class="chip" id="langNow">…</span>
      </div>
      <p class="hint" style="margin:.6rem 0 0">等价于 <code>pd lang use &lt;locale&gt;</code>；
        <code>--lang</code> / <code>PROOT_DISTRO_LANG</code> / <code>PD_LANG</code>
        环境变量优先级更高时，这里的改动会被压住。</p>
    </div>
  </section>

  <section id="tab-update">
    <h2>检查 / 执行更新</h2>
    <p class="hint">
      更新取自 <b>GitHub Releases</b>（pd 本体与 nproot 运行时各自的仓库），
      如需 nproot 测试版，请在终端执行 <code>pd update --nightly</code>（仅 arm64）。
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
    <p class="hint">任务在 pd 进程内运行（无子进程），无法中断；更新 pd 本体后
      正在运行的面板仍是旧版本，重启 <code>pd web</code> 生效。</p>
  </section>

  <section id="tab-mirror">
    <h2>当前生效镜像源</h2>
    <pre class="slim mono" id="mirShow">加载中…</pre>
    <div class="row" style="margin-bottom:1rem">
      <button class="ghost" id="mirRefresh">刷新</button>
      <button class="ghost" id="mirUnset">清除（回默认 DaoCloud）</button>
    </div>
    <h2>镜像源列表</h2>
    <p class="hint">点行内按钮切换，等价于 <code>pd mirror use &lt;ID&gt;</code>；
      环境变量 <code>PD_REGISTRY_URL</code> 优先级最高，会压住这里的配置。</p>
    <div id="mirList">加载中…</div>
    <h2>测速</h2>
    <p class="hint">并发探测全部镜像源；勾选后测完自动切到最快源（--use-best）。</p>
    <div class="card">
      <div class="row">
        <label class="chk"><input type="checkbox" id="mirBest"> 自动切换到最快源</label>
        <button class="act" id="mirTestBtn">开始测速</button>
      </div>
    </div>
  </section>

</main>

<div id="console">
  <div class="chead">
    <b id="jobTitle">任务</b>
    <span class="badge run" id="jobBadge">…</span>
    <span class="chip mono" id="jobElapsed"></span>
    <span class="spacer"></span>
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
let jobId = null, jobTimer = null;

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
  $("#ovVersion").textContent = OV.version_text || "(pd version 无输出)";
  $("#pdchip").textContent = ((OV.version_text || "").split("\n")[0]) || "";

  let w = "";
  if (!OV.loopback)
    w += `<div class="warnbar"><b>面板正监听非回环地址 ${esc(OV.listen)}。</b>
      同一网络里的任何设备都能打开本页（token 之外再无防线），建议改回
      127.0.0.1。</div>`;
  if (OV.busy)
    w += `<div class="warnbar">有一个任务正在运行，下面的读取值是任务开始前的快照。</div>`;
  $("#ovWarn").innerHTML = w;

  renderContainers(OV.containers);
  renderSettings();
  renderMirror();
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
function renderContainers(names){
  $("#ovContainers").innerHTML = containerRows(names);
  $("#ctList").innerHTML = containerRows(names);
}
function copyCmd(cmd){
  navigator.clipboard.writeText(cmd)
    .then(() => toast("已复制：" + cmd, "ok"))
    .catch(() => toast("复制失败，请手动选择", "err"));
}

/* ---------------- 设置 ---------------- */
function settingValue(v){
  if (Array.isArray(v)) return v.join(",");
  return String(v);
}
function renderSettings(){
  const box = $("#setList");
  if (!OV || !OV.settings || !OV.settings.length){
    box.innerHTML = `<p class="hint">读取不到设置项。</p>`;
    return;
  }
  box.innerHTML = OV.settings.map(s => {
    const isBool = typeof s.value === "boolean" || s.value === "true" || s.value === "false";
    const on = s.value === true || s.value === "true";
    let ctl;
    if (isBool){
      ctl = `<label class="switch">
        <input type="checkbox" data-item="${esc(s.name)}" ${on ? "checked" : ""}>
        <span></span></label>`;
    } else {
      ctl = `<input type="text" data-item="${esc(s.name)}" value="${esc(settingValue(s.value))}"
        placeholder="${esc(settingValue(s.default))}">`;
    }
    return `<div class="setrow">
      <div class="name">${esc(s.name)}
        <small>默认：${esc(settingValue(s.default))}${s.is_default ? "" : "（已改）"}</small></div>
      <div class="doc">${esc(s.doc)}</div>
      <div class="ctl">${ctl}
        ${isBool ? "" : `<button class="ghost" data-save="${esc(s.name)}">保存</button>`}
        <button class="ghost" data-reset="${esc(s.name)}">恢复默认</button>
      </div></div>`;
  }).join("");

  const langRow = $("#langRow");
  langRow.querySelectorAll("button").forEach(b => b.remove());
  (OV.languages || []).forEach(l => {
    const b = document.createElement("button");
    b.className = "ghost";
    b.textContent = `${l.name} (${l.code})`;
    b.addEventListener("click", () => useLang(l.code));
    langRow.appendChild(b);
  });
  $("#langNow").textContent = "当前语言：" + (OV.lang || "未知");
}
async function useLang(code){
  const r = await api("/api/lang/use", {lang: code});
  if (r.ok){
    toast("语言已切换：" + code + "（页面文案刷新见 pd 终端输出）", "ok");
    await loadOverview();
  } else {
    toast(r.error || "切换失败", "err");
  }
}
$("#setList").addEventListener("change", async e => {
  const item = e.target.dataset.item;
  if (!item) return;
  const value = e.target.checked ? "true" : "false";
  const r = await api("/api/setting/put", {item, value});
  if (r.ok) toast(`已设置 ${item} = ${value}`, "ok");
  else toast(r.error || "设置失败", "err");
  loadOverview();
});
$("#setList").addEventListener("click", async e => {
  const save = e.target.dataset.save;
  if (save){
    const input = $(`#setList input[data-item="${save}"]`);
    const r = await api("/api/setting/put", {item: save, value: input.value.trim()});
    if (r.ok) toast(`已设置 ${save} = ${input.value.trim()}`, "ok");
    else toast(r.error || "设置失败", "err");
    loadOverview();
    return;
  }
  const reset = e.target.dataset.reset;
  if (reset){
    const r = await api("/api/setting/reset", {item: reset});
    if (r.ok) toast(`已恢复默认：${reset}`, "ok");
    else toast(r.error || "恢复失败", "err");
    loadOverview();
  }
});
$("#setResetAll").addEventListener("click", async () => {
  const r = await api("/api/setting/reset", {});
  if (r.ok) toast("全部设置已恢复默认", "ok");
  else toast(r.error || "恢复失败", "err");
  loadOverview();
});
$("#setRefresh").addEventListener("click", () => loadOverview());

/* ---------------- 容器：创建 / 删除 ---------------- */
$("#instBtn").addEventListener("click", async () => {
  const target = $("#instTarget").value.trim();
  if (!target){ toast("先填目标，比如 ubuntu:24.04", "err"); return; }
  const r = await api("/api/install", {target});
  if (r.ok){ attachJob(r.job); $("#instTarget").value = ""; }
  else { toast(r.error || "创建请求被拒绝", "err"); if (r.output) consoleShowText(r.output); }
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
    $("#dlgErr").textContent = r.error || r.output || "删除请求被拒绝";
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
  else { toast(r.error || "更新请求被拒绝", "err"); if (r.output) consoleShowText(r.output); }
});

/* ---------------- 镜像源 ---------------- */
function renderMirror(){
  const m = OV.mirror || {};
  $("#mirShow").textContent =
    m.url || "(未配置)" + (m.from_env ? "\n（PD_REGISTRY_URL 环境变量覆盖中）" : "");
  const list = OV.mirrors || [];
  if (!list.length){
    $("#mirList").innerHTML = `<p class="hint">没有读到镜像源表。</p>`;
    return;
  }
  const rows = list.map(mi =>
    `<tr><td>${esc(mi.id)}</td><td>${esc(mi.name)}</td><td>[${esc(mi.region || "?")}]</td>
     <td class="mono" style="white-space:normal">${esc(mi.url)}</td>
     <td><button class="ghost" onclick="useMirror('${esc(mi.id)}')">切换</button></td></tr>`
  ).join("");
  $("#mirList").innerHTML = `<div class="tblwrap"><table>
    <tr><th>ID</th><th>名称</th><th>区域</th><th>URL</th><th></th></tr>${rows}</table></div>`;
}
window.useMirror = async function(id){
  const r = await api("/api/mirror/use", {target: id});
  if (r.ok) attachJob(r.job);
  else { toast(r.error || "切换被拒绝", "err"); if (r.output) consoleShowText(r.output); }
};
$("#mirRefresh").addEventListener("click", () => loadOverview());
$("#mirUnset").addEventListener("click", async () => {
  const r = await api("/api/mirror/unset", {});
  if (r.ok) attachJob(r.job);
  else toast(r.error || "清除被拒绝", "err");
});
$("#mirTestBtn").addEventListener("click", async () => {
  const r = await api("/api/mirror/test", {use_best: $("#mirBest").checked});
  if (r.ok) attachJob(r.job);
  else toast(r.error || "测速被拒绝", "err");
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
    jobTimer = setTimeout(pollJob, 800);
  } else {
    badge.textContent = j.exit_code === 0 ? "完成" : ("退出码 " + j.exit_code);
    badge.className = "badge " + (j.exit_code === 0 ? "ok" : "err");
    $("#jobElapsed").textContent = "耗时 " + j.elapsed + "s";
    jobTimer = null;
    refreshJobChip();
    loadOverview();
  }
}
$("#jobClose").addEventListener("click", () => $("#console").classList.remove("open"));
$("#jobchip").addEventListener("click", consoleShow);

async function refreshJobChip(){
  try{
    const r = await api("/api/jobs");
    const running = (r.jobs || []).filter(x => x.running).length;
    const chip = $("#jobchip");
    chip.style.display = running ? "" : "none";
    if (running) chip.textContent = running + " 个任务运行中";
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
  refreshJobChip();
  setInterval(refreshJobChip, 4000);
}
if (TOKEN){ hideLogin(); init(); } else { showLogin(); }
</script>
</body>
</html>
"""

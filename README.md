<div align="center">

# proot-distro-i18n

**官方 [termux/proot-distro](https://github.com/termux/proot-distro) 的中文汉化版，适配 [nproot](https://github.com/masgzy/nproot) 无 ptrace 运行时**

[![License](https://img.shields.io/github/license/masgzy/proot-distro-i18n?style=flat-square&label=License)](LICENSE)
[![Release](https://img.shields.io/github/v/release/masgzy/proot-distro-i18n?style=flat-square&label=Release)](https://github.com/masgzy/proot-distro-i18n/releases/latest)
[![publish](https://img.shields.io/github/actions/workflow/status/masgzy/proot-distro-i18n/publish.yml?style=flat-square&label=publish)](https://github.com/masgzy/proot-distro-i18n/actions/workflows/publish.yml)
[![tests](https://img.shields.io/github/actions/workflow/status/masgzy/proot-distro-i18n/tests.yml?style=flat-square&label=tests)](https://github.com/masgzy/proot-distro-i18n/actions/workflows/tests.yml)
[![Python](https://img.shields.io/badge/python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Upstream](https://img.shields.io/badge/upstream-termux%2Fproot--distro-6E7681?style=flat-square&logo=github)](https://github.com/termux/proot-distro)
[![Last Commit](https://img.shields.io/github/last-commit/masgzy/proot-distro-i18n?style=flat-square)](https://github.com/masgzy/proot-distro-i18n/commits)

```bash
pip install git+https://github.com/masgzy/proot-distro-i18n.git
```

</div>

> [!WARNING]
> **本仓库是适配 nproot 的魔改 / 测试版本。** 它跟随上游与 nproot 的联调需求持续演进，
> 行为随时可能变化，不作稳定性承诺。
>
> **如果只是想要中文界面，不建议使用本仓库**——请关注官方
> [termux/proot-distro](https://github.com/termux/proot-distro) 的进展并使用其正式发行版。
> 本仓库的镜像源加速、`setting`/`lang`/`update` 等扩展子命令都是围绕 nproot 适配做的，
> 你要的"稳定 + 中文"和它要给的"新功能 + 联调"不是一回事。

## 目录

- [简介](#简介)
- [与上游的差异](#与上游的差异)
- [安装](#安装)
- [快速开始](#快速开始)
- [命令速览](#命令速览)
- [pd web 管理面板](#pd-web-管理面板)
- [镜像源管理（mirror）](#镜像源管理mirror)
- [用户设置（setting）](#用户设置setting)
- [界面语言（lang）](#界面语言lang)
- [自动更新（update）](#自动更新update)
- [nproot 支持](#nproot-支持)
- [配置文件](#配置文件)
- [环境变量](#环境变量)
- [故障排查](#故障排查)
- [开发与贡献](#开发与贡献)
- [许可证](#许可证)
- [致谢](#致谢)

## 简介

PRoot-Distro 是 proot 用户空间模拟器（chroot、`mount --bind`、binfmt_misc）的封装工具，
提供便捷的 Linux 容器管理能力，并借助 Docker registry 支持提供任意发行版。

本仓库在官方代码库之上做了四层增强：

1. **完整汉化**：CLI 输出、错误提示、帮助文档、shell 补全全部中文化，术语遵循
   Termux 中文社区习惯；`PD_LANG=en` / `pd lang use en` 可切回英文。
2. **镜像源管理**：`mirror` 子命令把"换源"从硬编码升级为一等公民——可见、可测、可切。
3. **用户设置**：`setting` 子命令 + `config.json`，宿主穿透、发行版软件源切换、容器
   DNS 等偏好持久化。
4. **nproot 适配**：优先使用无 ptrace 的 [nproot](https://github.com/masgzy/nproot) 作为
   容器运行时，无需任何配置；未安装时自动回退传统 proot，行为与原版一致。

官方 **5.5.0 – 5.10.3** 的全部更新已跟进合并（上游最新 tag 已到
[v5.11.0](https://github.com/termux/proot-distro/releases/latest)，尚未跟进）。

## 与上游的差异

| 维度 | 官方 | 本仓库 |
|---|---|---|
| 语言 | 英文直出 | 默认中文，`--lang en` / `pd lang use en` 切英文，help pages 双语 |
| 运行时 | 仅支持 `proot` | 优先 `nproot`（无 ptrace），未装回退 `proot`；`PD_PROOT_BIN` 显式指定 |
| 镜像源 | — | 内置 17 个镜像源 + 用户自定义 JSON + `mirror` 子命令（ls/test/use/unset/show） |
| 用户设置 | — | `pd setting`：`passthrough` / `distro_mirror` / `dns`，存 `config.json` |
| 界面语言 | — | `pd lang`，默认 zh_CN，纯 JSON 翻译免编译 |
| 自更新 | — | `pd update`：pd 本体 + nproot 运行时，取自两个仓库的 GitHub Releases |
| 版本查询 | — | `pd version`（`v` / `ver` / `-V`）：版本、构建 hash、运行时、语言 |
| shell 补全 | 英文 | bash/fish/zsh 全中文，含 mirror/search 子命令 |
| 性能 | 路径每次重算 | `lru_cache` 缓存路径（8.8x）、并发镜像源探测、atomic-replace 配置写入 |
| 下载 | 单连接 | TCP 窗口调优 + 大文件分块并行下载 |

## 安装

### 方式 1：pip 从 GitHub 安装（推荐）

```bash
pip install git+https://github.com/masgzy/proot-distro-i18n.git
# 国内镜像加速
pip install git+https://github.cnxiaobai.com/https://github.com/masgzy/proot-distro-i18n.git
pip install git+https://v6.gh-proxy.org/https://github.com/masgzy/proot-distro-i18n.git
```

装好之后升级用 `pd update`（见[自动更新](#自动更新update)）：它直接安装 Release
预编译 wheel，不在设备上现场构建，不会出现 `pip install --upgrade git+...`
长时间卡在 `Preparing metadata` 的问题。

### 方式 2：克隆后本地安装

```bash
git clone https://github.com/masgzy/proot-distro-i18n.git
cd proot-distro-i18n
pip install .
```

### 方式 3：直接运行（无需安装）

```bash
git clone https://github.com/masgzy/proot-distro-i18n.git
cd proot-distro-i18n
python3 proot-distro.py mirror ls
```

### 入口与别名

pip 安装后同时得到三个等价入口：`proot-distro`、`pd` 和 `pdi18n`（与配套的
`nproot` 名字对得上，脚本里区分两套工具时用这个最不容易混淆）。

### shell 补全（可选）

```bash
cp proot_distro/completions/proot-distro.bash ~/.local/share/bash-completion/completions/proot-distro
cp proot_distro/completions/proot-distro.fish ~/.config/fish/completions/proot-distro.fish
cp proot_distro/completions/proot-distro.fish ~/.config/fish/completions/pd.fish
mkdir -p ~/.local/share/zsh/site-functions
cp proot_distro/completions/_proot-distro ~/.local/share/zsh/site-functions/_proot-distro
```

### 防 apt 升级覆盖

本仓库通过 pip 安装，入口与官方 apt 包 `proot-distro` 同路径。首次成功运行后，
若检测到官方 apt 包已装且入口确已被 pip 版覆盖，会自动 `apt-mark hold proot-distro`
防止 `apt upgrade` 换回官方版。想回官方版：

```bash
apt-mark unhold proot-distro && apt install --reinstall proot-distro
```

不想要这个检测：`export PD_NO_AUTO_HOLD=1`。

## 快速开始

```bash
pd install ubuntu:24.04     # 安装 Ubuntu 24.04 容器
pd login ubuntu             # 登录
pd list                     # 列出已安装的容器
pd backup ubuntu --output ~/ubuntu.tar.xz
pd remove ubuntu            # 删除
```

## 命令速览

| 子命令 | 别名 | 说明 |
|---|---|---|
| `install` | `add` `i` `in` `ins` | 安装发行版 / OCI 镜像为容器 |
| `login` | `sh` | 登录容器 |
| `list` | `li` `ls` | 列出容器（`-q` 只打名字） |
| `remove` | `rm` | 删除容器 |
| `rename` | — | 重命名容器 |
| `reset` | — | 重置容器到刚安装状态 |
| `backup` | `bak` `bkp` | 备份容器 |
| `restore` | — | 从备份恢复容器 |
| `copy` | `cp` | 复制容器 |
| `run` | — | 在容器里执行单条命令 |
| `ps` / `kill` | — | 查看 / 终止后台会话 |
| `search` | `se` `s` | 在 Docker Hub 搜索镜像 |
| `build` / `push` | — | 从 Dockerfile 构建 / 推送镜像 |
| `clear-cache` | `clear` `cl` | 清理下载缓存（`--orphan` / `--build-cache`） |
| `sync` | — | 同步容器间文件 |
| `mirror` | `mir` `mr` | 镜像源管理（本仓库新增） |
| `setting` | — | 用户设置（本仓库新增） |
| `lang` | — | 界面语言（本仓库新增） |
| `update` | — | 自更新 pd 本体 + nproot（本仓库新增） |
| `version` | `v` `ver` | 版本与构建信息（本仓库新增；顶层 `-V` 亦可） |
| `web` | — | 本地 Web 管理面板（本仓库新增） |
| `help` | `h` `hel` `he` | 帮助 |

提 issue 时请附上 `pd version` 的完整输出（版本、构建 hash、实际运行时与语言）。

## pd web 管理面板

内置的本地 Web 管理面板：`pd web` 一条命令启动，把最常敲的几条命令点出来
——改设置、跑更新、建 / 删容器、切镜像源。面板与 pd **同进程**，操作直接
调用 Python 层实现（无子进程）：快速读取走无打印输出的数据层，长任务
（install / update / 测速）在后台线程里跑的就是 CLI 分发的那些命令入口，
输出实时流到页面上的任务控制台。

| ![pd web 设置页](webui/pd-web.png) |
|:--:|
| 设置页：`passthrough` / `distro_mirror` 开关、`dns` 输入与恢复默认，等价 `pd setting put/reset` |

```bash
pd web                   # 默认 http://127.0.0.1:8799
pd web -p 8888 --open    # 指定端口并尝试自动打开浏览器
```

- **改设置**：`pd setting` 的完整界面化（开关 / 输入 / 单项与全部恢复默认），
  界面语言切换也在这里；
- **更新**：`pd update` 的 `--check` / `--force` / `--pd-only` / `--runtime-only`
  全部做成勾选项，不用记长参数；
- **容器**：创建（发行版名或 OCI 镜像引用）、删除（回显容器名二次确认）、
  登录命令一键复制；
- **镜像源**：表格化查看 17 个内置源、行内切换、并发测速（`--use-best`
  一键切最快）。

安全模型：默认只监听 `127.0.0.1`（`-l/--listen` 绑外网地址时终端与页面都会
警告）；首次运行随机生成 token（保存于 `pd-web.json`，权限 0600），所有 API
要求 `Authorization: Bearer <token>`。任务在进程内运行、不可中断，同一时刻
只跑一个，完整语义见 `pd web -h`。手机上的实际效果见
[`webui/pd-web-mobile.png`](webui/pd-web-mobile.png)，镜像源表格见
[`webui/pd-web-mirror.png`](webui/pd-web-mirror.png)。

## 镜像源管理（mirror）

```bash
pd mirror ls                       # 内置 17 个镜像源 + 当前生效源
pd mirror test                     # 并发测速，测完提示切换最快源
pd mirror test --use-best          # 测完自动切最快（脚本友好）
pd mirror use 1panel-live          # 按 ID 切换（URL 也行）
pd mirror show                     # 只打印当前生效 URL
pd mirror unset                    # 清除配置，回默认 DaoCloud
pd mirror distro ubuntu            # 容器内软件源一键切国内镜像
pd mirror distro ubuntu --revert   # 还原
```

- `test` 选项：`-t SECONDS` 超时（默认 6s）、`--json`、`--reachable-only`、`--no-use`；
- `distro` 适配 Debian/Ubuntu/Kali（含 ports 与 deb822）、Alpine、Arch/Manjaro、
  Fedora、Rocky/Alma、openSUSE、Void、Gentoo，按 `/etc/os-release` 识别，原文件
  备份为 `<文件名>.pd.bak`，重复执行幂等；
- 环境变量 `PD_REGISTRY_URL` 优先级最高，会压住配置文件（`mirror show` 输出的是
  真实生效值，`mirror use/unset` 会警告 env 覆盖）；
- 自定义镜像源：`~/.config/proot-distro/mirrors.json`（Termux：
  `$PREFIX/etc/proot-distro/mirrors.json`）放一个 JSON 数组，同 `id` 覆盖内置源。

## 用户设置（setting）

```bash
pd setting ls                          # 列出全部设置项与当前值
pd setting put passthrough true        # 打开宿主 Termux 穿透
pd setting put distro_mirror true      # 装容器时自动切国内软件源
pd setting put dns auto                # 容器 DNS 跟随宿主（默认）
pd setting put dns 223.5.5.5,119.29.29.29   # 固定 nameserver（最多 3 个）
pd setting reset passthrough           # 单项恢复默认
pd setting reset                       # 全部恢复默认（不影响语言）
```

| 设置 | 默认 | 说明 |
|---|---|---|
| `passthrough` | `false` | `false`：从容器 PATH 移除 Termux 的 bin 目录，容器内执行不到 Termux 程序；`true`：容器内程序优先，Termux 二进制兜底。对新会话生效 |
| `distro_mirror` | `false` | `true`：`install` 解包完成后立即把容器内 apt/apk/dnf/pacman/zypp 源切到国内镜像（阿里云/清华） |
| `dns` | `auto` | 容器内 `/etc/resolv.conf`。`auto` 跟随宿主（无则落回静态 8.8.8.8/8.8.4.4）；也可固定最多 3 个 IP。安装时写入，每次 login 前重刷（仅限本程序写入的文件，容器内 root 自己改过的不动） |

布尔值写法随意：`true/false`、`1/0`、`t/f`、`yes/no`、`on/off`（大小写均可），存储时
统一归一化。设置存于 `config.json`，原子写入；修改对**新会话**生效。

> 国内网络里 `apk`/`apt`/`dnf` 解析失败的常见根因就是上游把 `nameserver 8.8.8.8`
> 写死进每个新容器——`dns` 设置和 `distro_mirror` 就是针对这个的组合拳。

## 界面语言（lang）

```bash
pd lang get          # 当前生效语言及来源
pd lang use zh_CN    # 持久化（写配置文件，立即生效）
pd lang use en       # 切英文
pd lang list         # 已内置的 locale
pd lang reset        # 清除偏好，回默认逻辑
```

优先级：`--lang` 标志 > `PROOT_DISTRO_LANG` > `PD_LANG` > 配置文件 > 默认 `zh_CN`。
Termux 的 locale 支持是残缺的（`LANG` 通常为 `C`，Android 不向终端上报系统语言），
任何基于系统 locale 的自动检测都行不通，所以需要一个显式的持久化偏好。

翻译是纯 JSON（`proot_distro/locales/zh_CN.json`，`{原文: 译文}` 扁平字典），
无 gettext、无编译，编辑即生效。

## 自动更新（update）

```bash
pd update --check           # 只报告可用更新
pd update                   # 更新 pd 本体 + nproot 运行时
pd update --pd-only         # 只更新 pd 本体
pd update --runtime-only    # 只更新 nproot
pd update --force           # 已是最新也重装
pd update --nightly --check # 查看 nproot 最新成功构建
pd update --nightly         # 只安装 nproot 测试版（arm64）
pd update --nightly --force # 强制重装测试版
```

- **pd 本体**：从 Release 下载预编译 wheel（`proot_distro_i18n-<版本>-py3-none-any.whl`）
  交 pip 本地安装，不现场构建；
- **nproot 运行时**：下载本机架构的 `nproot-android-<arch>.zip`，白名单校验压缩包
  成员后原子替换（正在运行的会话继续用旧版，新会话用新版）。

**默认走 GitHub Releases**。从 v5.12.0 起，`--nightly` 可从 nightly.link 下载
nproot 主分支最近一次成功的 GitHub Actions 推送构建，并校验 GitHub 提供的 SHA-256。
它不更新 pd 本体，也不能与 `--pd-only` 同用。测试版可能不稳定，产物过期或校验失败
时不会安装。此选项只对本次有效；下次普通更新会回到正式版渠道。
要立即切回正式版，运行 `pd update --runtime-only --force`。提前获取 pd 本体源码：

```bash
pip install --upgrade git+https://github.com/masgzy/proot-distro-i18n.git
```

GitHub API 未认证额度每 IP 每小时 60 次；限流时可导出 `PD_GITHUB_TOKEN`
（`GITHUB_TOKEN` / `GH_TOKEN` 亦可）提高额度——token 只从环境变量读取。

## nproot 支持

[nproot](https://github.com/masgzy/nproot) 是配套的 proot 分支，不依赖 `ptrace`
即可运行容器，命令行与 proot 兼容。本仓库对它的支持是自动的：

- **无需配置**：按 `$PREFIX/bin`（Termux）→ `/usr/bin`、`/usr/local/bin` → `PATH`
  → `~/.local/bin` 顺序探测，任何一处装了 `nproot`，login / run / build 就用它；
- **平滑回退**：没有 `nproot` 时回退传统 `proot`；都没有则报错提示；
- **显式指定**：`PD_PROOT_BIN=/path/to/nproot` 优先级高于探测；
- **临时目录**：启动容器时自动导出验证过可写的 `PROOT_TMP_DIR`（Android 没有
  `/tmp`，proot 只认这个变量）。

## 配置文件

| 文件 | 桌面 Linux | Termux |
|---|---|---|
| 镜像源指针 | `~/.config/proot-distro/mirror.json` | `$PREFIX/etc/proot-distro/mirror.json` |
| 语言 + 用户设置 | `~/.config/proot-distro/config.json` | `$PREFIX/etc/proot-distro/config.json` |
| pd-web token | `~/.config/proot-distro/pd-web.json` | `$PREFIX/etc/proot-distro/pd-web.json` |
| 容器存储 | `~/.local/share/proot-distro/containers/<名>/` | `$PREFIX/var/lib/proot-distro/containers/<名>/` |

所有写入均为 atomic-replace（`tmp + os.replace`），中断不留半写文件。桌面环境
`config.json` 不可写时自动回退用户级路径。

## 环境变量

| 变量 | 用途 | 默认 |
|---|---|---|
| `PD_LANG` | 覆盖界面语言（`zh_CN` / `en`） | 见优先级链 |
| `PROOT_DISTRO_LANG` | 同上（优先级更高） | — |
| `PD_PROOT_BIN` | 显式指定运行时二进制 | 自动探测 |
| `PD_REGISTRY_URL` | 覆盖 registry URL（优先级最高） | — |
| `PD_DOCKER_AUTH` | Docker 仓库鉴权 `username:password` | — |
| `PD_GITHUB_TOKEN` | `pd update` 查 GitHub API 的令牌（`GITHUB_TOKEN` / `GH_TOKEN` 亦可） | — |
| `PD_FORCE_NO_COLORS` | `true` 禁用颜色 | — |
| `PD_NO_AUTO_HOLD` | `true` 关闭首次运行守护 | — |
| `TERMUX__PREFIX` | Termux prefix 路径 | `/data/data/com.termux/files/usr` |
| `TERMUX__HOME` | Termux home 路径 | `$PREFIX/files/home` |

## 故障排查

```bash
# 镜像源拉取失败：先测速再切换
pd mirror test --use-best

# proot 未安装（login/list 报错）
pkg install proot          # 或安装 nproot

# 颜色异常 / 中文乱码
export PD_FORCE_NO_COLORS=true
export LANG=zh_CN.UTF-8

# 嵌套 proot：不要在 proot 容器里跑 pd，退出来再跑
```

## 开发与贡献

```bash
git clone https://github.com/masgzy/proot-distro-i18n.git
cd proot-distro-i18n
pip install -e .[test]
pytest                       # live 标记的用例需 RUN_LIVE_TESTS=1（会碰网络/执行 proot）
```

- **项目结构**：入口 `proot-distro.py` → `proot_distro/cli.py`；子命令在
  `proot_distro/commands/`（argparse 集中在 `parser.py`）；帮助页双语
  `commands/help/pages.py` / `pages_en.py`；翻译 `locales/zh_CN.json`；
  shell 补全 `completions/`。详细结构见 [STRUCTURE.md](STRUCTURE.md)。
- **添加镜像源**：内置表在 `proot_distro/mirrors.py` 的 `BUILTIN_MIRRORS`；
  用户自定义走 `mirrors.json`（无需改代码），同 `id` 覆盖内置。
- **添加翻译**：源码用 `_("...")` 包裹 → `zh_CN.json` 加 `"原文": "译文"`；
  新语言复制一份改名为 `<locale>.json` 并在 `i18n.py` 的 `AVAILABLE_LANGUAGES`
  登记。
- **发布流程**：推送 `v*` tag → `publish.yml` 构建 wheel/sdist 附到 GitHub Release
  （含构建证明）；`tests.yml` 在每次 push / PR 跑单测。仅 nproot 支持
  `--nightly`；内置 `pd web` 管理面板
  （`proot_distro/commands/web.py` + `webui_page.py`）。

## 许可证

[GPL-3.0](LICENSE)（继承官方 proot-distro）。

## 致谢

- 原版 proot-distro 作者：Sylirre <sylirre@termux.dev>
- [Termux 项目](https://termux.dev)
- 所有镜像源维护者（DaoCloud、1Panel、毫秒镜像、轩辕镜像、gh-proxy、cnxiaobai 等）

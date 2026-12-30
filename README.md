# RuleForge

[![build](https://github.com/kakbga/Geodat-Editor/actions/workflows/build.yml/badge.svg)](https://github.com/kakbga/Geodat-Editor/actions/workflows/build.yml)
[![license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

规则文件编辑器：解析、编辑并导出 **V2Ray geosite/geoip `.dat`**、**Mihomo `.mrs`**、**纯文本**和
**YAML** 规则文件。界面用 WebView2 显示，壳是原生窗口（不是浏览器标签页）。

<img src="assets/screenshot.png" alt="RuleForge 界面" width="760">

> RuleForge 只产出**规则集文件**，策略写在主配置里（见[策略列](#策略列proxy--direct)）。

---

## 目录

- [功能一览](#功能一览)
- [支持的格式](#支持的格式)
- [安装与运行](#安装与运行)
- [快速上手](#快速上手)
- [使用说明](#使用说明)
  - [打开文件](#打开文件)
  - [编辑规则](#编辑规则)
  - [分类](#分类)
  - [搜索与反查](#搜索与反查)
  - [分页](#分页)
  - [复制与粘贴](#复制与粘贴)
  - [多文件标签页](#多文件标签页)
  - [全部分类视图](#全部分类视图)
  - [多选分类打包导出](#多选分类打包导出)
- [导出](#导出)
- [策略列（PROXY / DIRECT）](#策略列proxy--direct)
- [新建文件](#新建文件)
- [规则类型（16 种）](#规则类型16-种)
- [界面文案](#界面文案)
- [卸载](#卸载)
- [开发](#开发)
  - [目录结构](#目录结构)
  - [本地构建](#本地构建)
  - [GitHub Actions](#github-actions)
  - [测试](#测试)
  - [往返自检](#往返自检)
  - [技术实现](#技术实现)
- [已知限制](#已知限制)
- [许可](#许可)

---

## 功能一览

| 能力 | 说明 |
|---|---|
| 多格式解析 | `geosite.dat` / `geoip.dat`（protobuf，支持 gzip）、Mihomo `.mrs`（zstd + domain/ipcidr）、`.txt` / `.list`、`.yaml` / `.yml` |
| 导出 | DAT / MRS / TXT / LIST / YAML（classical / domain / ipcidr），可按客户端选格式，范围可选全部、当前分类或已勾选的多个分类 |
| 打开方式 | 拖放、文件选择、URL 下载、批量粘贴 |
| 原地编辑 | 双击规则内容或分类名直接改；✏️ 重命名分类 |
| 反查 | 输入域名或 IP，列出当前文件里能直接判定的域名 / IP 原子规则，一键定位 |
| 批量选择 | 每行复选框，整页全选、批量删除、复制选中项 |
| 批量粘贴 | 一次贴多行，重复自动跳过，无法识别的行单独提示 |
| 多标签页 | 像 VS Code 一样同时开多个文件，各自保留状态 |
| 校验 | `.dat`/`.mrs` 校验魔数与结构，文本/YAML 抽样校验；不认识的直接拒绝并说明原因 |
| 大文件 | 超过 30 MB 先确认，硬上限 200 MB |

## 支持的格式

| 格式 | 读 | 写 | 说明 |
|---|---|---|---|
| `geosite.dat` | ✅ | ✅ | protobuf，可 gzip；域名/关键字/正则/属性 |
| `geoip.dat` | ✅ | ✅ | protobuf，可 gzip；IP 段 |
| `.mrs`（domain） | ✅ | ✅ | zstd + `MRS` 头 + 域名 trie |
| `.mrs`（ipcidr） | ✅ | ✅ | 写入时合并相邻网段 |
| `.txt` | ✅ | ✅ | geosite 语法、规则行、纯值列表都能读 |
| `.list` | ✅ | ✅ | Clash / QuantumultX / Surge 规则行 |
| `.yaml` / `.yml` | ✅ | ✅ | mihomo rule-provider 的 `payload` / `rules`（classical / domain / ipcidr） |

MRS 只支持 domain / ipcidr 两种 behavior；classical 的 `.mrs` 会明确报不支持。

## 安装与运行

**安装包（推荐）**

1. 到 [Releases](https://github.com/kakbga/Geodat-Editor/releases/latest) 下载最新的 `RuleForge_<版本>_x64-setup.exe`
   （每次成功打包都会自动创建或更新对应版本的 Release，并附带同名 `.sha256` 校验文件；Actions 的 **Artifacts** 里也保留同样的文件）
2. 双击运行；SmartScreen 提示「未知发布者」→ 更多信息 → 仍要运行（未签名，正常现象）
3. UAC 提示 → 是
4. 安装向导里可以**选择安装路径**，默认 `C:\Program Files\RuleForge`
5. 桌面和开始菜单都会创建快捷方式

**便携版**

解压 `RuleForge_<版本>_x64-portable.zip`：

- 免安装：直接双击 `RuleForge.exe`
- 想装：双击 `install.cmd`（默认 Program Files；拒绝 UAC 则装到 `%LOCALAPPDATA%\Programs\RuleForge`）

**运行行为**

- 原生窗口（WinForms + 内嵌 WebView2），无地址栏，不借用 Edge 窗口，**不会打开浏览器标签页**
- 只监听 `127.0.0.1` 的随机端口；关窗即退出，不留后台进程
- 环境变量 `RULEFORGE_HOME` 可指定数据目录（日志、WebView2 缓存）

命令行参数（调试用）：

```
RuleForge.exe --serve --port 51234   只启动本地服务
RuleForge.exe --browser              用默认浏览器打开
RuleForge.exe --install              安装到当前用户目录
RuleForge.exe --uninstall            卸载
```

## 快速上手

1. 把 `.dat` / `.mrs` / `.txt` / `.list` / `.yaml` **拖进窗口**（或点「打开」）
2. 左边选分类，右边看规则；双击任意一行即可改
3. 点「导出」，选客户端和格式，保存

想从零做一个：点「创建」→ 选类型（geosite / geoip / 域名集 / IP 集 / 规则集）→ 选格式 → 开始粘贴。

## 使用说明

### 打开文件

- **拖放**：文件拖到窗口任意位置
- **选择文件**：顶栏「打开」，或 `Ctrl+O`
- **URL**：顶栏「URL」，直接下载远程规则文件（只支持 http/https）
- **粘贴**：没有文件时也可以直接 `Ctrl+V` 把内容贴成新文件

超过 30 MB 会先弹确认；超过 200 MB 直接拒绝。文件不认识时会说明原因（不是有效的 `.dat`、
YAML 结构不对、文本里没有能识别的规则等）。

文本类文件（`.txt` / `.list`）和粘贴用同一套清理规则：`#` / `//` 注释、YAML 的 `- ` 与引号、
`payload:` / `rules:` 头部、`.conf` 的 `[Rule]` 段头都会被忽略——所以把 rule-provider 文件或
`[Rule]` 段整段存成 `.txt` 也能正确读出。

### 编辑规则

- **双击规则内容**：就地变成输入框，回车保存，Esc 取消
- **双击分类名**：重命名分类
- **类型下拉**：把某条规则换成另一种类型，下拉里按 L1–L4 分组，选中后显示各客户端写法
- **新增**：表格上方的「新增规则」按钮，在末尾追加一条
- **删除**：勾选后点「删除」，或「全选」后批量删
- 规则集文件里的 `RULE`（未识别行）是只读的，避免改坏整行

### 分类

- 左侧是分类列表，括号里是条数；`＋` 新增分类
- 每个分类前的复选框用于**多选打包导出**，不影响右侧浏览
- 分类搜索只匹配**分类名**（大小写不敏感）；输入完整名称时该分类排最前，空分类（0 条）也能搜到

### 搜索与反查

**规则搜索**（表格上方）过滤当前分类的规则，命中数显示在状态栏。

**反查**（工具栏「反查」）输入域名或 IP，列出当前文件里**能直接判定**的域名 / IP 原子规则：

| 方式 | 含义 |
|---|---|
| 命中匹配（默认） | 这条域名 / IP 原子规则**真的会**命中该值；支持 DOMAIN / DOMAIN-SUFFIX / DOMAIN-KEYWORD / DOMAIN-REGEX / DOMAIN-WILDCARD（`*` 任意字符、`?` 单字符）/ PATTERN / DOTLESS / IP-CIDR |
| 包含匹配 | 规则值里含有这段文字，用来找「相关规则」 |

以下内容**不参与反查**：`GEOSITE` / `GEOIP` / `IP-ASN` / `IP-SUFFIX` / `RULE-SET` / `MATCH` / `AND` / `OR` / `NOT` / `SUB-RULE`、
`PROCESS` / `PORT` / `NETWORK`，以及来源 IP 规则（`SRC-IP-CIDR` / `src`）和需要 DNS 解析的 IP 规则。
规则的实际命中顺序、DNS 解析、来源 IP 等由客户端（mihomo / Surge / QX）判断。

范围可选「全部分类」或「当前分类」，每条结果点「定位」直接跳到那一页。

### 分页

每页可选 50 / 100 / 200 / 500 / 1000 条，**默认 100**，选择会记住。滚到底部自动加载下一页。

### 复制与粘贴

| 快捷键 | 作用 |
|---|---|
| `Ctrl+C` | 复制选中的值（一行一个域名 / IP） |
| `Ctrl+Shift+C` | 复制成 Clash 规则行（`DOMAIN-SUFFIX,x`） |
| `Ctrl+V` | 打开批量粘贴 |
| `Ctrl+F` | 聚焦规则搜索 |
| `Ctrl+O` / `Ctrl+N` / `Ctrl+E` | 打开 / 新建 / 导出 |

一次最多复制 **500000** 条，超出会提示只复制了前 500000 条。

**批量粘贴**顶部有「识别方式」：

- **自动识别**（推荐）：逐行判断
  - Clash / mihomo：`DOMAIN-SUFFIX,x,PROXY`、`IP-CIDR,x,no-resolve`、`GEOSITE,cn`、`RULE-SET,x`、`PROCESS-NAME,x`、`AND,(...)`
  - QuantumultX 小写：`host-suffix,x`、`host,x`、`host-keyword,x`、`ip-cidr,x`、`geoip,cn`
  - geosite 语法：`domain:x @attr`、`full:x`、`regexp:...`、`keyword:x`、`dotless:x`、`cidr:x`
  - 裸值按语义分类：`google.com` → DOMAIN-SUFFIX、`*.example.com` → DOMAIN-WILDCARD、
    `+.example.com` / `.example.com` → PATTERN、`^ad[0-9]\\.` → DOMAIN-REGEX、
    `10.0.0.0/8` / `2001:db8::/32` → IP-CIDR
  - 域名集文档里的裸值按域名集语义分类：裸域名 → 精确、`*.x` / `+.x` / `.x` → PATTERN（`*` 只匹配一层）
  - YAML 域名集 `payload` 的裸域名按**精确匹配**导入；YAML `rules:`（完整规则行）的最后一列按策略解析
  - 噪音自动清理：`#` / `//` 注释（含行尾）、BOM、`.conf` 的 `[Rule]` 段头、
    YAML 的 `- `、单双引号（含全角）、`payload:` / `rules:` 头部行都会被忽略，
    所以整个 rule-provider 或 `[Rule]` 段可以直接整段贴进来
  - 正则里的逗号会保留（`^a{1,2}$`）；YAML `rules:` / `.conf` 的最后一列按策略解析，
    YAML `payload:` / `.list` 不拆策略
- **按客户端格式**：与导出对话框一一对应 —— Mihomo YAML（classical / rules / domain / ipcidr）、Mihomo 域名集文本（每行模式，裸值=精确）、v2ray geosite 规则行、
  v2ray geoip IP 段、QuantumultX `.list`、Surge `.list` / `.conf`、TXT 规则行 / 纯域名列表
- **指定类型**：选 16 种类型之一，每行都按该类型写入 —— 整行规则只取它的值列
  （`DOMAIN,example.com` → `example.com`），裸值（含带逗号的正则）原样使用，geosite 前缀上的
  `@attr` 也会保留

不同文件能吃的内容不同：IP 类文件（geoip / IP 集）只收 IP/CIDR；域名类文件不收 IP 以外的规则；
规则集文件全收。

### 多文件标签页

- 顶栏标签：文件名 + 未导出标记（黄点）+ `✕` 关闭
- 「打开」「创建」「URL」都会**新开一个标签**，不替换当前文件
- `＋` 打开一个**空白起始页**（和刚启动时一样：拖拽 / 选择文件 / 创建 / URL / 快捷卡片），
  在里面上传或创建后，这个起始页自动变成对应的文件标签
- 每个标签各自保留分类、搜索、分页状态；关闭有未导出修改的标签会先确认
- 关掉最后一个标签回到空白页

### 全部分类视图

分类列表最上面的「全部分类」（虚线框）点击后：

- 表格跨所有分类，并多出一列**分类**
- 分类名是蓝色按钮，点了直接跳到该分类并定位
- 这个视图**只读**：双击编辑、删除、新增、批量粘贴都隐藏/禁用，避免跨分类误操作
- 搜索也是全局搜索

### 多选分类打包导出

勾选几个分类后，列表上方出现：

```
已选 2 个分类   [打包导出]  [清空]
```

- **打包导出**：直接生成一个 `.dat` —— geosite / 域名集走 `geosite.dat`，geoip / IP 集走 `geoip.dat`，
  多个分类作为多个 category 保留在一个文件里；只勾一个时文件名带该分类名
- 规则集文件（`.list` / `.yaml`）写不成 DAT，会弹导出对话框让你选格式
- 导出对话框的「导出范围」里也有「打包已选 N 个分类」，可选任意客户端格式

## 导出

### 按客户端

先选**客户端**，再选它能读的**格式**，最后选范围。客户端与格式定义在
[`src/core/clients.py`](src/core/clients.py)，改那里就能增删。

| 客户端 | 格式 | 说明 |
|---|---|---|
| **Mihomo / Meta**（默认） | YAML · classical | `behavior: classical` + `format: yaml`，保留全部类型（含 GEOSITE / RULE-SET / AND） |
| | YAML · domain | `behavior: domain` + `format: yaml`，只写域名（`+.x` / `x` / `.x` / `*.x`） |
| | YAML · ipcidr | `behavior: ipcidr` + `format: yaml`，只写 IP 段 |
| | MRS · domain | `behavior: domain` + `format: mrs`，只写域名原子 |
| | MRS · ipcidr | `behavior: ipcidr` + `format: mrs`，只写 IP 段 |
| **v2rayN / Xray** | geosite.dat | 域名分类数据，`GEOSITE,xxx` 引用 |
| | geoip.dat | IP 分类数据，`GEOIP,xx` 引用 |
| **QuantumultX** | `.list` | 小写 token：`host-suffix` / `host` / `host-keyword` / `ip-cidr` / `ip6-cidr` / `geoip`；不自动补策略 |
| **Surge / Shadowrocket** | `.list` | 大写 token：`DOMAIN-SUFFIX` / `DOMAIN` / `IP-CIDR` / `GEOIP` / `PROCESS-NAME`；`MATCH` 自动写成 `FINAL` |
| | `.conf` | 可直接粘进 `[Rule]` 段 |
| **TXT** | `.txt`（规则行） | 每行一条，保留策略列 |
| | 纯域名 / IP 列表 | 只保留值，便于自己二次处理 |

### 跳过与提示

**原则：只写能忠实表达的规则，其余的跳过并计数提示。**

| 格式 | 能表达 | 会跳过 |
|---|---|---|
| YAML（classical）/ `.list` | 除 `DOMAIN-REGEX` 和含 `*` 的域名集 PATTERN 外的规则（`DOMAIN2` 按后缀写出；`.x` 转成 `DOMAIN-WILDCARD,*.x`） | 正则 / 含 `*` 的域名集 PATTERN |
| YAML（domain） | 域名后缀 `+.x` / 精确 `x` / 子域 `.x` / 单层通配 `*.x`（`*` 在域名集里只匹配一层）；DOTLESS 按精确域名写出；`DOMAIN-WILDCARD` 仅在等价时转换（`*.example.com` → `.example.com`，无通配的字面量 → 精确） | KEYWORD / REGEX / IP / 引用 / 逻辑与规则行 / 不能等价转换的 `DOMAIN-WILDCARD`（含 `?`、名称内 `*`） |
| YAML（ipcidr） | IP 段 | 域名类 |
| geosite 文本（`.txt`） | 域名后缀 / 精确 / 关键字 / DOTLESS / IP；`+.x` 与裸 PATTERN 分别写成 `domain:` / `full:` | 正则 / WILDCARD / 带 `*` 或 `.x` 的 PATTERN / 引用 |
| `geosite.dat` / `geoip.dat` | **全部 L1 原子（含正则）**；`DOMAIN-WILDCARD` 通配、`.x` 和域名集 PATTERN 的通配写成等价正则 | GEOSITE / GEOIP / RULE-SET / PROCESS / PORT / NETWORK / LOGIC / RULE |
| `.mrs`（domain） | 域名后缀 / 精确 / 子域 / 单层通配 / DOTLESS（按精确域名写出）/ 可等价转换的 `DOMAIN-WILDCARD` | 不能等价转换的 `DOMAIN-WILDCARD` / KEYWORD / REGEX / 引用 / IP |
| `.mrs`（ipcidr） | IP 段 | 域名类 |
| QX `.list` | host-suffix / host / host-keyword / ip-cidr / geoip | 正则 / WILDCARD / 带通配的 PATTERN / GEOSITE / RULE-SET / 等 |
| Surge `.list` / `.conf` | 大写 token 家族；`DOMAIN-WILDCARD` 用 glob；`.x` 转成 `*.x` | DOTLESS / 含 `*` 的域名集 PATTERN / GEOSITE / NETWORK / PORT / 等 |
| TXT 规则行 | 同 `.list` | — |
| TXT 纯值列表 | **只有后缀域名 + IP 段**（裸值无法区分精确/通配） | 其余全部 |

**正则（`DOMAIN-REGEX`）只有 `.dat` 能写**，其他格式会跳过并在提示里报数量。

跳过时的提示形如：

```
QuantumultX 无法表示 3 条规则，已跳过：GEOSITE×1, PROCESS×1, RULE×1
TXT 无法表示 7 条规则，已跳过：DOMAIN×1, DOMAIN-KEYWORD×1, DOMAIN-REGEX×1, …
```

导出另存为会弹系统保存对话框，默认目录是桌面。

## 策略列（PROXY / DIRECT）

RuleForge 只负责产出**规则集文件**（远程调用的 `Gemini.yaml` / `.list` / `.mrs` / `geosite.dat`），
所以编辑界面**不提供策略字段**——避免把 `PROXY` 写进规则集导致客户端解析失败。

策略写在主配置里，一次生效整包：

```yaml
rule-providers:
  Gemini:
    type: http
    behavior: classical
    format: yaml
    url: "https://你的仓库/Gemini.yaml"
    path: ./ruleset/Gemini.yaml
    interval: 86400

rules:
  - RULE-SET,Gemini,日本节点
```

导入已有文件时如果某行带第三列（`DOMAIN-SUFFIX,x,PROXY`）：

- 解析时识别出策略，界面上不显示也不参与编辑
- 导出到 mihomo / Surge 规则集时自动丢弃，并提示「已忽略 N 条策略列」
- 导出到 TXT 规则行 / Surge `.conf` 时保留（这两类文件需要策略）

## 新建文件

| 文件类型 | 可保存格式 |
|---|---|
| geosite | DAT |
| geoip | DAT |
| 域名集 | MRS / TXT / YAML |
| IP 集 | MRS / TXT / YAML |
| 规则集 | TXT / LIST / YAML |

`.list` 是 Clash 规则行列表，QuantumultX / Surge / Shadowrocket / Clash 都能吃
（QX 的类型关键字大小写不敏感，导出到 QX 时统一写小写）。

## 规则类型（16 种）

| 层 | 类型 | 说明 |
|---|---|---|
| **L1** 匹配原子 | `DOMAIN-SUFFIX` `DOMAIN` `DOMAIN-KEYWORD` `DOMAIN-REGEX` `DOTLESS` `DOMAIN-WILDCARD` `PATTERN` `IP-CIDR` | 可写入 DAT；MRS / 域名集只写可表达的子集 |
| **L2** 引用 | `GEOSITE` `GEOIP` `RULE-SET` | 只能留在规则行格式 |
| **L3** 环境/逻辑 | `PROCESS` `PORT` `NETWORK` `LOGIC` | 同上 |
| **L4** 原文 | `RULE` | 未识别行，整行只读 |

编辑时下拉按层分组；选中后下方显示**各客户端写法**（如 `DOMAIN-SUFFIX` / `host-suffix` / `domain_suffix`）。

> `DOMAIN-WILDCARD` 是路由规则的 glob：`*` 匹配任意字符（包括 `.`），`?` 匹配一个字符。
> `PATTERN` 里的 `*` 则是 Mihomo **域名集**的单层通配（`*.example.com` 只匹配一层子域）。
> 两者是不同语法，导出时只做等价转换。

## 界面文案

所有界面文字集中在 [`src/web/strings.js`](src/web/strings.js)，改成 `键: '文字'` 即可，键名（A1、B2…）不要动：

```js
B1: '规则文件编辑器',
B2: '高性能 GeoSite/GeoIP 文件查看器，基于 Python 与 WebView2 构建。',
```

| 前缀 | 覆盖范围 |
|---|---|
| `A` | 顶栏按钮、提示 |
| `B` | 空状态：标题、副标题、拖放框、快捷卡片 |
| `C` | 分类栏 |
| `D` | 表格区：搜索、反查、表头、选中条 |
| `E` | 状态栏与处理状态 |
| `F` | 编辑规则弹窗 |
| `G` | 导出弹窗 |
| `H` | 创建 / 粘贴 / 反查弹窗 |
| `I` | 提示语（toast） |

改完：源码模式刷新即可；已安装版本改 `C:\Program Files\RuleForge\app\_internal\web\strings.js`
后重启程序（服务每次请求都读磁盘，不必重新打包）。

`tests/test_strings.py` 会检查「代码里用到的键」与「strings.js 定义的键」是否一一对应。

## 版本号

版本号只有**一个来源**：[`src/version.py`](src/version.py) 里的 `APP_VERSION`。

```python
APP_VERSION = "2.7.5"
```

改这一行即可，其余都由它派生：

| 位置 | 怎么拿到版本 |
|---|---|
| `/api/health`、窗口标题、右下角角标 | `server.py` / `app.js` 读取（标题在启动时设置） |
| `build/version_info.txt`（`rfserver.exe` 的文件属性） | `build.ps1` 构建时生成 |
| `RuleForge_<版本>_x64-setup.exe` 文件名、安装向导、注册表 `DisplayVersion` | `build.ps1` 读出后传给 NSIS |
| 便携版安装器 `install.ps1` | 读包里的 `version.txt`（构建时写入） |
| CI 产物名 `RuleForge-<版本>-windows-x64` | 工作流读取 `src/version.py` |
| GitHub Release 标签 `v<版本>` | 工作流读取 `src/version.py` 自动创建/更新 |

`tests/test_version.py` 会校验「所有地方是否都和 `src/version.py` 一致」，CI 上也会跑；
手动推送 `vX.Y.Z` 标签时，工作流仍会校验 tag 与版本文件是否匹配；平时每次构建会自动发布，不需要手动打 tag。

## 卸载

从「设置 → 应用 → RuleForge → 卸载」、控制面板，或安装目录里的 `uninstall.exe` 启动：

```
你想要完全删除 RuleForge 所有组件吗？      [ 否 ]  [ 是 ]
```

- **是**：删程序、快捷方式、开始菜单、注册表（HKLM/HKCU）、日志与缓存（`%APPDATA%\RuleForge`、`%LOCALAPPDATA%\RuleForge`）
- **否**：只删程序、快捷方式、注册表，日志与缓存保留

静默卸载（PowerShell 里行首的 `&` 不能省，否则 `/S` 会被当成除法）：

```powershell
& "C:\Program Files\RuleForge\uninstall.exe" /S          # 保留日志与缓存
& "C:\Program Files\RuleForge\uninstall.exe" /S /purge   # 全部删除
```

参数：`/S` 保留日志与缓存，`/S /purge` 全部删除，`/S /keepdata` 强制保留数据。

注册表处理：安装包用 `SetRegView 64` 写入 64 位视图；卸载时同时清理 64 位与 32 位（WOW6432Node）两个视图，
所以旧版本残留也会一起清掉。

## 开发

### 目录结构

```
Geodat Editor                仓库根目录
├── .github
│   └── workflows
│       └── build.yml        CI：跑测试 → 打包 → 上传产物 → 发布 Releases
├── assets                   图标与截图
│   ├── icon-256.png         文档用 PNG
│   ├── icon-source.png      图标主图（512px，透明圆角）
│   ├── ruleforge.ico        多尺寸图标：窗口 / exe / 安装包
│   └── screenshot.png       README 顶部的界面截图
├── build                    构建脚本与源码
│   ├── README.txt           随安装包分发的说明（版本由构建注入）
│   ├── build.ps1            一键构建：PyInstaller → csc → ZIP → NSIS
│   ├── host.cs              原生宿主（WinForms + 内嵌 WebView2）
│   ├── install.ps1          便携版安装 / 卸载
│   ├── installer.nsi        NSIS 安装包
│   ├── license.txt          许可文本
│   ├── uninstall.cs         卸载程序
│   └── uninstall.manifest   卸载程序的 manifest
├── src                      运行时（打包后进 app/_internal）
│   ├── app.py               入口：--serve / --install / --uninstall / --browser
│   ├── server.py            本地 HTTP API + 静态托管
│   ├── version.py           版本号唯一来源（APP_VERSION）
│   ├── core                 解析与导出
│   │   ├── clients.py       客户端与导出格式表
│   │   ├── detect.py        文件类型识别与校验
│   │   ├── doc.py           文档模型（分类、分页、编辑、导出）
│   │   ├── geodat.py        geosite.dat / geoip.dat
│   │   ├── model.py         16 种规则类型与 token 映射
│   │   ├── mrs.py           Mihomo .mrs（zstd + trie）
│   │   ├── protobuf.py      protobuf 编解码
│   │   └── textfmt.py       .txt / .list / .yaml
│   └── web                  界面（无构建步骤）
│       ├── app.js           前端逻辑
│       ├── icon.png         界面图标（由 ruleforge.ico 派生）
│       ├── index.html       页面结构
│       ├── strings.js       界面文案，改文字只动这里
│       └── style.css        样式
├── tests                    测试，test_*.py 由 CI 自动跑
│   ├── test_api.py          HTTP 接口端到端
│   ├── test_clients.py      按客户端导出
│   ├── test_conversions.py  格式互转
│   ├── test_core.py         编解码与文档编辑
│   ├── test_paste.py        批量粘贴
│   ├── test_qx_list.py      QuantumultX .list
│   ├── test_roundtrip.py    往返自检工具
│   ├── test_strings.py      界面文案键一致性
│   ├── test_tabs.py         多标签页 API
│   ├── test_types.py        16 种类型与 token
│   ├── test_version.py      版本号一致性
│   └── verify_packaged.py   打包产物验收
├── tools                    辅助脚本
│   ├── check-rules.cmd      拖拽文件即可跑往返自检
│   ├── extract_icon.py      从 exe / ico 提取图标
│   ├── make_icon.py         由 assets/icon-source.png 生成各尺寸图标
│   └── roundtrip.py         往返自检：导出 → 读回 → 逐条比对
├── RuleForge.spec           PyInstaller 配置
├── requirements-build.txt   构建依赖清单（CI 与本地通用）
├── README.md                本文件
├── LICENSE                  MIT 许可
├── .gitignore               忽略规则
└── .gitattributes           行尾与二进制规则
```

`build/version_info.txt` 不进仓库，由 `build/build.ps1` 在构建时生成。

### 本地构建

依赖：Python 3.13、Windows 10/11、WebView2 运行时（Win11 自带）、`.NET Framework 4.x` 的 `csc.exe`。

```powershell
# 1) 装构建依赖（PyInstaller、PyYAML、zstandard）
python -m pip install -r requirements-build.txt

# 2) 准备 WebView2 SDK 的三个 DLL（二选一）
#    a. 放到 vendor/webview2sdk/
#    b. 设置环境变量 RULEFORGE_WEBVIEW2=<目录>

# 3) 打包
pwsh build/build.ps1 -WithNsisInstaller
```

构建顺序：PyInstaller（onedir）→ `csc` 编译宿主与卸载程序 → 便携版 ZIP → NSIS 安装包。
版本号只在 `src/version.py` 的 `APP_VERSION` 一处维护，构建脚本和 NSIS 都从这里读。
只要安装包、不要便携版时加 `-SkipZip`：`pwsh build/build.ps1 -Clean -WithNsisInstaller -SkipZip`。
`makensis` 的查找顺序：`RULEFORGE_MAKENSIS` → `tools/nsis` → PATH → 安装目录；
找不到就跳过安装包，只出便携版。

产物在 `dist\`：

```
dist\RuleForge_<版本>_x64-setup.exe      安装包
dist\RuleForge_<版本>_x64-portable.zip   便携版
```

### GitHub Actions

仓库自带 [`.github/workflows/build.yml`](.github/workflows/build.yml)，在 Windows 运行器上自动：

装 Python 依赖 → 从 NuGet 拉 WebView2 SDK → 装 NSIS → 跑全部测试 → 打包 → 生成 SHA-256 → 上传产物 → 发布或更新 Releases。

触发：推送 `main`、推送 `v*` 标签、或手动 **Run workflow**（手动运行时可取消勾选「同时打包便携版 ZIP」，只出安装包）。
PR 只构建和验证，不发布 Release。

- 每次成功的构建都会发布到 GitHub **Releases**，标签为 `v<src/version.py 的版本>`（例如 `v2.8.0`）。
  该版本的 Release 不存在时会自动创建并打标签；已存在时按内置模板更新说明和资产。
- 同版本号再次构建：同名资产（安装包 / 便携包 / 对应的 `.sha256`）会被覆盖；本次构建没有产出的旧资产
  （例如这次没打便携包）也会从该 Release 移除。
- 同版本号再次构建时，`v<版本>` 标签也会移动到本次构建的提交，源码归档与 Release 资产保持一致，
  发布页不会残留“落后 N 个提交”的提示。
- 每个安装包 / 便携包旁都会附带一个同名 `.sha256` 文件，内容为 `<sha256>  <文件名>`，可随 Release 或 Artifacts 一起下载。
- `src/version.py` 仍然是版本号唯一来源；平时不需要手动打 tag。
- Actions 的 **Artifacts → RuleForge-<版本>-windows-x64** 也会保留同样产物。

### 测试

`tests\` 下都是 `test_` 开头的独立脚本，自带 `main()`，失败时退出码非 0。
加 `test_` 前缀是为了让 `pytest` / `unittest discover` / CI 的通配符能自动找到它们。

| 脚本 | 检查项 | 覆盖 |
|---|---|---|
| `test_core.py` | 37 | 编解码、文档编辑、检测、导出、性能 |
| `test_types.py` | 73 | 16 种类型与 Clash/QX token 往返 |
| `test_version.py` | 18 | 版本号单一来源与各处一致性 |
| `test_conversions.py` | 24 | 格式互转矩阵、文本文件噪音清理 |
| `test_clients.py` | 42 | 按客户端导出、策略列、跳过提示 |
| `test_paste.py` | 70 | 批量粘贴矩阵、引号/注释/段头、裸值分类、指定类型、性能 |
| `test_qx_list.py` | 11 | QuantumultX `.list` |
| `test_strings.py` | 25 | 界面文案键一致性 |
| `test_tabs.py` | 9 | 多文件标签页 API |
| `test_api.py` | 23 | HTTP 接口端到端（自带服务器） |
| `test_roundtrip.py` | 18 | 往返自检、wildcard/正则/别名/MATCH 等价 |
| `verify_packaged.py` | 13 | 冻结版启动、样例解析、便携包安装/卸载 |

全部通过（共 363 项检查）。单独跑：

```powershell
python tests\test_core.py
python tests\test_api.py
```

### 往返自检

`tools/roundtrip.py` 把每个文件按**所有支持的导出格式**各转一遍，再读回来逐条比对：

```
python tools/roundtrip.py 文件或目录 [...]
```

- `ok` 完全一致
- `loss` 该格式本来就装不下这些规则（导出时会提示，例如 MRS 装不了 KEYWORD）
- `BUG` 没有任何提示却对不上 ← 这才需要处理
- `skip` 该格式不适用（例如把纯域名集导成 geoip）

也可以把文件或文件夹拖到 `tools/check-rules.cmd` 上，结果写到 `roundtrip-report.json`。

比较时的等价规则（不算差异）：

- `+.x`（mihomo 域名集后缀）== `DOMAIN-SUFFIX,x`
- 域名集里的裸值 == `DOMAIN,x`
- MRS / geoip 的 IP 集会合并相邻网段，按「合并后的地址段」比较，而不是按行

### 技术实现

打包后的目录：

```
RuleForge\
├── RuleForge.exe          原生宿主：WinForms + 内嵌 WebView2
├── app\
│   ├── rfserver.exe       本地 HTTP 服务（Python，PyInstaller 打包）
│   └── _internal\         Python 运行时、web\、yaml、zstandard、VC 运行库
├── WebView2Loader.dll
├── Microsoft.Web.WebView2.*.dll
└── assets\ruleforge.ico
```

启动流程：`RuleForge.exe` 选一个只监听 `127.0.0.1` 的随机端口 → 拉起 `app\rfserver.exe --serve --port N`
→ 等 `/api/health` 就绪 → WebView2 加载界面。关窗时宿主结束服务进程；宿主被强杀时
Job Object（`KILL_ON_JOB_CLOSE`）保证服务进程一并退出，不留后台残留。

## 已知限制

- **sing-box 未支持**：它读 `.srs`（不是 `.mrs`），要单独写编码器并用真实 `sing-box.exe` 验证。
- **MRS / 域名集只能表达域名集能表达的规则**：`DOMAIN-KEYWORD`、`DOMAIN-REGEX`、引用型规则，以及
  不能等价转换的 `DOMAIN-WILDCARD` 通配（含 `?`、名称内 `*` 等）写不进去，导出时会提示跳过了多少条；
  `*.example.com` 这类可等价转换的会写成子域规则。
- **`DOMAIN-WILDCARD` 和域名集 PATTERN 的通配不是一回事**：路由规则 `DOMAIN-WILDCARD` 的 `*` 可跨点、
  `?` 匹配单字符；域名集 PATTERN 的 `*` 只匹配一层。两者导出转换时只做等价映射，不能等价就跳过并提示。
- **正则语法**：反查和校验使用 Python 正则，Mihomo 使用 regexp2（IgnoreCase）。常见写法一致，但极少数
  regexp2 专有语法（如 `(?<name>...)` 命名分组）可能无法在 RuleForge 中校验/反查，以 Mihomo 为准。
- **裸值 TXT 的歧义**：`.txt` 中不带 `+.` / `.` / `*` 标记的裸域名默认按后缀处理；如果它是
  `behavior: domain` 文本规则集且需要精确匹配，请用粘贴预设「Mihomo 域名集文本（每行模式，裸值=精确）」导入。
- **规则集里不写策略**：mihomo / Surge 的 rule-provider 由主配置的 `RULE-SET,名称,策略` 决定出口；
  导入时带第三列会在导出规则集时丢弃并提示。
- **geosite 属性（`@ads` 等）只在 DAT / TXT 里保留**，YAML / MRS / QX 不承载属性。
- 安装包未做代码签名，首次运行会被 SmartScreen 拦一下。

## 许可

[MIT](LICENSE)

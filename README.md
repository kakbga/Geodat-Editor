# RuleForge 2.7.4

规则文件编辑器：解析、编辑并导出 **V2Ray geosite/geoip `.dat`**、**Mihomo `.mrs`**、**纯文本**与 **YAML** 规则文件。

![界面预览](shots/12-ruleforge-geosite.png)

## 名字与图标

新版命名为 **RuleForge**（规则工坊），图标也是重新绘制的：蓝紫渐变圆角卡片 + 三条规则线 + 锻造火花，
和原来的 GeoViewer 名称/图标没有任何复用。图标源文件：ssets/ruleforge.ico、ssets/icon-256.png，
生成脚本：	ools/make_icon.py。

![图标](assets/icon-check.png)

## 功能

- **域名 / IP 反查**：输入域名或 IP，列出当前文件里所有会命中的规则，可一键定位
- **批量选择**：每行复选框，支持整页全选、批量删除、Ctrl+C 复制选中项
- **导出另存为**：弹出系统保存对话框，默认目录是桌面
- **类型标签用英文**：DOMAIN / FULL / REGEXP / KEYWORD / DOTLESS / WILDCARD / PATTERN / CIDR / RULE


- **多格式解析**：`geosite.dat` / `geoip.dat`（protobuf，支持 gzip）、Mihomo `.mrs`（zstd + domain/ipcidr 二进制）、`.txt` / `.list`（geosite 语法、Clash 规则行、域名列表、CIDR 列表）、`.yaml` / `.yml`（rule-provider 的 `payload` / `rules`）
- **导出**：`.dat`、`.mrs`、`.txt`、`.yaml`，可选「全部」或「当前分类」；无法用目标格式表达的规则会被跳过并提示
- **三种打开方式**：拖放、文件选择、URL 下载
- **原地编辑**：双击规则内容或分类名即可编辑；✏️ 图标可重命名分类
- **搜索**：分类与规则同时过滤，侧栏显示命中数
- **分页**：每页 50 / 100 / 200 / 500 / 1000 条，默认 50，设置会记住
- **Ctrl+V 批量粘贴**：一次粘贴多行，重复项自动跳过，无法识别的行单独提示
- **IPv4 自动规范化**：`1.2.3.4` → `1.2.3.4/32`，`10.1.2.3/8` → `10.0.0.0/8`
- **文件校验**：`.dat`/`.mrs` 校验魔数与结构，文本/YAML 抽样校验内容；不支持的文件会被拒绝并说明原因
- **大文件提示**：超过 30 MB 会先确认，硬上限 200 MB
- **新建文件**：选择类型（geosite / geoip / 规则集）与格式（DAT / TXT / MRS / YAML）

## 运行

**安装（默认装到 Program Files，安装时可以改路径）**

1. 双击 `dist/RuleForge_2.7.4_x64-setup.exe`
2. SmartScreen 提示「未知发布者」→ 更多信息 → 仍要运行（未签名，正常现象）
3. UAC 提示 → 点「是」
4. 安装向导里可以**选择安装路径**，默认 `C:\Program Files\RuleForge`
5. 桌面和开始菜单都会创建快捷方式

**便携版**：`dist/RuleForge_2.7.4_x64-portable.zip` 解压后
- 免安装：直接双击 `RuleForge.exe`
- 想装：双击 `install.cmd`（默认 Program Files，可拒绝 UAC 改为装到 `%LOCALAPPDATA%\Programs\RuleForge`）

启动后是一个标题为 `RuleForge 2.7.4` 的**原生窗口**（WinForms + 内嵌 WebView2，无地址栏，不借用 Edge 窗口），
关窗即退出；只监听 `127.0.0.1` 的随机端口，**不会打开浏览器标签页**。

命令行参数（调试用）：

```
RuleForge.exe --serve --port 51234   # 只启动本地服务
RuleForge.exe --browser              # 用默认浏览器打开
```

环境变量 `RULEFORGE_HOME` 可指定数据目录（日志、WebView2 缓存），便于便携使用。

## 多文件标签页

像 VS Code 一样同时打开多个文件：

- 标签栏的 `＋` 打开一个**空白起始页**（和刚启动软件时一样：拖拽 / 选择文件 / 创建文件 / URL / 快捷卡片），
  在里面上传或创建后，这个起始页会自动变成对应的文件标签
- 「打开」「创建」「URL」都会**新开一个标签页**，不再替换当前文件
- 顶部标签栏：文件名 + 未导出标记（黄点）+ `✕` 关闭；`＋` 再开一个文件
- 点标签切换文件，每个文件各自保留分类、搜索、分页状态
- 关闭有未导出修改的标签会先确认
- 关闭最后一个标签回到空白页

后端改成按 id 管理多个文档，所有编辑 / 导出接口作用于"当前标签"。

## 多选分类打包导出

左侧每个分类前面有勾选框，勾选几个分类后分类列表上方会出现：

```
已选 2 个分类   [打包导出]  [清空]
```

- **打包导出**：直接生成一个 `.dat` —— geosite / 域名集 走 `geosite.dat`，geoip / IP 集 走 `geoip.dat`，
  多个分类会作为多个 category 保留在一个文件里；只勾一个分类时文件名带该分类名
- 规则集文件（.list/.yaml 这种）不能写成 DAT，会弹出导出对话框让你选格式
- 导出对话框的「导出范围」里也多了「打包已选 N 个分类」，可以选任意客户端格式
- 勾选不会影响右侧正在浏览的分类

## 导出：按客户端

导出对话框先选**客户端**，再选该客户端能读的**格式**，最后选范围。
客户端与格式都在 [`core/clients.py`](core/clients.py) 里定义，改那里就能增删。

| 客户端 | 导出格式 | 说明 |
|---|---|---|
| **Mihomo / Meta**（默认） | YAML · classical（通用的） | `behavior: classical` + `format: yaml`，保留全部类型（含 GEOSITE / RULE-SET / AND） |
| | MRS · domain（域名集） | `behavior: domain` + `format: mrs`，只写域名原子 |
| | MRS · ipcidr（IP 集） | `behavior: ipcidr` + `format: mrs`，只写 IP 段 |
| **v2rayN / Xray** | geosite.dat | 域名分类数据，`GEOSITE,xxx` 引用 |
| | geoip.dat | IP 分类数据，`GEOIP,xx` 引用 |
| **QuantumultX** | 规则集（.list） | 小写 token：`host-suffix` / `host` / `host-keyword` / `ip-cidr` / `ip6-cidr` / `geoip`；不自动补策略 |
| **Surge / Shadowrocket** | 规则集（.list） | 大写 token：`DOMAIN-SUFFIX` / `DOMAIN` / `IP-CIDR` / `GEOIP` / `PROCESS-NAME`，`MATCH` 自动写成 `FINAL` |
| | 配置片段（.conf） | 可直接粘进 `[Rule]` 段 |
| **TXT（纯文本）** | 规则行（.txt） | 每行一条，保留策略列 |
| | 纯域名 / IP 列表 | 只保留值，便于自己二次处理 |

无法表示的规则会**跳过并提示**（按类型报数量），例如：
`QuantumultX 无法表示 3 条规则，已跳过：GEOSITE×1, PROCESS×1, RULE×1`。

默认客户端是 **Mihomo / Meta**，选择会被记住；sing-box 暂未支持（它用 `.srs`，不是 `.mrs`）。

## 新建文件

「创建」对话框里可选：

| 文件类型 | 可保存格式 |
|---|---|
| geosite | DAT |
| geoip | DAT |
| 域名集 | MRS / TXT / YAML |
| IP 集 | MRS / TXT / YAML |
| 规则集 | TXT / **LIST** / YAML |

`.list` 是 Clash 规则行列表，QuantumultX / Surge / Shadowrocket / Clash 都吃（QX 的类型关键字大小写不敏感，
`DOMAIN-SUFFIX` 与 `host-suffix` 等价；导出到 QX 时仍会统一写成小写）。

粘贴时可以直接贴：

- Clash / mihomo 规则行：`DOMAIN-SUFFIX,x`、`IP-CIDR,x,no-resolve`
- QuantumultX 小写规则：`host-suffix,x`、`ip-cidr,x`
- geosite 语法：`domain:x`、`full:x`、`regexp:...`、`keyword:x`、`dotless:x`、`cidr:10.0.0.0/8`
- 裸 IP / 网段：`10.0.0.0/8`、`2001:db8::/32`

## 界面文案

所有界面文字集中在 [`src/web/strings.js`](src/web/strings.js)，改成 `键: '文字'` 即可，键名（A1、B2…）不要动：

```js
B1: '规则文件编辑器',
B2: '高性能 GeoSite/GeoIP 文件查看器，基于 Python 与 WebView2 构建。',
```

| 前缀 | 覆盖范围 |
|---|---|
| `A` | 顶栏按钮、提示 |
| `B` | 空状态：标题、副标题、拖放框、快捷卡片、快捷键提示 |
| `C` | 分类栏 |
| `D` | 表格区：搜索、反查、表头、选中条 |
| `E` | 状态栏与处理状态（就绪 / 创建中… / 上传中… 等） |
| `F` | 编辑规则弹窗 |
| `G` | 导出弹窗 |
| `H` | 创建 / 粘贴 / 反查弹窗 |
| `I` | 提示语（toast） |

改完：

- 源码模式：刷新浏览器即可
- 已安装版本：直接改 `C:\Program Files\RuleForge\app\_internal\web\strings.js` 后重启程序（服务每次请求都读磁盘，无需重新打包）

`tests/test_strings.py` 会检查「代码里用到的键」与「strings.js 里定义的键」是否一一对应，防止改漏。


## 策略列（PROXY / DIRECT）

RuleForge 只负责产出**规则集文件**（仓库里远程调用的 `Gemini.yaml` / `.list` / `.mrs` / `geosite.dat`），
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

导入已有文件时，如果某行带了第三列（`DOMAIN-SUFFIX,x,PROXY`），程序会：

- 解析时识别出策略，界面上不显示也不参与编辑
- 导出到 mihomo / Surge 规则集时自动丢弃，并提示「已忽略 N 条策略列」
- 导出到 TXT 规则行 / Surge `.conf` 时保留（这两类文件需要策略）

## 复制选中

选中规则后，底部选择条有两个复制按钮（都支持「全选当前分类」的状态）：

- **复制（Ctrl+C）**：只复制值，一行一个域名 / IP
- **复制规则行（Ctrl+Shift+C）**：复制成 Clash 规则集行，例如 `DOMAIN-SUFFIX,apple.com`

一次最多复制 200000 条，超出会提示只复制了前 200000 条。

## 批量粘贴

粘贴框顶部有「识别方式」：

- **自动识别（推荐）**：一行一行判断，支持
  - Clash / mihomo：`DOMAIN-SUFFIX,x,PROXY`、`IP-CIDR,x,no-resolve`、`GEOSITE,cn`、`RULE-SET,x`、`PROCESS-NAME,x`、`AND,(...)`
  - QuantumultX 小写：`host-suffix,x`、`host,x`、`host-keyword,x`、`ip-cidr,x`、`geoip,cn`
  - geosite 前缀：`domain:x @attr`、`full:x`、`regexp:...`、`keyword:x`、`dotless:x`、`cidr:x`
  - 裸值：`google.com`、`+.example.com`、`*.example.com`、`10.0.0.0/8`、`2001:db8::/32`
  - `#` 注释行、YAML 的 `- ` 列表符号会自动跳过 / 去掉
- **按客户端格式**：和导出对话框一一对应 —— Mihomo YAML（classical / rules）、v2ray geosite 规则行、v2ray geoip IP 段、QuantumultX `.list`、Surge `.list` / `.conf`、TXT 规则行 / 纯域名列表
- **指定类型**：选 16 种类型中的一种，每行都按该类型写入（`DOMAIN-SUFFIX,x` 这种带前缀的行会自动取第二列）

粘贴到不同文件时的差异：IP 类文件（geoip / IP 集）只接受 IP/CIDR，域名类文件不接受 IP 以外的行；规则集文件接受全部。

## 全部分类浏览

左侧分类列表最上面有一行 **「全部分类」**（虚线框），点击后：

- 表格跨所有分类，并在「规则」后面多出一列 **分类**
- 分类名是蓝色按钮，点它直接跳到该分类并定位到那条规则
- 这个视图是**只读**的：双击编辑、删除、新增、批量粘贴都会隐藏/禁用，避免跨分类误操作
- 搜索框在这个视图下也是全局搜索（跨分类）
- 再点左侧任意具体分类，就回到单分类视图，分类列自动隐藏

## 搜索分类

左侧「搜索分类名」只过滤**分类名**（不搜规则内容），大小写不敏感；

- 输入完整分类名时，该分类**排在最前**（`exact: true`）
- 新建但还没有规则的分类（0 条）也能被搜到

## 反查

「反查」弹窗可以输入域名或 IP，列出当前文件里所有会命中的规则：

- **全部分类**（默认）：扫描整份文件的所有分类
- **当前分类**：只查左侧选中的分类

匹配方式有两种：

- **命中匹配**（默认）：这条规则是否真的会命中该域名 / IP
  （后缀规则会命中子域；`DOMAIN,x` 精确规则只命中 `x` 本身，所以查父域 `apple.com` 不会命中 `apps.apple.com`）
- **包含匹配**：规则值里含有这段文字，用来查「相关规则」
  （查 `apple.com` 会列出 `apps.apple.com`、`www.apple.com` 等）

每条结果显示分类名、类型、规则值，点「定位」直接跳到那条规则所在页。

## 规则类型（16 种）

| 层 | 类型 | 说明 |
|---|---|---|
| **L1** 匹配原子 | `DOMAIN-SUFFIX` `DOMAIN` `DOMAIN-KEYWORD` `DOMAIN-REGEX` `DOTLESS` `DOMAIN-WILDCARD` `PATTERN` `IP-CIDR` | 可写入 DAT / MRS |
| **L2** 引用 | `GEOSITE` `GEOIP` `RULE-SET` | 只能留在规则行格式里 |
| **L3** 环境/逻辑 | `PROCESS` `PORT` `NETWORK` `LOGIC` | 同上 |
| **L4** 原文 | `RULE` | 未识别行，整行只读 |

编辑时下拉按层分组，选中后下方会显示**各客户端的写法**（如 `DOMAIN-SUFFIX` / `host-suffix` / `domain_suffix`），不分子类型。

## 卸载

从「设置 → 应用 → RuleForge → 卸载」、控制面板，或安装目录里的 `uninstall.exe` 启动，只弹一个框：

```
你想要完全删除 RuleForge 所有组件吗？      [ 否 ]  [ 是 ]
```

- **是**：删程序、快捷方式、开始菜单、注册表（HKLM/HKCU）、日志与缓存（`%APPDATA%\RuleForge`、`%LOCALAPPDATA%\RuleForge`）
- **否**：只删程序、快捷方式、注册表，日志与缓存保留

静默卸载（PowerShell 里行首的 `&` 不能省，否则 `/S` 会被当成除法）：

```bat
:: cmd.exe
"C:\Program Files\RuleForge\uninstall.exe" /S
"C:\Program Files\RuleForge\uninstall.exe" /S /purge
```

```powershell
# PowerShell
& "C:\Program Files\RuleForge\uninstall.exe" /S
& "C:\Program Files\RuleForge\uninstall.exe" /S /purge

# 或者
Start-Process "C:\Program Files\RuleForge\uninstall.exe" -ArgumentList '/S','/purge'
```

参数：`/S` 保留日志与缓存，`/S /purge` 全部删除，`/S /keepdata` 强制保留数据。

注册表处理（v2.2.3 起）：

- 安装包是 32 位程序，`SetRegView 64` 让它把 `HKLM` 写进 **64 位视图**，与 64 位的 `uninstall.exe` 一致
- 卸载时 `uninstall.exe` 会同时清理 **64 位和 32 位（WOW6432Node）两个视图**，
  所以旧版本（≤2.2.2）留下的残留也会被一起删掉
- 清理位置：
  `HKLM/HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\RuleForge`、
  `HKLM/HKCU\Software\RuleForge`、`HKLM\SOFTWARE\WOW6432Node\...\RuleForge`

## 技术实现

```
RuleForge/
├── RuleForge.exe          # 原生宿主：WinForms + 内嵌 WebView2，无地址栏、无 Edge 窗口框架
├── app/
│   ├── rfserver.exe       # 本地 HTTP 服务（Python，PyInstaller 打包）
│   └── _internal/         # Python 运行时、yaml、zstandard、VC 运行库
├── WebView2Loader.dll     # WebView2 加载器
├── Microsoft.Web.WebView2.*.dll
└── assets/ruleforge.ico
```

启动流程：`RuleForge.exe` 选一个只监听 `127.0.0.1` 的随机端口 → 拉起 `app\rfserver.exe --serve --port N`
→ 等 `/api/health` 就绪 → 在 WebView2 里加载界面。关窗时宿主结束服务进程；宿主被强杀时，
Job Object（`KILL_ON_JOB_CLOSE`）保证服务进程一并退出，不会留下后台残留。

源码目录见下节「目录结构」。

## 目录结构

```
src\                 运行时要用的代码（打包后进 app\_internal）
  app.py              入口：--serve / --install / --uninstall / --browser
  server.py           本地 HTTP API + 静态托管
  core\               解析与导出（geosite/geoip/MRS/文本/YAML）
  web\                界面：index.html / app.js / style.css / strings.js / icon.png
build\                构建脚本：build.ps1、host.cs（原生宿主）、uninstall.cs、installer.nsi
tests\                测试脚本，文件名统一 test_*.py（见下）
tools\                roundtrip.py（往返自检）、check-rules.cmd、图标生成
assets\               应用与安装包用的图标
RuleForge.spec        PyInstaller 配置
requirements-build.txt 构建依赖清单（CI 与本地通用）
.github\workflows\   GitHub Actions：测试 + 打包 + 上传产物
```

## 关于 `test_` 前缀

`tests\` 下的脚本都以 `test_` 开头，这是 Python 测试的通用约定，好处是：

- `pytest tests\`、`python -m unittest discover` 能自动发现它们
- 我们的 CI 用 `Get-ChildItem tests -Filter 'test_*.py'` 一次跑完所有测试
- 一眼能看出「这是测试，不是运行时代码」

每个脚本都是独立可执行的（自带 `main()`，失败时退出码非 0），所以也能单独跑：

```powershell
python tests\test_core.py
python tests\test_api.py
```

## 从源码构建

依赖：Python 3.13、Windows 10/11、WebView2 运行时（Win11 自带）、`.NET Framework 4.x` 的 `csc.exe`。

```powershell
# 1) 安装构建依赖（PyInstaller、PyYAML、zstandard）
python -m pip install -r requirements-build.txt

# 2) 准备 WebView2 SDK 的三个 DLL（任选其一）
#    a. 放到 vendor/webview2sdk/
#    b. 设置环境变量 RULEFORGE_WEBVIEW2=<目录>

# 3) 打包 exe + 安装包
pwsh build/build.ps1 -WithNsisInstaller
```

构建脚本会依次执行 PyInstaller（onedir）、`csc` 编译原生宿主与卸载程序、便携版 ZIP 打包，
以及 NSIS 安装包（`makensis` 优先取 `RULEFORGE_MAKENSIS`，其次 `tools/nsis`，最后 PATH / 安装目录）。

### 用 GitHub Actions 构建（推荐）

仓库自带 [`.github/workflows/build.yml`](.github/workflows/build.yml)，在 Windows 运行器上自动完成：
装 Python 依赖 → 从 NuGet 拉 WebView2 SDK → 装 NSIS → 跑全部测试 → 打包 → 上传产物。

触发方式：推送到 `main`、提交 Pull Request、或手动 `Run workflow`。

产物在 Actions 运行的 **Artifacts → RuleForge-windows-x64**：

```
RuleForge_<版本>_x64-setup.exe      NSIS 安装包
RuleForge_<版本>_x64-portable.zip   便携版
```

打 `v*` 标签（例如 `git tag v2.7.5 && git push origin v2.7.5`）时，还会自动把这两个文件附到
GitHub Release 上。


## 往返自检（不用逐条测试）

`tools/roundtrip.py` 会把每个文件按**所有支持的导出格式**各转一遍，再把产物读回来，
逐条比对规则集：

```
python tools/roundtrip.py 文件或目录 [...]
```

- `ok`   完全一致
- `loss` 该格式本来就装不下这些规则（导出时会给出提示，例如 MRS 装不了 KEYWORD）
- `BUG`  没有任何提示却对不上 ← 这才需要处理
- `skip` 该格式不适用（例如把纯域名集导成 geoip）

也可以把文件或文件夹直接拖到 `tools/check-rules.cmd` 上，结果会写到 `roundtrip-report.json`。

比较时的等价规则（不算差异）：

- `+.x`（mihomo 域名集后缀）== `DOMAIN-SUFFIX,x`
- 域名集里的裸值 == `DOMAIN,x`
- MRS / geoip 的 IP 集会合并相邻网段，因此按「合并后的地址段」比较，而不是按行

## 测试

```
python tests/test_core.py          # 15 项：解析 / 编码 / 文档编辑 / 导出
python tests/test_types.py         # 50 项：16 种类型、Clash 与 QX token 往返、跳过提示
python tests/test_conversions.py   # 21 项：格式互转矩阵
python tests/test_clients.py       # 21 项：按客户端导出、策略列处理
python tests/test_strings.py       # 13 项：界面文案键与值一致性
python tests/test_paste.py         # 26 项：批量粘贴矩阵、指定类型、反查范围
python tests/verify_packaged.py    # 13 项：冻结版启动、样例解析、便携包安装/卸载
```

全部通过（共 159 项检查）。

2.3.6 的回归修复：

- 导入 geosite 语法时 `cidr:` 前缀与裸 IP 会被丢弃 → 现在正确识别为 IP 段
- 规则集文本贴进「规则集」文件时，`domain:` / `full:` / `cidr:` 前缀会被当成整行规则 → 现在按类型解析
- 空文件导出 `.list` / `.txt` / `.yaml` 报「没有可导出的内容」→ 现在允许导出空文本文件（二进制仍会拒绝）

## 已知限制

- **sing-box 未支持**：它读 `.srs`（不是 `.mrs`）。要做的话需要单独写 `.srs` 编码器，并用真实的 `sing-box.exe` 验证。
- **MRS 只能表达域名后缀/精确/通配和 IP 段**：`DOMAIN-KEYWORD`、`DOMAIN-REGEX`、`DOTLESS` 以及 `GEOSITE`/`GEOIP`/`RULE-SET` 等引用型规则写不进去，导出时会提示跳过了多少条。
- **规则集里不写策略**：mihomo / Surge 的 rule-provider 由主配置的 `RULE-SET,名称,策略` 决定出口；导入时若某行带第三列，导出规则集时会自动丢弃并提示。
- **geosite 属性（@ads 等）只在 DAT / TXT 里保留**，YAML / MRS / QX 不承载属性。
- 安装包未做代码签名，首次运行会被 SmartScreen 拦一下。

## 许可

MIT

RuleForge 1.1.0 — 规则文件编辑器
==============================

支持格式
--------
* V2Ray / Xray  geosite.dat / geoip.dat  （protobuf，可 gzip）
* Mihomo 规则集  .mrs                     （zstd + domain/ipcidr 二进制）
* 纯文本        .txt / .list              （geosite 语法、Clash 规则行、域名列表、CIDR 列表）
* YAML          .yaml / .yml              （rule-provider 的 payload / rules）

安装（两种方式，都不需要临时目录）
--------------------------------
方式一（默认，和常见软件一致）：
    双击安装包 → UAC 点“是” → 选择安装路径（默认 C:\Program Files\RuleForge）
    → 桌面与开始菜单都会创建快捷方式 → 控制面板里可卸载
    （安装包自身使用中性的“下载/安装”图标，不显示软件图标）

方式二（不想要管理员权限）：
    解压便携版压缩包 → 双击 install.cmd → 在 UAC 提示里点“否”
    → 安装到 %LOCALAPPDATA%\Programs\RuleForge（仅当前用户）

方式三（免安装）：
    直接双击 RuleForge.exe 运行，不写任何系统位置。

为什么不用 setup.exe：
    旧版的 NSIS 安装包要把临时文件写进 %TEMP%。如果它是在受限目录/沙箱里被打开的，
    Windows 会直接拒绝，于是报 “Error writing temporary file”。
    现在的安装脚本完全在 PowerShell 里完成复制、快捷方式和卸载登记，不写临时文件，
    所以放在哪里运行都能装。

启动后的窗口
------------
一个标题为 “RuleForge 1.1.0” 的独立窗口（Edge 应用模式，没有地址栏），
任务栏图标是 RuleForge 自己的图标；关掉窗口程序就退出。
首次启动会挑一个随机端口只监听 127.0.0.1，不会打开浏览器标签页。


## 导出：按客户端

导出对话框先选**客户端**，再选该客户端能读的**格式**，最后选范围：

| 客户端 | 导出格式 | 说明 |
|---|---|---|
| **mihomo / Clash.Meta**（默认） | YAML · classical | `behavior: classical` + `format: yaml`，保留全部类型（含 GEOSITE / RULE-SET / AND） |
| | MRS · domain | `behavior: domain` + `format: mrs`，只写域名原子 |
| | MRS · ipcidr | `behavior: ipcidr` + `format: mrs`，只写 IP 段 |
| **v2rayN / Xray** | geosite.dat | 域名分类数据（`GEOSITE,xxx` 引用） |
| | geoip.dat | IP 分类数据（`GEOIP,xx` 引用） |
| **QuantumultX** | .list | 小写 token：`host-suffix` / `host` / `host-keyword` / `ip-cidr` / `ip6-cidr` / `geoip`；不自动补策略 |
| **Surge / Shadowrocket** | .list / .conf | 大写 token：`DOMAIN-SUFFIX` / `DOMAIN` / `IP-CIDR` / `GEOIP` / `PROCESS-NAME`，`MATCH` 自动写成 `FINAL` |
| **TXT（纯文本）** | 规则行 / 纯域名列表 | 规则行保留策略列；纯列表只留值 |

无法表示的规则会**跳过并提示**（按类型报数量），例如：
`QuantumultX 无法表示 3 条规则，已跳过：GEOSITE×1, PROCESS×1, RULE×1`。

默认客户端是 **mihomo / Clash.Meta**，选择会被记住；sing-box 暂未支持（它用 `.srs`，不是 `.mrs`）。

## 规则类型（16 种）

| 层 | 类型 | 说明 |
|---|---|---|
| **L1** 匹配原子 | `DOMAIN-SUFFIX` `DOMAIN` `DOMAIN-KEYWORD` `DOMAIN-REGEX` `DOTLESS` `DOMAIN-WILDCARD` `PATTERN` `IP-CIDR` | 可写入 DAT / MRS |
| **L2** 引用 | `GEOSITE` `GEOIP` `RULE-SET` | 只能留在规则行格式里 |
| **L3** 环境/逻辑 | `PROCESS` `PORT` `NETWORK` `LOGIC` | 同上 |
| **L4** 原文 | `RULE` | 未识别行，整行只读 |

编辑时下拉按层分组，选中后下方会显示**各客户端的写法**（如 `DOMAIN-SUFFIX` / `host-suffix` / `domain_suffix`），不分子类型。

## 卸载

从「设置 → 应用 → RuleForge → 卸载」、控制面板，或安装目录里的 `uninstall.exe` 启动，流程是：

1. 「确定要卸载 RuleForge 吗？」→ 否 = 取消
2. 「你想要完全删除 RuleForge 所有组件吗？」
   - **是**：连日志与缓存一起删（`%APPDATA%\RuleForge`、`%LOCALAPPDATA%\RuleForge`）
   - **否**：只删程序、快捷方式、注册表，保留日志与缓存
3. 关掉正在运行的 RuleForge / rfserver、删快捷方式、删注册表（HKLM/HKCU）、删安装目录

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

常用操作
--------
* 打开：拖放文件、点击「打开」或从 URL 加载
* 双击分类名或规则内容即可原地编辑；分类名右侧 ✏️ 也可重命名
* Ctrl+V 批量粘贴，重复规则自动跳过；Ctrl+F 搜索；Ctrl+E 导出
* 每页条数可调（默认 50），分类与规则都支持搜索
* 导出：.dat / .mrs / .txt / .yaml，可选「全部」或「当前分类」
* IPv4 输入 1.2.3.4 会自动补全为 1.2.3.4/32，10.1.2.3/8 自动规范到 10.0.0.0/8

注意事项
--------
* 打开超过 30 MB 的文件会有确认提示，超大文件（>200 MB）会被拒绝
* .mrs 无法保存 keyword / regexp / dotless 规则，导出时会提示并跳过
* classical 类型的 .mrs 不能解析（mihomo 本身也不支持）
* 导出是“另存”，不会自动覆盖原文件

数据与日志
----------
* 运行日志：%APPDATA%\RuleForge\logs\app.log
* 异常日志：%APPDATA%\RuleForge\logs\error.log
* 可用环境变量 RULEFORGE_HOME 指定数据目录（便携用法）

卸载
----
开始菜单 → RuleForge → 卸载 RuleForge（装在 Program Files 时会再要一次管理员权限），
或者在“应用和功能”里卸载。

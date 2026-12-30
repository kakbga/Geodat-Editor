RuleForge 规则文件编辑器
========================

版本：@VERSION@
项目主页：https://github.com/kakbga/Geodat-Editor

支持格式
--------
* V2Ray / Xray   geosite.dat / geoip.dat   （protobuf，可 gzip）
* Mihomo 规则集   .mrs                      （zstd + domain / ipcidr 二进制）
* 纯文本         .txt / .list              （geosite 语法、Clash 规则行、域名列表、CIDR 列表）
* YAML           .yaml / .yml              （mihomo rule-provider：classical / domain / ipcidr）

安装
----
方式一（安装包，推荐）
    双击 RuleForge_x.y.z_x64-setup.exe
    → SmartScreen 提示“未知发布者”时点「更多信息 → 仍要运行」（未签名，正常现象）
    → UAC 点「是」
    → 安装向导里可以选择安装路径，默认 C:\Program Files\RuleForge
    → 桌面和开始菜单都会创建快捷方式，控制面板里可卸载

方式二（便携版 + 安装给自己）
    解压 portable.zip → 双击 install.cmd → UAC 里点「否」
    → 装到 %LOCALAPPDATA%\Programs\RuleForge（仅当前用户）

方式三（免安装）
    直接双击 RuleForge.exe 运行，不写任何系统位置；
    想换数据目录可以设置环境变量 RULEFORGE_HOME。

启动后的窗口
------------
原生窗口（WinForms + 内嵌 WebView2），没有地址栏，也不会打开浏览器标签页。
启动时只监听 127.0.0.1 的随机端口，关掉窗口程序就退出，不留后台进程。

常用操作
--------
* 打开：把文件拖进窗口 / 点「打开」/ 从 URL 下载 / 没有文件时直接 Ctrl+V 粘贴
* 创建：点「创建」选类型（geosite、geoip、域名集、IP 集、规则集）和格式
* 编辑：双击规则内容或分类名直接改；双击只读行不会生效
* 搜索：左上搜索分类名，表格上方搜索规则内容；Ctrl+F 直接聚焦
* 反查：输入域名或 IP，列出能直接判定的域名 / IP 原子规则，可一键定位
  （GEOSITE / GEOIP / RULE-SET / MATCH / 逻辑规则、来源 IP 和需 DNS 的规则不参与）
* 批量粘贴：Ctrl+V，支持自动识别 / 按客户端格式 / 指定类型，重复项自动跳过
* 多标签：顶栏可以同时打开多个文件，「＋」开一个新的空白起始页
* 全部分类：点左侧最上面的「全部分类」，跨分类浏览并多出「分类」列（只读）
* 多选打包：勾选多个分类后「打包导出」，多个分类合并进一个 .dat
* 复制：Ctrl+C 复制值，Ctrl+Shift+C 复制 Clash 规则行
* 导出：Ctrl+E，先选客户端再选格式，可导出全部 / 当前分类 / 已勾选的分类

导出（按客户端）
----------------
* mihomo / Clash.Meta（默认）
    - YAML · classical    behavior: classical + format: yaml，保留全部类型
    - YAML · domain       behavior: domain + format: yaml，只写域名
                          （+.x 含子域 / .x 仅子域 / *.x 单层通配 / x 精确）
    - YAML · ipcidr       behavior: ipcidr + format: yaml，只写 IP 段
    - MRS · domain        behavior: domain + format: mrs，只写域名
    - MRS · ipcidr        behavior: ipcidr + format: mrs，只写 IP 段
* v2rayN / Xray
    - geosite.dat         域名分类数据（GEOSITE,xxx 引用）
    - geoip.dat           IP 分类数据（GEOIP,xx 引用）
* QuantumultX
    - .list               小写 token：host-suffix / host / host-keyword / host-regex /
                          ip-cidr / ip6-cidr / geoip，不自动补策略
* Surge / Shadowrocket
    - .list / .conf       大写 token：DOMAIN-SUFFIX / DOMAIN / IP-CIDR / GEOIP /
                          PROCESS-NAME；MATCH 会写成 FINAL
* TXT
    - 规则行              每行一条，保留策略列
    - 纯域名 / IP 列表     只保留后缀域名与 IP 段，其余类型会跳过

目标格式装不下的规则会被跳过并按类型报数量，例如：
    QuantumultX 无法表示 3 条规则，已跳过：GEOSITE×1, PROCESS×1, RULE×1

规则类型（16 种，编辑时下拉按层分组）
------------------------------------
L1 匹配原子  DOMAIN-SUFFIX  DOMAIN  DOMAIN-KEYWORD  DOMAIN-REGEX  DOTLESS
             DOMAIN-WILDCARD  PATTERN  IP-CIDR          （可写入 DAT，MRS/域名集写可表达的子集）
L2 引用      GEOSITE  GEOIP  RULE-SET                    （只能在规则行格式里）
L3 环境/逻辑 PROCESS  PORT  NETWORK  LOGIC
L4 原样保留  RULE                                        （未识别行，整行只读）

策略列（PROXY / DIRECT）
------------------------
RuleForge 只产出规则集文件，策略请写在主配置里，例如：

    rules:
      - RULE-SET,Gemini,日本节点

导入的文件如果某行带第三列（DOMAIN-SUFFIX,x,PROXY）：界面不显示也不参与编辑；
导出到 mihomo / Surge 规则集会丢弃并提示；导出到 TXT 规则行 / Surge .conf 时保留。

注意事项
--------
* 超过 30 MB 的文件会先确认，超过 200 MB 直接拒绝
* 一次最多复制 500000 条，超出会提示只复制了前 500000 条
* .mrs 只能保存域名集规则和 IP 段；keyword / regexp、引用，以及不能等价转换的
  DOMAIN-WILDCARD 通配会跳过并提示（DOMAIN-WILDCARD 的 * 可跨点、? 单字符，
  与域名集 PATTERN 的单层 * 不是同一种语法）
* classical 类型的 .mrs 不支持解析（mihomo 本身也不支持）
* geosite 的 @属性 只在 DAT / TXT 中保留，YAML / MRS / QX 不承载
* 导出是「另存」，不会覆盖原文件

卸载
----
从「设置 → 应用 → RuleForge → 卸载」、控制面板，或安装目录里的 uninstall.exe：

1. 「确定要卸载 RuleForge 吗？」→ 否 = 取消
2. 「你想要完全删除 RuleForge 所有组件吗？」
     是：连日志与缓存一起删（%APPDATA%\RuleForge、%LOCALAPPDATA%\RuleForge）
     否：只删程序、快捷方式、注册表，保留日志与缓存
3. 自动结束正在运行的 RuleForge / rfserver，然后删快捷方式、注册表（HKLM/HKCU）、安装目录

静默卸载（PowerShell 行首的 & 不能省，否则 /S 会被当成除法）：

    & "C:\Program Files\RuleForge\uninstall.exe" /S          保留日志与缓存
    & "C:\Program Files\RuleForge\uninstall.exe" /S /purge   全部删除
    & "C:\Program Files\RuleForge\uninstall.exe" /S /keepdata 强制保留数据

注册表：安装包用 SetRegView 64 写入 64 位视图；卸载时同时清理 64 位与 32 位
（WOW6432Node）两个视图，旧版本残留也会一并删除。

数据与日志
----------
* 运行日志：%APPDATA%\RuleForge\logs\app.log
* 环境变量 RULEFORGE_HOME 可指定数据目录（便携用法）

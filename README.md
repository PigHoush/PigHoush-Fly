# PigHoush Fly

[![platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D4.svg)](#)
[![Python](https://img.shields.io/badge/python-3.13-3776AB.svg)](runtime/)
[![PySide6](https://img.shields.io/badge/UI-PySide6%20Qt6-41CD52.svg)](#)
[![kernel](https://img.shields.io/badge/kernel-mihomo%20v1.19.34-6E56CF.svg)](https://github.com/MetaCubeX/mihomo)
[![license](https://img.shields.io/badge/license-MIT-3DA639.svg)](LICENSE)

自用轻量代理壳。**只做壳，不做内核** —— 内核是官方的 [mihomo](https://github.com/MetaCubeX/mihomo)（MIT），我们负责把订阅转成内核配置、按进程放行、托盘开关。

原名 `PigHoush Proxy`，2026-12-09 改名 **Fly**（工程目录、界面、窗口标题、托盘一并改；内核、配置项、环境变量前缀 `PIGPROXY_*` 保持不变，老脚本还能用）。

## 界面（FlClash 式侧栏 + 卡片化）

<img src="docs/screenshots/ui-overview-dark.png" width="100%">

概览页：顶部是运行控制，中间是放行白名单与进程内分流开关，下方是速率曲线与运行日志。

内核启停与重载在后台执行：概览/仪表盘的按钮会显示「启动中… / 停止中… / 重载中…」并禁用，托盘启停与出站模式同步禁用；完成后自动恢复，窗口不再被最长 30 秒的内核启动卡住。

<img src="docs/screenshots/ui-dashboard-dark.png" width="100%">

仪表盘：主卡片集中展示下行 / 上行 / 活跃连接 / 累计流量和启停按钮，下面依次是速率曲线、当前出口 / 内核状态和订阅流量。

<img src="docs/screenshots/ui-nodes.png" width="100%">

节点页：订阅解析出来的节点清单，支持搜索、隐藏信息节点、测速整组、每 15 分钟自动刷新。

深色/浅色各有一套色板，统一由 `ui.py` 的 `_PALETTES` 生成 QSS；界面只用变量，不散落硬编码颜色：

| 用途 | 色值 |
|---|---|
| 窗口底 | `#0d1117` |
| 卡片 | `#161d28` / 边框 `#283446` |
| 输入、按钮 | `#1e2836` / 悬停边框 `#4E9BE8` |
| 正文 / 次要 / 更暗 | `#eef5ff` / `#9fb1c7` / `#72849b` |
| 强调色 | `#4E9BE8` |
| 上行曲线 | `#4ade80` |

左侧是 FlClash 式侧栏：品牌区（方形透明 logo 72px + `PigHoush Fly` 主标题带强调色 + mihomo 副标题）、导航（仪表盘 / 概览 / 订阅 / 节点 / 连接 / 规则）和底部「本地代理」小卡。内容区顶部是页标题 + 副标题 + 状态胶囊（运行中／已停止 / 启动中… / 停止中… / 重载中…）+ 圆形主题按钮。窗口宽度小于 980px 时侧栏自动收成 68px 图标栏（图标带 tooltip，logo 40px，品牌文字和底部小卡收起）。logo 取自基座 `brand-icons\fly` 的 1600×1600 透明母版：深色皮肤用白墨、浅色皮肤用黑墨，等比居中显示；侧栏槽位 72px 是为了让 Fly 本身 2.29:1 的宽扁墨迹有足够可见高度。窗口 / 任务栏 / 托盘用带圆角底的 App 图标：`app.ico`（深底白墨，也内嵌进 exe）与 `app-dark.ico`（浅底黑墨，浅色皮肤用），由 `tools\make_app_icons.py` 从同一母版生成九档 ICO，墨迹不裁剪、不拉伸。

速率趋势曲线照基座 `monitor.js` 的画法：深底 `#1a1d23` + 三档淡网格 + 面积渐变（实到透）+ 2px 描边，滚动近 60 秒，右上角给当前 ↓/↑ 读数。**只画速率，不做 CPU/显存的系统监控**（用户明确不需要）。

### 双皮肤

内容区右上角的圆形按钮来回切，值存 `config.json` 的 `theme`（`dark` / `light`），重启保持。浅色色板：

| 用途 | 深色 | 浅色 |
|---|---|---|
| 窗口底 | `#0d1117` | `#f4f8fd` |
| 卡片 | `#161d28` | `#ffffff` |
| 字段 | `#1e2836` | `#f7fbff` |
| 边框 | `#283446` / `#35465c` | `#dce8f5` / `#c3d9ee` |
| 正文 | `#eef5ff` | `#1c2e42` |
| 次要 / 更暗 | `#9fb1c7` / `#72849b` | `#5f748a` / `#93a7bb` |
| 选中 | `#22344b` | `#e1eefb` |

QSS 用 `string.Template` 从 `_PALETTES` 生成两套，所有颜色只在一处定义。控件级颜色不许写死在代码里——一律挂 `objectName`（`metric` / `proc` / `procdim` / `dot_on` / `dot_off`），交给主题。切主题时对子控件 `unpolish` + `polish` 一遍。

### 侧栏导航

侧栏顺序：**仪表盘** / 概览 / 订阅 / 节点 / **连接** / **规则**。仪表盘是一屏总览：下行 / 上行 / 活跃连接 / 本次累计四个大数字、放大版速率曲线、当前出口（节点 + IP + 地区）、内核信息（mihomo 版本 · 出站模式 · TUN · 已运行时长）、订阅流量条；右上角还有一颗「启动内核 / 停止内核」，和概览页那颗是同一个动作，状态与配色实时同步。「本次累计」从启动内核那一刻算起，重启清零。连接页是实时连接表：目标、**进程**、规则、链路、上传、下载、时长；左上可在「明细／按进程汇总」之间切，汇总视图按进程统计连接数与时上下行（谁在占带宽）；搜索实时过滤（连进程名一起搜）；**点表头按该列排序**，再点翻方向（上传/下载/时长默认降序，文本默认升序），排序在数据层做、每秒刷新后保持；「自动刷新 1s」只在连接页可见时拉 `/connections`；双击断开单条，另有「全部断开」；底部给条数与累计上下行。**进程列要有值必须开 TUN**——系统代理入站时内核拿不到进程名，列会空着，界面会在底部直接写明原因。

窗口尺寸是算出来的，不是写死的：启动时按屏幕可用区域取 `min(1080, 可用宽×0.92) × min(960, 可用高×0.90)` 并居中，最小不低于 **760×560**（再小侧栏收成 68px 图标栏）。概览页内容最高，装不下时整页出竖向滚动条，控件不会互相覆盖。

规则页是只读的规则清单（序号 / 类型 / 内容 / 策略 + 搜索）：内核在跑就读 `/rules`，没跑就显示上次生成的那份。Fly 的规则由白名单自动生成，「我调了白名单到底生成了什么」在这里看，不用再靠日志里 `match` 行反推。只在切到该页时读一次，不后台轮询。

概览控制卡另有「出站模式」（规则 / 全局 / 直连，走 `PATCH /configs` 只改 mode，不整份重载；**选择会记进 `config.json` 的 `mode`，重启内核后沿用**）、「开机自启」（关闭 / 普通 / 计划任务三档，见「开机自启」一节）和「启动时缩到托盘」（`start_min`，开机自启时不弹窗口；托盘不可用时仍会显示窗口，免得程序起来了界面上什么都没有）。

概览底部还显示**出口**：当前策略组最终选中的叶子节点名（沿 `/proxies` 的 `now` 链解析，不显示“自动选择”这类组名）+ 真实出口 IP 与地区（走本地代理口查 Cloudflare trace，`ipinfo` 兜底，30 秒一次，也可点「刷新出口」）；内核没起来时直接写「内核未运行」。

系统代理行另有「退出时还原系统代理」勾选，对应 `system_proxy_on_exit`：勾选为 `restore`，退出时按备份恢复接管前的系统代理设置；取消为 `off`，退出时只关闭指向本程序的代理，不恢复其它软件原来的设置。

订阅**剩余流量 <10% 或到期 <7 天**时，状态卡会亮一行红字（和「订阅已更新，点重载」同一区域），同时弹一次托盘气泡；每次运行只弹一次。

日志卡顶部有一排工具：关键字过滤、「只看规则命中」（只保留带 `match` 的行）、「跟随内核日志」（每 2 秒把当天 `logs\core-*.log` 的新增行追加进来，只跟新行不灌历史，内核重启把日志重建了也能续上）、「读内核日志」（把尾部 200 行一次性拉进来；文件很大时只读末尾 256 KB）、**日志级别**（普通 / 调试 / 只看警告 / 只看错误，存 `log_level`；内核在跑时 `PATCH /configs` 热改，排查规则不命中切「调试」）、清空。过滤对两者同时生效——这也是验证白名单是否真的命中的最快路径。跟随只在概览页可见时跑，勾选状态记在 `log_follow`。跟随时只吃整行——内核正在写的半行留在文件里，等写完再显示；落后超过 512 KB 只取最近一段。

节点页工具栏除「测速整组」外还有**定时测速**（关闭 / 每 5、15、30 分钟）：停在节点页且内核在跑时到点自动整组测速，手动测速会顺带重置计时，正在测的时候不会重入。间隔记在 `auto_test_min`。右下角「测速源…」改**测速地址**（存 `test_url`，默认 `gstatic.com/generate_204`）——机场对默认地址不通时整组会全红，其实节点能用，换个 204 地址再测即可；按钮提示里显示当前地址。

订阅页除地址管理外，还显示机场给的**剩余流量与到期日**，并提供**自动更新**（关闭 / 每 6、12、24、48 小时）。

## 订阅流量与自动更新

- 流量来自下载订阅时的响应头 `subscription-userinfo`（`upload/download/total/expire`，字节 + Unix 秒）。机场给就给，不给就显示「机场未返回流量信息」。
- 结果单独落在 `profiles\subscription.meta.json`，**不写进订阅原文**；从本地文件导入不覆盖已记录的流量。
- 从本地文件导入时，若程序里还留着订阅地址会问一次：**清掉地址**（只认这份文件，自动更新停止，旧流量信息一并删除）还是**保留**（下次到点仍会用远程订阅覆盖）。
- 自动更新在启动后先检查一次，之后每分钟看一次是否到点；到点用后台线程拉，不卡界面，失败只写日志不弹窗，**失败后退避 10 分钟再试**（不刷屏）。
- 自动更新只换订阅文件，**不会自动重载内核**（重载 = 重启内核，不该在你不知情的时候发生）。要生效回概览点「重载规则」。
- 换完会主动提醒：内核在跑时概览状态卡亮一行橙色「订阅已自动更新（节点 x 个 / 组 y 个），点「重载规则」生效」，同时弹一个托盘气泡；点过重载这行就消失。内核没跑就不提醒，下次启动自然用新的。
- 间隔写在 `config.json` 的 `auto_update_hours`（0 = 关闭）。

## 工具自身更新（0.9.0）

概览页最底下有一张「版本与更新」卡：显示当前版本和仓库 `PigHoush/PigHoush-Fly`，点「检查更新」去 GitHub 取最新 Release。

- **版本来源**：先看 `https://github.com/PigHoush/PigHoush-Fly/releases/latest` 的 302 跳转拿 tag（不限额，实测 0.4–0.6 s），失败再回退 `api.github.com` 的最新 Release（匿名接口每小时 60 次，本机实测经常被限流）。内核在跑时走本机代理口，否则依次试系统代理和直连。
- **有新版时**：状态行变橙「发现新版本 vX（当前 v0.9.x）」，出现主按钮「立即更新到 vX」。点它先弹一次确认（写明仓库地址、以及 `config.json`、`profiles\`、`logs\` 不会被覆盖），确认后后台下载 `PigHoushFly-win-<版本>.zip`（支持断点续传，进度条按 MB 显示），用同名 `.sha256` 校验通过，再解压到 `runtime\update\stage-<版本>\`。
- **替换流程**：按「退出时还原系统代理」的设置先还原代理 → 停内核 → 写 `runtime\update\apply_update.ps1` 并脱离启动 → Fly 自己退出。脚本等旧 Fly 进程和旧内核都退出后，用 `robocopy /E` 把新文件覆盖进安装目录；只按文件名排除 `config.json`、`version.txt`、`appnames.json`、`selftest.txt`、`launch_check.txt`、`fly.lock`，也不会删安装目录里多出来的文件。复制成功会清掉 `runtime\update\` 里的 stage 和 zip，失败则保留以便重试。最后重新拉起 `PigHoush Fly.exe`（没有 exe 就用 `launch.vbs`）。脚本日志在 `runtime\update\update.log`，用系统自带的 Windows PowerShell 5.1 执行，不依赖 pwsh。
- **启动时自动检查**：卡上的「启动时自动检查更新」对应 `config.json` 的 `check_update_on_start`（默认 `true`）。启动 6 秒后后台查一次，**只提示不自动装**：日志写 `[UPD]` 行，有新版时状态行变橙并弹托盘气泡。
- **发版约定**：Release tag 用 `vX.Y.Z`；Windows 附件命名 `PigHoushFly-win-<版本>.zip` + `PigHoushFly-win-<版本>.zip.sha256`（内容是 `<64位hex>  <文件名>`），zip 内顶层目录为 `PigHoushFly\`。下载后会读解压出来的 `app\cfg.py` 版本号自检，和 tag 不一致直接报错、不替换。缺 zip 或 sha256 附件也只报错不更新。
- **macOS**：目前只查版本，有新版时提示去发布页，不做一键替换。

## 开机自启

`config.json` 的 `run_at_login` 是三档字符串，界面上是一个下拉：

| 值 | 做法 | TUN |
|---|---|---|
| `none` | 都不写 | — |
| `run` | `HKCU\...\Run` 一条 `PigHoushFly`（普通权限） | 起不来 |
| `task` | 计划任务 `PigHoushFly`，ONLOGON + `HighestAvailable` | 能起来 |

- 选 `task` 这一步需要**管理员权限**（用管理员身份运行一次 `PigHoush Fly.exe`），因为创建「最高权限」计划任务本身要提权。失败会弹窗并回退到真实状态，不会把旧的 `run` 先删掉。
- 切换模式时先建新的、成功后再拆旧的，避免中途失败落成「两头空」。
- 计划任务用 XML 导入（`/XML`）而不是 `/TR`，绕开 schtasks 对含空格路径的引号转义问题。

除了概览页那个三档下拉，**托盘右键菜单里也有一条可勾选的「开机自启」**（0.7.12 起）：勾上就走计划任务（最高权限、开机即带 TUN），取消就两个都拆掉。它显示的是系统里的真实状态（`none` / `run` / `task` 三档文案不同），失败时把 schtasks 的原话弹进托盘气泡，并且**不会**偷偷降级成普通自启——普通自启起不来 TUN，进程白名单会整条失效。窗口与托盘两处改动互相跟随。

## 托盘

关窗口不退出，缩到托盘（首次会提示一句）。右键菜单按顺序：显示窗口 / 当前叶子节点（只读）/ 启动·停止内核 / 出站模式（子菜单，带勾选）/ 开机自启（勾选）/ 启动即自动起内核（勾选）/ 系统代理开关 / 打开程序目录 / 打开日志目录 / 退出。菜单每次展开前才刷新状态（`aboutToShow`），不为托盘单独轮询；内核操作进行中时启停与出站模式会禁用。

「开机自启」决定 Fly 起不起来，「启动即自动起内核」决定 Fly 起来后内核跟不跟着起——后者就是 `config.json` 的 `autostart`（0.7.13 起托盘里可切），只影响下次启动，不会顺手停掉正在跑的内核。

鼠标悬停在托盘图标上会显示「运行状态 · 当前节点 · **实时 ↓↑ 速率** · 订阅剩余流量」，不开窗口就能看一眼；速率每 2 秒更新一次，文本没变就不重设（避免托盘提示反复重绘）。

## 为什么是这套

现成第三方壳的体量按十万行计，改造成本高于重写；而内核只是一颗 58 MB 的单文件 exe，MIT 授权，持续更新。所以壳自己写，内核照搬。

## 一条硬事实：Windows 上按进程放行必须走 TUN（macOS 不需要）

这是本工程的第一个实测结论，写在这里免得以后再踩。**先说范围：以下全部是 Windows 实测；macOS 的结论相反，见本节末尾。**


- **mixed-port（HTTP/SOCKS 入站）拿不到进程名**。`find-process-mode: always` 会让面板能看到 `process`，但规则匹配阶段不参与，`PROCESS-NAME` / `PROCESS-NAME-REGEX` / `PROCESS-PATH` 全部落到末尾 `MATCH`。实测过 5 种写法（含正则、PATH），日志一律 `match Match using DIRECT`。换成同内核的其它壳、同一入站方式，结论相同。
- **TUN 入站能拿到进程名**，规则真的命中。同一颗内核、同一套配置，只把入站换成 TUN，日志立刻变成：

```
[TCP] 198.18.0.1:43969(curl.exe) --> www.gstatic.com:443
      match ProcessNameRegex((?i)^curl(\.exe)?$) using 节点选择[🇦🇱…]
[TCP] 198.18.0.1:55633(curl.exe) --> www.gstatic.com:443
      match Match using DIRECT          ← 白名单里没有它时
```

代价是 TUN 需要 **管理员权限**（建虚拟网卡 + 改路由表），且会全局接管流量。`PigHoush Fly.exe` 只在 `config.json` 的 `tun` 为 `true` 时请求提权；关掉 TUN 就按普通权限起，不弹 UAC。

### macOS：不用 TUN 也能按进程放行

mac 上同一颗内核走 mixed-port 入站就能反查到进程名（darwin 用 libproc 查 socket→pid，普通用户即可），实测 `/connections` 里能读到 `metadata.process`（如 `curl`、`Doubao Browser Helper`），日志形如：

```
[TCP] 127.0.0.1:50167(curl) --> ipinfo.io:443
      match ProcessNameRegex(^curl) using 节点选择[🇺🇸United States 01]
```

所以 mac 版把 TUN 降级成**可选加强**（用来覆盖不读系统代理的 App 和 UDP），不装 root 内核守护也能正常用：

- 界面跑在用户态（不会为了 TUN 去提权），`config.json` 的 `tun` 默认 `false`。
- 白名单条目建议写成前缀正则，例如 `re:^Doubao`——豆包主进程叫 `Doubao`，真正发请求的是 `Doubao Browser Helper`，写死 `Doubao` 会漏掉整族。
- 想用 TUN 才装 root 内核守护：`sudo tools/fly/install-core-daemon.sh`（安装脚本会把守护脚本拷进 `/Library/Application Support/` 再烧死路径，绝不去执行用户可写目录里的脚本）。
- 打包：`bash tools/mac/build_app.sh` 生成 `PigHoush Fly.app`（相对路径启动器 + icns + ad-hoc 签名）。不打包直接跑 python 时，菜单栏显示 `python3`、系统也认不出这是一个应用。

## 目录

```
PigHoush Fly\
  PigHoush Fly.exe       ★ 双击就用这个：27 KB 原生 GUI 程序，无控制台，自带 app.ico 图标
  config.json            端口/策略/白名单/订阅地址/TUN 开关（唯一配置入口）
  core\mihomo.exe        v1.19.34 内核（不随本工程版本走，单独可换）
  core\wintun.dll        TUN 驱动（0.14.1，启动时自动复制到 runtime\）
  profiles\subscription.yaml   订阅原文缓存（下次更新直接覆盖这个）
  profiles\subscription.meta.json  流量与到期（响应头 subscription-userinfo 的落地，界面只读它）
  runtime\config.yaml    每次启动/重载生成的最终内核配置（别手改，会被覆盖）
  runtime\system_proxy_backup.json  系统代理快照（还原用）
  runtime\python\      自带 CPython 3.13.11 + PySide6-Essentials + PyYAML（不再引用别的工具的解释器）
  runtime\selftest.txt 最近一次 --selftest 的结果
  runtime\appnames.json 进程中文名缓存（开始菜单 / 卸载注册表 / 版本资源三层，7 天重建）
  runtime\update\       工具自身更新的临时目录（下载的 zip、stage-<版本>\、apply_update.ps1、update.log；替换成功后自动清掉）
  logs\core-YYYYMMDD.log 内核日志
  logs\app-YYYYMMDD.log  程序自身的未捕获异常（pythonw 没有 stderr，靠它留痕）
  app\                   cfg.py / core.py / winproxy.py / subs.py / nodes.py / appnames.py / updater.py / ui.py / main.pyw / launcher.cs
  app\assets\            品牌 logo（logo.png 方形透明版 / logo-white.png / logo-dark.png）+ 系统图标 app.ico（深底白墨）/ app-dark.ico（浅底黑墨）+ 快捷方式透明标 shortcut-white.ico / shortcut-black.ico
  build-exe.bat          改过 app\launcher.cs 或图标后跑一次，用系统自带 csc.exe 重编译 exe
  launch.vbs             兜底入口：wscript 执行，零控制台，不需要 .NET
  start.bat              脚本入口，优先转 exe、没有 exe 就转 launch.vbs（bat 本身仍会闪一下 cmd）
```

### 为什么是 exe 而不是 PyInstaller 打包

`PigHoush Fly.exe` 只有约 27 KB，它**不含业务代码**——只是一个用 Windows 自带 `csc.exe`（.NET Framework 4.x）编出来的启动器，负责：读 `config.json` 找解释器、按 `tun` 决定要不要提权、用 `pythonw` 拉起 `app\main.pyw`。

这样改 `app\*.py` 立刻生效、不用重新打包；也不需要给自带 runtime 装 pip 和 PyInstaller。代价是 exe 旁边仍要留着 `app\`、`core\`、`runtime\`、`config.json`——它不是"单文件绿色包"。真要一个能发给别人的单文件包，得用 PyInstaller 把 PySide6 和内核一起塞进去（约 80–90 MB，每次改代码重打包，启动还要解压 2–4 秒），那是另一条路。

## 关键约定（与 PigHoush 其它工具的规矩一致）

1. **端口只写在 `config.json`**，bat 不硬编码；也支持环境变量覆盖：`PIGPROXY_PORT`、`PIGPROXY_CONTROLLER_PORT`、`PIGPROXY_POLICY`、`PIGPROXY_CORE`。
2. **默认端口 7899 / 控制端口 9099**，避开常见的 7890，可以两者同时开。
3. 系统代理**默认不动**。要接管就点「设为系统代理」，会先把原值快照下来；退出或点「还原」再写回去。概览系统代理行的「退出时还原系统代理」控制 `system_proxy_on_exit`：默认勾选 `restore`，退出时按备份恢复接管前的系统代理；取消为 `off`，退出时只关闭指向本程序的代理。启动时会先做一次自检：系统代理开着、指向本机端口、而该端口没有任何程序监听（典型是被强杀或断电留下的残留），**自动关掉**并在日志写一行 [FIX]，避免开机整机没网。还原时也会先探活，备份里那个代理已经没人听就不再原样回写。**从没点过「设为系统代理」时，退出不会去关系统代理**——否则会把别的软件设的代理一并关掉。「还原系统代理」在无快照时会先说明当前代理来自其它软件，确认后才关。
4. **TUN 是白名单生效的前提**，`config.json` 里 `tun: true`。关掉 TUN 就退化成「只有指到 7899 的程序走代理」，白名单规则不会命中。
5. 启动前会清掉占着端口的僵尸内核（上一轮没退干净时不会再把端口卡死）。
6. **解释器自带**：`runtime\python\pythonw.exe` 是本工程自己的 Python，`config.json` 的 `python` 默认指它；
   要换就改这一个字段。不再引用 `PigHoush Cut` 或 `PigHoush Chat Studio` 的 python。

## 策略说明

- **严格白名单**（默认）：规则列表 = 订阅里的 REJECT 类规则（保留广告拦截）+ 每个白名单进程一条 `PROCESS-NAME-REGEX,(?i)^stem(\.exe)?$` + 「常用外网直通」的一批 `DOMAIN-SUFFIX,…,节点选择` + `MATCH,DIRECT`。
  结果：TUN 入站下只有勾选的 exe 走代理，其它程序即使进了虚拟网卡也判 DIRECT；黑名单类 REJECT 规则仍然生效。git / pip / npm 这类命令行工具靠「常用外网直通」的域名规则走节点，不必把自己加进白名单。
- **透传订阅**：完全按订阅的规则分流，白名单不生效。

### 订阅信息行剔除（0.7.3）

部分机场会把套餐信息也做成节点条目塞进 `proxies`，例如 `🇦🇱 剩余流量：76.35 GB`、`🇦🇱 套餐到期：2027-12-28`。它们在运营商侧是真实服务器，`url-test` 测速能过（实测 176–208 ms），于是会占节点列表、参与自动排序，甚至被选成出口。

`generate_config()` 会在生成运行配置时按关键词剔除这些行（剩余流量 / 距离下次重置 / 套餐到期 / 官网：/ 到期时间 / 重置剩余），并从所有代理组成员里同步摘掉，日志写明剔了几条。**只改生成出来的 `runtime\config.yaml`，不动订阅原文**，下次订阅更新不会冲掉。

另外 `profile.store-selected` 为 `true`：你在界面手选的节点会记进 `runtime\cache.db`，重启沿用。想回到自动测速，点回「自动选择」即可。

### 进程内分流（`split_domestic`，0.7.0）

白名单是"进程维度全有全无"：豆包一旦放行，它连国内同步服务器也一起被甩到境外节点，长连接容易掉——这就是"开着代理能翻 GitHub、手机端却不同步"的来源。

打开 `split_domestic`（默认开，界面是白名单卡下的「国内域名直连」复选框）后，每个白名单进程会**先**出一批逻辑规则，**再**出整进程走代理那条：

```
AND,((PROCESS-NAME-REGEX,(?i)^Doubao(\.exe)?$),(OR,((DOMAIN-SUFFIX,doubao.com),(DOMAIN-SUFFIX,bytedance.com),…))),DIRECT
PROCESS-NAME-REGEX,(?i)^Doubao(\.exe)?$,节点选择
```

- 域名按 8 个一批塞进 `OR`，46 个默认域名 → 6 条/进程。
- 域名表在 `config.json` 的 `domestic_domains`，留空用内置默认表（字节系 + 夸克/UC + 通用国内基础服务）。改了表要「重载规则」。
- 默认表只覆盖服务端域名后缀，不解 IP 地理；新的国内服务要自己加，或者直接开下面的「国内 IP 直连」。
- **必须开 TUN**：HTTP 代理口入站拿不到进程名，这批规则一条都不会命中。

### UDP 与国内 IP 直连（`udp_direct` / `geoip_direct`，0.7.7）

进程兜底那条规则管的是整个进程，不区分 TCP / UDP，也不区分目的地。结果是白名单进程的 QUIC、STUN、NTP 全被送出国——节点 UDP 转发不稳，实时通道（权限确认、语音、同步）就断成「点了没反应」，NTP 走节点还会把本机时钟带偏。

两个开关（默认都开，界面在「国内域名直连」下面）各给每个白名单进程补一条规则，都排在进程兜底之前：

```
AND,((NETWORK,udp),(PROCESS-NAME-REGEX,(?i)^Doubao(\.exe)?$)),DIRECT
AND,((PROCESS-NAME-REGEX,(?i)^Doubao(\.exe)?$),(GEOIP,CN)),DIRECT
```

- 最终的进程规则顺序：`国内域名 AND` → `UDP AND` → `国内 IP AND` → `进程兜底走节点`。
- `geoip_direct` 首次启动会让内核下载 GeoIP 库（约 3 秒），之后走本地缓存。
- 另有一个「先放行」名单 `reject_exceptions`（默认 `["bdurl.net"]`）：订阅里的广告规则会把字节的短链统计域拦掉，客户端在被拒域名上死循环重试，这几条 `DOMAIN-SUFFIX,…,DIRECT` 排在整个规则表第 0 位。

### 常用外网直通（`foreign_passthrough`，0.7.5）

白名单是进程维度的，`git.exe`、`python.exe`、`node.exe` 只要没勾上，落到 `MATCH,DIRECT` 就是裸连——`github.com` 这种被墙域名会**静默失败**，报错只显示 `Empty reply from server` / `TLS connect error`，看不出是分流没放行。

打开 `foreign_passthrough`（默认开，界面是白名单卡下「常用外网直通（N 个域名 → 节点）」+ 右边「编辑域名…」）后，会给每个域名出一条与进程无关的规则：

```
DOMAIN-SUFFIX,github.com,节点选择
DOMAIN-SUFFIX,pypi.org,节点选择
```

- 默认 23 条：GitHub 系（github.com / githubusercontent.com / githubassets.com / github.io / ghcr.io / github.dev）、GitLab、Bitbucket、pip（pypi.org / pythonhosted.org / python.org）、npm（npmjs.org / npmjs.com / nodejs.org / yarnpkg.com / pnpm.io）、Hugging Face、Docker Hub、crates.io、proxy.golang.org。
- 点「编辑域名…」弹出的多行框直接改：一行一个后缀，`#` 开头当注释，空行/带逗号或空格的坏行会被丢掉；**全清空保存 = 回落到内置默认表**，不会把规则清成 0 条。
- 域名表落在 `config.json` 的 `foreign_domains`，开关落在 `foreign_passthrough`；改完点「重载规则」生效。
- 规则顺序：`REJECT 类` → `进程内分流的 AND 直连` → `进程走代理` → `外网直通域名` → `MATCH,DIRECT`。也就是说豆包/夸克自己的国内域名仍先命中直连，不会被这批域名规则抢走。
- 关掉这颗开关就回到纯白名单行为（只有勾选的进程走代理），适合想严格锁流量的场景。

`config.json` 的默认白名单已补 `git.exe`、`node.exe`（git 与 npm 本体）。`python.exe` 没有默认加：它同时跑 ComfyUI / Tela 这类本地服务，整个进程扔到境外节点会连本地和国内镜像一起绕，pip 的需求由 `pypi.org` / `pythonhosted.org` 两条域名规则覆盖。真要连 python 一起走代理，在进程列表里自己勾。

白名单支持两种写法：`xxx.exe`（进程名，覆盖带/不带 `.exe` 两种写法）、`re:^firefox`（正则，原样落成 `PROCESS-NAME-REGEX`）。

进程列表里每行 exe 名后面跟一个灰字中文名（`quark.exe 夸克网盘`、`weixin.exe 微信`），鼠标悬停显示安装路径。取名按「开始菜单快捷方式 → 卸载注册表 → exe 版本资源」三级兜底，缓存 7 天在 `runtime\appnames.json`；三级都取不到就只显示 exe 名。搜索框同时匹配 exe 名和中文名——输「资源管理器」能直接找到 `explorer.exe`。

## 用法

1. 双击 `PigHoush Fly.exe`。`config.json` 里 `tun` 为 `true` 时弹一次 UAC，同意即可；关掉 TUN 就不弹
2. **订阅页**：粘机场的 Clash/mihomo 链接 →「导入并启用」（后台下载，不卡界面，下载中按钮变灰）
3. **节点页**：选策略组 →「测速整组」→ 双击延迟最低的那个切过去
4. 「刷新进程」→ 勾上要放行的（默认已带 `Doubao.exe`、`quark.exe`、`git.exe`、`node.exe`）；`git` / `pip` / `npm` 想走节点不必勾进程，「常用外网直通」的域名规则已经覆盖
5. 点「启动内核」→ 按钮显示「启动中…」但窗口仍可操作；完成后状态变绿，网卡 `PigHoushTun` 出现。启动最长约 30 秒
6. 需要整机接管系统代理时点「设为系统代理」；不想要了点「还原系统代理」。是否在退出时恢复接管前的系统代理，看「退出时还原系统代理」勾选
7. 改完白名单点「重载规则」（走重启内核语义，0.2–0.3 s）
8. 想让它定期自己拉订阅：订阅页「订阅自动更新」选间隔（每 6/12/24/48 小时）。它只换订阅文件，**不会自动重载内核**，换完记得回概览点一次「重载规则」
9. 想确认自己从哪出去：概览/仪表盘的「出口」一行显示最终叶子节点名 + 出口 IP 与地区，点「刷新出口」可手动更新（自动 30 秒节流）
10. 想升级 Fly 自己：概览页底部「版本与更新」→「检查更新」→ 有新版时点「立即更新到 vX」。确认后工具会自己下载、校验、退出、替换并重启；`config.json`、`profiles\`、`logs\` 不动。不想每次启动都查，取消勾选「启动时自动检查更新」即可

## 订阅

只认 Clash / mihomo 格式（yaml 里有 `proxies`）。机场那种 base64 节点列表会直接报错，让你回后台改选格式——不做猜测式转换，也不会把错的配置写进内核。

- 下载用 `clash-verge/v2.0.0` 的 UA，多数机场靠 UA 决定返回内容。
- 下载走系统代理，所以本机系统代理指向可用出口时，墙外地址也能拉。
- 每次导入/更新都会把旧文件存成 `profiles\subscription.yaml.bak-时间戳`。
- 界面上地址是打码的（token 不外露）；要完整地址用「复制当前地址」按钮。
- 换完订阅要回「概览」点「重载规则」。

## 节点

- 组和成员全部来自内核 `/proxies`，切换走 `PUT /proxies/{group}`。
- 「测速整组」并发 8、单节点 5 s 超时，颜色分级 `≤100 绿 / <300 黄 / <800 橙 / 其余红 / 超时灰`。
- 「隐藏信息节点」默认开：滤掉 `DIRECT`/`REJECT` 这类内置出口，以及机场用节点名写公告的「剩余流量 / 官网 / 到期 / 套餐」。
- 内核没启动时只能看节点清单（从订阅文件读），测速和切换会提示先启内核。

## 已知限制

- 必须 Windows + 管理员。没有管理员权限时 TUN 起不来，程序会直接报「请用管理员身份运行 PigHoush Fly.exe」。
- UDP / QUIC 的进程识别弱于 TCP，浏览器走 QUIC 时可能判到直连。
- 订阅更新（手动或自动）都只替换 `profiles\subscription.yaml`，不自动重载内核：换完要回概览点「重载规则」。
- 内核日志里 `can't initial ASN: can't download ASN.mmdb` 是订阅里 `IP-ASN` 规则要用的库没下下来（jsdelivr 直连不稳），不影响白名单，属噪音。
- 节点质量会干扰验证：同一节点对 `google.com` 可能 TLS 失败（curl exit 35）而对 `gstatic` 正常。**验证别用 200/000 判断，读内核日志的 `match` 行**。
- 内核版本不跟本工程走，换 `core\mihomo.exe` 即可。
- **开机自启分两档**：普通档只拉起界面，TUN 仍要自己以管理员运行；计划任务档（`run_at_login: "task"`）是 ONLOGON + 最高权限，开机即带 TUN，但创建这条任务需要一次管理员权限。
- **工具自身更新只在 Windows 一键替换**：macOS 版只查版本、提示去发布页；更新脚本用 Windows PowerShell 5.1。下载源是 GitHub Release，网络不通时状态行会直接报错，不影响 Fly 现有版本继续用。
- **与其它代理软件同时开会叠加**：两家都改成系统代理/都开 TUN 时会互相覆盖，用一个关一个。
- **系统代理会绕开进程规则**：豆包/夸克这类 Chromium 壳读系统代理。系统代理指向别的软件（例如某个本地 HTTP 代理端口）时，它们的流量从 HTTP 代理口进内核，进程名缺失，白名单和进程内分流**都不生效**。底部地址栏会直接报这句。要按进程分流，就关掉系统代理、只走 TUN。

## 许可

MIT，详见 [LICENSE](LICENSE)。内核 mihomo 同为 MIT，随包分发需保留其版权声明。

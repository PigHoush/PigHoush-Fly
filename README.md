# PigHoush Fly

自用轻量代理壳。**只做壳，不做内核** —— 内核是官方的 [mihomo](https://github.com/MetaCubeX/mihomo)（MIT），我们负责把订阅转成内核配置、按进程放行、托盘开关。

原名 `PigHoush Proxy`，2026-12-09 改名 **Fly**（工程目录、界面、窗口标题、托盘一并改；内核、配置项、环境变量前缀 `PIGPROXY_*` 保持不变，老脚本还能用）。

## 界面（对齐 `_PigHoush UI 基座`）

深色基准照基座四件套的色板来，不自己另起一套：

| 用途 | 色值 |
|---|---|
| 窗口底 | `#16181d` |
| 卡片 | `#1f2229` / 边框 `#2e323c` |
| 输入、按钮 | `#262a33` / 悬停边框 `#4E9BE8` |
| 正文 / 次要 / 更暗 | `#e8eaef` / `#9aa1ad` / `#7a828e` |
| 强调色 | `#4E9BE8` |
| 上行曲线 | `#4ade80` |

顶栏是基座那套：左侧品牌区（logo 42px + `PigHoush Fly` 主标题带强调色 + 副标题），右侧状态圆点与「运行中／已停止」。logo 取自基座品牌资产，深色皮肤用白版，`app\assets\logo.png` 是居中补成正方形的透明版，`app.ico` 供窗口与任务栏用。

速率趋势曲线照基座 `monitor.js` 的画法：深底 `#1a1d23` + 三档淡网格 + 面积渐变（实到透）+ 2px 描边，滚动近 60 秒，右上角给当前 ↓/↑ 读数。**只画速率，不做 CPU/显存的系统监控**（用户明确不需要）。

### 双皮肤

顶栏右侧一个按钮来回切，值存 `config.json` 的 `theme`（`dark` / `light`），重启保持。浅色取自基座 `theme-light.css`：

| 用途 | 深色 | 浅色 |
|---|---|---|
| 窗口底 | `#16181d` | `#f2f7fc` |
| 卡片 | `#1f2229` | `#ffffff` |
| 字段 | `#262a33` | `#f7fbfe` |
| 边框 | `#2e323c` / `#3a3f4a` | `#d6e7f4` / `#bbd9f0` |
| 正文 | `#e8eaef` | `#2f4356` |
| 次要 / 更暗 | `#9aa1ad` / `#7a828e` | `#64788c` / `#9db4c6` |
| 选中 | `#2a3140` | `#e3effa` |

QSS 用 `string.Template` 从 `_PALETTES` 生成两套，所有颜色只在一处定义。控件级颜色不许写死在代码里——一律挂 `objectName`（`metric` / `proc` / `procdim` / `dot_on` / `dot_off`），交给主题。切主题时对子控件 `unpolish` + `polish` 一遍。

### 页签

概览 / 订阅 / 节点 / **连接**。连接页是 FlClash 那种实时连接表：目标、**进程**、规则、链路、上传、下载、时长；左上可在「明细／按进程汇总」之间切，汇总视图按进程统计连接数与时上下行（谁在占带宽）；搜索实时过滤（连进程名一起搜）；「自动刷新 1s」只在连接页可见时拉 `/connections`；双击断开单条，另有「全部断开」；底部给条数与累计上下行。**进程列要有值必须开 TUN**——系统代理入站时内核拿不到进程名，列会空着，界面会在底部直接写明原因。

概览控制卡另有「出站模式」（规则 / 全局 / 直连，走 `PATCH /configs` 只改 mode，不整份重载）和「开机自启」（关闭 / 普通 / 计划任务三档，见「开机自启」一节）。

概览底部还显示**出口**：当前策略组选中的节点名 + 真实出口 IP 与地区（走本地代理口查 `ipinfo.io`，30 秒一次，也可点「刷新出口」）；内核没起来时直接写「内核未运行」。

日志卡顶部有一排工具：关键字过滤、「只看规则命中」（只保留带 `match` 的行）、「跟随内核日志」（每 2 秒把当天 `logs\core-*.log` 的新增行追加进来，只跟新行不灌历史，内核重启把日志重建了也能续上）、「读内核日志」（把尾部 200 行一次性拉进来）、清空。过滤对两者同时生效——这也是验证白名单是否真的命中的最快路径。跟随只在概览页可见时跑，勾选状态记在 `log_follow`。

节点页工具栏除「测速整组」外还有**定时测速**（关闭 / 每 5、15、30 分钟）：停在节点页且内核在跑时到点自动整组测速，手动测速会顺带重置计时，正在测的时候不会重入。间隔记在 `auto_test_min`。

订阅页除地址管理外，还显示机场给的**剩余流量与到期日**，并提供**自动更新**（关闭 / 每 6、12、24、48 小时）。

## 订阅流量与自动更新

- 流量来自下载订阅时的响应头 `subscription-userinfo`（`upload/download/total/expire`，字节 + Unix 秒）。机场给就给，不给就显示「机场未返回流量信息」。
- 结果单独落在 `profiles\subscription.meta.json`，**不写进订阅原文**；从本地文件导入不覆盖已记录的流量。
- 自动更新在启动后先检查一次，之后每分钟看一次是否到点；到点用后台线程拉，不卡界面，失败只写日志不弹窗。
- 自动更新只换订阅文件，**不会自动重载内核**（重载 = 重启内核，不该在你不知情的时候发生）。要生效回概览点「重载规则」。
- 换完会主动提醒：内核在跑时概览状态卡亮一行橙色「订阅已自动更新（节点 x 个 / 组 y 个），点「重载规则」生效」，同时弹一个托盘气泡；点过重载这行就消失。内核没跑就不提醒，下次启动自然用新的。
- 间隔写在 `config.json` 的 `auto_update_hours`（0 = 关闭）。

## 开机自启

`config.json` 的 `run_at_login` 是三档字符串，界面上是一个下拉：

| 值 | 做法 | TUN |
|---|---|---|
| `none` | 都不写 | — |
| `run` | `HKCU\...\Run` 一条 `PigHoushFly`（普通权限） | 起不来 |
| `task` | 计划任务 `PigHoushFly`，ONLOGON + `HighestAvailable` | 能起来 |

- 选 `task` 这一步需要**管理员权限**（用管理员身份运行一次 `start.bat`），因为创建「最高权限」计划任务本身要提权。失败会弹窗并回退到真实状态，不会把旧的 `run` 先删掉。
- 切换模式时先建新的、成功后再拆旧的，避免中途失败落成「两头空」。
- 计划任务用 XML 导入（`/XML`）而不是 `/TR`，绕开 schtasks 对含空格路径的引号转义问题。

## 托盘

关窗口不退出，缩到托盘（首次会提示一句）。右键菜单按顺序：显示窗口 / 当前节点（只读）/ 启动·停止内核 / 出站模式（子菜单，带勾选）/ 系统代理开关 / 打开程序目录 / 打开日志目录 / 退出。菜单每次展开前才刷新状态（`aboutToShow`），不为托盘单独轮询。

鼠标悬停在托盘图标上会显示「运行状态 · 当前节点 · 订阅剩余流量」，不开窗口就能看一眼。

## 为什么是这套

FlClash 那套壳是 16.7 万行 Dart + 2.3 万行 Rust，改皮成本远高于重写；而内核只是一颗 58 MB 的单文件 exe，MIT 授权，天天在更新。所以壳自己写，内核照搬。

## 一条硬事实：按进程放行必须走 TUN

这是本工程的第一个实测结论，写在这里免得以后再踩：

- **mixed-port（HTTP/SOCKS 入站）拿不到进程名**。`find-process-mode: always` 会让面板能看到 `process`，但规则匹配阶段不参与，`PROCESS-NAME` / `PROCESS-NAME-REGEX` / `PROCESS-PATH` 全部落到末尾 `MATCH`。实测过 5 种写法（含正则、PATH），日志一律 `match Match using DIRECT`。FlClash 同内核同入站，同样不成立。
- **TUN 入站能拿到进程名**，规则真的命中。同一颗内核、同一套配置，只把入站换成 TUN，日志立刻变成：

```
[TCP] 198.18.0.1:43969(curl.exe) --> www.gstatic.com:443
      match ProcessNameRegex((?i)^curl(\.exe)?$) using 节点选择[🇦🇱…]
[TCP] 198.18.0.1:55633(curl.exe) --> www.gstatic.com:443
      match Match using DIRECT          ← 白名单里没有它时
```

代价是 TUN 需要 **管理员权限**（建虚拟网卡 + 改路由表），且会全局接管流量。`start.bat` 会自动请求提权。

## 目录

```
PigHoush Fly\
  config.json            端口/策略/白名单/订阅地址/TUN 开关（唯一配置入口）
  core\mihomo.exe        v1.19.34 内核（不随本工程版本走，单独可换）
  core\wintun.dll        TUN 驱动（0.14.1，启动时自动复制到 runtime\）
  profiles\subscription.yaml   订阅原文缓存（下次更新直接覆盖这个）
  profiles\subscription.meta.json  流量与到期（响应头 subscription-userinfo 的落地，界面只读它）
  runtime\config.yaml    每次启动/重载生成的最终内核配置（别手改，会被覆盖）
  runtime\system_proxy_backup.json  系统代理快照（还原用）
  runtime\python\      自带 CPython 3.13.11 + PySide6-Essentials + PyYAML（不再引用别的工具的解释器）
  runtime\selftest.txt 最近一次 --selftest 的结果
  logs\core-YYYYMMDD.log 内核日志
  logs\app-YYYYMMDD.log  程序自身的未捕获异常（pythonw 没有 stderr，靠它留痕）
  app\                   cfg.py / core.py / winproxy.py / subs.py / nodes.py / ui.py / main.pyw
  app\assets\            品牌 logo（logo.png 方形透明版 / logo-white.png / logo-dark.png / app.ico）
  start.bat              双击即起（未提权会自动请求管理员）
```

## 关键约定（与 PigHoush 其它工具的规矩一致）

1. **端口只写在 `config.json`**，bat 不硬编码；也支持环境变量覆盖：`PIGPROXY_PORT`、`PIGPROXY_CONTROLLER_PORT`、`PIGPROXY_POLICY`、`PIGPROXY_CORE`。
2. **默认端口 7899 / 控制端口 9099**，避开 FlClash 的 7890，可以两者同时开。
3. 系统代理**默认不动**。要接管就点「设为系统代理」，会先把原值快照下来；退出或点「还原」再写回去。
4. **TUN 是白名单生效的前提**，`config.json` 里 `tun: true`。关掉 TUN 就退化成「只有指到 7899 的程序走代理」，白名单规则不会命中。
5. 启动前会清掉占着端口的僵尸内核（上一轮没退干净时不会再把端口卡死）。
6. **解释器自带**：`runtime\python\pythonw.exe` 是本工程自己的 Python，`config.json` 的 `python` 默认指它；
   要换就改这一个字段。不再引用 `PigHoush Cut` 或 `PigHoush Chat Studio` 的 python。

## 策略说明

- **严格白名单**（默认）：规则列表 = 订阅里的 REJECT 类规则（保留广告拦截）+ 每个白名单进程一条 `PROCESS-NAME-REGEX,(?i)^stem(\.exe)?$` + `MATCH,DIRECT`。
  结果：TUN 入站下只有勾选的 exe 走代理，其它程序即使进了虚拟网卡也判 DIRECT；黑名单类 REJECT 规则仍然生效。
- **透传订阅**：完全按订阅的规则分流，白名单不生效。

白名单支持两种写法：`xxx.exe`（进程名，覆盖带/不带 `.exe` 两种写法）、`re:^firefox`（正则，原样落成 `PROCESS-NAME-REGEX`）。

## 用法

1. 双击 `start.bat`（会弹 UAC，同意）
2. **订阅页**：粘机场的 Clash/mihomo 链接 →「导入并启用」；要换订阅就再贴一次
3. **节点页**：选策略组 →「测速整组」→ 双击延迟最低的那个切过去
4. 「刷新进程」→ 勾上要放行的（默认已带 `Doubao.exe`、`quark.exe`）
5. 点「启动内核」→ 状态变绿，网卡 `PigHoushTun` 出现
6. 需要整机接管系统代理时点「设为系统代理」；不想要了点「还原系统代理」
7. 改完白名单点「重载规则」（走重启内核语义，0.2–0.3 s）
8. 想让它定期自己拉订阅：订阅页「订阅自动更新」选间隔（每 6/12/24/48 小时）。它只换订阅文件，**不会自动重载内核**，换完记得回概览点一次「重载规则」
9. 想确认自己从哪出去：概览状态卡的「出口」一行显示节点名 + 出口 IP 与地区，点「刷新出口」可手动更新（自动 30 秒节流）

## 订阅

只认 Clash / mihomo 格式（yaml 里有 `proxies`）。机场那种 base64 节点列表会直接报错，让你回后台改选格式——不做猜测式转换，也不会把错的配置写进内核。

- 下载用 `clash-verge/v2.0.0` 的 UA，多数机场靠 UA 决定返回内容。
- 下载走系统代理，所以 FlClash 开着系统代理时墙外地址也能拉。
- 每次导入/更新都会把旧文件存成 `profiles\subscription.yaml.bak-时间戳`。
- 界面上地址是打码的（token 不外露）；要完整地址用「复制当前地址」按钮。
- 换完订阅要回「概览」点「重载规则」。

## 节点

- 组和成员全部来自内核 `/proxies`，切换走 `PUT /proxies/{group}`。
- 「测速整组」并发 8、单节点 5 s 超时，颜色分级 `≤100 绿 / <300 黄 / <800 橙 / 其余红 / 超时灰`。
- 「隐藏信息节点」默认开：滤掉 `DIRECT`/`REJECT` 这类内置出口，以及机场用节点名写公告的「剩余流量 / 官网 / 到期 / 套餐」。
- 内核没启动时只能看节点清单（从订阅文件读），测速和切换会提示先启内核。

## 已知限制

- 必须 Windows + 管理员。没有管理员权限时 TUN 起不来，程序会直接报「请用管理员身份运行 start.bat」。
- UDP / QUIC 的进程识别弱于 TCP，浏览器走 QUIC 时可能判到直连。
- 订阅更新（手动或自动）都只替换 `profiles\subscription.yaml`，不自动重载内核：换完要回概览点「重载规则」。
- 内核日志里 `can't initial ASN: can't download ASN.mmdb` 是订阅里 `IP-ASN` 规则要用的库没下下来（jsdelivr 直连不稳），不影响白名单，属噪音。
- 节点质量会干扰验证：同一节点对 `google.com` 可能 TLS 失败（curl exit 35）而对 `gstatic` 正常。**验证别用 200/000 判断，读内核日志的 `match` 行**。
- 内核版本不跟本工程走，换 `core\mihomo.exe` 即可。
- **开机自启分两档**：普通档只拉起界面，TUN 仍要自己以管理员运行；计划任务档（`run_at_login: "task"`）是 ONLOGON + 最高权限，开机即带 TUN，但创建这条任务需要一次管理员权限。
- **与 FlClash 同时开会叠加**：两家都改成系统代理/都开 TUN 时会互相覆盖，用一个关一个。

## 许可

本工程自用不公开，留痕推私有仓库。内核 mihomo 为 MIT，随包分发需保留其版权声明。

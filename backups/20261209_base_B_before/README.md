# PigHoush Proxy

自用轻量代理壳。**只做壳，不做内核** —— 内核是官方的 [mihomo](https://github.com/MetaCubeX/mihomo)（MIT），我们负责把订阅转成内核配置、按进程放行、托盘开关。

## 为什么是这套

FlClash 那套壳是 16.7 万行 Dart + 2.3 万行 Rust，改皮成本远高于重写；而内核只是一颗 58 MB 的单文件 exe，MIT 授权，天天在更新。所以壳自己写，内核照搬。

## 目录

```
PigHoush Proxy\
  config.json            端口/策略/白名单/订阅地址（唯一配置入口）
  core\mihomo.exe        v1.19.34 内核（不随本工程版本走，单独可换）
  profiles\subscription.yaml   订阅原文缓存（下次更新直接覆盖这个）
  runtime\config.yaml    每次热重载生成的最终内核配置（别手改，会被覆盖）
  runtime\system_proxy_backup.json  系统代理快照（还原用）
  logs\core-YYYYMMDD.log 内核日志
  app\                   cfg.py / core.py / winproxy.py / ui.py / main.pyw
  start.bat              双击即起（python 路径从 config.json 读）
```

## 关键约定（与 PigHoush 其它工具的规矩一致）

1. **端口只写在 `config.json`**，bat 不硬编码；也支持环境变量覆盖：`PIGPROXY_PORT`、`PIGPROXY_CONTROLLER_PORT`、`PIGPROXY_POLICY`、`PIGPROXY_CORE`。
2. **默认端口 7899 / 控制端口 9099**，避开 FlClash 的 7890，可以两者同时开。
3 系统代理**默认不动**。要接管就点「设为系统代理」，会先把原值快照下来；退出或点「还原」再写回去。
4. 不启用 TUN（要 wintun + 管理员 + 常驻服务，那部分是 FlClash 已经踩完的坑，本工程不做）。

## 策略说明

- **严格白名单**（默认）：规则列表 = 订阅里的 REJECT 类规则（保留广告拦截）+ 每个白名单进程一条 `PROCESS-NAME,xxx,节点选择` + `MATCH,DIRECT`。
  结果：只有勾选的那几个 exe 走代理，其它程序即使把请求发到 7899 也会被判为 DIRECT。
- **透传订阅**：完全按订阅的规则分流，白名单不生效。

白名单支持两种写法：`xxx.exe`（进程名精确匹配）、`re:^firefox`（正则，落成 `PROCESS-NAME-REGEX`）。

## 用法

1. 双击 `start.bat`
2. 「刷新进程」→ 勾掉不要的，勾上要放行的（默认已带 `Doubao.exe`、`quark.exe`）
3. 点「启动内核」→ 状态变绿
4. 想让整台机器都用：点「设为系统代理」；不想了：点「还原系统代理」
5. 改完白名单点「重载规则」（热重载，不断现有连接）

## 已知限制

- `PROCESS-NAME` 依赖内核的 `find-process-mode: always`（已在生成配置里强制开启）。UDP 连接的进程识别弱于 TCP，QUIC 一般是直连/回落。
- 只支持 Windows。
- 订阅更新目前是手动：把新 yaml 覆盖 `profiles\subscription.yaml` 后点「重载规则」。（自动拉取订阅留到下个版本）
- 内核版本不跟本工程走，换 `core\mihomo.exe` 即可。

## 许可

本工程自用不公开。内核 mihomo 为 MIT，随包分发需保留其版权声明。

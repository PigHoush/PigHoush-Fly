"""内核封装：配置生成 + mihomo 子进程生命周期 + 外部控制 API。"""
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

import yaml

CREATE_NO_WINDOW = 0x08000000

# 订阅会把套餐信息（剩余流量 / 到期时间 / 官网）也做成「节点」条目塞进 proxies，
# 它们有真实服务器、测速能过，于是会混进 url-test 参与排序、甚至被选中。
_INFO_NAME_RE = re.compile(r"剩余流量|距离下次重置|套餐到期|官网[:：]|到期时间|重置剩余")


def _is_info_proxy(name) -> bool:
    """订阅里的套餐信息行（不是可用节点）。"""
    return bool(_INFO_NAME_RE.search(str(name or "")))


def _strip_info_proxies(sub: dict, log=print) -> list[str]:
    """把套餐信息行从 proxies 与所有代理组成员里摘掉，返回被摘掉的名字。"""
    proxies = sub.get("proxies") or []
    drop = [str(p.get("name")) for p in proxies if _is_info_proxy(p.get("name"))]
    if not drop:
        return []
    drop_set = set(drop)
    sub["proxies"] = [p for p in proxies if str(p.get("name")) not in drop_set]
    for g in sub.get("proxy-groups") or []:
        members = g.get("proxies")
        if isinstance(members, list):
            g["proxies"] = [m for m in members if str(m) not in drop_set]
    log(f"已剔除订阅信息行 {len(drop)} 条: {'; '.join(drop)}")
    return drop


def _proc_regex(name: str) -> str:
    """白名单条目 → PROCESS-NAME-REGEX 的正则。

    实测：Windows 下 PROCESS-NAME 对 ".exe" 后缀的匹配不稳，
    用可选的 (\\.exe)? 覆盖两种写法（与上游 bittorrent 预设同款思路）。
    """
    stem = name[:-4] if name.lower().endswith(".exe") else name
    stem_re = stem.replace("\\", "\\\\").replace(".", "\\.").replace("+", "\\+")
    return f"(?i)^{stem_re}(\\.exe)?$"


def _domestic_rules(regex: str, domains: list[str], batch: int = 8) -> list[str]:
    """「该进程 + 国内域名 → 直连」的规则。

    mihomo 的逻辑规则支持 AND 里嵌套 OR，所以按 batch 个域名合成一条：
        AND,((PROCESS-NAME-REGEX,re),(OR,((DOMAIN-SUFFIX,a),(DOMAIN-SUFFIX,b)))),DIRECT
    单条 OR 太长时内核解析会慢，这里按 8 个一批切。
    """
    out: list[str] = []
    if not domains:
        return out
    for i in range(0, len(domains), batch):
        chunk = domains[i:i + batch]
        subs = ",".join(f"(DOMAIN-SUFFIX,{d})" for d in chunk)
        out.append(f"AND,((PROCESS-NAME-REGEX,{regex}),(OR,({subs}))),DIRECT")
    return out


def _foreign_rules(domains: list[str], group: str) -> list[str]:
    """「常用外网直通」：不管哪个进程访问这些域名都走节点。

    git / pip / npm 这类命令行工具不是白名单进程，落到 MATCH 后只能直连，
    被墙域名会静默失败；这里按域名前缀无条件放行，和进程无关。
    """
    out: list[str] = []
    for d in domains:
        d = str(d).strip().lstrip(".").lower()
        if not d or "," in d:
            continue
        out.append(f"DOMAIN-SUFFIX,{d},{group}")
    return out


# 固定直连域名：不属于国内站点，但经境外节点没有任何收益，只会白白多一条跨境连接。
# edge.microsoft.com 是豆包内嵌 WebView 的连通性探测，实测每次一条出境连接。
FIXED_DIRECT_DOMAINS = ("edge.microsoft.com",)

# 固定拦截：与业务无关、只会白占连接槽的目的地。
# NVIDIA Overlay.exe 每 5 秒向 optimizationguide-pa.googleapis.com 连一轮（一轮 15 个
# 解析结果全部超时，日志里刷满 warning）。用进程名限定，只拦它这一路——同一个域名
# 浏览器也可能用到，不按域名一刀切。
FIXED_REJECT_RULES = (
    "AND,((PROCESS-NAME-REGEX,(?i)^NVIDIA Overlay(\\.exe)?$)"
    ",(DOMAIN-SUFFIX,optimizationguide-pa.googleapis.com)),REJECT",
)


def generate_config(cfg: dict, log=print):
    """把订阅原文合并成内核可直接吃的 config.yaml，返回 (路径, 规则列表)。"""
    root = pathlib.Path(cfg["_root"])
    sub_path = root / str(cfg.get("subscription_file", "profiles/subscription.yaml"))
    if not sub_path.exists():
        raise FileNotFoundError(f"订阅文件不存在: {sub_path}")
    sub = yaml.safe_load(sub_path.read_text(encoding="utf-8")) or {}

    port = int(cfg["port"])
    cport = int(cfg["controller_port"])

    # —— 运行期覆盖：端口只来自 config.json ——
    sub["mixed-port"] = port
    sub["port"] = 0
    sub["socks-port"] = 0
    sub["redir-port"] = 0
    sub["tproxy-port"] = 0
    sub["allow-lan"] = False
    sub["mode"] = str(cfg.get("mode") or "rule")      # 沿用上次切的出站模式
    sub["log-level"] = str(cfg.get("log_level") or "info")   # 界面可切，排查规则时用 debug
    sub["external-controller"] = f"127.0.0.1:{cport}"
    sub["secret"] = str(cfg.get("secret") or "")
    # strict：只在遇到 PROCESS-NAME 规则时才去查进程。always 是每条连接都查一次，
    # 本机豆包单日四千多条连接，白花这份开销，而规则结果完全一样。
    sub["find-process-mode"] = "strict"
    sub["ipv6"] = True
    tun = sub.get("tun") or {}
    # TUN 入站：只有当 config.json 里 tun=true 时才开。
    # 原因见 README：mihomo 的 mixed-port（HTTP 代理）入站路径不会再解析进程，
    # PROCESS-NAME 规则只有在 TUN 入站时才能拿到进程名。
    if cfg.get("tun"):
        tun.update({
            "enable": True,
            # mixed = TCP 走系统栈、UDP 仍走 gvisor。纯 gvisor 要自己实现完整 TCP，
            # 长连接（豆包那条 wss）和大响应（切对话拉历史）容易卡在重传上。
            "stack": "mixed",
            "device": str(cfg.get("tun_device") or "PigHoushTun"),
            "auto-route": True,
            "auto-detect-interface": True,
            "dns-hijack": ["any:53"],
            # 9000 只是内核默认的"越大越好"，真实链路是 1500，大包要靠 PMTUD 收敛，
            # IPv6 路径上收敛不好就会偶发卡住几秒。
            "mtu": 1500,
        })
        dns = sub.get("dns") or {}
        dns["enable"] = True
        # 国内域名（尤其豆包/字节系）不给 fake-ip：它们整条走直连，再套一层假地址
        # 只会让客户端把 198.18.x 存进连接池，重连时多付一次解析往返。
        filt = [str(x) for x in (dns.get("fake-ip-filter") or [])]
        for raw in (cfg.get("domestic_domains") or []):
            d = str(raw).strip().lstrip(".").lower()
            if d and f"+.{d}" not in filt:
                filt.append(f"+.{d}")
        dns["fake-ip-filter"] = filt
        sub["dns"] = dns
    else:
        tun["enable"] = False
    sub["tun"] = tun
    # QUIC 嗅探只是为了按域名分流而拆 QUIC Initial；本机 UDP 已整条直连，
    # 这份解析只剩开销，去掉（HTTP/TLS 嗅探保留）。
    sn = sub.get("sniffer") or {}
    sniff = sn.get("sniff") or {}
    if isinstance(sniff, dict) and sniff.pop("QUIC", None) is not None:
        sn["sniff"] = sniff
        sub["sniffer"] = sn
    prof = sub.get("profile") or {}
    prof["store-selected"] = True
    prof["store-fake-ip"] = False
    sub["profile"] = prof

    group = str(cfg.get("proxy_group") or "节点选择")
    # 先摘掉订阅里的套餐信息行，否则它们会进 url-test 组参与测速、被选成出口
    _strip_info_proxies(sub, log)
    sub_rules = [str(r) for r in (sub.get("rules") or [])]
    extra = [str(r) for r in (cfg.get("extra_rules") or [])]

    if str(cfg.get("policy")) == "whitelist":
        keep = []
        if cfg.get("keep_reject_rules"):
            for rule in sub_rules:
                parts = [p.strip() for p in rule.split(",")]
                if any(p.upper() in ("REJECT", "REJECT-DROP") for p in parts[2:]):
                    keep.append(rule)
        proc_rules = []
        # 白名单进程的「先放行」例外：订阅里的广告规则会连坐它们的统计/短链域名，
        # 被 REJECT 之后客户端会一直重试（实测豆包一天在 dig.bdurl.net 上重试十万次），
        # 所以这几条必须排在 REJECT 之前。
        exc_rules = []
        for raw in cfg.get("reject_exceptions") or []:
            d = str(raw).strip().lstrip(".").lower()
            if d and "," not in d:
                exc_rules.append(f"DOMAIN-SUFFIX,{d},DIRECT")
        split = bool(cfg.get("split_domestic"))
        domains = [str(d).strip().lstrip(".").lower()
                   for d in (cfg.get("domestic_domains") or []) if str(d).strip()]
        # —— 国内兜底直连（0.7.8）——
        # 上面那份域名表是枚举式的，漏一个就把这次请求甩到境外节点；授权、登录、
        # 埋点这类一次性新域名最容易踩，而它们恰恰对首包延迟最敏感。
        # 这里用订阅自带的 cn / cn-ip 规则集兜一层：国内域名与国内 IP 先判直连，
        # 剩下的目的地才按进程走节点。规则集缺失时自动退回原行为。
        providers = sub.get("rule-providers") or {}
        cn_rules: list[str] = []
        if split and "cn" in providers:
            cn_rules.append("RULE-SET,cn,DIRECT")
        if cfg.get("geoip_direct") and "cn-ip" in providers:
            cn_rules.append("RULE-SET,cn-ip,DIRECT")
        fixed_rules = [f"DOMAIN-SUFFIX,{d},DIRECT" for d in FIXED_DIRECT_DOMAINS]
        # 固定拦截排在直连之前：REJECT 是终点动作，放后面就没机会命中了。
        fixed_reject = list(FIXED_REJECT_RULES)
        for item in cfg.get("whitelist") or []:
            name = str(item).strip()
            if not name:
                continue
            if name.lower().startswith("re:"):
                regex = name[3:]
            else:
                regex = _proc_regex(name)
            # 先给这个进程放一条「国内域名直连」，再放整进程走代理：
            # 豆包/夸克访问国内服务（含手机端同步）不能被甩到境外节点，
            # 否则同步会断、延迟也会飙升。
            if split:
                proc_rules.extend(_domestic_rules(regex, domains))
            # 这个进程的 UDP 一律直连：QUIC / STUN / NTP 走节点的 UDP 转发不稳，
            # 实时通道（权限确认、语音、同步）断掉的表现就是「点了没反应」。
            if cfg.get("udp_direct"):
                proc_rules.append(f"AND,((NETWORK,udp),(PROCESS-NAME-REGEX,{regex})),DIRECT")
            # 落到国内 IP 的也别送出国：NTP、国内 CDN、回源都靠这条兜住。
            if cfg.get("geoip_direct"):
                proc_rules.append(f"AND,((PROCESS-NAME-REGEX,{regex}),(GEOIP,CN)),DIRECT")
            proc_rules.append(f"PROCESS-NAME-REGEX,{regex},{group}")
        # 常用外网直通放在进程规则之后、MATCH 之前：它按域名生效，
        # 补的是「白名单进程之外的工具」（git / pip / npm / 命令行）。
        foreign_rules = []
        if cfg.get("foreign_passthrough"):
            fdoms = cfg.get("foreign_domains") or []
            foreign_rules = _foreign_rules(fdoms, group)
        sub["rules"] = (exc_rules + keep + cn_rules + fixed_rules + fixed_reject + proc_rules
                        + foreign_rules + extra
                        + [f"MATCH,{str(cfg.get('default_action', 'DIRECT'))}"])
    else:
        if not any(str(r).split(",")[0].strip().upper() == "MATCH" for r in sub_rules):
            sub["rules"] = sub_rules + [f"MATCH,{group}"]

    out = root / "runtime" / "config.yaml"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        yaml.safe_dump(sub, allow_unicode=True, sort_keys=False, default_flow_style=False),
        encoding="utf-8",
    )
    log(f"配置已生成: {out}  规则 {len(sub['rules'])} 条")
    return out, [str(r) for r in sub["rules"]]


class ApiError(RuntimeError):
    pass


class Api:
    def __init__(self, port: int, secret: str = "", timeout: float = 4.0):
        self.base = f"http://127.0.0.1:{int(port)}"
        self.secret = secret or ""
        self.timeout = timeout

    def call(self, path: str, method: str = "GET", payload=None, timeout: float = None):
        url = self.base + path
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        if payload is not None:
            req.add_header("Content-Type", "application/json")
        if self.secret:
            req.add_header("Authorization", f"Bearer {self.secret}")
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                body = resp.read().decode("utf-8", "ignore")
                return json.loads(body) if body.strip() else {}
        except urllib.error.HTTPError as e:
            raise ApiError(f"HTTP {e.code}: {e.reason}") from e
        except Exception as e:
            raise ApiError(str(e)) from e

    def alive(self) -> bool:
        try:
            self.call("/version")
            return True
        except Exception:
            return False


class Core:
    """mihomo 子进程管理。"""

    def __init__(self, cfg: dict, log=print):
        self.cfg = cfg
        self.log = log
        self.proc = None
        self._logfile = None
        self.rules = []

    # ---------- 生命周期 ----------
    def start(self) -> None:
        if self.is_running():
            self.log("内核已在运行")
            return
        root = pathlib.Path(self.cfg["_root"])
        cfg_path, rules = generate_config(self.cfg, self.log)
        self.rules = rules

        exe = root / str(self.cfg.get("core_path", "core/mihomo.exe"))
        if not exe.exists():
            raise FileNotFoundError(f"内核不存在: {exe}")
        work = root / "runtime"
        work.mkdir(parents=True, exist_ok=True)
        # TUN 需要内核工作目录里有 wintun.dll；顺手清掉抢端口的僵尸内核
        if self.cfg.get("tun"):
            import winproxy
            if not winproxy.is_admin():
                raise RuntimeError(
                    "TUN 模式需要管理员权限：请右键 PigHoush Fly.exe →「以管理员身份运行」"
                )
            dll = root / "core" / "wintun.dll"
            if dll.exists():
                (work / "wintun.dll").write_bytes(dll.read_bytes())
            else:
                raise FileNotFoundError(f"TUN 需要 wintun.dll: {dll}")
            self._report_tun_leftover()
        self._kill_port_hogs()
        log_path = root / "logs" / f"core-{time.strftime('%Y%m%d')}.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self._logfile = open(log_path, "ab", buffering=0)
        args = [str(exe), "-d", str(work), "-f", str(cfg_path)]
        self.log("启动内核: " + " ".join(args))
        try:
            self.proc = subprocess.Popen(
                args,
                cwd=str(work),
                stdout=self._logfile,
                stderr=subprocess.STDOUT,
                creationflags=CREATE_NO_WINDOW,
            )
        except Exception:
            self._close_log()
            raise

        api = Api(self.cfg["controller_port"], self.cfg.get("secret", ""))
        deadline = time.time() + 30
        while time.time() < deadline:
            if self.proc.poll() is not None:
                self._close_log()
                raise RuntimeError(
                    f"内核启动即退出（code={self.proc.returncode}），详见 logs\\{log_path.name}"
                )
            if api.alive():
                # /version 很早就能响应，真正可用要等 proxies 装完
                try:
                    proxies = api.call("/proxies").get("proxies") or {}
                    if len(proxies) > 2:
                        self.log(f"内核就绪，{len(proxies)} 个条目，控制器端口 " + str(self.cfg["controller_port"]))
                        return
                except Exception:
                    pass
            time.sleep(0.3)
        self.stop()               # 半启动的内核只会让界面误以为"运行中"，清掉更干净
        raise RuntimeError("内核启动超时（30s 内未装完 proxies），已停止内核")

    def stop(self) -> None:
        proc = self.proc
        self.proc = None
        if not proc:
            self._close_log()
            return
        try:
            proc.terminate()
            try:
                proc.wait(timeout=6)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=3)
        except Exception as e:
            self.log(f"停止内核异常: {e}")
        finally:
            # 兜底：确认没有一个残留的同名子进程继续占端口
            try:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                               capture_output=True, creationflags=CREATE_NO_WINDOW, timeout=8)
            except Exception:
                pass
            self._close_log()
            self.log("内核已停止")

    def _kill_port_hogs(self) -> None:
        """清掉还占着端口的僵尸内核：上一轮 terminate 不彻底时会卡住下一次启动。"""
        ports = {int(self.cfg["port"]), int(self.cfg["controller_port"])}
        try:
            out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True,
                                 creationflags=CREATE_NO_WINDOW, timeout=10).stdout.decode("mbcs", "ignore")
        except Exception:
            return
        for line in out.splitlines():
            parts = line.split()
            if len(parts) < 5 or parts[3].upper() != "LISTENING":
                continue
            try:
                if int(parts[1].rsplit(":", 1)[1]) not in ports:
                    continue
                pid = int(parts[4])
            except Exception:
                continue
            try:
                info = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                                      capture_output=True, timeout=8).stdout.decode("mbcs", "ignore")
            except Exception:
                continue
            if "mihomo" not in info.lower():
                self.log(f"端口被非内核进程占用: {info.strip()[:80]}")
                continue
            self.log(f"清理僵尸内核 PID {pid}")
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True,
                           creationflags=CREATE_NO_WINDOW, timeout=8)
            time.sleep(0.8)

    def _report_tun_leftover(self) -> None:
        """TUN 网卡还在、但没有任何内核在跑 → 可能是上次异常退出的残留，报出来。

        2026-12-14 实测（gvisor + auto-route + dns-hijack，强杀内核）：Wintun 网卡
        会随进程一起被系统回收，它带的路由一起消失，物理网卡 DNS 全程没被改动，
        强杀后 curl 直连正常。所以这里只报告不删除——删网卡属高危动作，交给人判断。
        """
        name = str(self.cfg.get("tun_device") or "PigHoushTun")
        try:
            out = subprocess.run(["netsh", "interface", "show", "interface"],
                                 capture_output=True, creationflags=CREATE_NO_WINDOW,
                                 timeout=8).stdout.decode("mbcs", "ignore")
        except Exception:                                     # noqa: BLE001
            return
        if name not in out:
            return
        self.log(
            f"[WARN] 发现 TUN 网卡「{name}」仍然存在，可能是上次内核异常退出的残留。"
            f"若网络不通，可在管理员命令行执行："
            f'netsh interface set interface "{name}" admin=disable'
        )
    def _close_log(self):
        if self._logfile:
            try:
                self._logfile.close()
            except Exception:
                pass
            self._logfile = None

    def is_running(self) -> bool:
        return bool(self.proc and self.proc.poll() is None)

    # ---------- 状态 ----------
    @property
    def api(self) -> Api:
        return Api(self.cfg["controller_port"], self.cfg.get("secret", ""))

    def version(self) -> str:
        try:
            return str(self.api.call("/version").get("version", ""))
        except Exception:
            return ""

    def connections(self):
        try:
            return self.api.call("/connections").get("connections") or []
        except Exception:
            return []

    # ---------- 运行态控制（对齐 FlClash 的基础项） ----------
    MODES = ("rule", "global", "direct")

    def get_mode(self) -> str:
        """当前出站模式：rule / global / direct。取不到返回空串。"""
        try:
            return str(self.api.call("/configs").get("mode", "") or "")
        except Exception:
            return ""

    def set_mode(self, mode: str) -> str:
        """只改 mode 字段（PATCH /configs），不触发整份配置重载。"""
        mode = mode if mode in self.MODES else "rule"
        self.api.call("/configs", "PATCH", {"mode": mode})
        return mode

    def set_log_level(self, level: str) -> str:
        """热改内核日志级别（PATCH /configs），不用重启内核。"""
        level = level if level in ("info", "debug", "warning", "error") else "info"
        self.api.call("/configs", "PATCH", {"log-level": level})
        return level

    def close_connection(self, conn_id: str) -> None:
        self.api.call(f"/connections/{conn_id}", "DELETE")

    def close_all_connections(self) -> None:
        self.api.call("/connections", "DELETE")

    def reload(self) -> None:
        """换配置并生效。

        这里走「重启内核」而不是 PUT /configs：内核热重载会同步等待所有 rule-provider
        重新拉取完毕（首次实测 75 s，走直连），体验不可接受；重启后进程 2 s 内起来，
        provider 在后台加载，而我们的白名单规则（PROCESS-NAME + 末尾 MATCH）不依赖
        provider，所以白名单改完立刻生效。
        """
        self.log("应用新配置（重启内核）…")
        self.stop()
        self.start()

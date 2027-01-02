"""内核封装：配置生成 + mihomo 子进程生命周期 + 外部控制 API。"""
import json
import os
import pathlib
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import yaml

CREATE_NO_WINDOW = 0x08000000
IS_WIN = os.name == "nt"

# macOS（权限模型 A）：内核由 root 守护（LaunchDaemon）持有，界面拿不到子进程句柄。
# 所以「在不在跑」改成 pid 文件 + 控制器端口判断，启停改成写控制文件。
DAEMON_PLIST = pathlib.Path("/Library/LaunchDaemons/com.pighoush.fly.core.plist")


def daemon_installed() -> bool:
    return (not IS_WIN) and DAEMON_PLIST.exists()


def _popen_kwargs() -> dict:
    """Windows 用 CREATE_NO_WINDOW 藏黑窗；POSIX 传 creationflags 会直接 ValueError，
    改用 start_new_session 让内核脱离当前终端会话。"""
    if IS_WIN:
        return {"creationflags": CREATE_NO_WINDOW}
    return {"start_new_session": True}


def _tcp_alive(port: int, host: str = "127.0.0.1", timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False

# 订阅会把套餐信息（剩余流量 / 到期时间 / 官网）也做成「节点」条目塞进 proxies，
# 它们有真实服务器、测速能过，于是会混进 url-test 参与排序、甚至被选中。
_INFO_NAME_RE = re.compile(r"剩余流量|距离下次重置|套餐到期|官网[:：]|到期时间|重置剩余")


def _is_info_proxy(name) -> bool:
    """订阅里的套餐信息行（不是可用节点）。"""
    return bool(_INFO_NAME_RE.search(str(name or "")))


def resolve_proxy_leaf(proxies: dict, name: str) -> str:
    """把策略组名沿 `now` 链解析到最终节点。

    mihomo 的 `/proxies` 里，Selector / URLTest 一类的组也有 `now`；直接显示
    组名会出现“当前出口：自动选择”，用户看不出到底走了哪个节点。这里只看
    `/proxies` 已返回的字典，不额外请求控制口；链断在未知节点或成环时停在
    当前项，避免死循环。
    """
    cur = str(name or "").strip()
    seen: set[str] = set()
    while cur and cur not in seen and len(seen) < 32:
        seen.add(cur)
        entry = proxies.get(cur) or {}
        nxt = str(entry.get("now") or "").strip() if isinstance(entry, dict) else ""
        if not nxt or nxt == cur or nxt in seen:
            break
        cur = nxt
    return cur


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
    # Windows：strict = 只在遇到 PROCESS-NAME 规则时才查进程。always 是每条连接都查一次，
    # 本机豆包单日四千多条连接，白花这份开销，而规则结果完全一样。
    # macOS：实测 mixed-port 入站也能拿到进程名（darwin 上用 libproc 反查 socket→pid），
    # 单次不到 1ms，所以直接 always——连接页的「进程」列与按进程汇总才有数据可用。
    sub["find-process-mode"] = "strict" if IS_WIN else "always"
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
            "auto-route": True,
            "auto-detect-interface": True,
            "dns-hijack": ["any:53"],
            # 9000 只是内核默认的"越大越好"，真实链路是 1500，大包要靠 PMTUD 收敛，
            # IPv6 路径上收敛不好就会偶发卡住几秒。
            "mtu": 1500,
        })
        # device 名字只有 Windows（Wintun）需要；macOS 的 utun 由内核自建，名字由系统分配
        if IS_WIN:
            tun["device"] = str(cfg.get("tun_device") or "PigHoushTun")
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
        self._daemon = False      # True = 内核由 macOS 的 root 守护持有，本进程没有句柄

    # ---------- 生命周期 ----------
    def _control_path(self) -> pathlib.Path:
        return pathlib.Path(self.cfg["_root"]) / "runtime" / "control" / "core-wanted"

    def _write_control(self, flag: str) -> None:
        """给 macOS 的 root 守护下指令：run / off。界面本身不需要任何权限。"""
        p = self._control_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("run" if flag == "run" else "off", encoding="utf-8")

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

        # 顺手清掉抢端口的僵尸内核
        if self.cfg.get("tun"):
            if IS_WIN:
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
            else:
                # macOS：TUN 要 root，界面永远不带 root 跑，权限只能由内核守护承担
                if not daemon_installed():
                    raise RuntimeError(
                        "TUN 需要内核守护（root 权限）。请先执行一次：\n"
                        "  sudo ~/PigHoush/tools/fly/install-core-daemon.sh\n"
                        "装完再启用 TUN；只想用 HTTP 代理请先关掉 TUN。"
                    )
                self._report_tun_leftover()

        # macOS 且已装守护：内核由 root 守护持有，这里只发指令，不自己 spawn
        if daemon_installed():
            self._daemon = True
            self.log("内核由 root 守护托管，发出启动指令…")
            self._write_control("run")
            api = Api(self.cfg["controller_port"], self.cfg.get("secret", ""))
            deadline = time.time() + 20
            while time.time() < deadline:
                if api.alive():
                    try:
                        proxies = api.call("/proxies").get("proxies") or {}
                        if len(proxies) > 2:
                            self.log(f"内核就绪（守护托管），{len(proxies)} 个条目，控制器端口 "
                                     + str(self.cfg["controller_port"]))
                            return
                    except Exception:
                        pass
                time.sleep(0.4)
            self._write_control("off")
            raise RuntimeError(
                "守护没有在 20s 内把内核拉起来，详见 runtime/logs/core-*.log 与 "
                "/Library/Logs/PigHoushFly-daemon.log"
            )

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
                **_popen_kwargs(),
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
                    f"内核启动即退出（code={self.proc.returncode}），详见 {log_path}"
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
        self.stop("启动超时，回收半启动的内核")
        raise RuntimeError("内核启动超时（30s 内未装完 proxies），已停止内核")

    def system_proxy_is_ours(self) -> tuple[bool, str]:
        """系统代理当前是否指向本程序端口。返回 (是否我们, 当前 server 串)。"""
        try:
            import winproxy
        except Exception:                                     # noqa: BLE001
            return False, ""
        try:
            st = winproxy.read() or {}
        except Exception as e:                                # noqa: BLE001
            self.log(f"[WARN] 读系统代理失败：{e}")
            return False, ""
        if not st.get("ProxyEnable"):
            return False, ""
        server = str(st.get("ProxyServer") or "")
        own = str(int(self.cfg["port"]))
        try:
            for host, port in winproxy.parse_proxy(server):
                if winproxy.is_loopback(host) and str(port) == own:
                    return True, server
            return False, server
        except Exception:                                     # noqa: BLE001
            return own in server, server

    def _release_system_proxy(self) -> None:
        """停内核前先把系统代理摘掉。

        2026-12-29 实测事故：内核被停止、系统代理开关仍指向 127.0.0.1:7899，
        端口已无人监听 → 整机所有读系统代理的程序（Safari、豆包等）把请求
        送去空端口，表现为「整台上不了网」，且没有任何界面提示。
        只要代理是指向我们自己的端口，就先关掉；指向别人的代理不动。
        """
        try:
            import winproxy
        except Exception:                                     # noqa: BLE001
            return
        ours, server = self.system_proxy_is_ours()
        if not ours:
            if server:
                self.log(f"系统代理指向别处（{server}），不擅自关闭")
            return
        try:
            winproxy.disable()
            self.log("已先还原系统代理（HTTP/HTTPS 代理已关闭），再停内核")
        except Exception as e:                                # noqa: BLE001
            self.log(f"[WARN] 还原系统代理失败：{e}；如断网请手动点「还原系统代理」")

    def stop(self, reason: str = "") -> None:
        # 谁让它停的：2026-12-29 出过一次「内核莫名其妙没了、找不到调用者」，
        # 现在每个入口都把来源写进日志，下次一眼能看出是按钮、重载还是退出。
        self.log(f"停止内核（来源：{reason or '未标注'}）")
        self._release_system_proxy()
        # macOS + 守护托管：本进程没有句柄，只能写「停止」让守护收尾
        if (not IS_WIN) and self.proc is None and daemon_installed():
            self._write_control("off")
            deadline = time.time() + 10
            while time.time() < deadline:
                if not _tcp_alive(self.cfg["controller_port"]):
                    self.log("内核已停止（守护托管）")
                    return
                time.sleep(0.4)
            self.log("[WARN] 已发出停止指令，但控制器端口仍在监听；守护最迟 3s 内会完成收尾")
            return

        proc = self.proc
        self.proc = None
        if not proc:
            if not IS_WIN:
                # 没有句柄但端口上确实有内核（上个进程遗留、或被界面「接管」的那种），
                # 只按端口+进程名校验后收掉，避免界面上点了停止却什么都没发生。
                if _tcp_alive(self.cfg["controller_port"]):
                    self.log("检测到无句柄的内核，按端口回收…")
                    self._kill_port_hogs()
                    self.log("内核已停止")
                else:
                    self._close_log()
                return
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
            if IS_WIN:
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
        if not IS_WIN:
            # macOS 没有 netstat -ano / tasklist，用 lsof 找 pid、ps 核身份，绝不误杀非内核进程
            for port in sorted(ports):
                try:
                    out = subprocess.run(
                        ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
                        capture_output=True, text=True, timeout=10,
                    ).stdout
                except Exception:
                    continue
                for raw in out.split():
                    try:
                        pid = int(raw)
                    except ValueError:
                        continue
                    try:
                        comm = subprocess.run(["ps", "-p", str(pid), "-o", "comm="],
                                              capture_output=True, text=True,
                                              timeout=8).stdout.strip()
                    except Exception:
                        continue
                    if "mihomo" not in comm.lower():
                        self.log(f"端口 {port} 被非内核进程占用：{comm or pid}")
                        continue
                    self.log(f"清理僵尸内核 PID {pid}")
                    try:
                        os.kill(pid, signal.SIGKILL)
                    except Exception:
                        pass
                    time.sleep(0.6)
            return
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
        if not IS_WIN:
            # macOS：utun 由内核自建、随内核退出自动消失，没有「残留网卡要手动删」这回事
            try:
                out = subprocess.run(["ifconfig", "-l"], capture_output=True,
                                     text=True, timeout=8).stdout
            except Exception:                                 # noqa: BLE001
                return
            utuns = [n for n in out.split() if n.startswith("utun")]
            if utuns:
                self.log(f"[提示] 系统现有 {len(utuns)} 个 utun 接口（{'、'.join(utuns[:4])}…）；"
                         "运行期内核会持有自己的那一个，退出即回收，无需手动清理。")
            return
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

    def tun_enabled(self):
        """问内核「TUN 到底开没开」，而不是照抄 config.json。

        2026-12-29：界面把 config.json 里的 tun=true 直接显示成「TUN 开」，
        而内核实际是上一份配置起出来的（tun.enable=false），状态失真。
        返回 True/False；内核不可达时返回 None（调用方自行降级显示）。
        """
        try:
            api = Api(self.cfg["controller_port"], self.cfg.get("secret", ""))
            data = api.call("/configs", timeout=2.0) or {}
        except Exception:                                     # noqa: BLE001
            return None
        tun = data.get("tun")
        if isinstance(tun, dict):
            return bool(tun.get("enable"))
        if isinstance(tun, bool):
            return tun
        return None

    def is_running(self) -> bool:
        if IS_WIN:
            return bool(self.proc and self.proc.poll() is None)
        if self.proc is not None:
            return self.proc.poll() is None
        # macOS 守护托管：先看守护写的 pid 文件，文件还没写出时退回探控制器端口
        pidf = pathlib.Path(self.cfg["_root"]) / "runtime" / "control" / "core.pid"
        try:
            pid = int(pidf.read_text(encoding="utf-8").strip())
            os.kill(pid, 0)
            return True
        except Exception:                                    # noqa: BLE001
            return _tcp_alive(self.cfg["controller_port"])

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

    # ---------- 运行态控制（对齐同类工具的基础项） ----------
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
        # 停内核会顺手摘掉系统代理（防止指向空端口），重启后要按原样装回去：
        # 否则「应用新配置」一按，内核是起来了，但系统代理已经悄悄关掉。
        was_ours = self.system_proxy_is_ours()[0]
        self.stop("应用新配置（重启内核）")
        self.start()
        if was_ours:
            try:
                import winproxy
                winproxy.enable(f"127.0.0.1:{int(self.cfg['port'])}")
                self.log("重启完成，系统代理已恢复")
            except Exception as e:                            # noqa: BLE001
                self.log(f"[WARN] 重启后恢复系统代理失败：{e}；请手动点「设为系统代理」")

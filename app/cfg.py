"""配置读写。端口等只落 config.json，支持环境变量覆盖。"""
import json
import os
import pathlib

VERSION = "0.11.0"  # 与 更新日志.md 顶部一致

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"

# 环境变量覆盖：只覆盖这几个运行期参数，写文件时不落回
ENV_MAP = (
    ("PIGPROXY_PORT", "port", int),
    ("PIGPROXY_CONTROLLER_PORT", "controller_port", int),
    ("PIGPROXY_POLICY", "policy", str),
    ("PIGPROXY_CORE", "core_path", str),
)

DEFAULTS = {
    "version": 1,
    "port": 7899,
    "controller_port": 9099,
    "secret": "",
    "core_path": "core\\mihomo.exe",
    "python": "runtime\\python\\pythonw.exe",
    "subscription_url": "",
    "subscription_label": "",
    "subscription_file": "profiles\\subscription.yaml",
    "policy": "whitelist",
    "proxy_group": "节点选择",
    "whitelist": ["quark.exe", "Doubao.exe"],
    "keep_reject_rules": True,
    "default_action": "DIRECT",
    # TUN 入站：只有它开着，PROCESS-NAME 白名单才拿得到进程名（mixed-port 入站拿不到）
    "tun": False,
    "tun_device": "PigHoushTun",
    "autostart": False,
    "theme": "dark",          # dark / light，顶栏「换成浅色皮肤」按钮切换
    "mode": "rule",           # 出站模式：rule / global / direct（重启内核后沿用）
    "run_at_login": "none",   # 开机自启方式："none" / "run"（HKCU Run，普通权限）/ "task"（计划任务，最高权限带 TUN）
    "auto_update_hours": 0,   # 订阅自动更新间隔（小时），0 = 关闭
    "log_follow": False,      # 日志页「跟随内核日志」：每 2 秒把 core-*.log 的增量追加进来
    "auto_test_min": 0,       # 节点页定时测速（分钟），0 = 关闭
    "system_proxy_on_exit": "restore",
    "start_min": False,       # 启动时直接缩到托盘，不弹窗口（开机自启场景用）
    "check_update_on_start": True,   # 启动后后台查一次 GitHub 最新 Release（只在界面提示，不自动安装）
    "test_url": "http://www.gstatic.com/generate_204",   # 节点测速地址，机场对默认地址不通时可换
    "log_level": "info",      # 内核日志级别：info / debug / warning / error
    # —— 新交互（v0.10 阶段 1+2）——
    "favorite_nodes": [],     # 收藏的节点名（节点页 ★ / 出口快切顶部）
    "recent_nodes": [],       # 最近用过的节点名（出口快切「最近使用」，最多 8 个）
    "sidebar_collapsed": False,   # 侧栏手动收起（Ctrl+B）；宽 < 1040 时自动收起，与它无关
    # —— 进程内分流（0.7.0）——
    # 开：白名单进程访问下面这些国内域名走直连，其余目的地照常走代理。
    # 关：回到老行为（白名单进程所有流量都走代理）。
    "split_domestic": True,
    # 走直连的国内域名（DOMAIN-SUFFIX，不带前导点）。豆包/夸克的国内服务与手机端同步都在这里。
    "domestic_domains": [],
    # —— 白名单进程的 UDP 与国内 IP（0.7.7）——
    # 开：白名单进程的 UDP（QUIC / STUN / NTP）一律直连，落到国内 IP 的连接也直连。
    # 原因：节点的 UDP 转发不稳，实时通道（权限确认、语音、同步）一断就是「点了没反应」；
    # NTP 走节点还会把本机时钟带偏。TCP 的境外流量不受影响，照常走节点。
    "udp_direct": True,
    "geoip_direct": True,
    # 广告规则会连坐白名单进程自己的统计/短链域名（实测豆包在 dig.bdurl.net 上重试十万次），
    # 这里列出的域名先放行直连，再做拦截。留空则由 DEFAULT_REJECT_EXCEPTIONS 兜底。
    "reject_exceptions": [],
    # —— 常用外网直通（0.7.5）——
    # 开：下面这些域名不管是谁在访问（git / pip / npm / 浏览器 / 命令行）都走节点。
    # 关：回到「只有白名单进程走代理」，其它程序碰到被墙域名就是直连失败。
    "foreign_passthrough": True,
    # 走节点的外网域名（DOMAIN-SUFFIX，不带前导点）。留空则用内置默认表。
    "foreign_domains": [],
}

# —— 平台差异（2026-12-29 macOS 移植）——
# Windows 的默认值是 exe + 反斜杠；macOS 的内核没有后缀、运行时是 POSIX 路径。
# 不能只靠 path_of 的分隔符替换：它只把 "/" 换成 os.sep，反斜杠在 mac 上不会变，
# 于是 "core\\mihomo.exe" 会被当成一个名字里带反斜杠的文件，永远找不到。
IS_WIN = os.name == "nt"
if not IS_WIN:
    DEFAULTS.update({
        "core_path": "core/mihomo",
        "python": "runtime/python/bin/python3",
        "subscription_file": "profiles/subscription.yaml",
    })


# 进程内分流用的国内域名默认表：豆包（字节系）+ 夸克（阿里系）。
# 只放「走代理会出问题」的国内服务域名；用户可在 config.json 的 domestic_domains 里覆盖。
DEFAULT_DOMESTIC_DOMAINS = [
    # —— 豆包 / 字节系 ——
    "doubao.com", "doubao.cn", "bytedance.com", "bytedance.net", "byted.org",
    "byteimg.com", "bytednsdoc.com", "bytetos.com", "byted-static.com",
    "volces.com", "volccdn.com", "zijieapi.com", "snssdk.com",
    "pstatp.com", "toutiao.com", "ixigua.com", "bytegoofy.com",
    "ibytedapm.com", "bytecdntp.com", "bytecdn.cn", "feishu.cn", "larkoffice.com",
    # 0.7.6 实测补：豆包真实连接里被甩到香港节点的抖音系域名
    "douyin.com", "bytedancevod.com", "bytedanceapi.com", "bytetcc.com",
    # —— 夸克 / UC ——
    "quark.cn", "myquark.cn", "uc.cn", "ucweb.com", "alipan.com",
    # —— 通用国内基础服务（登录/推送/统计，走代理必出问题）——
    "weixin.qq.com", "qq.com", "gtimg.cn", "qpic.cn", "myqcloud.com",
    "aliyun.com", "aliyuncs.com", "alicdn.com", "alidns.com",
    "taobao.com", "tmall.com", "youku.com",
    "bdstatic.com", "baidu.com",
    # 华为设备连通性探测（被甩到节点会把「有没有网」判错）
    "hicloud.com",
]


# 常用外网直通默认表：开发工具链 + 日常必用的一批境外站点。
# 只放「国内直连一定打不开、且不该被进程白名单卡住」的域名；
# 用户可在界面上「编辑域名…」改，也可在 config.json 的 foreign_domains 里覆盖。
DEFAULT_FOREIGN_DOMAINS = [
    # —— GitHub / Git ——
    "github.com", "githubusercontent.com", "githubassets.com", "github.io",
    "ghcr.io", "github.dev", "gitlab.com", "bitbucket.org",
    # —— pip ——
    "pypi.org", "pythonhosted.org", "python.org",
    # —— npm / node ——
    "npmjs.org", "npmjs.com", "nodejs.org", "yarnpkg.com", "pnpm.io",
    # —— 模型 / 容器 / 常用下载 ——
    "huggingface.co", "hf.co", "docker.io", "registry-1.docker.io",
    "crates.io", "golang.org", "proxy.golang.org",
]

# 广告/统计规则误伤白名单进程时，先放行的域名。
# bdurl.net 是字节的短链统计域，被订阅的 category-ads-all 拦掉之后，
# 豆包会在它上面无限重试（实测一天十万次），连接池与启动都被拖慢。
DEFAULT_REJECT_EXCEPTIONS = ["bdurl.net"]


_TYPES = {
    "port": int,
    "controller_port": int,
    "auto_update_hours": int,
    "auto_test_min": int,
    "tun": bool,
    "log_follow": bool,
    "theme": str,
    "mode": str,
    "policy": str,
    "run_at_login": str,
    "system_proxy_on_exit": str,
    "start_min": bool,
    "check_update_on_start": bool,
    "test_url": str,
    "log_level": str,
    "sidebar_collapsed": bool,
    "split_domestic": bool,
    "foreign_passthrough": bool,
    "udp_direct": bool,
    "geoip_direct": bool,
}

_PORT_RANGE = {"port", "controller_port"}


def _coerce(key: str, value):
    """手改 config.json 写错类型时收敛回默认值，别让界面构造阶段直接崩。"""
    caster = _TYPES.get(key)
    if caster is None:
        return value
    if caster is bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        return str(value).strip().lower() in ("1", "true", "yes", "on")
    if caster is int:
        try:
            num = int(value)
        except (TypeError, ValueError):
            return DEFAULTS.get(key)
        if key in _PORT_RANGE and not (1 <= num <= 65535):
            return DEFAULTS.get(key)
        return num
    return str(value)


def load() -> dict:
    data = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        try:
            for k, v in json.loads(CONFIG_PATH.read_text(encoding="utf-8")).items():
                data[k] = _coerce(k, v)
        except Exception:
            pass
    for env_key, field, caster in ENV_MAP:
        raw = os.environ.get(env_key)
        if raw:
            try:
                data[field] = caster(raw)
            except Exception:
                pass
    data["_root"] = str(ROOT)
    # 进程内分流的域名表：config.json 留空就用内置默认表，
    # 这样老配置不用手加字段也能拿到「国内域名直连」。
    if not data.get("domestic_domains"):
        data["domestic_domains"] = list(DEFAULT_DOMESTIC_DOMAINS)
    if not data.get("foreign_domains"):
        data["foreign_domains"] = list(DEFAULT_FOREIGN_DOMAINS)
    if not data.get("reject_exceptions"):
        data["reject_exceptions"] = list(DEFAULT_REJECT_EXCEPTIONS)
    for _list_key in ("favorite_nodes", "recent_nodes"):
        _v = data.get(_list_key)
        if not isinstance(_v, list):
            _v = []
        data[_list_key] = [str(x) for x in _v if isinstance(x, str)][:64]
    return data


def save(data: dict) -> None:
    clean = {k: v for k, v in data.items() if not k.startswith("_")}
    CONFIG_PATH.write_text(
        json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def path_of(data: dict, rel_key: str) -> pathlib.Path:
    return ROOT / str(data.get(rel_key, "")).replace("/", os.sep)

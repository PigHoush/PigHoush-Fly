"""配置读写。端口等只落 config.json，支持环境变量覆盖。"""
import json
import os
import pathlib

VERSION = "0.6.12"  # 与 更新日志.md 顶部一致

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
    "test_url": "http://www.gstatic.com/generate_204",   # 节点测速地址，机场对默认地址不通时可换
    "log_level": "info",      # 内核日志级别：info / debug / warning / error
}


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
    "test_url": str,
    "log_level": str,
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
    return data


def save(data: dict) -> None:
    clean = {k: v for k, v in data.items() if not k.startswith("_")}
    CONFIG_PATH.write_text(
        json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def path_of(data: dict, rel_key: str) -> pathlib.Path:
    return ROOT / str(data.get(rel_key, "")).replace("/", os.sep)

"""系统代理（WinINET）读写与还原。只在用户显式点按钮时改动，退出默认还原。"""
import ctypes
import json
import pathlib
import winreg

KEY = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
INTERNET_OPTION_SETTINGS_CHANGED = 39


def _settings_changed():
    try:
        ctypes.windll.wininet.InternetSetOptionW(0, INTERNET_OPTION_SETTINGS_CHANGED, 0, 0)
        ctypes.windll.wininet.InternetSetOptionW(0, 37, 0, 0)  # REFRESH
    except Exception:
        pass


def is_admin() -> bool:
    """TUN 模式的硬前提：创建虚拟网卡与改路由表都必须提权。"""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def read() -> dict:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k:
        out = {}
        for name in ("ProxyEnable", "ProxyServer", "ProxyOverride"):
            try:
                out[name] = winreg.QueryValueEx(k, name)[0]
            except FileNotFoundError:
                out[name] = None
        return out


def snapshot(root: pathlib.Path) -> pathlib.Path:
    p = root / "runtime" / "system_proxy_backup.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(read(), ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def enable(server: str) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "ProxyEnable", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "ProxyServer", 0, winreg.REG_SZ, server)
    _settings_changed()


def disable() -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "ProxyEnable", 0, winreg.REG_DWORD, 0)
    _settings_changed()


def restore(root: pathlib.Path) -> str:
    p = root / "runtime" / "system_proxy_backup.json"
    if not p.exists():
        # 没有备份 = 本程序从没改过系统代理。此时不能去 disable()：
        # 那会把 FlClash 等其它软件设的系统代理一并关掉，退出后直接断网。
        return "没有备份：本程序没改过系统代理，保持原样"
    cfg = json.loads(p.read_text(encoding="utf-8"))
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "ProxyEnable", 0, winreg.REG_DWORD, int(cfg.get("ProxyEnable") or 0))
        srv = cfg.get("ProxyServer")
        if srv:
            winreg.SetValueEx(k, "ProxyServer", 0, winreg.REG_SZ, str(srv))
        ovr = cfg.get("ProxyOverride")
        if ovr:
            winreg.SetValueEx(k, "ProxyOverride", 0, winreg.REG_SZ, str(ovr))
    _settings_changed()
    p.unlink(missing_ok=True)
    return "已还原到启动前的系统代理设置"

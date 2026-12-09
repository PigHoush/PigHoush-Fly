"""开机自启（HKCU\\...\\Run），不碰注册表其它位置。

只在用户自己的 Run 键下写一条值，卸载/关闭就是把这条值删掉，不留痕迹。
注意：这条自启是**普通权限**启动，TUN 模式仍需手动以管理员运行（建虚拟网卡要提权）。
"""
import sys
import winreg

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "PigHoushFly"


def command(root, python) -> str:
    return f'"{python}" "{root}\\app\\main.pyw"'


def is_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            val, _ = winreg.QueryValueEx(k, VALUE_NAME)
            return bool(val)
    except FileNotFoundError:
        return False
    except OSError:
        return False


def enable(root, python) -> str:
    cmd = command(root, python)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
        winreg.SetValueEx(k, VALUE_NAME, 0, winreg.REG_SZ, cmd)
    return cmd


def disable() -> bool:
    """删掉自启值；不在就返回 False（不算错误）。"""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, VALUE_NAME)
            return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def current_python(cfg: dict, root) -> str:
    """优先用工程自带的 runtime pythonw（不弹黑窗），没有就退回当前解释器。"""
    from pathlib import Path

    cand = Path(root) / str(cfg.get("python") or "runtime\\python\\pythonw.exe")
    if cand.exists():
        return str(cand)
    return sys.executable

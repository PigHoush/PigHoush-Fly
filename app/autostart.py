"""开机自启：两种模式二选一，只动自己的那一条，不碰注册表其它位置。

1) run  —— `HKCU\\...\\Run` 一条值，普通权限启动。TUN 起不来（建虚拟网卡要提权）。
2) task —— 计划任务 `PigHoushFly`，ONLOGON + HighestAvailable。开机即是管理员，
           TUN 能直接建起来，代价是创建任务本身要管理员权限（一次性）。

切换模式时先把另一种卸载掉，不留残余；`set_mode` 在新建失败时不动旧状态。
"""
import pathlib
import subprocess
import sys
import tempfile
import winreg
from xml.sax.saxutils import escape

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "PigHoushFly"
TASK_NAME = "PigHoushFly"
CREATE_NO_WINDOW = 0x08000000

MODES = ("none", "run", "task")
MODE_LABEL = {"none": "关闭", "run": "普通（不带 TUN）", "task": "计划任务（带 TUN）"}


def command(root, python) -> str:
    return f'"{python}" "{root}\\app\\main.pyw"'


# ---------- 普通权限：HKCU Run ----------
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


# ---------- 最高权限：计划任务 ----------
_TASK_XML = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>PigHoush Fly 开机自启（最高权限，TUN 可用）</Description>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger><Enabled>true</Enabled></LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author"><RunLevel>HighestAvailable</RunLevel></Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{exe}</Command>
      <Arguments>"{script}"</Arguments>
    </Exec>
  </Actions>
</Task>
"""


def _schtasks(args, timeout=25):
    return subprocess.run(
        ["schtasks", *args],
        capture_output=True,
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )


def task_exists(timeout=6):
    """探测任务是否存在。超时给短值：窗口启动时会调一次，schtasks 卡住不能拖住界面。"""
    try:
        return _schtasks(["/Query", "/TN", TASK_NAME], timeout=timeout).returncode == 0
    except Exception:
        return False


def enable_task(root, python) -> str:
    """用 XML 建任务：ONLOGON + HighestAvailable。

    走 /XML 而不是 /TR，绕开 schtasks 对含空格路径的引号转义坑。
    创建 HighestAvailable 任务需要管理员，失败时把 schtasks 原话带出去。
    """
    exe = str(python)
    script = str(pathlib.Path(root) / "app" / "main.pyw")
    xml = _TASK_XML.format(exe=escape(exe), script=escape(script))
    tmp = pathlib.Path(tempfile.gettempdir()) / "pighoush_fly_task.xml"
    tmp.write_text(xml, encoding="utf-16")
    r = _schtasks(["/Create", "/TN", TASK_NAME, "/XML", str(tmp), "/F"])
    if r.returncode != 0:
        msg = (r.stderr or b"").decode("mbcs", "ignore").strip() or \
              (r.stdout or b"").decode("mbcs", "ignore").strip()
        raise RuntimeError(
            "创建计划任务失败（这一步需要管理员权限，请先用管理员身份运行一次 PigHoush Fly.exe）：\n"
            + (msg[:300] or f"schtasks exit {r.returncode}")
        )
    return f'计划任务 {TASK_NAME} · "{exe}" "{script}"'


def disable_task() -> bool:
    try:
        return _schtasks(["/Delete", "/TN", TASK_NAME, "/F"]).returncode == 0
    except Exception:
        return False


# ---------- 统一的模式读写 ----------
def mode() -> str:
    if task_exists():
        return "task"
    if is_enabled():
        return "run"
    return "none"


def set_mode(target: str, root, python) -> str:
    """切换自启模式。新方式建成功之后才拆旧的，失败时不动现状。"""
    target = target if target in MODES else "none"
    if target == "task":
        msg = enable_task(root, python)
        disable()                      # 计划任务就位后再删 Run 键，避免两头空
        return "开机自启已开（计划任务，最高权限，开机即带 TUN）：" + msg
    if target == "run":
        msg = enable(root, python)
        disable_task()
        return "开机自启已开（普通权限）：" + msg
    disable_task()
    disable()
    return "开机自启已关"


def current_python(cfg: dict, root) -> str:
    """优先用工程自带的 runtime pythonw（不弹黑窗），没有就退回当前解释器。"""
    cand = pathlib.Path(root) / str(cfg.get("python") or "runtime\\python\\pythonw.exe")
    if cand.exists():
        return str(cand)
    return sys.executable
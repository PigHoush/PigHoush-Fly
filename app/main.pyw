"""PigHoush Fly 入口（无控制台窗口，原名 PigHoush Proxy）。

支持：
  --version        打印版本后退出（pythonw 下没有 stdout，改写 runtime\\version.txt）
  --selftest       不建窗口，只查依赖与文件（结果同时写 runtime\\selftest.txt）
  --already-running 由 PigHoush Fly.exe 在检测到已有实例时调用，只弹提示后退出

单实例：GUI 启动前用命名互斥量占位。已有实例在跑时提示后退出，
避免重复双击拉起第二套托盘图标、第二份内核探活和端口抢占。
"""
import ctypes
import pathlib
import sys
from ctypes import wintypes

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import cfg as C  # noqa: E402

# Local\ 作用域 = 当前登录会话；提权与非提权实例在同一会话里能互相看见。
# 句柄存成模块级变量，活到进程结束，由系统在退出时自动释放。
_MUTEX_NAME = "Local\\PigHoushFly-SingleInstance"
_ERROR_ACCESS_DENIED = 5
_ERROR_ALREADY_EXISTS = 183
_mutex_handle = None


def _acquire_single_instance() -> bool:
    """占位成功返回 True；已有实例在跑返回 False；互斥量本身出问题时不阻断启动。"""
    global _mutex_handle
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        k32.CreateMutexW.restype = wintypes.HANDLE
        handle = k32.CreateMutexW(None, False, _MUTEX_NAME)
        err = ctypes.get_last_error()
        if not handle:
            # ACCESS_DENIED：已有一个更高完整性级别（提权）的实例持有同名互斥量。
            return err != _ERROR_ACCESS_DENIED
        if err == _ERROR_ALREADY_EXISTS:
            k32.CloseHandle(handle)
            return False
        _mutex_handle = handle
        return True
    except Exception:                                        # noqa: BLE001
        return True


def _warn_already_running() -> None:
    """已有实例：弹一句提示。这里刻意不重试、不强行结束旧进程。"""
    try:
        ctypes.windll.user32.MessageBoxW(
            None,
            "PigHoush Fly 已经在运行。\n\n"
            "请在任务栏右下角的托盘图标里打开它，不要重复启动。\n"
            "重复启动会抢同一个端口和同一份内核进程。",
            "PigHoush Fly",
            0x00000040,                                      # MB_ICONINFORMATION
        )
    except Exception:                                        # noqa: BLE001
        pass


def _emit(text: str) -> None:
    """pythonw.exe 下 sys.stdout 是 None，直接 print 会抛 AttributeError，
    静默退出且看不到版本号。没有控制台就落到 runtime\\version.txt。"""
    if sys.stdout is not None:
        print(text)
        return
    try:
        out = pathlib.Path(C.ROOT) / "runtime" / "version.txt"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
    except Exception:                                        # noqa: BLE001
        pass


if __name__ == "__main__":
    args = [a.lower() for a in sys.argv[1:]]
    if "--already-running" in args:
        _warn_already_running()
        sys.exit(0)
    if "--version" in args:
        _emit(f"PigHoush Fly {C.VERSION}")
        sys.exit(0)
    if "--selftest" in args:
        import selftest  # noqa: E402
        sys.exit(selftest.run())

    if not _acquire_single_instance():
        _warn_already_running()
        sys.exit(0)

    from ui import main  # noqa: E402
    sys.exit(main())
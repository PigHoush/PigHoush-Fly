"""开机自启（macOS）：LaunchAgent + launchctl。

对外接口与 Windows 版（autostart_win.py）一一对应，ui.py 不用改。

和 Windows 的三档相比，macOS 这里只有一件事可做——往
`~/Library/LaunchAgents/com.pighoush.fly.gui.plist` 写一个用户级 LaunchAgent。
原因：界面进程永远不进 root（Qt 要用户会话），所以「带 TUN 的管理员自启」
在 macOS 上不是界面的事，而是 root 内核守护（com.pighoush.fly.core，
RunAtLoad + KeepAlive）的事。因此：
- `run`   = 登录时起界面（内核按需由守护拉起，或 TUN 关闭时由界面自己 spawn）
- `task`  = 同上 + 要求内核守护已安装；守护没装就提示先装，不自作主张
"""
from __future__ import annotations

import os
import pathlib
import re
import subprocess
import sys

LABEL = "com.pighoush.fly.gui"
CORE_LABEL = "com.pighoush.fly.core"
PLIST = pathlib.Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
CORE_PLIST = pathlib.Path("/Library/LaunchDaemons") / f"{CORE_LABEL}.plist"

MODES = ("none", "run", "task")
MODE_LABEL = {
    "none": "关闭",
    "run": "登录时启动（用户态）",
    "task": "登录时启动（带 TUN，需内核守护）",
}


def _uid() -> int:
    return os.getuid()


def _run(args, timeout=20):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)


_XML_ESCAPE = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}


def _esc(s: str) -> str:
    return "".join(_XML_ESCAPE.get(ch, ch) for ch in str(s))


def command(root, python) -> str:
    return f'"{python}" "{pathlib.Path(root) / "app" / "main.pyw"}"'


def _plist_text(root, python) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>{LABEL}</string>
    <key>ProgramArguments</key>
    <array>
        <string>{_esc(python)}</string>
        <string>{_esc(pathlib.Path(root) / "app" / "main.pyw")}</string>
    </array>
    <key>WorkingDirectory</key><string>{_esc(root)}</string>
    <key>RunAtLoad</key><true/>
    <key>KeepAlive</key><false/>
    <key>LimitLoadToSessionType</key><string>Aqua</string>
    <key>ProcessType</key><string>Interactive</string>
</dict>
</plist>
"""


# ---------- LaunchAgent 读写 ----------
def is_enabled() -> bool:
    return PLIST.exists()


def enable(root, python) -> str:
    """写 LaunchAgent 并 bootstrap 到当前用户会话；失败把 launchctl 原话带出去。"""
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    PLIST.write_text(_plist_text(root, python), encoding="utf-8")
    _run(["launchctl", "bootout", f"gui/{_uid()}/{LABEL}"])   # 可能本来不在，忽略返回值
    r = _run(["launchctl", "bootstrap", f"gui/{_uid()}", str(PLIST)])
    if r.returncode != 0:
        # 已加载时 bootstrap 会报 37 / "already bootstrapped"；不算失败
        if not re.search(r"already|37", (r.stderr or "") + (r.stdout or ""), re.I):
            raise RuntimeError(
                "加载 LaunchAgent 失败：\n"
                + ((r.stderr or r.stdout or "").strip()[:300] or f"launchctl exit {r.returncode}")
            )
    return f'LaunchAgent {LABEL} · "{python}" "{pathlib.Path(root) / "app" / "main.pyw"}"'


def disable() -> bool:
    """卸载并删掉 plist；本来就没有则返回 False（不算错误）。"""
    had = PLIST.exists()
    if had:
        _run(["launchctl", "bootout", f"gui/{_uid()}/{LABEL}"])
        PLIST.unlink(missing_ok=True)
    return had


# ---------- 内核守护（root LaunchDaemon）探测 ----------
def task_exists(timeout=6) -> bool:
    """接口名沿用 Windows 版，语义在 macOS 上是「内核守护是否已安装」。"""
    if not CORE_PLIST.exists():
        return False
    try:
        r = _run(["launchctl", "print", f"system/{CORE_LABEL}"], timeout=timeout)
        return r.returncode == 0
    except Exception:                                         # noqa: BLE001
        return False


def enable_task(root, python) -> str:
    if not CORE_PLIST.exists():
        raise RuntimeError(
            "「带 TUN 的自启」在 macOS 上靠 root 内核守护实现，界面本身不提权。\n"
            "请先执行一次：\n"
            "  sudo ~/PigHoush/tools/fly/install-core-daemon.sh"
        )
    return enable(root, python)


def disable_task() -> bool:
    """这里是「不额外做卸载」：守护属于系统级安装，不随界面自启开关一起拆。"""
    return False


# ---------- 统一的模式读写 ----------
def mode() -> str:
    if not PLIST.exists():
        return "none"
    return "task" if CORE_PLIST.exists() else "run"


def set_mode(target: str, root, python) -> str:
    target = target if target in MODES else "none"
    if target == "none":
        disable()
        return "开机自启已关"
    if target == "task":
        msg = enable_task(root, python)
        return "开机自启已开（登录时的界面 + 内核守护自启，TUN 可用）：" + msg
    msg = enable(root, python)
    return "开机自启已开（登录时启动界面）：" + msg


def current_python(cfg: dict, root) -> str:
    """用工程自带的 runtime python（可搬迁、不吃系统解释器）。"""
    cand = pathlib.Path(root) / str(cfg.get("python") or "runtime/python/bin/python3")
    if cand.exists():
        return str(cand)
    return sys.executable

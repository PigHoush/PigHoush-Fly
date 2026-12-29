"""开机自启：按平台分派。

- Windows：HKCU Run / schtasks（autostart_win.py，原实现原样保留）
- macOS：LaunchAgent + launchctl（autostart_mac.py）

对外接口名保持一致，ui.py 不需要区分平台。
"""
from __future__ import annotations

import os

_IS_WIN = os.name == "nt"

if _IS_WIN:                                                    # pragma: no cover
    from autostart_win import (                                # noqa: F401
        MODE_LABEL,
        MODES,
        TASK_NAME,
        VALUE_NAME,
        command,
        current_python,
        disable,
        disable_task,
        enable,
        enable_task,
        is_enabled,
        mode,
        set_mode,
        task_exists,
    )
else:                                                          # pragma: no cover
    from autostart_mac import (                                # noqa: F401
        CORE_LABEL,
        CORE_PLIST,
        LABEL,
        MODE_LABEL,
        MODES,
        PLIST,
        command,
        current_python,
        disable,
        disable_task,
        enable,
        enable_task,
        is_enabled,
        mode,
        set_mode,
        task_exists,
    )

__all__ = [
    "MODE_LABEL", "MODES", "command", "current_python", "disable", "disable_task",
    "enable", "enable_task", "is_enabled", "mode", "set_mode", "task_exists",
]

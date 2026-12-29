"""系统代理设置：按平台分派。

- Windows：注册表 WinINET（winproxy_win.py，原实现原样保留）
- macOS：networksetup / scutil（winproxy_mac.py）

对外接口名保持一致，ui.py 与 core.py 的调用点不需要区分平台。
"""
from __future__ import annotations

import os

_IS_WIN = os.name == "nt"

if _IS_WIN:                                                    # pragma: no cover
    from winproxy_win import (                                 # noqa: F401
        LOOPBACK,
        disable,
        enable,
        guard_stale,
        is_admin,
        is_loopback,
        parse_proxy,
        port_alive,
        read,
        restore,
        snapshot,
    )
else:                                                          # pragma: no cover
    from winproxy_mac import (                                 # noqa: F401
        LOOPBACK,
        active_service,
        disable,
        enable,
        guard_stale,
        is_admin,
        is_loopback,
        parse_proxy,
        port_alive,
        read,
        restore,
        services,
        snapshot,
    )

__all__ = [
    "LOOPBACK", "disable", "enable", "guard_stale", "is_admin", "is_loopback",
    "parse_proxy", "port_alive", "read", "restore", "snapshot",
]

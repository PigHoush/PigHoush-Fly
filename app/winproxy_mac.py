"""系统代理（macOS）：networksetup + scutil 读写、还原与残留自愈。

和 Windows 版（winproxy_win.py）对外接口完全一致，ui.py 不用改：
read / enable / disable / restore / snapshot / guard_stale / is_admin。

平台差异（都是实测踩出来的口径，不是照抄）：
- Windows 是注册表一个 ProxyEnable 开关管全局；macOS 是**按网络服务**设的，
  Wi-Fi 与 USB 网卡可能同时存在，所以要挑「当前默认路由那张网卡对应的服务」，
  否则会出现「设了但系统不走」。
- `networksetup -setwebproxy` 只改 HTTP，HTTPS 要单独 `-setsecurewebproxy`，
  两个状态也要各自 `-setwebproxystate on/off`。
- 读取用 `networksetup -getwebproxy`（带 Enabled/Server/Port），比 scutil 好解析；
  scutil --proxy 只用于旁证。
"""
from __future__ import annotations

import json
import pathlib
import re
import socket
import subprocess

LOOPBACK = ("127.0.0.1", "localhost", "::1")
_TIMEOUT = 10


def _run(args, timeout=_TIMEOUT) -> str:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout).stdout or ""


def is_admin() -> bool:
    """macOS 上界面永远不该是 root；这里保留接口，返回「当前是否 root」。"""
    import os
    try:
        return os.geteuid() == 0
    except Exception:                                         # noqa: BLE001
        return False


# ---------------- 网络服务定位 ----------------
def services() -> list[str]:
    """所有可用网络服务（跳过整行说明与带 * 的停用项）。"""
    out = _run(["networksetup", "-listallnetworkservices"])
    names = []
    for ln in out.splitlines()[1:]:
        s = ln.strip()
        if not s or s.startswith("An asterisk"):
            continue
        names.append(s.lstrip("*").strip())
    return names


def _primary_device() -> str:
    out = _run(["route", "-n", "get", "default"])
    for ln in out.splitlines():
        s = ln.strip()
        if s.lower().startswith("interface:"):
            return s.split(":", 1)[1].strip()
    return ""


def _service_for(device: str) -> str:
    """设备名（en0）→ 网络服务名（Wi-Fi）。"""
    out = _run(["networksetup", "-listnetworkserviceorder"])
    cur = ""
    for ln in out.splitlines():
        s = ln.strip()
        m = re.match(r"^\(\d+\)\s+(.+)$", s)
        if m:
            cur = m.group(1).strip()
            continue
        m2 = re.search(r"Device:\s*([^\)]+)", s)
        if m2 and cur and m2.group(1).strip() == device:
            return cur
    return ""


def active_service() -> str:
    """当前默认路由对应的服务；定位不到就取第一个可用服务。"""
    dev = _primary_device()
    if dev:
        svc = _service_for(dev)
        if svc:
            return svc
    all_svc = services()
    return all_svc[0] if all_svc else ""


# ---------------- 读写 ----------------
def _parse_getproxy(text: str) -> dict:
    out = {"Enabled": False, "Server": "", "Port": 0}
    for ln in text.splitlines():
        k, _, v = ln.partition(":")
        k, v = k.strip(), v.strip()
        if k == "Enabled":
            out["Enabled"] = v.lower() in ("yes", "on", "1")
        elif k == "Server":
            out["Server"] = v
        elif k == "Port":
            try:
                out["Port"] = int(v)
            except ValueError:
                out["Port"] = 0
    return out


def _get_proxy(svc: str) -> dict:
    if not svc:
        return {"http": {"Enabled": False, "Server": "", "Port": 0},
                "https": {"Enabled": False, "Server": "", "Port": 0},
                "exceptions": []}
    http = _parse_getproxy(_run(["networksetup", "-getwebproxy", svc]))
    https = _parse_getproxy(_run(["networksetup", "-getsecurewebproxy", svc]))
    exc = [x.strip() for x in _run(["networksetup", "-getproxybypassdomains", svc]).splitlines()
           if x.strip() and not x.strip().lower().startswith("there aren")]
    return {"http": http, "https": https, "exceptions": exc}


def read() -> dict:
    """给界面看的当前状态，字段名沿用 Windows 版，避免改 ui.py。"""
    st = _get_proxy(active_service())
    enabled = bool(st["http"]["Enabled"] or st["https"]["Enabled"])
    src = st["https"] if st["https"]["Enabled"] else st["http"]
    server = f"{src['Server']}:{src['Port']}" if src.get("Server") and src.get("Port") else ""
    return {
        "ProxyEnable": 1 if enabled else 0,
        "ProxyServer": server,
        "ProxyOverride": ";".join(st["exceptions"]),
        "_service": active_service(),
    }


def parse_proxy(server) -> list:
    """`127.0.0.1:7899` 或 `http=127.0.0.1:7899;https=...` → [(host, port)]，拆不出就跳过。"""
    out = []
    if not server:
        return out
    for part in str(server).split(";"):
        part = part.strip()
        if not part:
            continue
        if "=" in part:
            part = part.split("=", 1)[1].strip()
        host, sep, port = part.rpartition(":")
        if not sep or not host:
            continue
        try:
            port = int(port)
        except ValueError:
            continue
        if not (0 < port < 65536):
            continue
        out.append((host.strip("[]"), port))
    return out


def is_loopback(host: str) -> bool:
    return host.lower() in LOOPBACK or host.startswith("127.")


def port_alive(host: str, port: int, timeout: float = 0.35) -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


# ---------------- 写 ----------------
def _split(server: str) -> tuple[str, int]:
    parts = parse_proxy(server)
    if not parts:
        raise ValueError(f"代理地址无法解析: {server!r}")
    return parts[0]


def enable(server: str) -> None:
    svc = active_service()
    if not svc:
        raise RuntimeError("找不到可用的网络服务，无法设置系统代理")
    host, port = _split(server)
    for flag in ("-setwebproxy", "-setsecurewebproxy"):
        _run(["networksetup", flag, svc, host, str(port)])
    _run(["networksetup", "-setwebproxystate", svc, "on"])
    _run(["networksetup", "-setsecurewebproxystate", svc, "on"])


def disable() -> None:
    svc = active_service()
    if not svc:
        return
    _run(["networksetup", "-setwebproxystate", svc, "off"])
    _run(["networksetup", "-setsecurewebproxystate", svc, "off"])


def _backup_path(root: pathlib.Path) -> pathlib.Path:
    return pathlib.Path(root) / "runtime" / "system_proxy_backup.json"


def snapshot(root: pathlib.Path, own_server: str = "") -> pathlib.Path:
    """记下当前系统代理（含服务名与两段状态），供 restore 原样回写。"""
    svc = active_service()
    st = _get_proxy(svc)
    cur = st["https"] if st["https"]["Enabled"] else st["http"]
    own_host, own_port = "", 0
    try:
        own_host, own_port = _split(own_server)
    except Exception:                                         # noqa: BLE001
        pass
    foreign = bool(st["http"]["Enabled"] or st["https"]["Enabled"]) and (
        cur.get("Server") != own_host or cur.get("Port") != own_port
    )
    payload = {"service": svc, "state": st, "own_server": own_server, "_foreign": foreign}
    p = _backup_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def restore(root: pathlib.Path) -> str:
    """还原到启动前的状态。没有备份就什么都不做——不去关别人设的代理。"""
    p = _backup_path(root)
    if not p.exists():
        return "没有备份：本程序没改过系统代理，保持原样"
    try:
        bak = json.loads(p.read_text(encoding="utf-8"))
    except Exception:                                         # noqa: BLE001
        p.unlink(missing_ok=True)
        return "备份文件损坏，已删除，系统代理保持原样"

    svc = bak.get("service") or active_service()
    st = bak.get("state") or {}
    note = ""
    if not svc:
        p.unlink(missing_ok=True)
        return "找不到网络服务，未还原系统代理"

    was_on = bool((st.get("http") or {}).get("Enabled") or (st.get("https") or {}).get("Enabled"))
    src = (st.get("https") if (st.get("https") or {}).get("Enabled") else st.get("http")) or {}
    host, port = src.get("Server"), src.get("Port")
    if was_on and host and port:
        # 回写前先确认端口有人在听：备份时别人开着代理、现在早退了的情况要改成关闭
        if is_loopback(host) and not port_alive(host, port):
            disable()
            note = f"；备份里的 {host}:{port} 已无程序监听，改为关闭"
        else:
            _run(["networksetup", "-setwebproxy", svc, host, str(port)])
            _run(["networksetup", "-setsecurewebproxy", svc, host, str(port)])
            exc = st.get("exceptions") or []
            if exc:
                _run(["networksetup", "-setproxybypassdomains", svc, *exc])
            _run(["networksetup", "-setwebproxystate", svc, "on"])
            _run(["networksetup", "-setsecurewebproxystate", svc, "on"])
    else:
        disable()
    p.unlink(missing_ok=True)
    return "已还原到启动前的系统代理设置" + note


def guard_stale() -> str:
    """启动自检：系统代理指着本机端口、但没人在听 → 关掉。

    和 Windows 版同一个故障机理：代理软件被强杀/断电后开关留在「开」，
    下次开机所有读系统代理的程序全部连不上，表现成「整机没网」。
    """
    st = read()
    if int(st.get("ProxyEnable") or 0) != 1:
        return ""
    server = str(st.get("ProxyServer") or "")
    targets = [(h, p) for h, p in parse_proxy(server) if is_loopback(h)]
    if not targets:
        return ""
    if any(port_alive(h, p) for h, p in targets):
        return ""
    disable()
    return f"系统代理原本指向 {server}，但该端口没有程序在监听，已自动关闭（否则开机会断网）"

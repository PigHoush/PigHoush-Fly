"""系统代理（WinINET）读写、还原与残留自愈。

只在用户显式点按钮时改动，退出默认还原。
另有一条启动自检 guard_stale()：代理开关留在“开着但没人听”的状态时自动关掉，
避免被强杀/断电后下次进系统所有走系统代理的程序全部连不上。
"""
import ctypes
import json
import pathlib
import socket
import winreg

KEY = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
INTERNET_OPTION_SETTINGS_CHANGED = 39
LOOPBACK = ("127.0.0.1", "localhost", "::1")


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


def parse_proxy(server) -> list:
    """把 ProxyServer 拆成 [(host, port)]。

    两种写法都要认：`127.0.0.1:7890` 和 `http=127.0.0.1:7890;https=127.0.0.1:7890`。
    拆不出来的部分直接跳过，不抛异常——注册表里可能是任何脏值。
    """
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
    """本机端口有没有人在听。够用就行，不区分协议。"""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def guard_stale() -> str:
    """启动自检：系统代理指着本机端口、但那个端口没人监听 → 关掉它。

    典型故障是代理软件被强杀或断电，ProxyEnable 留在 1，下次开机没有任何
    进程监听那个端口，所有读系统代理的程序全部 connection refused，表现成
    “整机没网，开一次代理软件再关掉就好”。
    只处理 loopback 且全部端口都不通的情况：远端代理不动，端口正常的也不动。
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


def snapshot(root: pathlib.Path, own_server: str = "") -> pathlib.Path:
    """记下当前系统代理，供 restore 回写。

    own_server 是本程序自己要设的地址；当前值跟它不一样、又处于开启状态时，
    标记 _foreign，说明这份备份是别人（别的代理软件）设的，不是本程序的。
    """
    st = read()
    if own_server:
        cur = [f"{h}:{p}" for h, p in parse_proxy(st.get("ProxyServer"))]
        mine = [f"{h}:{p}" for h, p in parse_proxy(own_server)]
        st["_foreign"] = bool(int(st.get("ProxyEnable") or 0)) and bool(cur) and cur != mine
    p = root / "runtime" / "system_proxy_backup.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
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
    bak = json.loads(p.read_text(encoding="utf-8"))
    on = int(bak.get("ProxyEnable") or 0)
    srv = bak.get("ProxyServer")
    note = ""
    if on == 1 and srv:
        # 要回写的代理如果本机端口已经没人听（比如备份时 FlClash 正开着，
        # 现在早退了），回写等于把断网状态还原回来 —— 这种情况直接关掉。
        targets = [(h, pt) for h, pt in parse_proxy(srv) if is_loopback(h)]
        if targets and not any(port_alive(h, pt) for h, pt in targets):
            on = 0
            note = f"；备份里的 {srv} 已无程序监听，改为关闭"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "ProxyEnable", 0, winreg.REG_DWORD, on)
        if srv:
            winreg.SetValueEx(k, "ProxyServer", 0, winreg.REG_SZ, str(srv))
        ovr = bak.get("ProxyOverride")
        if ovr:
            winreg.SetValueEx(k, "ProxyOverride", 0, winreg.REG_SZ, str(ovr))
    _settings_changed()
    p.unlink(missing_ok=True)
    return "已还原到启动前的系统代理设置" + note
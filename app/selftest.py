"""自检：不建窗口，只查依赖与文件。`python app\\main.pyw --selftest` 或 `PigHoush Fly.exe --selftest`。

输出同时写 runtime\\selftest.txt（pythonw 没有 stdout 时也能看）。
"""
import os
import pathlib
import socket
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "runtime" / "selftest.txt"

_lines: list[str] = []


def say(text: str = "") -> None:
    _lines.append(text)
    print(text)


def check(name: str, label: str) -> bool:
    ok = bool(label)
    say(f"[{'OK  ' if ok else '缺  '}] {name}：{label or '未找到'}")
    return ok


def port_free(port: int) -> bool:
    try:
        with socket.socket() as s:
            s.settimeout(0.4)
            return s.connect_ex(("127.0.0.1", int(port))) != 0
    except Exception:
        return True


def run() -> int:
    import cfg as C

    c = C.load()
    ok = 0
    total = 0

    say(f"PigHoush Fly 自检 · 根目录 {ROOT}")
    say(f"解释器：{sys.executable}")
    say()

    total += 1
    self_contained = str(ROOT) in sys.prefix and "runtime" in sys.prefix
    ok += check("自带 Python 运行时", f"{sys.version.split()[0]}（{sys.prefix}）" if self_contained else "")

    total += 1
    try:
        from PySide6 import QtCore
        ok += check("PySide6 / Qt", f"{QtCore.qVersion()}（QtWidgets 可用）")
    except Exception as e:                                   # noqa: BLE001
        check("PySide6 / Qt", "")
        say(f"        导入失败：{e}")

    total += 1
    try:
        import yaml
        ok += check("PyYAML", yaml.__version__)
    except Exception as e:                                   # noqa: BLE001
        check("PyYAML", "")
        say(f"        导入失败：{e}")

    total += 1
    ok += check("配置 config.json", f"port {c['port']} / controller {c['controller_port']} / policy {c['policy']}")

    total += 1
    core = C.path_of(c, "core_path")
    detail = f"{core.name}（{core.stat().st_size / 1e6:.0f} MB）" if core.exists() else ""
    ok += check("mihomo 内核", detail)
    if core.exists():
        try:
            r = subprocess.run([str(core), "-v"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=10)
            say(f"        版本：{(r.stdout or r.stderr).strip().splitlines()[0][:60]}")
        except Exception as e:                               # noqa: BLE001
            say(f"        版本读取失败：{e}")

    total += 1
    if sys.platform.startswith("win"):
        wintun = ROOT / "core" / "wintun.dll"
        ok += check("wintun.dll（TUN 驱动）",
                    f"{wintun.stat().st_size:,} B" if wintun.exists() else "")
    else:
        # macOS 没有驱动文件：TUN 走系统 utun，前提是内核守护以 root 存在
        daemon = pathlib.Path("/Library/LaunchDaemons/com.pighoush.fly.core.plist")
        helper = pathlib.Path("/Library/Application Support/PigHoushFly/fly-core-daemon.sh")
        ok += check("utun（系统自带，无需驱动）", "可用")
        say(f"[提示] 内核守护：{'已安装' if (daemon.exists() and helper.exists()) else '未安装（TUN 不可用；先跑 tools/fly/install-core-daemon.sh）'}")

    total += 1
    prof = C.path_of(c, "subscription_file")
    ok += check(f"订阅 {c.get('subscription_file')}",
                f"{prof.stat().st_size:,} B" if prof.exists() else "")

    total += 1
    try:
        import subs as S
        ui_ = (S.meta(ROOT, c) or {}).get("userinfo") or {}
        line = " · ".join(x for x in (S.traffic_line(ui_), S.expire_line(ui_)) if x)
        ok += check("订阅流量与到期", line)
    except Exception as e:                                   # noqa: BLE001
        check("订阅流量与到期", "")
        say(f"        读取失败：{e}")

    try:
        import autostart as A
        say(f"[提示] 开机自启：{A.MODE_LABEL.get(A.mode(), '读取失败')}")
    except Exception as e:                                   # noqa: BLE001
        say(f"[提示] 开机自启：读取失败（{e}）")

    if sys.platform.startswith("win"):
        total += 1
        try:
            id_ = __import__("ctypes").windll.shell32.IsUserAnAdmin()
            ok += check("管理员权限（TUN 前提）", "已提权" if id_ else "")
        except Exception:                                    # noqa: BLE001
            check("管理员权限（TUN 前提）", "")
    else:
        # macOS 的界面永远以普通用户跑，TUN 权限由内核守护承担，这里只报身份（不计入必查项）
        uid = os.geteuid()
        say(f"[提示] 当前用户：uid {uid}{'（root，不该用来跑界面）' if uid == 0 else '（正常：普通用户）'}")

    # 端口只做提示，不算缺项
    busy = [p for p in (int(c["port"]), int(c["controller_port"])) if not port_free(p)]
    say(f"[提示] 端口 {c['port']}/{c['controller_port']}：{'被占用 ' + str(busy) if busy else '空闲'}")

    say()
    say(f"合计 {total} 项，缺 {total - ok} 项")
    try:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text("\n".join(_lines) + "\n", encoding="utf-8")
    except Exception:                                        # noqa: BLE001
        pass
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(run())

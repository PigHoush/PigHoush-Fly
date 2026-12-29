r"""进程中文名：开始菜单快捷方式 → 卸载注册表 → exe 版本资源，三级兜底。

为什么要三级（都是本机实测出来的）：
- 开始菜单 lnk 的名字最贴用户认知（`quark.exe` → 夸克网盘、`qqpcsoftmgr.exe` → 软件管理），
  但只覆盖装过快捷方式的软件，绿色版没有；
- 卸载注册表的 DisplayName / DisplayIcon 覆盖国产软件的中文名（安装型都有），绿色软件没有；
- exe 自身的版本资源人人都有，但一半是英文（不少中文应用给的是英文名）或干脆等于文件名
  （unins000.exe → Setup/Uninstall），所以它排最后。

结果落在 `runtime\appnames.json`，按「exe 完整路径（小写）」索引，7 天重建一次。
lnk 那层要解析 Shell Link 二进制，这里改成一次性 PowerShell 生成（CREATE_NO_WINDOW，
不弹窗），失败就跳过，不影响另外两层。
"""
from __future__ import annotations

import ctypes
import json
import os
import pathlib
import re
import subprocess
import threading
import time
from ctypes import wintypes

IS_WIN = os.name == "nt"

if IS_WIN:
    import winreg
else:
    winreg = None

CACHE_TTL = 7 * 86400          # 7 天重建一次；装新软件后想让名字立刻出现点「刷新进程」旁的手动重建
CACHE_NAME = "appnames.json"

# 这些描述没信息量，等于没取到
_USELESS = {
    "", "setup", "uninstall", "setup/uninstall", "installer", "update", "updater",
    "launcher", "application", "app", "main", "prototype", "test",
}

_lock = threading.Lock()
_mem: dict | None = None       # 进程内缓存，避免每秒读盘
_dirty = 0                     # 版本资源层按需写入的条数，攒够了落一次盘


# ---------------- 版本资源 ----------------

if IS_WIN:
    _ver = ctypes.WinDLL("version")
    _ver.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
    _ver.GetFileVersionInfoSizeW.restype = wintypes.DWORD
    _ver.GetFileVersionInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    _ver.GetFileVersionInfoW.restype = wintypes.BOOL
    _ver.VerQueryValueW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR,
                                    ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.UINT)]
    _ver.VerQueryValueW.restype = wintypes.BOOL
else:
    _ver = None        # macOS 没有 PE 版本资源，名字靠 .app 包名（见 name_for）


def _version_strings(path: str) -> dict:
    """读 exe 版本资源里的 FileDescription / ProductName；读不到返回空字典。"""
    if _ver is None:
        return {}
    size = _ver.GetFileVersionInfoSizeW(str(path), None)
    if not size:
        return {}
    buf = ctypes.create_string_buffer(size)
    if not _ver.GetFileVersionInfoW(str(path), 0, size, buf):
        return {}
    ptr = ctypes.c_void_p()
    ln = wintypes.UINT()

    # 先问文件自己声明了哪些语言块，中文块（0804）排前面，再退英文（0409）、中性（0000）
    trans = []
    if _ver.VerQueryValueW(buf, "\\VarFileInfo\\Translation", ctypes.byref(ptr), ctypes.byref(ln)):
        raw = ctypes.string_at(ptr, ln.value)
        for i in range(0, len(raw) - 3, 4):
            lang = int.from_bytes(raw[i:i + 2], "little")
            cp = int.from_bytes(raw[i + 2:i + 4], "little")
            trans.append((lang, cp))
    trans.sort(key=lambda p: 0 if p[0] == 0x0804 else (1 if p[0] == 0x0409 else 2))
    trans += [(0x0804, 0x04B0), (0x0409, 0x04B0), (0x0000, 0x04B0)]

    out = {}
    for key in ("FileDescription", "ProductName"):
        for lang, cp in trans:
            sub = "\\StringFileInfo\\%04x%04x\\%s" % (lang, cp, key)
            if _ver.VerQueryValueW(buf, sub, ctypes.byref(ptr), ctypes.byref(ln)) and ln.value:
                val = ctypes.wstring_at(ptr).strip()
                if val:
                    out[key] = val
                    break
    return out


# ---------------- 卸载注册表 ----------------

_UNINST = [
    (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
    (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
    (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
] if winreg is not None else []


def _registry_names() -> tuple[dict, list]:
    """返回 ({exe路径: 应用名}, [(安装目录, 应用名)])，目录按长度倒序便于最长前缀匹配。"""
    exact, dirs = {}, []
    if winreg is None:
        return exact, dirs
    for hive, sub in _UNINST:
        try:
            root = winreg.OpenKey(hive, sub)
        except OSError:
            continue
        with root:
            try:
                count = winreg.QueryInfoKey(root)[0]
            except OSError:
                continue
            for i in range(count):
                try:
                    child = winreg.EnumKey(root, i)
                except OSError:
                    break
                try:
                    sk = winreg.OpenKey(root, child)
                except OSError:
                    continue
                with sk:
                    def gv(key):
                        try:
                            return str(winreg.QueryValueEx(sk, key)[0]).strip()
                        except OSError:
                            return ""

                    disp = gv("DisplayName")
                    if not disp:
                        continue
                    icon = gv("DisplayIcon").split(",")[0].strip().strip('"')
                    loc = gv("InstallLocation").strip().strip('"')
                if icon.lower().endswith(".exe"):
                    exact.setdefault(icon.lower(), disp)
                if loc and len(loc) > 3:
                    dirs.append((loc.rstrip("\\").lower(), disp))
    dirs.sort(key=lambda x: -len(x[0]))
    return exact, dirs


# ---------------- 开始菜单快捷方式 ----------------

_PS = r'''
$ErrorActionPreference = "SilentlyContinue"
$sh = New-Object -ComObject WScript.Shell
$dirs = @("$env:APPDATA\Microsoft\Windows\Start Menu\Programs",
          "$env:ProgramData\Microsoft\Windows\Start Menu\Programs")
$lines = New-Object System.Collections.Generic.List[string]
foreach ($d in $dirs) {
  Get-ChildItem -LiteralPath $d -Recurse -Filter *.lnk | ForEach-Object {
    try {
      $t = $sh.CreateShortcut($_.FullName).TargetPath
      if ($t -and ($t -like "*.exe") -and (Test-Path -LiteralPath $t)) {
        $lines.Add($_.BaseName + "`t" + $t)
      }
    } catch {}
  }
}
[IO.File]::WriteAllLines("__OUT__", $lines, (New-Object Text.UTF8Encoding($false)))
'''


def _lnk_names(root: pathlib.Path) -> dict:
    """开始菜单 lnk → exe 路径。读失败返回空（不影响另外两层）。"""
    if not IS_WIN:
        return {}      # macOS 没有 .lnk；应用名走 .app 包名，不需要这一层
    out_file = root / "runtime" / "appnames_lnk.txt"
    script = _PS.replace("__OUT__", str(out_file).replace("\\", "\\\\"))
    exe = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
    if not os.path.exists(exe):
        return {}
    try:
        subprocess.run(
            [exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True, timeout=45, creationflags=0x08000000,
        )
    except Exception:
        return {}
    got = {}
    try:
        text = out_file.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return {}
    for line in text.splitlines():
        if "\t" not in line:
            continue
        name, target = line.split("\t", 1)
        name, target = name.strip(), target.strip().lower()
        if name and target.endswith(".exe"):
            # 同一个 exe 可能挂着多个快捷方式（「夸克」和「夸克网盘」），留更具体的那个
            old = got.get(target, "")
            if len(name) > len(old):
                got[target] = name
    return got


# ---------------- 缓存 ----------------

def _cache_file(root: pathlib.Path) -> pathlib.Path:
    d = root / "runtime"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return d / CACHE_NAME


def _empty() -> dict:
    return {"built": 0, "lnk": {}, "reg": {}, "ver": {}, "dirs": []}


def _load(root: pathlib.Path) -> dict:
    global _mem
    if _mem is not None:
        return _mem
    data = _empty()
    try:
        raw = json.loads(_cache_file(root).read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            data.update({k: raw.get(k, data[k]) for k in data})
    except (OSError, ValueError):
        pass
    _mem = data
    return data


def _save(root: pathlib.Path) -> None:
    data = _load(root)
    data["built"] = int(time.time())
    try:
        _cache_file(root).write_text(
            json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def rebuild(root: pathlib.Path) -> int:
    """重建 lnk + 注册表两层（版本资源层是按需懒查，不在这里跑）。返回条目数。"""
    lnk = _lnk_names(root)
    reg, dirs = _registry_names()
    with _lock:
        data = _load(root)
        data["lnk"], data["reg"], data["dirs"] = lnk, reg, dirs
    _save(root)
    return len(lnk) + len(reg)


def _clean(name: str, exe: str) -> str:
    """过滤「等于文件名」「Setup/Uninstall」这类没信息量的描述。"""
    n = (name or "").strip()
    if not n:
        return ""
    low = n.lower()
    stem = exe.lower()
    if stem.endswith(".exe"):
        stem = stem[:-4]
    if low in _USELESS or low == stem or low == exe.lower():
        return ""
    # 「某应用 版本 0.8.96+2026081701」这类尾巴对认应用没帮助
    m = re.match(r"^(.{2,40}?)\s*版本[\s\d].*$", n)
    if m:
        n = m.group(1).strip()
        if len(n) < 2 or n.lower() == stem:
            return ""
    return n


def _remember_ver(root: pathlib.Path, data: dict, key: str, val: str) -> None:
    """把版本资源层的查询结果记进内存，攒够 40 条落一次盘，避免每次启动重查。"""
    global _dirty
    with _lock:
        data["ver"][key] = val
        _dirty += 1
        flush = _dirty >= 40
    if flush:
        _save(root)
        with _lock:
            _dirty = 0


def name_for(root: pathlib.Path, path: str, exe: str = "") -> str:
    """查一个进程的中文名；查不到返回空串。path 为空时只能靠 exe 名反查 lnk / 注册表。"""
    data = _load(root)
    exe = (exe or os.path.basename(path or "")).lower()
    key = (path or "").lower()

    if not IS_WIN:
        # macOS：/Applications/Xxx.app/Contents/MacOS/xxx → 取 Xxx.app 的包名当显示名；
        # 不在 .app 里的（命令行工具、守护进程）就退回可执行文件名。
        m = re.search(r"/([^/]+)\.app/", path or "")
        got = _clean(m.group(1), exe) if m else ""
        if not got:
            stem = pathlib.Path(path).name if path else ""
            got = stem if len(stem) > 1 else ""
        return got

    if key:
        for layer in ("lnk", "reg", "ver"):
            got = _clean(data[layer].get(key, ""), exe)
            if got:
                return got
        # 安装目录兜底：绿色软件之外的绝大多数安装型软件都命中
        for d, nm in data["dirs"]:
            if key.startswith(d + "\\") or key.startswith(d + "/"):
                got = _clean(nm, exe)
                if got:
                    return got

    if not key and exe:
        for layer in ("lnk", "reg"):
            for target, nm in data[layer].items():
                if target.rsplit("\\", 1)[-1] == exe:
                    got = _clean(nm, exe)
                    if got:
                        return got

    # 版本资源：每个 exe 读一次（约 1-2 ms），结果进内存 + 攒批落盘
    if key and os.path.exists(path):
        strings = _version_strings(path)
        got = ""
        for field in ("FileDescription", "ProductName"):
            got = _clean(strings.get(field, ""), exe)
            if got:
                break
        _remember_ver(root, data, key, got)
        return got
    return ""


def warm(root: pathlib.Path, on_done=None) -> None:
    """后台准备缓存；已经新鲜就立刻回调。

    lnk 那层要起 PowerShell，第一次约 1–3 秒，所以放线程里，调用方先在空名字下把列表画出来。
    """
    data = _load(root)
    fresh = data["built"] and (time.time() - data["built"] < CACHE_TTL) and data["lnk"]
    if fresh:
        if on_done:
            on_done()
        return

    def _work():
        try:
            rebuild(root)
        except Exception:
            pass
        if on_done:
            on_done()

    threading.Thread(target=_work, name="appnames-warm", daemon=True).start()
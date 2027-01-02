"""工具内自动更新：读 GitHub 仓库最新 Release，校验、下载、解压并替换自身。

流程（Windows）：
  1. latest_release()  读 https://github.com/PigHoush/PigHoush-Fly/releases/latest 的
     302 跳转拿到最新 tag；跳转拿不到才退回 GitHub API（匿名 API 每小时 60 次，实测常被限流）。
  2. prepare_update()  下载 PigHoushFly-win-<版本>.zip（支持断点续传）→ 用同名
     .sha256 附件核对 SHA256 → 解压到 runtime\\update\\stage-<版本>\\。
  3. write_apply_script() + launch_apply()  写一个独立于本进程的 PowerShell 替换脚本并拉起：
     等旧进程退出 → robocopy 覆盖程序文件（config.json / profiles / logs 等个人数据排除在外）→
     清掉更新包 → 重新启动 PigHoush Fly.exe。主程序随即退出。

macOS 只负责查版本（SUPPORTED=False），界面提示去发布页手动下载：
mac 的 .app 包结构未在真机验证过替换流程，不做没实测过的一键替换。

本模块只用标准库，不依赖 Qt，方便单独测试。
"""
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPO = "PigHoush/PigHoush-Fly"
GITHUB = "https://github.com"
LATEST_PAGE = f"{GITHUB}/{REPO}/releases/latest"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
IS_WIN = os.name == "nt"
SUPPORTED = IS_WIN
USER_AGENT = "PigHoushFly-Updater"
CHUNK = 256 * 1024
_UPDATE_DIRNAME = "update"


class UpdateError(RuntimeError):
    """更新流程里可以直接给用户看的错误。"""


# ---------------- 版本号 ----------------
def parse_version(text):
    """'v0.8.0' / '0.9.0' → (0, 8, 0)；解析不出数字返回 ()。"""
    s = str(text or "").strip()
    if s[:1] in ("v", "V"):
        s = s[1:]
    s = s.split("-", 1)[0].split("+", 1)[0]
    parts = []
    for piece in s.split("."):
        m = re.match(r"^(\d+)", piece)
        if not m:
            break
        parts.append(int(m.group(1)))
    return tuple(parts) if parts else ()


def is_newer(latest, current) -> bool:
    a, b = parse_version(latest), parse_version(current)
    if not a or not b:
        return False
    n = max(len(a), len(b))
    a = a + (0,) * (n - len(a))
    b = b + (0,) * (n - len(b))
    return a > b


def _version_from_tag(tag: str) -> str:
    tag = str(tag or "").strip()
    ver = tag[1:] if tag[:1] in ("v", "V") else tag
    if not parse_version(ver):
        raise UpdateError(f"仓库最新发布 tag 不是版本号：{tag!r}")
    return ver


# ---------------- 网络通道 ----------------
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """不跟随跳转：我们要的是 302 的 Location 里的 tag。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _opener(proxy=None, no_redirect=False):
    """proxy: URL 字符串 = 指定代理；None = 跟随系统代理；"" = 强制直连。"""
    if isinstance(proxy, str) and proxy == "":
        handler = urllib.request.ProxyHandler({})
    elif proxy:
        handler = urllib.request.ProxyHandler({"http": proxy, "https": proxy})
    else:
        handler = urllib.request.ProxyHandler()
    handlers = [handler]
    if no_redirect:
        handlers.append(_NoRedirect())
    return urllib.request.build_opener(*handlers)


def _channels(proxy_port):
    """先走本地代理（内核在跑时），再直连兜底；内核没跑则先跟随系统代理再直连。"""
    if proxy_port:
        return [f"http://127.0.0.1:{int(proxy_port)}", ""]
    return [None, ""]


def _channel_name(proxy):
    if proxy is None:
        return "系统代理"
    if proxy == "":
        return "直连"
    return "本地代理 " + str(proxy).replace("http://", "")


def _redirect_tag(proxy, timeout=10.0) -> str:
    req = urllib.request.Request(LATEST_PAGE, headers={"User-Agent": USER_AGENT}, method="GET")
    try:
        with _opener(proxy, no_redirect=True).open(req, timeout=timeout) as r:  # noqa: F841
            raise UpdateError("GitHub 没有返回发布页跳转")
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308):
            loc = str(e.headers.get("Location") or "")
            m = re.search(r"/releases/tag/([^/?#]+)", urllib.parse.unquote(loc))
            if m:
                return m.group(1)
            raise UpdateError(f"发布页跳转里没有版本号：{loc[:80]}") from e
        raise


def _api_latest(proxy, timeout=8.0) -> dict:
    req = urllib.request.Request(
        API_LATEST,
        headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"},
        method="GET",
    )
    with _opener(proxy).open(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))


def latest_release(proxy_port=0, timeout=10.0) -> dict:
    """返回最新 Release：{version, tag, html_url, assets, source}。

    先走网页 302（不吃 API 限流，实测最稳）；拿不到再用 API 兜底（能带上附件列表与说明）。
    """
    errors = []
    for proxy in _channels(proxy_port):
        try:
            tag = _redirect_tag(proxy, timeout=min(timeout, 10.0))
            ver = _version_from_tag(tag)
            return {
                "version": ver,
                "tag": tag,
                "html_url": f"{GITHUB}/{REPO}/releases/tag/{urllib.parse.quote(tag)}",
                "notes": "",
                "assets": {},
                "source": "redirect",
            }
        except Exception as e:                                   # noqa: BLE001
            errors.append(f"{_channel_name(proxy)}/页面: {e}")
        try:
            data = _api_latest(proxy, timeout=min(timeout, 8.0))
            tag = str(data.get("tag_name") or "").strip()
            ver = _version_from_tag(tag)
            assets = {}
            for a in data.get("assets") or []:
                name = str(a.get("name") or "")
                if name:
                    assets[name] = {
                        "url": str(a.get("browser_download_url") or ""),
                        "size": int(a.get("size") or 0),
                    }
            return {
                "version": ver,
                "tag": tag,
                "html_url": str(data.get("html_url") or f"{GITHUB}/{REPO}/releases/tag/{urllib.parse.quote(tag)}"),
                "notes": str(data.get("body") or ""),
                "assets": assets,
                "source": "api",
            }
        except Exception as e:                                   # noqa: BLE001
            errors.append(f"{_channel_name(proxy)}/API: {e}")
    raise UpdateError("检查更新失败：" + "；".join(errors[-2:])[:220])


def expected_asset_names(version: str):
    """发布资产命名契约（发版时照这个起名）：PigHoushFly-win-<版本>.zip + 同名 .sha256。"""
    ver = str(version or "").strip()
    zip_name = f"PigHoushFly-win-{ver}.zip" if IS_WIN else f"PigHoushFly-mac-{ver}.zip"
    return zip_name, zip_name + ".sha256"


def asset_urls(release: dict) -> dict:
    ver = str(release.get("version") or "")
    tag = str(release.get("tag") or ("v" + ver))
    zip_name, sha_name = expected_asset_names(ver)
    assets = release.get("assets") or {}
    base = f"{GITHUB}/{REPO}/releases/download/{urllib.parse.quote(tag)}/"
    z = assets.get(zip_name) or {}
    s = assets.get(sha_name) or {}
    return {
        "zip_name": zip_name,
        "zip_url": z.get("url") or (base + zip_name),
        "zip_size": int(z.get("size") or 0),
        "sha_name": sha_name,
        "sha_url": s.get("url") or (base + sha_name),
    }


def fetch_text(url: str, proxy_port=0, timeout=15.0, limit=65536) -> str:
    last = None
    for proxy in _channels(proxy_port):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
            with _opener(proxy).open(req, timeout=timeout) as r:
                return r.read(limit).decode("utf-8", "ignore")
        except Exception as e:                                   # noqa: BLE001
            last = e
    raise UpdateError(f"请求失败：{last}")


# ---------------- 校验 / 下载 / 解压 ----------------
def parse_sha256(text: str) -> str:
    m = re.search(r"\b([0-9a-fA-F]{64})\b", text or "")
    return m.group(1).lower() if m else ""


def sha256_file(path, progress=None) -> str:
    path = pathlib.Path(path)
    h = hashlib.sha256()
    total = path.stat().st_size
    done = 0
    with path.open("rb") as f:
        while True:
            buf = f.read(1 << 20)
            if not buf:
                break
            h.update(buf)
            done += len(buf)
            if progress:
                progress(done, total)
    return h.hexdigest()


def _wrap_progress(progress):
    """下载进度节流：百分比变了才回调，避免 128 MB 发上千次信号。"""
    if progress is None:
        return None
    state = {"pct": -1, "t": 0.0}

    def cb(done, total):
        pct = int(done * 100 / total) if total else -1
        now = time.time()
        if pct != state["pct"] or now - state["t"] >= 0.5:
            state["pct"] = pct
            state["t"] = now
            progress(done, total)

    return cb


def _download_once(url, part, dest, size, progress, proxy, timeout) -> pathlib.Path:
    have = part.stat().st_size if part.exists() else 0
    if size and have == size:
        if progress:
            progress(have, size)
        os.replace(part, dest)
        return dest
    if size and have > size:
        part.unlink()
        have = 0
    headers = {"User-Agent": USER_AGENT, "Accept": "application/octet-stream"}
    if have > 0:
        headers["Range"] = f"bytes={have}-"
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        resp = _opener(proxy).open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        if e.code == 416 and have > 0:
            if size and have == size:
                os.replace(part, dest)
                return dest
            part.unlink()
            raise UpdateError("断点续传的残片无效，已清除，请重试") from e
        raise
    with resp:
        status = getattr(resp, "status", None) or resp.getcode()
        total = int(resp.headers.get("Content-Length") or 0)
        if status == 206:
            m = re.search(r"/(\d+)\s*$", resp.headers.get("Content-Range") or "")
            if m:
                total = int(m.group(1))
            mode, done = "ab", have
        else:
            mode, done = "wb", 0
        if total:
            size = total
        with part.open(mode) as f:
            while True:
                chunk = resp.read(CHUNK)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, size)
    got = part.stat().st_size
    if size and got != size:
        raise UpdateError(f"下载不完整（{got}/{size} 字节）")
    if got <= 0:
        raise UpdateError("下载到 0 字节")
    os.replace(part, dest)
    return dest


def download(url, dest, size=0, progress=None, proxy_port=0, timeout=30.0) -> pathlib.Path:
    """下载到 dest（先写 .part，完整后改名；断了可续传，跨通道也续）。"""
    dest = pathlib.Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    errors = []
    for proxy in _channels(proxy_port):
        try:
            return _download_once(url, part, dest, int(size or 0), progress, proxy, timeout)
        except Exception as e:                                   # noqa: BLE001
            errors.append(f"{_channel_name(proxy)}: {e}")
    raise UpdateError("下载更新包失败：" + "；".join(errors[-2:])[:200])


def _zip_member_name(info) -> str:
    """未置 UTF-8 位的 zip 会被 zipfile 按 cp437 解码；中文文件名（更新日志.md）要还原回来。"""
    name = info.filename
    if not (info.flag_bits & 0x800):
        try:
            name = name.encode("cp437").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return name


def extract_zip(zip_path, dest_dir) -> pathlib.Path:
    """解压到 dest_dir（先清空），返回含 app/main.pyw 的包根目录。"""
    zip_path = pathlib.Path(zip_path)
    dest_dir = pathlib.Path(dest_dir)
    try:
        zf = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile as e:
        raise UpdateError(f"更新包不是有效的 zip：{e}") from e
    with zf:
        infos = zf.infolist()
        need = sum(max(0, i.file_size) for i in infos) + 32 * 1024 * 1024
        free = shutil.disk_usage(str(dest_dir.parent)).free
        if free < need:
            raise UpdateError(
                f"磁盘空间不足：解压更新包需要约 {need // 1048576} MB，当前只剩 {free // 1048576} MB"
            )
        if dest_dir.exists():
            shutil.rmtree(dest_dir, ignore_errors=True)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir.resolve()
        for info in infos:
            name = _zip_member_name(info).replace("\\", "/")
            parts = [p for p in name.split("/") if p not in ("", ".")]
            if not parts or ".." in parts or ":" in parts[0]:
                raise UpdateError(f"更新包里有异常路径：{name}")
            target = (dest / pathlib.Path(*parts)).resolve()
            try:
                target.relative_to(dest)
            except ValueError as e:
                raise UpdateError(f"更新包里有越界路径：{name}") from e
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, target.open("wb") as out:
                shutil.copyfileobj(src, out, 1 << 20)
    root = None
    if (dest_dir / "app" / "main.pyw").exists():
        root = dest_dir
    else:
        for child in dest_dir.iterdir():
            if child.is_dir() and (child / "app" / "main.pyw").exists():
                root = child
                break
    if root is None:
        raise UpdateError("更新包里没找到 app/main.pyw（不是有效的 Fly 安装包）")
    if IS_WIN and not (root / "runtime" / "python" / "pythonw.exe").exists():
        raise UpdateError("更新包缺少内置运行时 runtime/python/pythonw.exe")
    return root


def _payload_version(payload) -> str:
    try:
        text = (pathlib.Path(payload) / "app" / "cfg.py").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""
    m = re.search(r'^VERSION\s*=\s*["\']([^"\']+)["\']', text, re.MULTILINE)
    return m.group(1).strip() if m else ""


def prepare_update(release: dict, update_dir, proxy_port=0, progress=None) -> dict:
    """下载 → SHA256 校验 → 解压到 stage-<版本>，返回待安装信息。"""
    if not SUPPORTED:
        raise UpdateError("当前系统不支持一键替换程序，请前往发布页下载新版")
    ver = str(release.get("version") or "")
    if not ver:
        raise UpdateError("Release 信息里没有版本号")
    urls = asset_urls(release)
    update_dir = pathlib.Path(update_dir)
    update_dir.mkdir(parents=True, exist_ok=True)
    zip_path = update_dir / urls["zip_name"]
    cb = _wrap_progress(progress)

    # 1) 期望的 sha256（Release 里的 .sha256 附件，格式 "<hex>  文件名"）
    try:
        sha_text = fetch_text(urls["sha_url"], proxy_port=proxy_port, timeout=20.0)
    except Exception as e:                                       # noqa: BLE001
        raise UpdateError(f"读不到校验文件 {urls['sha_name']}：{e}") from e
    expected = parse_sha256(sha_text)
    if not expected:
        raise UpdateError(f"校验文件 {urls['sha_name']} 内容不对，已中止更新")

    # 2) 复用上次已下好的包（同一版本重试时不用重下 128 MB）
    if zip_path.exists():
        if sha256_file(zip_path) == expected:
            if cb:
                cb(zip_path.stat().st_size, zip_path.stat().st_size)
        else:
            try:
                zip_path.unlink()
            except OSError:
                pass
    if not zip_path.exists():
        try:
            download(urls["zip_url"], zip_path, size=urls["zip_size"],
                     progress=cb, proxy_port=proxy_port, timeout=30.0)
        except UpdateError:
            raise
        except Exception as e:                                   # noqa: BLE001
            raise UpdateError(f"下载更新包失败：{e}") from e
        got = sha256_file(zip_path)
        if got != expected:
            try:
                zip_path.unlink()
            except OSError:
                pass
            raise UpdateError(
                f"更新包 SHA256 校验失败（期望 {expected[:12]}…，实际 {got[:12]}…），已删除损坏文件"
            )

    # 3) 解压到版本自己的 stage 目录；顺手清掉以前遗留的 stage
    for old in update_dir.glob("stage-*"):
        if old.is_dir() and old.name != f"stage-{ver}":
            shutil.rmtree(old, ignore_errors=True)
    stage_dir = update_dir / f"stage-{ver}"
    payload = extract_zip(zip_path, stage_dir)

    # 4) 版本自检：包里 app/cfg.py 的 VERSION 必须等于 Release 版本，防止拿错包
    got_ver = _payload_version(payload)
    if got_ver and got_ver != ver:
        shutil.rmtree(stage_dir, ignore_errors=True)
        raise UpdateError(f"更新包版本（{got_ver}）与 Release（{ver}）不一致，已中止")

    return {
        "version": ver,
        "tag": str(release.get("tag") or ("v" + ver)),
        "payload": str(payload),
        "stage": str(stage_dir),
        "zip": str(zip_path),
        "html_url": str(release.get("html_url") or ""),
    }


# ---------------- 替换自身（Windows） ----------------
# 生成到 runtime\update\apply_update.ps1 的替换脚本：纯 ASCII、UTF-8 BOM、PS 5.1 语法。
# 只靠系统自带 robocopy / PowerShell，不依赖本工程 runtime（要覆盖的文件里就有它）。
_APPLY_PS1 = r'''param([switch]$NoRelaunch)
# PigHoush Fly auto-update apply script (generated by app\updater.py)
$ErrorActionPreference = 'Continue'
$root = '@ROOT@'
$payload = '@PAYLOAD@'
$zipPath = '@ZIP@'
$stageDir = '@STAGE@'
$logPath = '@LOG@'
$waitPid = @PID@
$waitCorePid = @COREPID@
$version = '@VERSION@'

function Write-Log([string]$msg) {
  try { Add-Content -LiteralPath $logPath -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' ' + $msg) -Encoding UTF8 } catch { }
}

Write-Log ('apply start v=' + $version + ' waitPid=' + $waitPid + ' waitCorePid=' + $waitCorePid)
try { $p = Get-Process -Id $waitPid -ErrorAction Stop; [void]$p.WaitForExit(90000) } catch { }
Write-Log 'old app exited'
if ($waitCorePid -gt 0) {
  try { $pc = Get-Process -Id $waitCorePid -ErrorAction Stop; [void]$pc.WaitForExit(30000) } catch { }
}
Start-Sleep -Milliseconds 600

$rcArgs = @($payload, $root, '/E', '/R:3', '/W:1', '/MT:8', '/NFL', '/NDL', '/NJH', '/NJS', '/NP', '/XF')
$rcArgs += @('config.json', 'version.txt', 'appnames.json', 'selftest.txt', 'launch_check.txt', 'fly.lock')
$null = & robocopy @rcArgs
$rc = $LASTEXITCODE
Write-Log ('robocopy exit=' + $rc)

if ($rc -lt 8) {
  Write-Log 'copy ok'
  $prefix = ($root + '\runtime\update\').ToLowerInvariant()
  if ($stageDir.ToLowerInvariant().StartsWith($prefix)) {
    try { Remove-Item -LiteralPath $stageDir -Recurse -Force -ErrorAction SilentlyContinue } catch { }
  } else {
    Write-Log 'skip stage cleanup: not under runtime\update'
  }
  if ($zipPath.ToLowerInvariant().StartsWith($prefix)) {
    try { Remove-Item -LiteralPath $zipPath -Force -ErrorAction SilentlyContinue } catch { }
  } else {
    Write-Log 'skip zip cleanup: not under runtime\update'
  }
  Write-Log 'cleanup done'
} else {
  Write-Log 'copy failed; keep stage and zip for retry'
}

if (-not $NoRelaunch) {
  $exe = Join-Path $root 'PigHoush Fly.exe'
  $vbs = Join-Path $root 'launch.vbs'
  try {
    if (Test-Path -LiteralPath $exe) {
      Start-Process -FilePath $exe -WorkingDirectory $root
      Write-Log 'relaunch exe'
    } elseif (Test-Path -LiteralPath $vbs) {
      Start-Process -FilePath 'wscript.exe' -ArgumentList ('"' + $vbs + '"') -WorkingDirectory $root
      Write-Log 'relaunch vbs'
    } else {
      Write-Log 'launcher not found'
    }
  } catch {
    Write-Log ('relaunch failed: ' + $_.Exception.Message)
  }
}
Write-Log 'apply end'
'''


def _ps_quote(text) -> str:
    return str(text).replace("'", "''")


def update_dir_of(root) -> pathlib.Path:
    return pathlib.Path(root) / "runtime" / _UPDATE_DIRNAME


def write_apply_script(root, payload, zip_path, stage_dir, wait_pid=0, wait_core_pid=0,
                       version="") -> pathlib.Path:
    """写 runtime\\update\\apply_update.ps1（UTF-8 BOM + CRLF），返回脚本路径。"""
    if not IS_WIN:
        raise UpdateError("当前系统不支持自动替换程序")
    upd = update_dir_of(root)
    upd.mkdir(parents=True, exist_ok=True)
    script_path = upd / "apply_update.ps1"
    log_path = upd / "update.log"
    content = _APPLY_PS1
    for token, value in (
        ("@ROOT@", _ps_quote(pathlib.Path(root).resolve())),
        ("@PAYLOAD@", _ps_quote(pathlib.Path(payload).resolve())),
        ("@ZIP@", _ps_quote(pathlib.Path(zip_path).resolve())),
        ("@STAGE@", _ps_quote(pathlib.Path(stage_dir).resolve())),
        ("@LOG@", _ps_quote(log_path.resolve())),
        ("@PID@", str(int(wait_pid or 0))),
        ("@COREPID@", str(int(wait_core_pid or 0))),
        ("@VERSION@", _ps_quote(version)),
    ):
        content = content.replace(token, value)
    content = content.replace("\r\n", "\n").replace("\n", "\r\n")
    script_path.write_text("\ufeff" + content, encoding="utf-8", newline="")
    return script_path


def launch_apply(script_path, extra_args=None) -> int:
    """脱离本进程启动替换脚本（替换成功后它会重新拉起 Fly）。"""
    if not IS_WIN:
        raise UpdateError("当前系统不支持自动替换程序")
    script_path = pathlib.Path(script_path)
    sys_root = os.environ.get("SystemRoot") or r"C:\Windows"
    ps = pathlib.Path(sys_root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    exe = str(ps) if ps.exists() else "powershell.exe"
    args = [exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
            "-File", str(script_path)]
    if extra_args:
        args.extend(list(extra_args))
    flags = 0
    if IS_WIN:
        flags = (getattr(subprocess, "CREATE_NO_WINDOW", 0)
                 | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    proc = subprocess.Popen(
        args,
        cwd=str(script_path.parent),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
        close_fds=True,
    )
    return proc.pid

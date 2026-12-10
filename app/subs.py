"""订阅：识别地址 / 下载 / 校验 / 落盘 / 统计。

只认 Clash·mihomo 格式（yaml 里带 proxies）。机场那种 base64 节点列表
不是配置文件，mihomo 吃不了，这里直接给明确报错，不做猜测式转换。
"""
import base64
import json
import pathlib
import time
import urllib.error
import urllib.request

import yaml

# 多数机场看 UA 决定返回什么格式，用 clash 系 UA 才拿得到 yaml
UA = "clash-verge/v2.0.0"


class SubsError(RuntimeError):
    pass


def looks_like_url(text: str) -> bool:
    t = (text or "").strip()
    return t.lower().startswith(("http://", "https://"))


def parse_userinfo(raw: str) -> dict:
    """解析响应头 subscription-userinfo（机场惯例，字节 + Unix 秒）。

    形如 `upload=1234; download=5678; total=100000000; expire=1735689600`。
    值不保证齐全，缺哪个就不返回哪个键；解析不了的值直接跳过。
    """
    out = {}
    if not raw:
        return out
    for part in str(raw).split(";"):
        if "=" not in part:
            continue
        key, val = part.split("=", 1)
        key = key.strip().lower()
        if key not in ("upload", "download", "total", "expire"):
            continue
        try:
            num = int(float(val.strip()))
        except Exception:
            continue
        if num >= 0:
            out[key] = num
    return out


def download_full(url: str, timeout: int = 40) -> dict:
    """下载订阅原文，并把响应头里的流量信息一起带回来。

    默认走系统代理（urllib 在 Windows 会读注册表里的代理设置），
    所以 FlClash 的系统代理开着时，墙外的订阅地址也能拿到。

    返回 {"text": 原文, "userinfo": {upload/download/total/expire} 或 {}}
    """
    url = (url or "").strip()
    if not looks_like_url(url):
        raise SubsError("订阅地址要以 http:// 或 https:// 开头")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    userinfo = {}
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            charset = "utf-8"
            ctype = resp.headers.get("Content-Type") or ""
            if "charset=" in ctype:
                charset = ctype.split("charset=")[-1].split(";")[0].strip() or "utf-8"
            userinfo = parse_userinfo(
                resp.headers.get("subscription-userinfo")
                or resp.headers.get("Subscription-Userinfo")
                or ""
            )
    except urllib.error.HTTPError as e:
        raise SubsError(f"下载失败：HTTP {e.code} {e.reason}") from e
    except urllib.error.URLError as e:
        raise SubsError(f"下载失败：{e.reason}（可先让 FlClash 开着系统代理再试）") from e
    except Exception as e:
        raise SubsError(f"下载失败：{e}") from e
    if not raw:
        raise SubsError("下载到的内容为空")
    try:
        text = raw.decode(charset, "ignore")
    except LookupError:
        text = raw.decode("utf-8", "ignore")
    return {"text": text, "userinfo": userinfo}


def download(url: str, timeout: int = 40) -> str:
    """只要原文的老接口，内部走 download_full。"""
    return download_full(url, timeout)["text"]


def parse(text: str) -> dict:
    """校验并统计。不是 mihomo 配置就抛错，顺手识别 base64 订阅。"""
    text = text or ""
    if not text.strip():
        raise SubsError("内容为空")
    try:
        data = yaml.safe_load(text)
    except Exception as e:
        raise SubsError(f"不是合法 YAML：{e}") from e
    if not isinstance(data, dict):
        raise SubsError("YAML 顶层不是字典，不像 mihomo 配置")
    if not data.get("proxies"):
        # 常见误投：机场给的 base64 节点列表（ss:// / vmess:// 一堆）
        probe = text.strip()
        try:
            decoded = base64.b64decode(probe + "=" * (-len(probe) % 4)).decode("utf-8", "ignore")
        except Exception:
            decoded = ""
        if "://" in decoded:
            raise SubsError(
                "这是 base64 编码的节点列表，不是 mihomo 配置文件。\n"
                "请在机场后台选「Clash / mihomo」订阅格式，再复制那个链接。"
            )
        raise SubsError("配置里没有 proxies 段，不像 Clash/mihomo 订阅")
    groups = [g for g in (data.get("proxy-groups") or []) if isinstance(g, dict)]
    return {
        "proxies": len(data.get("proxies") or []),
        "groups": len(groups),
        "rules": len(data.get("rules") or []),
        "group_names": [str(g.get("name")) for g in groups],
    }


def meta_path(root, cfg: dict) -> pathlib.Path:
    """订阅的附加信息（流量/到期）另存一个小 json，不污染订阅原文。"""
    root = pathlib.Path(root)
    target = root / str(cfg.get("subscription_file", "profiles/subscription.yaml"))
    return target.parent / "subscription.meta.json"


def save(root, cfg: dict, text: str, url: str = "", label: str = "",
         userinfo: dict | None = None) -> dict:
    """落盘到 profiles/subscription.yaml 并回写 config.json 的记录字段。

    userinfo 传 dict 时覆盖 subscription.meta.json；传 None 时保留旧值
    （本地文件导入没有响应头，不该把已有的流量信息抹掉）。
    """
    stats = parse(text)
    root = pathlib.Path(root)
    target = root / str(cfg.get("subscription_file", "profiles/subscription.yaml"))
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        stamp = time.strftime("%Y%m%d_%H%M%S")
        target.with_suffix(f".yaml.bak-{stamp}").write_bytes(target.read_bytes())
    target.write_text(text, encoding="utf-8")
    cfg["subscription_url"] = url or cfg.get("subscription_url", "")
    if label:
        cfg["subscription_label"] = label
    stats["path"] = str(target)
    stats["mtime"] = target.stat().st_mtime
    if isinstance(userinfo, dict):
        mp = meta_path(root, cfg)
        try:
            mp.write_text(
                json.dumps({"userinfo": userinfo, "updated_at": stats["mtime"]},
                           ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            stats["userinfo"] = userinfo
        except Exception:
            pass
    return stats


def meta(root, cfg: dict) -> dict:
    """读当前订阅的状态（不联网）。"""
    root = pathlib.Path(root)
    target = root / str(cfg.get("subscription_file", "profiles/subscription.yaml"))
    out = {
        "path": str(target),
        "url": str(cfg.get("subscription_url") or ""),
        "label": str(cfg.get("subscription_label") or ""),
        "exists": target.exists(),
        "userinfo": {},
    }
    mp = meta_path(root, cfg)
    if mp.exists():
        try:
            extra = json.loads(mp.read_text(encoding="utf-8"))
            if isinstance(extra.get("userinfo"), dict):
                out["userinfo"] = extra["userinfo"]
            if extra.get("updated_at"):
                out["userinfo_updated_at"] = float(extra["updated_at"])
        except Exception:
            pass
    if target.exists():
        out["mtime"] = target.stat().st_mtime
        try:
            out.update(parse(target.read_text(encoding="utf-8", errors="ignore")))
        except Exception as e:
            out["error"] = str(e)
    return out


def fmt_size(n) -> str:
    try:
        n = float(n)
    except Exception:
        return "—"
    if n < 1024:
        return f"{int(n)} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    if n < 1024 ** 3:
        return f"{n / 1024 / 1024:.2f} MB"
    if n < 1024 ** 4:
        return f"{n / 1024 ** 3:.2f} GB"
    return f"{n / 1024 ** 4:.2f} TB"


def traffic_line(userinfo: dict) -> str:
    """把 userinfo 折成一行给人看的文字；没有数据返回空串。"""
    if not userinfo:
        return ""
    up = int(userinfo.get("upload") or 0)
    dn = int(userinfo.get("download") or 0)
    total = int(userinfo.get("total") or 0)
    used = up + dn
    if total <= 0:
        return f"流量：已用 {fmt_size(used)}（机场未给出总量）"
    left = max(0, total - used)
    pct = min(100.0, used / total * 100) if total else 0.0
    return (
        f"流量：已用 {fmt_size(used)} / {fmt_size(total)}"
        f"（剩 {fmt_size(left)}，{pct:.1f}%）"
    )


def expire_line(userinfo: dict) -> str:
    """到期时间；expire 是 Unix 秒，0 或不合法返回空串。"""
    if not userinfo:
        return ""
    exp = int(userinfo.get("expire") or 0)
    if exp <= 0:
        return ""
    when = time.strftime("%Y-%m-%d", time.localtime(exp))
    days = int((exp - time.time()) // 86400)
    if days < 0:
        return f"到期：{when}（已过期 {-days} 天）"
    return f"到期：{when}（剩 {days} 天）"

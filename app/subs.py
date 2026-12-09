"""订阅：识别地址 / 下载 / 校验 / 落盘 / 统计。

只认 Clash·mihomo 格式（yaml 里带 proxies）。机场那种 base64 节点列表
不是配置文件，mihomo 吃不了，这里直接给明确报错，不做猜测式转换。
"""
import base64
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


def download(url: str, timeout: int = 40) -> str:
    """下载订阅原文。

    默认走系统代理（urllib 在 Windows 会读注册表里的代理设置），
    所以 FlClash 的系统代理开着时，墙外的订阅地址也能拿到。
    """
    url = (url or "").strip()
    if not looks_like_url(url):
        raise SubsError("订阅地址要以 http:// 或 https:// 开头")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            charset = "utf-8"
            ctype = resp.headers.get("Content-Type") or ""
            if "charset=" in ctype:
                charset = ctype.split("charset=")[-1].split(";")[0].strip() or "utf-8"
    except urllib.error.HTTPError as e:
        raise SubsError(f"下载失败：HTTP {e.code} {e.reason}") from e
    except urllib.error.URLError as e:
        raise SubsError(f"下载失败：{e.reason}（可先让 FlClash 开着系统代理再试）") from e
    except Exception as e:
        raise SubsError(f"下载失败：{e}") from e
    if not raw:
        raise SubsError("下载到的内容为空")
    try:
        return raw.decode(charset, "ignore")
    except LookupError:
        return raw.decode("utf-8", "ignore")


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


def save(root, cfg: dict, text: str, url: str = "", label: str = "") -> dict:
    """落盘到 profiles/subscription.yaml 并回写 config.json 的记录字段。"""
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
    }
    if target.exists():
        out["mtime"] = target.stat().st_mtime
        try:
            out.update(parse(target.read_text(encoding="utf-8", errors="ignore")))
        except Exception as e:
            out["error"] = str(e)
    return out


def fmt_size(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / 1024 / 1024:.2f} MB"

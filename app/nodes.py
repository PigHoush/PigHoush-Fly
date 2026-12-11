"""节点与策略组：读 /proxies、切节点、测延迟。全部走 mihomo 控制 API。"""
import urllib.parse

import yaml

GROUP_TYPES = {"Selector", "URLTest", "Fallback", "LoadBalance", "Relay"}
# 这些是内置出口，不是可选节点
BUILTIN_TYPES = {"Direct", "Reject", "RejectDrop", "Compatible", "Pass"}
# 机场惯用的"伪节点"：拿节点名当公告板
INFO_NAME_HINTS = ("剩余流量", "官网", "到期", "套餐", "过期", "重置", "客服", "群组", "订阅", "流量")
TEST_URL = "http://www.gstatic.com/generate_204"


def _is_info_node(name: str) -> bool:
    return any(h in name for h in INFO_NAME_HINTS)


def _proxies(api) -> dict:
    return api.call("/proxies").get("proxies") or {}


def groups(api, hide_info: bool = True) -> list:
    """返回 [{name,type,now,all,count}]，按组名排序，GLOBAL 置顶。"""
    data = _proxies(api)
    out = []
    for name, info in data.items():
        if str(info.get("type")) not in GROUP_TYPES:
            continue
        members = [str(x) for x in (info.get("all") or [])]
        if hide_info:
            members = [
                m for m in members
                if m not in ("DIRECT", "REJECT", "REJECT-DROP", "PASS", "COMPATIBLE")
                and str((data.get(m) or {}).get("type")) not in BUILTIN_TYPES
                and not _is_info_node(m)
            ]
        if not members:
            continue
        out.append({
            "name": str(name),
            "type": str(info.get("type")),
            "now": str(info.get("now") or ""),
            "all": members,
            "count": len(members),
        })
    out.sort(key=lambda g: (g["name"] != "GLOBAL", g["name"]))
    return out


def node_info(api, name: str) -> dict:
    data = _proxies(api)
    info = data.get(name) or {}
    hist = (info.get("history") or [])
    last = hist[-1] if hist else {}
    return {
        "name": name,
        "type": str(info.get("type") or ""),
        "alive": bool(info.get("alive", True)),
        "delay": int(last.get("delay") or 0) if last else None,
    }


def select(api, group: str, name: str) -> None:
    """把某个组的当前节点切到 name。"""
    api.call("/proxies/" + urllib.parse.quote(str(group), safe=""), "PUT", {"name": str(name)})


def delay(api, name: str, url: str = None, timeout_ms: int = 5000):
    """单节点测速。返回毫秒数；失败返回 None（超时、节点不可用都算 None）。

    url 为空时用默认 TEST_URL；界面会传 config.json 的 test_url（机场对默认
    地址不通时，整组测速会全红，其实节点能用）。
    """
    url = str(url or TEST_URL)
    q = urllib.parse.urlencode({"url": url, "timeout": timeout_ms})
    path = "/proxies/" + urllib.parse.quote(str(name), safe="") + "/delay?" + q
    try:
        resp = api.call(path, timeout=max(6.0, timeout_ms / 1000 + 3))
    except TypeError:
        # 老版本 Api.call 不接 timeout，退回默认超时
        try:
            resp = api.call(path)
        except Exception:
            return None
    except Exception:
        return None
    if isinstance(resp, dict) and resp.get("delay"):
        try:
            return int(resp["delay"])
        except Exception:
            return None
    return None


def delay_color(ms):
    """延迟配色：绿 / 黄 / 橙 / 红 / 灰（超时）。"""
    if ms is None:
        return "#6b7688"      # 未测 / 超时
    if ms <= 0:
        return "#e05561"      # 明确失败
    if ms < 100:
        return "#3ba55d"
    if ms < 300:
        return "#d6b24a"
    if ms < 800:
        return "#e08a4a"
    return "#e05561"


def delay_text(ms) -> str:
    if ms is None:
        return "—"
    if ms <= 0:
        return "超时"
    return f"{ms} ms"


def local_groups(cfg, root, hide_info: bool = True) -> list:
    """内核没起时的兜底：直接从订阅文件里读组和成员，让界面先能看。"""
    import pathlib
    p = pathlib.Path(root) / str(cfg.get("subscription_file", "profiles/subscription.yaml"))
    if not p.exists():
        return []
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8", errors="ignore")) or {}
    except Exception:
        return []
    pnames = [str(k) for k in (data.get("proxies") or {}).keys()] if isinstance(data.get("proxies"), dict) else []
    if not pnames:
        # 订阅里 proxies 通常是 list[{name:..}]
        pnames = [str(x.get("name")) for x in (data.get("proxies") or []) if isinstance(x, dict) and x.get("name")]
    out = []
    for g in (data.get("proxy-groups") or []):
        if not isinstance(g, dict):
            continue
        members = []
        for m in (g.get("proxies") or []):
            m = str(m)
            if hide_info and (m in ("DIRECT", "REJECT", "REJECT-DROP", "PASS") or _is_info_node(m)):
                continue
            members.append(m)
        members += [t for t in (g.get("use") or [])]
        if not members:
            continue
        out.append({
            "name": str(g.get("name") or ""),
            "type": str(g.get("type") or ""),
            "now": "",
            "all": members,
            "count": len(members),
        })
    if pnames and not out:
        if hide_info:
            pnames = [n for n in pnames if not _is_info_node(n)]
        out = [{"name": "全部节点", "type": "local", "now": "", "all": pnames, "count": len(pnames)}]
    out.sort(key=lambda g: (g["name"] != "GLOBAL", g["name"]))
    return out

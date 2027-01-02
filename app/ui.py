"""PigHoush Fly 主界面（PySide6，深色，与 PigHoush 其它工具同一套视觉）。"""
import collections
import ctypes
import datetime
import csv
import json
import os
import pathlib
import subprocess
import sys
import time
import traceback
import urllib.request
from ctypes import wintypes

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import (QAction, QBrush, QColor, QFont, QIcon, QLinearGradient,
                              QPainter, QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QFrame, QHBoxLayout,
    QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QMainWindow, QMenu, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSpinBox, QSplitter,
    QSizePolicy, QSystemTrayIcon, QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

import autostart
import appnames
import cfg as C
import nodes
import subs
import updater
import winproxy
from core import Api, ApiError, Core, daemon_installed as _daemon_ready, resolve_proxy_leaf

IS_WIN = os.name == "nt"

# 字体：Windows 用雅黑，macOS 用苹方；等宽同理（Consolas / Menlo）。
FONT_UI = "Microsoft YaHei UI" if IS_WIN else "PingFang SC"
FONT_MONO = "Consolas" if IS_WIN else "Menlo"
FONT_STACK = ('"Microsoft YaHei UI","Segoe UI"' if IS_WIN
              else '"PingFang SC","Helvetica Neue","Hiragino Sans GB"')

import string

# 色板两套：深色基准取 base.css 的 :root，浅色取 theme-light.css
_PALETTES = {
    "dark": {
        "bg": "#0d1117", "card": "#161d28", "field": "#1e2836",
        "line": "#283446", "line2": "#35465c",
        "text": "#eef5ff", "muted": "#9fb1c7", "dim": "#72849b",
        "topbar": "#0b1017", "sidebar": "#0b1017",
        "hover": "#263447", "press": "#182230",
        "head": "#1a2330", "log": "#0f1621",
        "scroll": "rgba(160,177,199,66)",
        "sel": "#22344b", "nav_active": "#1b2d43",
        "hero_from": "#142b47", "hero_to": "#151c26", "hero_border": "#2d4a6c",
        "danger_bg": "#2a1b1e", "danger_line": "#6b2f36", "danger": "#f87171",
        "primary_hover": "#63a9ee",
    },
    "light": {
        "bg": "#f4f8fd", "card": "#ffffff", "field": "#f7fbff",
        "line": "#dce8f5", "line2": "#c3d9ee",
        "text": "#1c2e42", "muted": "#5f748a", "dim": "#93a7bb",
        "topbar": "#f8fbff", "sidebar": "#f8fbff",
        "hover": "#eef5fd", "press": "#e5f0fb",
        "head": "#f3f8fe", "log": "#f7fbff",
        "scroll": "rgba(120,150,175,80)",
        "sel": "#e1eefb", "nav_active": "#e4f0fc",
        "hero_from": "#e4f2ff", "hero_to": "#ffffff", "hero_border": "#c4dcf2",
        "danger_bg": "#fdecef", "danger_line": "#fbc8d1", "danger": "#c5304e",
        "primary_hover": "#3f8bdb",
    },
}

_STYLE_TPL = string.Template("""/* PigHoush Fly —— FlClash 式侧栏/卡片，色板集中在 _PALETTES */
QWidget { background:$bg; color:$text; font-family:$fontstack; font-size:13px; }
QFrame#card { background:$card; border:1px solid $line; border-radius:16px; }
QFrame#hero { background:qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $hero_from, stop:1 $hero_to); border:1px solid $hero_border; border-radius:18px; }
QFrame#sidebar { background:$sidebar; border:none; border-right:1px solid $line; }
QFrame#sidecard { background:$field; border:1px solid $line; border-radius:12px; }
QFrame#statusPill { background:$card; border:1px solid $line; border-radius:16px; }
QFrame#pagehead { background:transparent; border:none; }
QWidget#brandText { background:transparent; }
QFrame#topbar { background:$topbar; border:none; border-bottom:1px solid $line; }
QLabel#title { font-size:19px; font-weight:700; color:$text; background:transparent; letter-spacing:0.3px; }
QLabel#sub { color:$dim; font-size:11.5px; background:transparent; letter-spacing:0.4px; }
QLabel#sec { color:$muted; font-size:11.5px; font-weight:600; letter-spacing:1.2px; background:transparent; }
QLabel#pageTitle { font-size:24px; font-weight:700; color:$text; background:transparent; letter-spacing:0.2px; }
QLabel#pageSub { color:$dim; font-size:12px; background:transparent; }
QLabel#sideValue { color:$text; font-size:12.5px; background:transparent; font-family:Consolas; }
QLabel#statusText { color:$muted; font-size:12px; font-weight:600; background:transparent; }
QLabel { background:transparent; }
QLabel#metric { font-size:22px; font-weight:600; color:$text; background:transparent; }
QLabel#dot_on { color:#3DBB86; font-size:16px; background:transparent; }
QLabel#dot_off { color:$dim; font-size:16px; background:transparent; }
QCheckBox#proc { color:$text; }
QCheckBox#procdim { color:$dim; }
QPushButton { background:$field; border:1px solid $line2; border-radius:10px; padding:7px 14px; color:$text; }
QPushButton:hover { background:$hover; border-color:#4E9BE8; }
QPushButton:pressed { background:$press; }
QPushButton:disabled { color:$dim; border-color:$line; }
QPushButton#primary { background:#4E9BE8; border:1px solid #4E9BE8; color:#ffffff; font-weight:600; }
QPushButton#primary:hover { background:$primary_hover; border-color:$primary_hover; }
QPushButton#ghost { background:transparent; border:1px solid $line2; color:$muted; font-weight:600; }
QPushButton#ghost:hover { color:#4E9BE8; border-color:#4E9BE8; background:$hover; }
QPushButton#icon { background:transparent; border:1px solid $line2; border-radius:17px; padding:0; color:$muted; font-size:15px; }
QPushButton#icon:hover { color:#4E9BE8; border-color:#4E9BE8; background:$hover; }
QPushButton#danger { background:$danger_bg; border:1px solid $danger_line; color:$danger; }
QPushButton#danger:hover { border-color:$danger; }
QPushButton#nav { background:transparent; border:1px solid transparent; border-radius:12px; padding:10px 14px; color:$muted; text-align:left; font-weight:600; }
QPushButton#nav:hover { background:$hover; color:$text; border-color:$line; }
QPushButton#nav:checked { background:$nav_active; color:$text; border-color:$line2; }
QPushButton#nav[compact="true"] { text-align:center; padding-left:0; font-size:17px; }
QLineEdit, QSpinBox, QComboBox { background:$field; border:1px solid $line2; border-radius:10px; padding:6px 10px; color:$text; selection-background-color:#4E9BE8; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border-color:#4E9BE8; }
QComboBox::drop-down { border:none; width:18px; }
QComboBox QAbstractItemView { background:$card; border:1px solid $line2; selection-background-color:$sel; color:$text; }
QPlainTextEdit { background:$log; border:1px solid $line; border-radius:12px; color:$muted; font-family:Consolas; font-size:12px; selection-background-color:#4E9BE8; }
QTableWidget { background:$card; border:none; gridline-color:$line; selection-background-color:$sel; selection-color:$text; color:$text; }
QTableWidget::item { padding:4px 6px; }
QHeaderView::section { background:$head; color:$muted; border:none; border-bottom:1px solid $line; padding:6px; font-size:12px; }
QListWidget { background:$card; border:1px solid $line; border-radius:12px; color:$text; }
QListWidget::item { padding:7px 6px; color:$muted; }
QListWidget::item:selected { background:$sel; color:$text; border-left:2px solid #4E9BE8; }
QTabWidget::pane { border:none; background:$bg; }
QTabBar::tab { background:transparent; color:$muted; padding:8px 18px; border:none; border-bottom:2px solid transparent; }
QTabBar::tab:selected { color:$text; border-bottom:2px solid #4E9BE8; }
QTabBar::tab:hover { color:$text; }
QCheckBox { padding:3px 4px; color:$text; }
QCheckBox::indicator { width:14px; height:14px; border:1px solid $line2; border-radius:4px; background:$field; }
QCheckBox::indicator:checked { background:#4E9BE8; border-color:#4E9BE8; }
QProgressBar { background:$field; border:1px solid $line; border-radius:7px; min-height:14px; max-height:14px; text-align:center; color:$dim; font-size:10px; }
QProgressBar::chunk { background:#4E9BE8; border-radius:6px; }
QMenu { background:$card; border:1px solid $line2; color:$text; padding:4px; }
QMenu::item { padding:6px 22px 6px 18px; border-radius:6px; }
QMenu::item:selected { background:$sel; color:$text; }
QMenu::separator { height:1px; background:$line; margin:4px 8px; }
QScrollArea { border:none; background:transparent; }
QScrollBar:vertical { background:transparent; width:9px; margin:0; }
QScrollBar::handle:vertical { background:$scroll; border-radius:4px; min-height:28px; }
QScrollBar::add-line, QScrollBar::sub-line { height:0; }
QSplitter::handle { background:$line; }
""")


def style_for(theme: str = "dark") -> str:
    pal = dict(_PALETTES.get(theme) or _PALETTES["dark"])
    pal["fontstack"] = FONT_STACK
    return _STYLE_TPL.substitute(pal)


STYLE = style_for("dark")
MODE_LABEL = {"rule": "规则", "global": "全局", "direct": "直连"}
# 托盘里那一条自启勾选的文案，按系统里的真实状态走（不跟 config.json 走，配置可能和实况不一致）
if IS_WIN:
    RUNLOGIN_TRAY_TEXT = {
        "none": "开机自启",
        "run": "开机自启（普通·不带 TUN）",
        "task": "开机自启（计划任务·带 TUN）",
    }
else:
    RUNLOGIN_TRAY_TEXT = {
        "none": "开机自启",
        "run": "开机自启（登录时启动）",
        "task": "开机自启（登录时启动·带 TUN）",
    }

ASSETS = pathlib.Path(__file__).resolve().parent / "assets"


def icon_pixmap(size: int = 64, theme: str = "dark", dy: int = 0) -> QPixmap:
    """品牌 logo（方形透明版）。深色皮肤用白版，浅色皮肤用黑版；读不到就退回字母 P。dy 为垂直微调（负值向上）。"""
    names = ("logo.png", "logo-white.png") if theme == "dark" else ("logo-dark.png", "logo.png")
    for name in names:
        f = ASSETS / name
        if f.exists():
            pm = QPixmap(str(f))
            if not pm.isNull():
                pm = pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                if dy:
                    canvas = QPixmap(size, size)
                    canvas.fill(Qt.transparent)
                    p = QPainter(canvas)
                    p.drawPixmap(0, dy, pm)
                    p.end()
                    return canvas
                return pm
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#4E9BE8"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, size - 4, size - 4, 14, 14)
    p.setPen(QColor("#ffffff"))
    f = QFont(FONT_UI, int(size * 0.42))
    f.setBold(True)
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, "P")
    p.end()
    return pm


def app_icon(theme: str = "dark") -> QIcon:
    """窗口 / 标题栏 / 任务栏 / 托盘：圆角底 App 图标。深色用 app.ico（深底白墨），浅色用 app-dark.ico（浅底黑墨），九档 16–256。"""
    if theme == "light":
        for n in ("app-dark.ico", "logo-dark.png"):
            f = ASSETS / n
            if f.exists():
                ic = QIcon(str(f))
                if not ic.isNull():
                    return ic
    ico = ASSETS / "app.ico"
    if ico.exists():
        ic = QIcon(str(ico))
        if not ic.isNull():
            return ic
    return QIcon(icon_pixmap(64, theme))


_TH32CS_SNAPPROCESS = 0x00000002
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_MAX_PATH = 520


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def running_processes() -> dict:
    """进程名（小写）→ 可执行文件完整路径；受保护进程取不到路径时给空串。

    Windows：Toolhelp 快照 + QueryFullProcessImageName（普通权限就能查大多数进程，
    系统级受保护进程会失败，跳过即可），整轮约 30–60 ms。这里不能退回 tasklist 拿名字，
    因为中文名要靠快捷方式/注册表按**路径**对上。
    macOS：`ps -axo comm=`，进程名取可执行路径末段（与 mihomo 的 PROCESS-NAME 口径一致）。
    """
    if not IS_WIN:
        try:
            text = subprocess.run(["ps", "-axo", "comm="], capture_output=True,
                                  text=True, timeout=15).stdout
        except Exception:                                      # noqa: BLE001
            return {}
        out = {}
        for ln in text.splitlines():
            p = ln.strip()
            if not p:
                continue
            if "/" in p:
                out.setdefault(pathlib.Path(p).name.lower(), p)
            else:
                out.setdefault(p.lower(), "")
        return out

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                               wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]

    out = {}
    snap = k32.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
    if snap and snap != wintypes.HANDLE(-1).value:
        try:
            entry = _PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
            ok = k32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                name = (entry.szExeFile or "").lower()
                if name.endswith(".exe") and name not in out:
                    path = ""
                    h = k32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False,
                                        entry.th32ProcessID)
                    if h:
                        try:
                            buf = ctypes.create_unicode_buffer(_MAX_PATH)
                            size = wintypes.DWORD(_MAX_PATH)
                            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                                path = buf.value
                        finally:
                            k32.CloseHandle(h)
                    out[name] = path
                ok = k32.Process32NextW(snap, ctypes.byref(entry))
        finally:
            k32.CloseHandle(snap)
    if out:
        return out

    # 兜底：快照失败（极少数受限环境）时退回 tasklist，只有名字没有路径
    try:
        text = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True, timeout=12,
        ).stdout.decode("gbk", "ignore")
        for row in csv.reader(text.splitlines()):
            if row:
                name = row[0].strip().lower()
                if name.endswith(".exe"):
                    out.setdefault(name, "")
    except Exception:
        pass
    return out


class RateGraph(QWidget):
    """基座式速率趋势曲线：向下填充面积 + 描边，滚动 60 秒。

    视觉照 _PigHoush UI 基座 monitor.js 的曲线：深底 #1a1d23、淡网格、
    面积渐变由实到透、2px 描边；下行 #4E9BE8，上行 #4ade80。
    """

    N = 60
    DOWN = QColor("#4E9BE8")
    UP = QColor("#4ade80")

    def __init__(self, theme: str = "dark"):
        super().__init__()
        self.up = collections.deque([0.0] * self.N, maxlen=self.N)
        self.down = collections.deque([0.0] * self.N, maxlen=self.N)
        self.setMinimumHeight(108)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.theme = theme
        self._apply_theme()

    def set_theme(self, theme: str):
        self.theme = theme
        self._apply_theme()

    def _apply_theme(self):
        if self.theme == "light":
            self.bg = QColor("#ffffff")
            self.grid_color = QColor(47, 67, 86, 22)
            self.label_color = QColor("#64788c")
        else:
            self.bg = QColor("#1a1d23")
            self.grid_color = QColor(148, 163, 184, 26)
            self.label_color = QColor("#9aa1ad")
        self.update()

    def push(self, up_bps, down_bps):
        self.up.append(max(0.0, float(up_bps)))
        self.down.append(max(0.0, float(down_bps)))
        self.update()

    @staticmethod
    def _fmt(bps: float) -> str:
        if bps >= 1024 * 1024:
            return f"{bps / 1024 / 1024:.1f}M/s"
        if bps >= 1024:
            return f"{bps / 1024:.0f}K/s"
        return f"{int(bps)}B/s"

    def _scale(self) -> float:
        peak = max(max(self.up), max(self.down), 1.0)
        # 给峰值留 25% 顶空，最小 64 KB/s，避免小流量时曲线贴顶
        return max(peak * 1.25, 64 * 1024)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(0, 0, -1, -1)
        p.setPen(Qt.NoPen)
        p.setBrush(self.bg)
        p.drawRoundedRect(r, 10, 10)

        top = r.top() + 26
        bot = r.bottom() - 10
        h = max(1, bot - top)
        left = r.left() + 10
        right = r.right() - 10
        w = max(1, right - left)

        # 网格
        p.setPen(QPen(self.grid_color, 1))
        for k in range(1, 4):
            y = top + h * k / 4
            p.drawLine(left, int(y), right, int(y))

        scale = self._scale()
        step = w / (self.N - 1)

        def curve(data, color):
            path = QPainterPath()
            pts = []
            for i, v in enumerate(data):
                x = left + i * step
                y = bot - min(1.0, v / scale) * h
                pts.append((x, y))
            path.moveTo(pts[0][0], pts[0][1])
            for x, y in pts[1:]:
                path.lineTo(x, y)
            # 面积填充
            fill = QPainterPath(path)
            fill.lineTo(pts[-1][0], bot)
            fill.lineTo(pts[0][0], bot)
            fill.closeSubpath()
            grad = QLinearGradient(0, top, 0, bot)
            c1 = QColor(color)
            c1.setAlpha(110)
            c2 = QColor(color)
            c2.setAlpha(12)
            grad.setColorAt(0.0, c1)
            grad.setColorAt(1.0, c2)
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(grad))
            p.drawPath(fill)
            p.setPen(QPen(color, 2))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)

        curve(self.down, self.DOWN)
        curve(self.up, self.UP)

        # 标题与峰值
        p.setPen(self.label_color)
        f = QFont(FONT_UI, 8)
        p.setFont(f)
        p.drawText(r.adjusted(12, 7, 0, 0), Qt.AlignTop | Qt.AlignLeft, "速率趋势 · 近 60 秒")
        p.setFont(QFont(FONT_MONO, 8))
        p.setPen(self.DOWN)
        p.drawText(r.adjusted(0, 7, -12, 0), Qt.AlignTop | Qt.AlignRight,
                   f"↓ {self._fmt(self.down[-1])}   ↑ {self._fmt(self.up[-1])}")
        p.end()


class Card(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(16, 12, 16, 14)
        self.layout_.setSpacing(8)

    def section(self, text: str):
        lab = QLabel(text)
        lab.setObjectName("sec")
        self.layout_.addWidget(lab)
        return lab


class _DelaySignals(QObject):
    one = Signal(str, object)   # (节点名, 毫秒数或 None)
    done = Signal()


class _DelayTask(QRunnable):
    """单节点测速，跑在线程池里，避免界面卡住。"""

    def __init__(self, api, name: str, sig: _DelaySignals, url: str = ""):
        super().__init__()
        self.api = api
        self.name = name
        self.sig = sig
        self.url = url

    def run(self):
        try:
            ms = nodes.delay(self.api, self.name, self.url or None)
        except Exception:
            ms = None
        self.sig.one.emit(self.name, ms)
        self.sig.done.emit()


class _AutoUpdateSignals(QObject):
    done = Signal(object, str)   # (download_full 的结果或 None, 错误文本)


class _AutoUpdateTask(QRunnable):
    """后台拉订阅。下载最长 40 秒，不能占着 UI 线程。"""

    def __init__(self, url: str, sig: _AutoUpdateSignals):
        super().__init__()
        self.url = url
        self.sig = sig

    def run(self):
        try:
            got = subs.download_full(self.url)
            self.sig.done.emit(got, "")
        except Exception as e:
            self.sig.done.emit(None, str(e))


class _ExitSignals(QObject):
    done = Signal(str, str, str, str)   # (节点名, IP, 地区, 错误)


class _ExitTask(QRunnable):
    """查两件事：当前策略组选的是哪个节点（控制口）+ 真实出口 IP（走代理口）。"""

    def __init__(self, api, proxy_port: int, group: str, sig: _ExitSignals):
        super().__init__()
        self.api = api
        self.proxy_port = proxy_port
        self.group = group
        self.sig = sig

    def run(self):
        node = ""
        try:
            data = (self.api.call("/proxies").get("proxies") or {})
            node = resolve_proxy_leaf(data, self.group)
        except Exception:
            node = ""
        ip = place = err = ""
        try:
            proxy = f"http://127.0.0.1:{int(self.proxy_port)}"
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({"http": proxy, "https": proxy})
            )
            # 主端点用 Cloudflare 的 trace：纯文本、无速率限制、比 ipinfo 稳。
            # ipinfo 匿名访问很容易 429（出口节点是共享 IP），只作兜底。
            try:
                req = urllib.request.Request(
                    "https://www.cloudflare.com/cdn-cgi/trace",
                    headers={"User-Agent": "PigHoushFly/0.6"},
                )
                with opener.open(req, timeout=8) as r:
                    text = r.read().decode("utf-8", "ignore")
                for line in text.splitlines():
                    if line.startswith("ip="):
                        ip = line[3:].strip()
                    elif line.startswith("loc="):
                        place = line[4:].strip()
            except Exception:                                 # noqa: BLE001
                ip = ""
            if not ip:
                req = urllib.request.Request(
                    "https://ipinfo.io/json", headers={"User-Agent": "PigHoushFly/0.6"}
                )
                with opener.open(req, timeout=8) as r:
                    data = json.loads(r.read().decode("utf-8", "ignore"))
                ip = str(data.get("ip") or "")
                place = " ".join(
                    x for x in (data.get("country"), data.get("region"), data.get("city")) if x
                )
        except Exception as e:
            err = str(e)[:80]
        self.sig.done.emit(node, ip, place, err)


class _CoreSignals(QObject):
    done = Signal(str, bool, str)   # (操作, 是否成功, 错误)


class _CoreTask(QRunnable):
    """后台启停/重载内核，避免最长 30 s 的等待阻塞界面。"""

    def __init__(self, op: str, core: Core, sig: _CoreSignals, reason: str = ""):
        super().__init__()
        self.op = op
        self.core = core
        self.sig = sig
        self.reason = reason

    def run(self):
        try:
            if self.op == "start":
                self.core.start()
            elif self.op == "stop":
                self.core.stop(self.reason)
            elif self.op == "reload":
                self.core.reload()
            else:
                raise ValueError(f"未知内核操作：{self.op}")
        except Exception as e:                                 # noqa: BLE001
            self.sig.done.emit(self.op, False, str(e)[:600])
        else:
            self.sig.done.emit(self.op, True, "")


class _UpdateCheckSignals(QObject):
    done = Signal(object, str)   # (Release 信息或 None, 错误)


class _UpdateCheckTask(QRunnable):
    """后台读 GitHub 仓库最新 Release；网络最长 10 秒，不占 UI 线程。"""

    def __init__(self, proxy_port: int, sig: _UpdateCheckSignals):
        super().__init__()
        self.proxy_port = proxy_port
        self.sig = sig

    def run(self):
        try:
            rel = updater.latest_release(self.proxy_port)
            self.sig.done.emit(rel, "")
        except Exception as e:                                 # noqa: BLE001
            self.sig.done.emit(None, str(e)[:300])


class _UpdateDownloadSignals(QObject):
    progress = Signal(int, int)   # (已下载字节, 总字节；总字节未知时 0)
    done = Signal(object, str)    # (待安装信息 dict 或 None, 错误)


class _UpdateDownloadTask(QRunnable):
    """后台下载更新包 → 校验 SHA256 → 解压到 runtime\\update\\stage-<版本>。"""

    def __init__(self, release: dict, proxy_port: int, update_dir: pathlib.Path,
                 sig: _UpdateDownloadSignals):
        super().__init__()
        self.release = release
        self.proxy_port = proxy_port
        self.update_dir = update_dir
        self.sig = sig

    def run(self):
        try:
            info = updater.prepare_update(
                self.release, self.update_dir, proxy_port=self.proxy_port,
                progress=lambda done, total: self.sig.progress.emit(int(done), int(total or 0)),
            )
            self.sig.done.emit(info, "")
        except Exception as e:                                 # noqa: BLE001
            self.sig.done.emit(None, str(e)[:400])


class MainWindow(QMainWindow):
    core_log_line = Signal(str)

    # 窗口最小阈值：再小顶栏（logo + 副标题 + 皮肤按钮 + 状态）和仪表盘四指标就会挤成一团
    MIN_W = 760
    MIN_H = 560
    # 理想尺寸：屏幕上放得下就用它，放不下按可用区域等比收，收不过最小阈值就停在阈值
    PREF_W = 1080
    PREF_H = 960
    PAGE_SUBS = (
        "内核状态、出口与流量一览",
        "运行控制、白名单、系统代理与日志",
        "订阅源、流量与自动更新",
        "策略组、节点与延迟测速",
        "实时连接与进程带宽",
        "当前生效的分流规则",
    )

    def __init__(self):
        super().__init__()
        self.cfg = C.load()
        self.root = pathlib.Path(self.cfg["_root"])
        self.core = Core(self.cfg, self.log)
        self._last_up = 0
        self._last_down = 0
        self._rows = {}
        self._tray = None
        self._quit_hinted = False
        self._groups = []
        self._node_rows = {}
        self._pending_delays = 0
        self._url_masked = False
        self._foreign_last = ""         # 上次告警过的外部系统代理；只在一个新值出现时提示一次
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(8)
        self._log_lines = collections.deque(maxlen=3000)
        # Core 的日志可能来自后台线程：统一走 Qt 信号，由主线程写日志框；
        # 主线程调用时 AutoConnection 仍是直接调用，不引入额外延迟。
        self.core_log_line.connect(self.log)
        self.core.log = self.core_log_line.emit
        self._auto_upd_busy = False
        self._auto_upd_fail_at = 0.0      # 上次自动更新失败的时间，失败后退避
        self._toggle_at = 0.0             # 上次点启停的时间，防连点
        self._core_busy = False
        self._core_op = ""
        self._core_sig = None
        self._quit_requested = False
        self._delay_total = 0             # 本轮测速的节点总数
        self._manual_busy = False         # 手动导入/更新订阅是否在下载
        self._manual_url = ""
        self._manual_sig = None
        self._exit_busy = False
        self._exit_last = 0.0
        self._ver_cache = ""
        self._reload_pending = False      # 订阅换了但内核还没重载
        self._follow_pos = 0              # 内核日志跟随的字节偏移
        self._follow_path = ""
        self._follow_reset = True
        self._auto_test_last = time.time()
        self._conn_sort = None            # (视图, 列, 是否降序)；None = 内核返回顺序
        self._tray_tip_cache = None
        self._run_start = 0.0             # 本次内核启动时间（仪表盘算运行时长）
        self._run_up = 0                  # 本次运行累计上行字节
        self._run_down = 0
        self._update_busy = False         # 正在查更新 / 下载更新包
        self._update_info = None          # 查到的新版本 Release（等用户点「立即更新」）
        self._update_check_sig = None     # 信号对象要留引用，否则被 GC 掉收不到回调
        self._update_dl_sig = None

        self.theme = str(self.cfg.get("theme") or "dark")
        self.setWindowTitle("PigHoush Fly")
        self.setWindowIcon(app_icon(self.theme))
        self._fit_window()
        self._build()
        self._apply_theme(self.theme)

        # 启动自检：上次被强杀/断电时，系统代理可能停在“开着但端口没人听”的状态。
        # 那种状态一进系统就是全断网（所有读系统代理的程序 connection refused），
        # 所以先兜掉再干别的；正常开着且端口通的话这里什么都不做。
        try:
            fixed = winproxy.guard_stale()
            if fixed:
                self.log("[FIX] " + fixed)
        except Exception as e:                                # noqa: BLE001
            self.log(f"[WARN] 系统代理自检失败：{e}")
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self.timer.start()
        self.refresh_processes()

        # 中文名要扫开始菜单 + 卸载注册表，第一次 1–3 秒，丢后台；
        # 建好只置一个标志位，由 _tick 在主线程里重画白名单
        self._names_ready = False
        appnames.warm(self.root, on_done=self._mark_names_ready)

        # 订阅自动更新：每分钟看一次是否到期，启动 4 秒后先看一次
        self.upd_timer = QTimer(self)
        self.upd_timer.setInterval(60_000)
        self.upd_timer.timeout.connect(self._maybe_auto_update)
        self.upd_timer.start()
        QTimer.singleShot(4000, self._maybe_auto_update)

        # 程序自动更新：启动 6 秒后静默查一次 GitHub 最新 Release；
        # 查到新版本只在「版本与更新」卡和托盘提示，不会自己装（要用户点「立即更新」）
        if bool(self.cfg.get("check_update_on_start", True)):
            QTimer.singleShot(6000, lambda: self._check_update(manual=False))

        if self.cfg.get("autostart"):
            QTimer.singleShot(600, self._start_core)

    # ---------------- UI ----------------
    def _mark_names_ready(self):
        """后台线程回调：只翻标志位，不碰任何控件。"""
        self._names_ready = True

    def _fit_window(self):
        """按屏幕可用区域挑初始尺寸，并把下限钉在最小阈值上。

        显示器小（笔记本 1366×768 / 缩放 150%）时不再硬塞 920×720 把窗口顶出屏幕外；
        屏幕够大就还是 920×720，和以前一样。
        """
        self.setMinimumSize(self.MIN_W, self.MIN_H)
        w, h = self.PREF_W, self.PREF_H
        scr = QApplication.primaryScreen()
        av = scr.availableGeometry() if scr is not None else None
        if av is not None and av.width() > 0 and av.height() > 0:
            # 留出任务栏与窗口边框，0.92 / 0.90 是实测 1080p 下既不贴边也不浪费的比例
            w = max(self.MIN_W, min(w, int(av.width() * 0.92)))
            h = max(self.MIN_H, min(h, int(av.height() * 0.90)))
        self.resize(w, h)
        if av is not None:
            fg = self.frameGeometry()
            fg.moveCenter(av.center())
            self.move(fg.topLeft())

    def _build_sidebar(self) -> QFrame:
        """FlClash 式侧栏：品牌 + 页面导航 + 本地代理小卡。窄窗口收成图标栏。"""
        side = QFrame()
        side.setObjectName("sidebar")
        self.sidebar = side
        side.setFixedWidth(264)
        outer = QVBoxLayout(side)
        outer.setContentsMargins(14, 18, 14, 16)
        outer.setSpacing(8)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel()
        self.logo_lab = logo
        # 新版图标是 1:1 方形画布，Fly 的墨迹本身是 2.29:1 的宽扁形；
        # 48px 方框里可见高度只剩约 19px，侧栏里像一条细线，所以放大到 72px 方框（可见约 66×29px）。
        logo.setPixmap(icon_pixmap(72, getattr(self, "theme", "dark"), dy=0))
        logo.setFixedSize(72, 72)
        logo.setStyleSheet("background:transparent;")
        brand.addWidget(logo)
        self.brand_text = QWidget()
        self.brand_text.setObjectName("brandText")
        bt = QVBoxLayout(self.brand_text)
        bt.setContentsMargins(0, 0, 0, 0)
        bt.setSpacing(0)
        t = QLabel('PigHoush <span style="color:#4E9BE8;">Fly</span>')
        t.setObjectName("title")
        bt.addWidget(t)
        self.sub = QLabel("mihomo 内核 · 按进程放行")
        self.sub.setObjectName("sub")
        bt.addWidget(self.sub)
        brand.addWidget(self.brand_text)
        brand.addStretch(1)
        outer.addLayout(brand)

        self.nav_section = QLabel("导航")
        self.nav_section.setObjectName("sec")
        self.nav_section.setContentsMargins(6, 12, 0, 2)
        outer.addWidget(self.nav_section)

        nav_specs = [
            ("◉", "仪表盘"), ("▦", "概览"), ("☁", "订阅"),
            ("⇄", "节点"), ("⇅", "连接"), ("≡", "规则"),
        ]
        self.nav_buttons = []
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for i, (icon, label) in enumerate(nav_specs):
            btn = QPushButton(f"{icon}  {label}")
            btn.setObjectName("nav")
            btn.setCheckable(True)
            btn.setMinimumHeight(42)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(label)
            btn.clicked.connect(lambda _=False, idx=i: self.tabs.setCurrentIndex(idx))
            self.nav_group.addButton(btn, i)
            outer.addWidget(btn)
            self.nav_buttons.append((btn, icon, label))

        outer.addStretch(1)
        self.sidecard = QFrame()
        self.sidecard.setObjectName("sidecard")
        sl = QVBoxLayout(self.sidecard)
        sl.setContentsMargins(12, 10, 12, 10)
        sl.setSpacing(2)
        cap = QLabel("本地代理")
        cap.setObjectName("sub")
        sl.addWidget(cap)
        self.side_addr = QLabel(f"127.0.0.1:{self.cfg.get('port', 7899)}")
        self.side_addr.setObjectName("sideValue")
        sl.addWidget(self.side_addr)
        outer.addWidget(self.sidecard)
        return side

    def _build_page_header(self) -> QFrame:
        """内容区顶部：页面标题 + 状态胶囊 + 主题按钮。"""
        bar = QFrame()
        bar.setObjectName("pagehead")
        row = QHBoxLayout(bar)
        row.setContentsMargins(18, 16, 18, 6)
        row.setSpacing(12)
        tbox = QVBoxLayout()
        tbox.setSpacing(2)
        self.page_title = QLabel("仪表盘")
        self.page_title.setObjectName("pageTitle")
        tbox.addWidget(self.page_title)
        self.page_sub = QLabel("内核状态、出口与流量一览")
        self.page_sub.setObjectName("pageSub")
        tbox.addWidget(self.page_sub)
        row.addLayout(tbox)
        row.addStretch(1)

        pill = QFrame()
        pill.setObjectName("statusPill")
        pill.setFixedHeight(32)
        pl = QHBoxLayout(pill)
        pl.setContentsMargins(12, 0, 12, 0)
        pl.setSpacing(6)
        self.dot = QLabel("●")
        self.dot.setObjectName("dot_off")
        pl.addWidget(self.dot)
        self.state_lab = QLabel("已停止")
        self.state_lab.setObjectName("statusText")
        pl.addWidget(self.state_lab)
        row.addWidget(pill, 0, Qt.AlignVCenter)
        row.addSpacing(4)
        self.btn_theme = QPushButton("◐")
        self.btn_theme.setObjectName("icon")
        self.btn_theme.setFixedSize(34, 34)
        self.btn_theme.setToolTip("切换浅色/深色主题")
        self.btn_theme.clicked.connect(self._toggle_theme)
        row.addWidget(self.btn_theme, 0, Qt.AlignVCenter)
        return bar

    def _sync_sidebar_width(self):
        if not hasattr(self, "sidebar"):
            return
        compact = self.width() < 980
        if compact == getattr(self, "_sidebar_compact", None):
            return
        self._sidebar_compact = compact
        self.sidebar.setFixedWidth(68 if compact else 264)
        if hasattr(self, "logo_lab"):
            sz = 40 if compact else 72
            self.logo_lab.setPixmap(icon_pixmap(sz, getattr(self, "theme", "dark"), dy=0))
            self.logo_lab.setFixedSize(sz, sz)
        if hasattr(self, "brand_text"):
            self.brand_text.setVisible(not compact)
        if hasattr(self, "nav_section"):
            self.nav_section.setVisible(not compact)
        if hasattr(self, "sidecard"):
            self.sidecard.setVisible(not compact)
        for btn, icon, label in getattr(self, "nav_buttons", []):
            btn.setText(icon if compact else f"{icon}  {label}")
            btn.setProperty("compact", bool(compact))
            btn.setToolTip(label)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _sync_nav(self, index: int):
        for i, item in enumerate(getattr(self, "nav_buttons", [])):
            item[0].setChecked(i == index)

    def _sync_page_header(self, index: int):
        if not hasattr(self, "page_title"):
            return
        self.page_title.setText(self.tabs.tabText(index))
        subs = self.PAGE_SUBS
        self.page_sub.setText(subs[index] if 0 <= index < len(subs) else "")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync_sidebar_width()

    def _build(self):
        self.tabs = QTabWidget()
        page_overview = QWidget()
        outer = QVBoxLayout(page_overview)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(12)


        # 控制卡
        ctl = Card()
        row1 = QHBoxLayout()
        self.btn_toggle = QPushButton("启动内核")
        self.btn_toggle.setObjectName("primary")
        self.btn_toggle.clicked.connect(self._toggle_core)
        row1.addWidget(self.btn_toggle)

        self.btn_reload = QPushButton("重载规则")
        self.btn_reload.clicked.connect(self._reload)
        row1.addWidget(self.btn_reload)

        row1.addSpacing(10)
        row1.addWidget(QLabel("策略"))
        self.policy = QComboBox()
        self.policy.addItem("严格白名单（只有勾选的进程走代理）", "whitelist")
        self.policy.addItem("透传订阅（按订阅规则分流）", "passthrough")
        idx = 0 if str(self.cfg.get("policy")) == "whitelist" else 1
        self.policy.setCurrentIndex(idx)
        self.policy.currentIndexChanged.connect(self._save_form)
        row1.addWidget(self.policy, 1)
        ctl.layout_.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("代理端口"))
        self.sp_port = QSpinBox()
        self.sp_port.setRange(1024, 65535)
        self.sp_port.setValue(int(self.cfg.get("port", 7899)))
        self.sp_port.valueChanged.connect(self._save_form)
        row2.addWidget(self.sp_port)

        row2.addWidget(QLabel("控制端口"))
        self.sp_ctrl = QSpinBox()
        self.sp_ctrl.setRange(1024, 65535)
        self.sp_ctrl.setValue(int(self.cfg.get("controller_port", 9099)))
        self.sp_ctrl.valueChanged.connect(self._save_form)
        row2.addWidget(self.sp_ctrl)

        self.addr = QLabel("")
        self.addr.setObjectName("sub")
        row2.addSpacing(6)
        row2.addWidget(self.addr)

        # TUN 开关：这是「按进程放行」能生效的前提（mixed-port 入站拿不到进程名）
        self.cb_tun = QCheckBox("TUN 模式（需管理员）" if IS_WIN else "TUN 模式（需内核守护）")
        self.cb_tun.setToolTip(
            "系统代理入站时内核拿不到进程名，PROCESS 规则会被跳过；\n"
            "开启 TUN 后流量从虚拟网卡进入，进程白名单才真正生效。"
        )
        self.cb_tun.setChecked(bool(self.cfg.get("tun")))
        self.cb_tun.stateChanged.connect(self._save_form)
        row2.addSpacing(10)
        row2.addWidget(self.cb_tun)
        row2.addStretch(1)
        ctl.layout_.addLayout(row2)

        # 系统代理两个按钮单独一行：跟端口、TUN 挤在同一行时，
        # 这一行的最小宽度会到 876，把整页顶到 946，窗口一窄就出横向滚动条
        row_sp = QHBoxLayout()
        row_sp.addWidget(QLabel("系统代理"))
        row_sp.addSpacing(6)
        self.btn_sysproxy = QPushButton("设为系统代理")
        self.btn_sysproxy.clicked.connect(self._set_system_proxy)
        row_sp.addWidget(self.btn_sysproxy)
        self.btn_restore = QPushButton("还原系统代理")
        self.btn_restore.setObjectName("danger")
        self.btn_restore.clicked.connect(self._restore_system_proxy)
        row_sp.addWidget(self.btn_restore)
        row_sp.addSpacing(10)
        self.cb_sys_exit = QCheckBox("退出时还原系统代理")
        self.cb_sys_exit.setToolTip(
            "勾选：退出时按备份恢复接管前的系统代理设置（之前是别的代理也会恢复）。\n"
            "取消：退出时只关闭指向本程序的系统代理，不恢复之前的代理。\n"
            "两种做法都会在内核停止前摘掉指向本程序的代理，避免端口没人听导致断网。"
        )
        self.cb_sys_exit.setChecked(
            str(self.cfg.get("system_proxy_on_exit") or "restore") == "restore"
        )
        self.cb_sys_exit.stateChanged.connect(self._save_sys_exit)
        row_sp.addWidget(self.cb_sys_exit)
        row_sp.addStretch(1)
        ctl.layout_.addLayout(row_sp)

        # 出站模式（对齐同类工具）+ 开机自启
        row3 = QHBoxLayout()
        row3.addWidget(QLabel("出站模式"))
        self.cb_mode = QComboBox()
        self.cb_mode.addItem("规则（按订阅规则分流）", "rule")
        self.cb_mode.addItem("全局（全部走代理）", "global")
        self.cb_mode.addItem("直连（不走代理）", "direct")
        self.cb_mode.setToolTip("切的是内核运行态（PATCH /configs 的 mode），不重启内核；选择会记进 config.json")
        self.cb_mode.activated.connect(self._on_mode_changed)
        _m = self.cb_mode.findData(str(self.cfg.get("mode") or "rule"))
        self.cb_mode.setCurrentIndex(_m if _m >= 0 else 0)
        row3.addWidget(self.cb_mode)
        row3.addSpacing(14)
        row3.addWidget(QLabel("开机自启"))
        self.cb_runlogin = QComboBox()
        for m in autostart.MODES:
            self.cb_runlogin.addItem(autostart.MODE_LABEL.get(m, m), m)
        if IS_WIN:
            self.cb_runlogin.setToolTip(
                "普通：写 HKCU\\...\\Run，登录后拉起界面，但 TUN 起不来。\n"
                "计划任务：ONLOGON + 最高权限，开机即是管理员，TUN 直接可用；\n"
                "创建这一步需要管理员权限（用管理员身份运行一次 PigHoush Fly.exe）。"
            )
        else:
            self.cb_runlogin.setToolTip(
                "两种都写同一个用户级 LaunchAgent（~/Library/LaunchAgents），"
                "登录后自动拉起界面，不需要任何提权。\n"
                "带 TUN 的那档只多一个前提：root 内核守护已安装"
                "（sudo tools/fly/install-core-daemon.sh），因为 macOS 上建 utun 必须是 root。"
            )
        try:
            cur_mode = autostart.mode()
        except Exception:
            cur_mode = "run" if bool(self.cfg.get("run_at_login")) else "none"
        idx = self.cb_runlogin.findData(cur_mode)
        self.cb_runlogin.setCurrentIndex(idx if idx >= 0 else 0)
        self.cb_runlogin.activated.connect(self._on_runlogin_changed)
        row3.addWidget(self.cb_runlogin)

        # 开机自启多半在登录瞬间，弹窗会挡人；配合计划任务用
        self.cb_startmin = QCheckBox("启动时缩到托盘")
        self.cb_startmin.setToolTip("开机自启时不弹窗口，只在托盘待命；双击托盘图标再打开")
        self.cb_startmin.setChecked(bool(self.cfg.get("start_min")))
        self.cb_startmin.stateChanged.connect(self._save_form)
        row3.addSpacing(14)
        row3.addWidget(self.cb_startmin)
        row3.addStretch(1)
        ctl.layout_.addLayout(row3)
        outer.addWidget(ctl)

        # 白名单卡
        wl = Card()
        wl.section("放行白名单 · 只有这些进程走代理")
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索进程名…")
        self.search.textChanged.connect(self._filter_rows)
        bar.addWidget(self.search, 1)
        self.btn_refresh = QPushButton("刷新进程")
        self.btn_refresh.clicked.connect(self.refresh_processes)
        bar.addWidget(self.btn_refresh)
        wl.layout_.addLayout(bar)

        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.host = QWidget()
        self.host_layout = QVBoxLayout(self.host)
        self.host_layout.setContentsMargins(0, 0, 6, 0)
        self.host_layout.setSpacing(2)
        self.host_layout.addStretch(1)
        self.area.setWidget(self.host)
        self.area.setMinimumHeight(210)
        wl.layout_.addWidget(self.area, 1)

        addrow = QHBoxLayout()
        self.new_name = QLineEdit()
        self.new_name.setPlaceholderText(
            "手动添加：chrome.exe 或 re:^firefox" if IS_WIN
            else "手动添加：Doubao 或 re:^firefox"
        )
        addrow.addWidget(self.new_name, 1)
        btn_add = QPushButton("添加")
        btn_add.clicked.connect(self._add_manual)
        addrow.addWidget(btn_add)
        wl.layout_.addLayout(addrow)

        # 进程内分流：白名单进程访问国内域名走直连，其余才走代理。
        # 豆包/夸克这类国产客户端把国内服务也甩到境外节点时会断同步，这里给个开关。
        self.cb_splitdom = QCheckBox(
            f"国内域名直连（{len(self.cfg.get('domestic_domains') or [])} 个域名）"
        )
        self.cb_splitdom.setToolTip(
            "勾上：白名单进程访问国内域名（豆包手机端同步、夸克网盘等）走直连，"
            "只有境外的目的地才走节点。\n"
            "必须开 TUN 才生效；关掉就回到「白名单进程全部走代理」。\n"
            "域名表在 config.json 的 domestic_domains，留空则用内置默认表。"
        )
        self.cb_splitdom.setChecked(bool(self.cfg.get("split_domestic")))
        self.cb_splitdom.stateChanged.connect(self._toggle_splitdom)
        wl.layout_.addWidget(self.cb_splitdom)

        # 白名单进程的 UDP 与国内 IP 直连。
        # 节点的 UDP 转发不稳，QUIC / STUN / NTP 一走节点，实时通道（权限确认、语音、
        # 同步）就断成「点了没反应」，NTP 还会把本机时钟带偏。
        self.cb_udp = QCheckBox("白名单进程的 UDP 也直连（QUIC / STUN / NTP）")
        self.cb_udp.setToolTip(
            "勾上：白名单进程发出的 UDP 一律直连，只有 TCP 的境外目的地才走节点。\n"
            "关掉：UDP 跟着进程兜底规则走节点，实时通道掉线的老问题会回来。\n"
            "开关落 config.json 的 udp_direct。"
        )
        self.cb_udp.setChecked(bool(self.cfg.get("udp_direct", True)))
        self.cb_udp.stateChanged.connect(self._toggle_udp)
        wl.layout_.addWidget(self.cb_udp)

        self.cb_geo = QCheckBox("白名单进程访问国内 IP 也直连")
        self.cb_geo.setToolTip(
            "勾上：白名单进程连到国内 IP（NTP、国内 CDN、回源）走直连，不送出国。\n"
            "按 IP 归属判断，域名表没覆盖到的国内服务也能兜住。\n"
            "开关落 config.json 的 geoip_direct。"
        )
        self.cb_geo.setChecked(bool(self.cfg.get("geoip_direct", True)))
        self.cb_geo.stateChanged.connect(self._toggle_geo)
        wl.layout_.addWidget(self.cb_geo)

        # 常用外网直通：按域名走节点，跟进程无关。
        # git / pip / npm 不是白名单进程，没有这一条它们会落到 MATCH,DIRECT 静默失败。
        frow = QHBoxLayout()
        self.cb_foreign = QCheckBox("")
        self.cb_foreign.setToolTip(
            "勾上：下面的外网域名不管哪个程序在访问（git / pip / npm / 浏览器 / 命令行）都走节点。\n"
            "关掉就回到「只有白名单进程走代理」，其它程序碰到被墙域名会直连失败。\n"
            "域名表点右边「编辑域名…」改，一行一个（写后缀，如 github.com）。"
        )
        self.cb_foreign.setChecked(bool(self.cfg.get("foreign_passthrough", True)))
        self.cb_foreign.stateChanged.connect(self._toggle_foreign)
        frow.addWidget(self.cb_foreign, 1)
        self.btn_foreign = QPushButton("编辑域名…")
        self.btn_foreign.setObjectName("ghost")
        self.btn_foreign.setToolTip("一行一个域名后缀；留空保存 = 用内置默认表")
        self.btn_foreign.clicked.connect(self._edit_foreign_domains)
        frow.addWidget(self.btn_foreign)
        wl.layout_.addLayout(frow)
        self._sync_foreign_label()
        outer.addWidget(wl, 1)

        # 状态卡
        st = Card()
        srow = QHBoxLayout()
        self.lab_conn = self._metric(srow, "活跃连接", "0")
        self.lab_up = self._metric(srow, "上行", "0 B/s")
        self.lab_down = self._metric(srow, "下行", "0 B/s")
        st.layout_.addLayout(srow)
        self.graph = RateGraph()
        st.layout_.addWidget(self.graph)

        # 出口信息：当前策略组的节点 + 实际出口 IP（走本地代理查，30 秒一次）
        exrow = QHBoxLayout()
        self.lab_exit = QLabel("出口：—")
        self.lab_exit.setObjectName("sub")
        self.lab_exit.setTextInteractionFlags(Qt.TextSelectableByMouse)
        exrow.addWidget(self.lab_exit, 1)
        self.btn_exit = QPushButton("刷新出口")
        self.btn_exit.setObjectName("ghost")
        self.btn_exit.clicked.connect(lambda: self._refresh_exit(force=True))
        exrow.addWidget(self.btn_exit)
        st.layout_.addLayout(exrow)

        # 订阅被后台换掉、但内核还在跑旧配置时亮起来
        self.lab_reload = QLabel("")
        self.lab_reload.setStyleSheet("color:#d99b2b;")
        self.lab_reload.setVisible(False)
        st.layout_.addWidget(self.lab_reload)

        # 流量快用完 / 快到期时亮一行红字（每次运行只弹一次托盘气泡）
        self.lab_notice = QLabel("")
        self.lab_notice.setStyleSheet("color:#e05561;")
        self.lab_notice.setVisible(False)
        st.layout_.addWidget(self.lab_notice)
        outer.addWidget(st)

        # 日志（可过滤；「读内核日志」把当天 core-*.log 的尾部拉进来一起过滤）
        logcard = Card()
        loghead = QHBoxLayout()
        lab_log = QLabel("运行日志")
        lab_log.setObjectName("sub")
        loghead.addWidget(lab_log)
        loghead.addSpacing(10)
        self.ed_log_filter = QLineEdit()
        self.ed_log_filter.setPlaceholderText("过滤关键字…")
        self.ed_log_filter.textChanged.connect(self._redraw_log)
        loghead.addWidget(self.ed_log_filter, 1)
        self.cb_log_match = QCheckBox("只看规则命中")
        self.cb_log_match.setToolTip("只保留带 match 的行：内核日志里每条规则的命中记录")
        self.cb_log_match.stateChanged.connect(self._redraw_log)
        loghead.addWidget(self.cb_log_match)
        self.cb_log_follow = QCheckBox("跟随内核日志")
        self.cb_log_follow.setToolTip(
            "勾上后每 2 秒把 logs\\core-今天.log 的新增行追加到下面，过滤照样生效。\n"
            "只在概览页可见时跑；关了内核也不写。"
        )
        self.cb_log_follow.blockSignals(True)
        self.cb_log_follow.setChecked(bool(self.cfg.get("log_follow")))
        self.cb_log_follow.blockSignals(False)
        self.cb_log_follow.toggled.connect(self._save_log_follow)
        loghead.addWidget(self.cb_log_follow)
        self.btn_klog = QPushButton("读内核日志")
        self.btn_klog.setObjectName("ghost")
        self.btn_klog.clicked.connect(self._tail_kernel_log)
        loghead.addWidget(self.btn_klog)

        # 日志级别：调规则时切 debug 才能看到每条规则的匹配过程
        self.cb_log_level = QComboBox()
        self.cb_log_level.addItem("普通日志", "info")
        self.cb_log_level.addItem("调试日志", "debug")
        self.cb_log_level.addItem("只看警告", "warning")
        self.cb_log_level.addItem("只看错误", "error")
        self.cb_log_level.setToolTip("内核日志级别。排查规则不命中时切「调试日志」，日志会明显变多")
        self.cb_log_level.setFixedWidth(96)
        _lv = str(self.cfg.get("log_level") or "info")
        _li = self.cb_log_level.findData(_lv)
        self.cb_log_level.setCurrentIndex(_li if _li >= 0 else 0)
        self.cb_log_level.activated.connect(self._on_log_level_changed)
        loghead.addWidget(self.cb_log_level)
        btn_log_clear = QPushButton("清空")
        btn_log_clear.setObjectName("ghost")
        btn_log_clear.clicked.connect(self._clear_log)
        loghead.addWidget(btn_log_clear)
        logcard.layout_.addLayout(loghead)

        self.logbox = QPlainTextEdit()
        self.logbox.setReadOnly(True)
        self.logbox.setMaximumBlockCount(600)
        self.logbox.setFixedHeight(132)
        logcard.layout_.addWidget(self.logbox)
        outer.addWidget(logcard)

        # 版本与更新：从 GitHub 仓库最新 Release 取版本，点一下下载、校验 SHA256 并替换自身
        upcard = Card()
        upcard.section("版本与更新")
        urow = QHBoxLayout()
        urow.addWidget(QLabel("当前版本"))
        self.lab_update_ver = QLabel(f"v{C.VERSION}")
        self.lab_update_ver.setTextInteractionFlags(Qt.TextSelectableByMouse)
        urow.addWidget(self.lab_update_ver)
        lab_repo = QLabel(f"仓库 {updater.REPO}")
        lab_repo.setObjectName("sub")
        urow.addSpacing(10)
        urow.addWidget(lab_repo)
        urow.addStretch(1)
        self.btn_update_check = QPushButton("检查更新")
        self.btn_update_check.setObjectName("ghost")
        self.btn_update_check.setToolTip("读取 GitHub 仓库最新 Release 的版本号")
        self.btn_update_check.clicked.connect(lambda: self._check_update(manual=True))
        urow.addWidget(self.btn_update_check)
        upcard.layout_.addLayout(urow)

        self.lab_update_status = QLabel("尚未检查更新")
        self.lab_update_status.setObjectName("sub")
        self.lab_update_status.setWordWrap(True)
        self.lab_update_status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        upcard.layout_.addWidget(self.lab_update_status)

        self.pb_update = QProgressBar()
        self.pb_update.setRange(0, 1000)
        self.pb_update.setTextVisible(False)
        self.pb_update.setVisible(False)
        upcard.layout_.addWidget(self.pb_update)

        urow2 = QHBoxLayout()
        self.btn_update_go = QPushButton("立即更新")
        self.btn_update_go.setObjectName("primary")
        self.btn_update_go.setVisible(False)
        self.btn_update_go.clicked.connect(self._start_update)
        urow2.addWidget(self.btn_update_go)
        self.cb_update_auto = QCheckBox("启动时自动检查更新")
        self.cb_update_auto.setToolTip(
            "启动 6 秒后在后台查一次 GitHub 最新版本；发现新版本会在托盘提示并亮出「立即更新」按钮。\n"
            "只检查、不自动安装；勾选状态记在 config.json 的 check_update_on_start。"
        )
        self.cb_update_auto.setChecked(bool(self.cfg.get("check_update_on_start", True)))
        self.cb_update_auto.stateChanged.connect(self._save_update_auto)
        urow2.addWidget(self.cb_update_auto)
        urow2.addStretch(1)
        upcard.layout_.addLayout(urow2)
        outer.addWidget(upcard)

        self.page_overview = page_overview
        # 概览页是整窗最高的一页（控制卡三行 + 白名单 + 曲线 + 日志），
        # 窗口高度不够时硬压会让控件互相重叠，套一层滚动区，装不下就滚
        self.page_overview_scroll = QScrollArea()
        self.page_overview_scroll.setWidgetResizable(True)
        self.page_overview_scroll.setFrameShape(QFrame.NoFrame)
        self.page_overview_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.page_overview_scroll.setWidget(page_overview)
        self.page_dash = self._build_dash_page()
        self.tabs.addTab(self.page_dash, "仪表盘")
        self.tabs.addTab(self.page_overview_scroll, "概览")
        self.tabs.addTab(self._build_subs_page(), "订阅")
        self.page_nodes = self._build_nodes_page()
        self.tabs.addTab(self.page_nodes, "节点")
        self.page_conn = self._build_connections_page()
        self.tabs.addTab(self.page_conn, "连接")
        self.page_rules = self._build_rules_page()
        self.tabs.addTab(self.page_rules, "规则")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.tabs.tabBar().hide()      # 导航改走侧栏，保留 QTabWidget 供页面切换逻辑使用

        root = QWidget()
        row = QHBoxLayout(root)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self._build_sidebar())
        content = QWidget()
        col = QVBoxLayout(content)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self._build_page_header())
        col.addWidget(self.tabs, 1)
        row.addWidget(content, 1)
        self.setCentralWidget(root)
        self._sync_sub_label()
        self._build_tray()
        self._sync_labels()
        self._refresh_exit()
        self._sync_sidebar_width()
        self._sync_nav(self.tabs.currentIndex())
        self._sync_page_header(self.tabs.currentIndex())

    # ---------------- 仪表盘页 ----------------
    def _build_dash_page(self):
        """一屏看全：速率 / 累计 / 出口 / 内核 / 订阅。只读展示，不在这里改配置。"""
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(12)

        top = Card()
        top.setObjectName("hero")
        mrow = QHBoxLayout()
        self.lab_d_dn = self._metric(mrow, "下行", "0 B/s")
        self.lab_d_up = self._metric(mrow, "上行", "0 B/s")
        self.lab_d_conn = self._metric(mrow, "活跃连接", "0")
        self.lab_d_total = self._metric(mrow, "本次累计", "↓0 B ↑0 B")
        mrow.addStretch(1)
        # 仪表盘直接给启停，不必再切回「概览」找按钮；和概览页那个 btn_toggle 是同一个动作
        self.btn_dash_toggle = QPushButton("启动内核")
        self.btn_dash_toggle.setObjectName("primary")
        self.btn_dash_toggle.setMinimumWidth(104)
        self.btn_dash_toggle.setToolTip("等同「概览」页的启动/停止内核")
        self.btn_dash_toggle.clicked.connect(self._toggle_core)
        mrow.addWidget(self.btn_dash_toggle, 0, Qt.AlignVCenter)
        top.layout_.addLayout(mrow)
        outer.addWidget(top)

        gcard = Card()
        self.graph_dash = RateGraph()
        self.graph_dash.setMinimumHeight(176)
        # 卡片会被 stretch 拉高，曲线要跟着撑满；但给一个上限，窗口高时别让
        # 一张空曲线卡吃掉整屏（FlClash 式的首页是卡片组，不是大图表）
        self.graph_dash.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        gcard.setMaximumHeight(360)
        gcard.layout_.addWidget(self.graph_dash)
        outer.addWidget(gcard, 1)

        info = Card()
        irow = QHBoxLayout()
        left = QVBoxLayout()
        left.setSpacing(3)
        lab_exit_t = QLabel("当前出口")
        lab_exit_t.setObjectName("sub")
        left.addWidget(lab_exit_t)
        self.lab_d_exit = QLabel("—")
        self.lab_d_exit.setWordWrap(True)
        self.lab_d_exit.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left.addWidget(self.lab_d_exit)
        left.addStretch(1)
        irow.addLayout(left, 3)

        right = QVBoxLayout()
        right.setSpacing(3)
        lab_core_t = QLabel("内核")
        lab_core_t.setObjectName("sub")
        right.addWidget(lab_core_t)
        self.lab_d_core = QLabel("未运行")
        self.lab_d_core.setWordWrap(True)
        right.addWidget(self.lab_d_core)
        right.addStretch(1)
        irow.addLayout(right, 2)
        info.layout_.addLayout(irow)
        outer.addWidget(info)

        scard = Card()
        srow = QHBoxLayout()
        lab_sub_t = QLabel("订阅")
        lab_sub_t.setObjectName("sub")
        srow.addWidget(lab_sub_t)
        self.pb_dash = QProgressBar()
        self.pb_dash.setRange(0, 1000)
        self.pb_dash.setTextVisible(False)   # 百分比放下面一行，压蓝条上读不清
        srow.addWidget(self.pb_dash, 1)
        scard.layout_.addLayout(srow)
        self.lab_d_sub = QLabel("—")
        self.lab_d_sub.setObjectName("sub")
        scard.layout_.addWidget(self.lab_d_sub)
        outer.addWidget(scard)
        outer.addStretch(1)
        return page

    def _update_dash(self, up_bps: int, down_bps: int, conn_n: int):
        if not hasattr(self, "lab_d_dn"):
            return
        self.lab_d_up.setText(self._rate(up_bps))
        self.lab_d_dn.setText(self._rate(down_bps))
        self.lab_d_conn.setText(str(conn_n))
        self._run_up += max(0, int(up_bps))
        self._run_down += max(0, int(down_bps))
        self.lab_d_total.setText(
            f"↓{subs.fmt_size(self._run_down)} ↑{subs.fmt_size(self._run_up)}"
        )
        self.graph_dash.push(up_bps, down_bps)
        self._dash_cnt = getattr(self, "_dash_cnt", 0) + 1
        if self._dash_cnt % 5 == 0:      # 版本/运行时长这类不用每秒读
            self._sync_dash_core()

    def _sync_dash_core(self):
        if not hasattr(self, "lab_d_core"):
            return
        if self._core_busy:
            self.lab_d_core.setText(self._core_busy_text())
            return
        if not self.core.is_running():
            self.lab_d_core.setText("未运行")
            self._run_start = 0.0
            return
        parts = []
        ver = self._ver_cache or ""
        if not ver:
            try:
                ver = self.core.version() or ""
            except Exception:
                ver = ""
            self._ver_cache = ver
        if ver:
            parts.append(f"mihomo {ver}")
        mode = self.cb_mode.currentData() if hasattr(self, "cb_mode") else ""
        parts.append(MODE_LABEL.get(str(mode), str(mode) or "—"))
        parts.append(self._tun_state_text())
        if self._run_start:
            sec = max(0, int(time.time() - self._run_start))
            h, m = sec // 3600, (sec % 3600) // 60
            parts.append(f"已运行 {h}h{m:02d}m" if h else f"已运行 {m}m{sec % 60:02d}s")
        self.lab_d_core.setText(" · ".join(parts))

    def _tun_state_text(self) -> str:
        """TUN 状态以内核实际配置为准，不照抄 config.json。

        2026-12-29 事故：config.json 里勾了 tun，但内核是旧配置起的
        （tun.enable=false），仪表盘照样显示「TUN 开」，用户以为流量已在走虚拟网卡。
        内核在线时问 /configs；5 秒内复用结果，避免每次刷新都打接口。
        """
        want = bool(self.cfg.get("tun"))
        if not self.core.is_running():
            return "TUN 待启动" if want else "TUN 关"
        now = time.time()
        ts, val = getattr(self, "_tun_probe", (0.0, None))
        if now - ts > 5:
            val = self.core.tun_enabled()
            self._tun_probe = (now, val)
        if val is True:
            return "TUN 开"
        if val is False:
            return "TUN 未生效（勾了未重启）" if want else "TUN 关"
        return "TUN 开" if want else "TUN 关"

    # ---------------- 订阅页 ----------------
    def _build_subs_page(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(12)

        card = Card()
        card.section("订阅地址 · 粘机场给的 Clash / mihomo 链接")
        row = QHBoxLayout()
        self.ed_url = QLineEdit()
        self.ed_url.textEdited.connect(self._on_url_typed)
        self.ed_url.setPlaceholderText("https://…/subscribe?token=…  （要 Clash / mihomo 格式，不是 base64 节点列表）")
        row.addWidget(self.ed_url, 1)
        btn_paste = QPushButton("从剪贴板粘贴")
        btn_paste.clicked.connect(self._paste_clipboard)
        row.addWidget(btn_paste)
        self.btn_import = QPushButton("导入并启用")
        self.btn_import.setObjectName("primary")
        self.btn_import.clicked.connect(self._import_subscription)
        row.addWidget(self.btn_import)
        card.layout_.addLayout(row)

        row2 = QHBoxLayout()
        btn_copy = QPushButton("复制当前地址")
        btn_copy.clicked.connect(self._copy_url)
        row2.addWidget(btn_copy)
        self.btn_update = QPushButton("更新订阅")
        self.btn_update.clicked.connect(self._update_subscription)
        row2.addWidget(self.btn_update)
        btn_file = QPushButton("从本地文件导入")
        btn_file.clicked.connect(self._import_file)
        row2.addWidget(btn_file)
        row2.addStretch(1)
        card.layout_.addLayout(row2)

        self.lab_sub = QLabel("")
        self.lab_sub.setObjectName("sub")
        self.lab_sub.setWordWrap(True)
        self.lab_sub.setTextInteractionFlags(Qt.TextSelectableByMouse)
        card.layout_.addWidget(self.lab_sub)

        # 机场流量与到期：来自订阅响应头 subscription-userinfo
        self.pb_traffic = QProgressBar()
        self.pb_traffic.setRange(0, 1000)
        self.pb_traffic.setValue(0)
        self.pb_traffic.setFormat("机场未返回流量信息")
        card.layout_.addWidget(self.pb_traffic)
        self.lab_traffic = QLabel("")
        self.lab_traffic.setObjectName("sub")
        self.lab_traffic.setWordWrap(True)
        card.layout_.addWidget(self.lab_traffic)
        outer.addWidget(card)

        # 自动更新
        updcard = Card()
        upd = QHBoxLayout()
        upd.addWidget(QLabel("订阅自动更新"))
        self.cb_autoupd = QCheckBox("开启")
        self.cb_autoupd.setChecked(int(self.cfg.get("auto_update_hours") or 0) > 0)
        self.cb_autoupd.setToolTip("启动后检查一次，之后到点自动拉一次；失败只写日志，不弹窗")
        self.cb_autoupd.stateChanged.connect(self._save_auto_update)
        upd.addWidget(self.cb_autoupd)

        self.cb_upd_hours = QComboBox()
        for h in (6, 12, 24, 48):
            self.cb_upd_hours.addItem(f"每 {h} 小时", h)
        _hours = int(self.cfg.get("auto_update_hours") or 0)
        _hi = self.cb_upd_hours.findData(_hours if _hours > 0 else 12)
        self.cb_upd_hours.setCurrentIndex(_hi if _hi >= 0 else 1)
        self.cb_upd_hours.activated.connect(self._save_auto_update)
        upd.addWidget(self.cb_upd_hours)
        upd.addStretch(1)
        self.lab_upd = QLabel("")
        self.lab_upd.setObjectName("sub")
        upd.addWidget(self.lab_upd)
        updcard.layout_.addLayout(upd)
        outer.addWidget(updcard)

        tip = QLabel(
            "导入后订阅会落盘到 profiles\\subscription.yaml（旧文件自动存 .bak-时间戳）。\n"
            "要让内核用上新订阅，回「概览」点「重载规则」。"
        )
        tip.setObjectName("sub")
        tip.setWordWrap(True)
        outer.addWidget(tip)
        outer.addStretch(1)
        return page

    @staticmethod
    def _mask_url(url: str) -> str:
        """显示用：把 token 部分打码，避免截图泄露。"""
        u = url or ""
        if len(u) <= 42:
            return u
        return u[:34] + "…" + u[-6:]

    def _check_sub_notice(self):
        """剩余流量 <10% 或到期 <7 天时在概览亮红字；每次运行只弹一次托盘气泡。"""
        if not hasattr(self, "lab_notice"):
            return
        msgs = []
        try:
            info = (subs.meta(self.root, self.cfg) or {}).get("userinfo") or {}
            total = int(info.get("total") or 0)
            used = int(info.get("upload") or 0) + int(info.get("download") or 0)
            if total > 0:
                left = max(0, total - used)
                if left / total < 0.10:
                    msgs.append(f"订阅流量只剩 {subs.fmt_size(left)}（{left / total * 100:.0f}%）")
            exp = int(info.get("expire") or 0)
            if exp > 0:
                days = (exp - time.time()) / 86400
                if days < 0:
                    msgs.append("订阅已过期")
                elif days < 7:
                    msgs.append(f"订阅 {int(days) + 1} 天内到期")
        except Exception:                                  # noqa: BLE001
            msgs = []
        if not msgs:
            self.lab_notice.setText("")
            self.lab_notice.setVisible(False)
            return
        text = " · ".join(msgs) + "，记得续费或换订阅"
        self.lab_notice.setText(text)
        self.lab_notice.setVisible(True)
        if not getattr(self, "_notice_shown", False):
            self._notice_shown = True
            if self._tray:
                self._tray.showMessage("PigHoush Fly", text, QSystemTrayIcon.Warning, 6000)
            self.log(text)

    def _sync_sub_label(self):
        self._check_sub_notice()
        m = subs.meta(self.root, self.cfg)
        ui = m.get("userinfo") or {}

        # 流量条：有总量画比例，只有已用就写个数字，都没有就说明机场没给
        total = int(ui.get("total") or 0)
        used = int(ui.get("upload") or 0) + int(ui.get("download") or 0)
        if hasattr(self, "pb_traffic"):
            self.pb_traffic.setRange(0, 1000)
            if total > 0:
                self.pb_traffic.setValue(min(1000, int(used / total * 1000)))
                self.pb_traffic.setFormat(f"{used / total * 100:.1f}%")
            elif used:
                self.pb_traffic.setValue(0)
                self.pb_traffic.setFormat(f"已用 {subs.fmt_size(used)}")
            else:
                self.pb_traffic.setValue(0)
                self.pb_traffic.setFormat("机场未返回流量信息")
        if hasattr(self, "lab_traffic"):
            parts = [x for x in (subs.traffic_line(ui), subs.expire_line(ui)) if x]
            self.lab_traffic.setText("  ·  ".join(parts))

        # 仪表盘上的订阅卡跟订阅页同一份数据
        if hasattr(self, "pb_dash"):
            self.pb_dash.setRange(0, 1000)
            if total > 0:
                self.pb_dash.setValue(min(1000, int(used / total * 1000)))
                self.pb_dash.setFormat(f"已用 {used / total * 100:.1f}%")
            else:
                self.pb_dash.setValue(0)
                self.pb_dash.setFormat("机场未返回流量")
            self.lab_d_sub.setText("  ·  ".join(
                x for x in (subs.traffic_line(ui), subs.expire_line(ui)) if x
            ) or "—")

        if not m.get("exists"):
            self.lab_sub.setText("还没有订阅。粘贴地址后点「导入并启用」。")
            return
        t = m.get("mtime")
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else "—"
        txt = (
            f"当前订阅：{m.get('label') or '（未命名）'}\n"
            f"地址：{self._mask_url(m.get('url') or '（本地文件导入，无地址）')}\n"
        )
        if m.get("error"):
            txt += f"状态：读取失败 —— {m['error']}"
        else:
            txt += (
                f"节点 {m.get('proxies', 0)} 个 · 策略组 {m.get('groups', 0)} 个 · 规则 {m.get('rules', 0)} 条\n"
                f"上次更新：{when}"
            )
        self.lab_sub.setText(txt)
        if m.get("url"):
            # 输入框只显示打码地址；完整 URL 只在「复制当前地址」时进剪贴板
            self._url_masked = True
            self.ed_url.setText(self._mask_url(m["url"]))
            self.ed_url.setToolTip("这里显示的是打码地址；要完整地址点「复制当前地址」")

    def _paste_clipboard(self):
        text = QApplication.clipboard().text().strip()
        if not text:
            self.log("剪贴板是空的")
            return
        self._url_masked = False
        self.ed_url.setText(text)
        self.log(f"已从剪贴板取到 {len(text)} 字符，点「导入并启用」生效")

    def _copy_url(self):
        url = str(self.cfg.get("subscription_url") or "")
        if not url:
            self.log("当前没有订阅地址可复制")
            return
        QApplication.clipboard().setText(url)
        self.log("订阅地址已复制到剪贴板")

    def _import_subscription(self, *_, url_override=None):
        url = (url_override if isinstance(url_override, str) else "").strip() or self.ed_url.text().strip()
        if self._url_masked and not isinstance(url_override, str):
            QMessageBox.information(
                self, "输入框里是打码地址",
                "要换订阅，请粘贴完整的新链接；\n只想刷新当前这个订阅，用「更新订阅」。",
            )
            return
        if not subs.looks_like_url(url):
            QMessageBox.warning(self, "地址不对", "订阅地址要以 http:// 或 https:// 开头。")
            return
        if self._manual_busy or self._auto_upd_busy:
            self.log("已经有一个订阅下载在进行，等它结束再点")
            return
        self._manual_busy = True
        self._manual_url = url
        for btn in (getattr(self, "btn_import", None), getattr(self, "btn_update", None)):
            if btn is not None:
                btn.setEnabled(False)
        self.log(f"开始下载订阅（后台）：{self._mask_url(url)}")
        sig = _AutoUpdateSignals(self)
        sig.done.connect(self._on_manual_sub_done)
        self._manual_sig = sig           # 保引用，别被 GC 掉
        self._pool.start(_AutoUpdateTask(url, sig))

    def _on_manual_sub_done(self, got, err):
        """手动导入/更新的后台结果，回到 UI 线程再落盘。"""
        self._manual_busy = False
        for btn in (getattr(self, "btn_import", None), getattr(self, "btn_update", None)):
            try:
                if btn is not None:
                    btn.setEnabled(True)
            except RuntimeError:           # 退出过程中控件已销毁
                pass
        url = self._manual_url or ""
        self._manual_url = ""
        if err or not got:
            self.log(f"[ERR] 下载失败：{err or '没有拿到内容'}")
            QMessageBox.critical(self, "下载失败", err or "没有拿到内容")
            return
        try:
            stats = subs.save(self.root, self.cfg, got["text"], url=url,
                              userinfo=got.get("userinfo"))
        except subs.SubsError as e:
            self.log(f"[ERR] {e}")
            QMessageBox.critical(self, "订阅格式不对", str(e))
            return
        self.cfg["subscription_label"] = self.cfg.get("subscription_label") or ""
        C.save(self.cfg)
        self.log(
            f"订阅已导入：节点 {stats['proxies']} 个 / 组 {stats['groups']} 个 / 规则 {stats['rules']} 条"
        )
        info = got.get("userinfo") or {}
        if info:
            self.log(" · ".join(x for x in (subs.traffic_line(info), subs.expire_line(info)) if x))
        else:
            self.log("机场没有返回 subscription-userinfo，流量与到期显示为空")
        self._sync_sub_label()
        self._load_nodes()
        if self.core.is_running():
            self.log("新订阅已落盘；点「重载规则」让内核生效")

    def _update_subscription(self):
        url = str(self.cfg.get("subscription_url") or "")
        if not subs.looks_like_url(url):
            url = "" if self._url_masked else self.ed_url.text().strip()
        if not subs.looks_like_url(url):
            QMessageBox.warning(self, "没有地址", "先导入一次订阅，或把地址填进输入框。")
            return
        self._import_subscription(url_override=url)

    def _on_url_typed(self, _text=""):
        self._url_masked = False

    # ---------------- 订阅自动更新 ----------------
    def _save_auto_update(self, *_):
        on = self.cb_autoupd.isChecked()
        hours = int(self.cb_upd_hours.currentData() or 12)
        self.cfg["auto_update_hours"] = hours if on else 0
        C.save(self.cfg)
        self.lab_upd.setText("")
        self.log("订阅自动更新：" + (f"每 {hours} 小时" if on else "关闭"))

    def _maybe_auto_update(self):
        hours = int(self.cfg.get("auto_update_hours") or 0)
        if hours <= 0 or self._auto_upd_busy:
            return
        url = str(self.cfg.get("subscription_url") or "")
        if not subs.looks_like_url(url):
            return
        if self._auto_upd_fail_at and time.time() - self._auto_upd_fail_at < 600:
            return                         # 刚失败过：10 分钟后再试，别每分钟刷一遍日志
        m = subs.meta(self.root, self.cfg)
        last = float(m.get("mtime") or 0)
        age = (time.time() - last) if last else 10 ** 9
        if age < hours * 3600:
            return
        self._auto_upd_busy = True
        if hasattr(self, "lab_upd"):
            self.lab_upd.setText("自动更新中…")
        self.log(f"订阅自动更新：距上次 {age / 3600:.1f} 小时，开始拉取…")
        sig = _AutoUpdateSignals(self)
        sig.done.connect(self._on_auto_update_done)
        self._upd_sig = sig          # 保引用，别被 GC 掉
        self._pool.start(_AutoUpdateTask(url, sig))

    def _on_auto_update_done(self, got, err):
        self._auto_upd_busy = False
        if hasattr(self, "lab_upd"):
            self.lab_upd.setText("")
        if err or not got:
            self._auto_upd_fail_at = time.time()
            self.log(f"[ERR] 订阅自动更新失败：{err or '没有拿到内容'}（10 分钟后再试）")
            return
        try:
            stats = subs.save(self.root, self.cfg, got["text"],
                              userinfo=got.get("userinfo"))
        except Exception as e:
            self.log(f"[ERR] 订阅自动更新落盘失败：{e}")
            return
        self.log(f"订阅已自动更新：节点 {stats['proxies']} 个 / 组 {stats['groups']} 个")
        self._sync_sub_label()
        note = f"节点 {stats['proxies']} 个 / 组 {stats['groups']} 个"
        if self.core.is_running():
            self._mark_reload_pending(note)
        else:
            self.log("自动更新只换了订阅文件；内核没跑，下次启动自然用新的")
        self._load_nodes()

    def _mark_reload_pending(self, note: str = ""):
        """订阅被后台换了、内核还跑旧配置：亮提示 + 托盘气泡，等用户点重载。"""
        self._reload_pending = True
        if hasattr(self, "lab_reload"):
            self.lab_reload.setText(f"订阅已自动更新（{note}），点「重载规则」生效")
            self.lab_reload.setVisible(True)
        if self._tray:
            self._tray.showMessage(
                "订阅已自动更新",
                (note + "；点「重载规则」生效") if note else "点「重载规则」生效",
                QSystemTrayIcon.Information,
                6000,
            )
        self.log("自动更新只换了订阅文件；要内核生效点「重载规则」")

    def _clear_reload_pending(self):
        self._reload_pending = False
        if hasattr(self, "lab_reload"):
            self.lab_reload.setVisible(False)
            self.lab_reload.setText("")

    def _import_file(self):
        from PySide6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(
            self, "选择 Clash / mihomo 配置", str(self.root / "profiles"),
            "YAML 配置 (*.yaml *.yml);;所有文件 (*)",
        )
        if not path:
            return
        try:
            text = pathlib.Path(path).read_text(encoding="utf-8", errors="ignore")
            # 程序里若还留着旧订阅地址，定时自动更新会把刚导入的文件又盖回去
            old_url = str(self.cfg.get("subscription_url") or "")
            drop_url = False
            if old_url:
                ans = QMessageBox.question(
                    self, "换成本地文件",
                    "程序里还留着订阅地址，定时自动更新会把这份文件覆盖掉。\n\n"
                    "要清掉那个地址吗？\n"
                    "· 是：只认这份本地文件，自动更新停止\n"
                    "· 否：保留地址，下次到点仍会用远程订阅覆盖",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
                )
                drop_url = ans == QMessageBox.Yes
            if drop_url:
                self.cfg["subscription_url"] = ""
            stats = subs.save(self.root, self.cfg, text, url="")
            if drop_url:                       # 换了来源，旧的流量/到期信息也不该再显示
                mp = subs.meta_path(self.root, self.cfg)
                try:
                    mp.unlink()
                except OSError:
                    pass
        except Exception as e:
            self.log(f"[ERR] 导入失败: {e}")
            QMessageBox.critical(self, "导入失败", str(e))
            return
        C.save(self.cfg)
        self.log(f"已从文件导入：节点 {stats['proxies']} 个 / 组 {stats['groups']} 个")
        if drop_url:
            self.log("已清掉原订阅地址：自动更新不会再覆盖这份文件")
        self._sync_sub_label()
        self._load_nodes()


    # ---------------- 连接页（对齐同类工具的实时连接） ----------------
    def _build_connections_page(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(10)

        bar = QHBoxLayout()
        self.cb_conn_view = QComboBox()
        self.cb_conn_view.addItem("明细", "list")
        self.cb_conn_view.addItem("按进程汇总", "proc")
        self.cb_conn_view.setToolTip(
            "按进程汇总：谁在占带宽（需要 TUN 才能拿到进程名）" if IS_WIN
            else "按进程汇总：谁在占带宽（macOS 由内核按 socket 反查进程，无需 TUN）"
        )
        self.cb_conn_view.activated.connect(lambda *_: self._fill_connections())
        bar.addWidget(self.cb_conn_view)

        self.ed_conn = QLineEdit()
        self.ed_conn.setPlaceholderText("搜索目标主机 / 进程 / 规则 / 链路…")
        self.ed_conn.textChanged.connect(lambda *_: self._fill_connections())
        bar.addWidget(self.ed_conn, 1)
        self.cb_conn_auto = QCheckBox("自动刷新 1s")
        self.cb_conn_auto.setChecked(True)
        bar.addWidget(self.cb_conn_auto)
        btn_refresh = QPushButton("刷新")
        btn_refresh.clicked.connect(self.refresh_connections)
        bar.addWidget(btn_refresh)
        btn_all = QPushButton("全部断开")
        btn_all.setObjectName("danger")
        btn_all.clicked.connect(self._close_all_conns)
        bar.addWidget(btn_all)
        outer.addLayout(bar)

        self.tbl_conn = QTableWidget(0, 7)
        self.tbl_conn.setHorizontalHeaderLabels(["目标", "进程", "规则", "链路", "上传", "下载", "时长"])
        self.tbl_conn.verticalHeader().setVisible(False)
        self.tbl_conn.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_conn.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_conn.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_conn.setShowGrid(False)
        hc = self.tbl_conn.horizontalHeader()
        hc.setSectionResizeMode(0, QHeaderView.Stretch)
        hc.setMinimumSectionSize(56)
        for i, w in ((1, 118), (2, 132), (3, 190), (4, 96), (5, 96), (6, 76)):
            hc.setSectionResizeMode(i, QHeaderView.Fixed)
            hc.resizeSection(i, w)
        # 排序自己算（每秒重建行，交给 QTableWidget 排会跟刷新打架）
        hc.setSortIndicatorShown(True)
        hc.sectionClicked.connect(self._sort_conn_table)
        self.tbl_conn.doubleClicked.connect(lambda *_: self._close_selected_conn())
        outer.addWidget(self.tbl_conn, 1)

        self.lab_conn_page = QLabel("")
        self.lab_conn_page.setObjectName("sub")
        outer.addWidget(self.lab_conn_page)
        self._conns = []
        return page

    # ---------------- 规则页 ----------------
    def _build_rules_page(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(10)

        bar = QHBoxLayout()
        self.ed_rule = QLineEdit()
        self.ed_rule.setPlaceholderText("搜索规则类型 / 内容 / 策略…")
        self.ed_rule.textChanged.connect(self._filter_rules)
        bar.addWidget(self.ed_rule, 1)
        btn_rules = QPushButton("刷新规则")
        btn_rules.clicked.connect(self._load_rules)
        bar.addWidget(btn_rules)
        outer.addLayout(bar)

        self.tbl_rules = QTableWidget(0, 4)
        self.tbl_rules.setHorizontalHeaderLabels(["#", "类型", "内容", "策略"])
        self.tbl_rules.verticalHeader().setVisible(False)
        self.tbl_rules.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_rules.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_rules.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_rules.setShowGrid(False)
        hr = self.tbl_rules.horizontalHeader()
        hr.setSectionResizeMode(2, QHeaderView.Stretch)
        hr.setMinimumSectionSize(48)
        for i, w in ((0, 52), (1, 148), (3, 176)):
            hr.setSectionResizeMode(i, QHeaderView.Fixed)
            hr.resizeSection(i, w)
        outer.addWidget(self.tbl_rules, 1)

        self.lab_rules = QLabel("")
        self.lab_rules.setObjectName("sub")
        outer.addWidget(self.lab_rules)
        return page

    def _rule_rows_now(self) -> list:
        """当前规则：[{type, payload, proxy}]。内核在跑读 /rules，否则用启动时生成的。"""
        rows = []
        if self.core.is_running():
            try:
                data = self._api.call("/rules") or {}
                for r in (data.get("rules") or []):
                    rows.append({
                        "type": str(r.get("type") or ""),
                        "payload": str(r.get("payload") or ""),
                        "proxy": str(r.get("proxy") or ""),
                    })
            except Exception as e:
                self.log(f"[ERR] 读规则失败: {e}")
        if rows:
            return rows
        # 兜底：generate_config 返回的是 "TYPE,PAYLOAD,TARGET" 字符串
        # （core.rules 也可能被外部替换成方法，这里兼容一下，别让规则页把窗口带崩）
        saved = getattr(self.core, "rules", None)
        if callable(saved):
            try:
                saved = saved()
            except Exception:
                saved = []
        for rule in (saved or []):
            parts = [p.strip() for p in str(rule).split(",")]
            if len(parts) >= 3:
                rows.append({"type": parts[0], "payload": ",".join(parts[1:-1]), "proxy": parts[-1]})
            elif len(parts) == 2:
                rows.append({"type": parts[0], "payload": parts[1], "proxy": ""})
        return rows

    def _load_rules(self):
        if not getattr(self, "tbl_rules", None):
            return
        rows = self._rule_rows_now()
        self.tbl_rules.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for col, text in ((0, str(i + 1)), (1, r["type"]), (2, r["payload"]), (3, r["proxy"])):
                item = QTableWidgetItem(text)
                if col == 0:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tbl_rules.setItem(i, col, item)
        self._filter_rules(self.ed_rule.text())
        src = "内核" if self.core.is_running() else "上次生成的配置"
        self.lab_rules.setText(
            f"共 {len(rows)} 条规则（来源：{src}） · "
            "规则由白名单自动生成，改完回「概览」点「重载规则」才会重新生成"
        )

    def _filter_rules(self, text: str):
        if not getattr(self, "tbl_rules", None):
            return
        q = (text or "").strip().lower()
        shown = 0
        for r in range(self.tbl_rules.rowCount()):
            hit = True
            if q:
                cells = []
                for col in range(self.tbl_rules.columnCount()):
                    it = self.tbl_rules.item(r, col)
                    cells.append(it.text() if it else "")
                hit = q in " ".join(cells).lower()
            self.tbl_rules.setRowHidden(r, not hit)
            shown += 1 if hit else 0
        if q:
            self.lab_rules.setText(f"匹配 {shown} 条 / 共 {self.tbl_rules.rowCount()} 条")

    def _on_tab_changed(self, idx: int):
        self._sync_nav(idx)
        self._sync_page_header(idx)
        # 只在切到规则页时读一次，别在后台每秒轮询 /rules
        if getattr(self, "page_rules", None) is not None and self.tabs.currentWidget() is self.page_rules:
            self._load_rules()

    @staticmethod
    def _conn_host(c) -> str:
        m = c.get("metadata") or {}
        return str(m.get("host") or m.get("destinationIP") or "")

    @staticmethod
    def _conn_proc(c) -> str:
        """连接所属进程名。只有 TUN 入站才有值，系统代理入站是空的。"""
        m = c.get("metadata") or {}
        p = str(m.get("process") or m.get("processPath") or "")
        if not p:
            return ""
        return p.replace("\\", "/").rsplit("/", 1)[-1]

    def _set_conn_columns(self, n: int, labels: list):
        """明细 7 列 / 按进程汇总 4 列，切换视图时重建表头与列宽。"""
        cur = [self.tbl_conn.horizontalHeaderItem(i).text()
               for i in range(self.tbl_conn.columnCount())]
        if self.tbl_conn.columnCount() == n and cur == labels:
            return
        self.tbl_conn.setColumnCount(n)
        self.tbl_conn.setHorizontalHeaderLabels(labels)
        hdr = self.tbl_conn.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        widths = ((1, 118), (2, 132), (3, 190), (4, 96), (5, 96), (6, 76)) if n == 7 \
            else ((1, 84), (2, 110), (3, 110), (4, 110))
        for i, w in widths:
            hdr.setSectionResizeMode(i, QHeaderView.Fixed)
            hdr.resizeSection(i, w)

    def refresh_connections(self, conns=None):
        if not self.core.is_running():
            self._conns = []
            self.tbl_conn.setRowCount(0)
            self.lab_conn_page.setText("内核未运行：连接列表要内核在线才能读。")
            return
        if conns is not None:
            self._conns = conns
        else:
            try:
                self._conns = self.core.connections() or []
            except Exception:
                self._conns = []
        self._fill_connections()

    def _conn_apply_sort_indicator(self, mode: str):
        """表头箭头跟着当前视图走：切到另一套列时把箭头清掉。"""
        hdr = self.tbl_conn.horizontalHeader()
        sort = getattr(self, "_conn_sort", None)
        if sort and sort[0] == mode:
            hdr.setSortIndicator(sort[1], Qt.DescendingOrder if sort[2] else Qt.AscendingOrder)
        else:
            hdr.setSortIndicator(-1, Qt.AscendingOrder)

    def _sort_conn_table(self, col: int):
        mode = self.cb_conn_view.currentData() if hasattr(self, "cb_conn_view") else "list"
        cur = getattr(self, "_conn_sort", None)
        if cur and cur[0] == mode and cur[1] == col:
            desc = not cur[2]
        else:
            desc = col >= 4      # 上传/下载/时长默认降序（找占带宽的更快），文本默认升序
        if mode == "proc" and col > 3:
            return
        self._conn_sort = (mode, col, desc)
        self._fill_connections()

    def _fill_connections(self):
        q = (self.ed_conn.text() or "").strip().lower()
        mode = self.cb_conn_view.currentData() if hasattr(self, "cb_conn_view") else "list"
        sort = getattr(self, "_conn_sort", None)
        if not (sort and sort[0] == mode):
            sort = None

        # —— 按进程汇总：谁在占带宽 ——
        if mode == "proc":
            agg = {}
            for c in self._conns:
                key = self._conn_proc(c) or "(未识别进程)"
                a = agg.setdefault(key, {"n": 0, "up": 0, "dn": 0})
                a["n"] += 1
                a["up"] += int(c.get("upload") or 0)
                a["dn"] += int(c.get("download") or 0)
            rows = [(k, v) for k, v in agg.items() if not q or q in k.lower()]
            keymap = {
                0: lambda kv: str(kv[0]).lower(),
                1: lambda kv: kv[1]["n"],
                2: lambda kv: kv[1]["up"],
                3: lambda kv: kv[1]["dn"],
            }
            if sort and sort[1] in keymap:
                rows.sort(key=keymap[sort[1]], reverse=sort[2])
            else:
                rows.sort(key=lambda kv: kv[1]["dn"] + kv[1]["up"], reverse=True)
            self._set_conn_columns(4, ["进程", "连接", "上传", "下载"])
            self._conn_apply_sort_indicator("proc")
            self.tbl_conn.setRowCount(len(rows))
            for r, (name, a) in enumerate(rows):
                cells = [name, str(a["n"]), self._rate(a["up"]), self._rate(a["dn"])]
                for col, text in enumerate(cells):
                    item = QTableWidgetItem(text)
                    if col >= 1:
                        item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    self.tbl_conn.setItem(r, col, item)
            self.lab_conn_page.setText(
                f"按进程汇总：{len(rows)} 个进程 · 共 {len(self._conns)} 条连接 · "
                "切回「明细」才能断开单条"
            )
            return

        # —— 明细 ——
        rows = []
        for c in self._conns:
            host = self._conn_host(c)
            proc = self._conn_proc(c) or "—"
            rule = str(c.get("rule") or "")
            chain = " → ".join(c.get("chains") or [])
            if q and q not in f"{host} {proc} {rule} {chain}".lower():
                continue
            up = int(c.get("upload") or 0)
            dn = int(c.get("download") or 0)
            dur_s = -1
            try:
                start = str(c.get("start") or "")
                if start:
                    ts = start.replace("Z", "+00:00")
                    dt = datetime.datetime.fromisoformat(ts)
                    now = datetime.datetime.now(dt.tzinfo) if dt.tzinfo else datetime.datetime.now()
                    dur_s = max(0, int((now - dt).total_seconds()))
            except Exception:
                dur_s = -1
            if dur_s < 0:
                dur = "—"
            elif dur_s >= 60:
                dur = f"{dur_s // 60}m{dur_s % 60:02d}s"
            else:
                dur = f"{dur_s}s"
            rows.append((c, host, proc, rule, chain, up, dn, dur_s, dur))

        keymap = {
            0: lambda r: str(r[1] or "").lower(),
            1: lambda r: str(r[2] or "").lower(),
            2: lambda r: str(r[3] or "").lower(),
            3: lambda r: str(r[4] or "").lower(),
            4: lambda r: r[5],
            5: lambda r: r[6],
            6: lambda r: r[7],
        }
        if sort and sort[1] in keymap:
            rows.sort(key=keymap[sort[1]], reverse=sort[2])

        self._set_conn_columns(7, ["目标", "进程", "规则", "链路", "上传", "下载", "时长"])
        self._conn_apply_sort_indicator("list")
        self.tbl_conn.setRowCount(len(rows))
        for r, (c, host, proc, rule, chain, up, dn, dur_s, dur) in enumerate(rows):
            cells = [host or "(无主机)", proc, rule or "—", chain or "—",
                     self._rate(up), self._rate(dn), dur]
            for col, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if col == 0:
                    item.setData(Qt.UserRole, str(c.get("id") or ""))
                if col >= 4:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tbl_conn.setItem(r, col, item)
        total_up = sum(int(c.get("upload") or 0) for c in self._conns)
        total_dn = sum(int(c.get("download") or 0) for c in self._conns)
        hint = " · 双击某行可断开该连接"
        if self._conns and not any(self._conn_proc(c) for c in self._conns):
            hint += ("（进程列空 = 没开 TUN，内核拿不到进程名）" if IS_WIN
                     else "（进程列空 = 这几条还没完成 socket→进程反查）")
        self.lab_conn_page.setText(
            f"共 {len(self._conns)} 条连接（显示 {len(rows)} 条） · "
            f"累计上传 {self._rate(total_up)} · 累计下载 {self._rate(total_dn)}" + hint
        )

    def _close_selected_conn(self):
        if hasattr(self, "cb_conn_view") and self.cb_conn_view.currentData() == "proc":
            return
        r = self.tbl_conn.currentRow()
        if r < 0:
            return
        item = self.tbl_conn.item(r, 0)
        cid = item.data(Qt.UserRole) if item else ""
        if not cid:
            return
        host = item.text()
        if QMessageBox.question(self, "断开连接", f"断开到 {host} 这条连接？") != QMessageBox.Yes:
            return
        try:
            self.core.close_connection(cid)
            self.log(f"已断开：{host}")
        except Exception as e:
            self.log(f"[ERR] 断开失败: {e}")
        self.refresh_connections()

    def _close_all_conns(self):
        if not self.core.is_running():
            self.log("内核没运行")
            return
        if QMessageBox.question(self, "断开全部", "断开当前所有连接？（正在用的会立刻重连）") != QMessageBox.Yes:
            return
        try:
            self.core.close_all_connections()
            self.log("已断开全部连接")
        except Exception as e:
            self.log(f"[ERR] 断开全部失败: {e}")
        self.refresh_connections()

    # ---------------- 出站模式 / 开机自启 ----------------
    def _on_mode_changed(self, _idx=0):
        if not self.core.is_running():
            self._sync_mode_combo()
            self.log("内核没运行：先把内核起来再切出站模式")
            return
        mode = self.cb_mode.currentData()
        try:
            got = self.core.set_mode(mode)
            self.log(f"出站模式已切为 {MODE_LABEL.get(got, got)}")
            self.cfg["mode"] = str(got or mode or "rule")   # 记住，下次启动内核沿用
            C.save(self.cfg)
        except Exception as e:
            self.log(f"[ERR] 切出站模式失败: {e}")
        self._sync_mode_combo()

    def _sync_mode_combo(self):
        cur = self.core.get_mode() if self.core.is_running() else str(self.cfg.get("mode") or "")
        if not cur:
            return
        idx = self.cb_mode.findData(cur)
        if idx >= 0:
            self.cb_mode.blockSignals(True)
            self.cb_mode.setCurrentIndex(idx)
            self.cb_mode.blockSignals(False)

    def _on_runlogin_changed(self, _idx=0):
        mode = str(self.cb_runlogin.currentData() or "none")
        root = str(self.root)
        try:
            msg = autostart.set_mode(mode, root, autostart.current_python(self.cfg, root))
            self.log(msg)
        except Exception as e:
            self.log(f"[ERR] 开机自启设置失败: {e}")
            QMessageBox.warning(self, "开机自启设置失败", str(e))
        mode = self._sync_runlogin()      # 下拉与托盘勾选一起对齐系统真实状态
        self.cfg["run_at_login"] = mode
        C.save(self.cfg)

    # ---------------- 节点页 ----------------
    def _build_nodes_page(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(8)

        bar = QHBoxLayout()
        self.node_search = QLineEdit()
        self.node_search.setPlaceholderText("搜索节点…")
        self.node_search.textChanged.connect(self._filter_nodes)
        bar.addWidget(self.node_search, 1)

        self.node_sort = QComboBox()
        self.node_sort.addItem("默认顺序", "default")
        self.node_sort.addItem("按延迟", "delay")
        self.node_sort.addItem("按名称", "name")
        self.node_sort.currentIndexChanged.connect(self._refill_nodes)
        bar.addWidget(self.node_sort)

        self.cb_hide_info = QCheckBox("隐藏信息节点")
        self.cb_hide_info.setChecked(True)
        self.cb_hide_info.setToolTip("机场常拿节点名当公告板（剩余流量 / 官网 / 到期），这些测速必然超时")
        self.cb_hide_info.stateChanged.connect(self._load_nodes)
        bar.addWidget(self.cb_hide_info)

        self.btn_test = QPushButton("测速整组")
        self.btn_test.clicked.connect(lambda *_: self._test_group())
        bar.addWidget(self.btn_test)

        self.cb_auto_test = QComboBox()
        for label, val in (("不定时测速", 0), ("每 5 分钟", 5), ("每 15 分钟", 15), ("每 30 分钟", 30)):
            self.cb_auto_test.addItem(label, val)
        self.cb_auto_test.setToolTip(
            "停在节点页且内核在跑时，按间隔自动整组测速。\n"
            "只在节点页可见时触发，不占后台资源；手动测速进行中不会重入。"
        )
        _atm = int(self.cfg.get("auto_test_min") or 0)
        _i = self.cb_auto_test.findData(_atm)
        self.cb_auto_test.setCurrentIndex(_i if _i >= 0 else 0)
        self.cb_auto_test.activated.connect(self._save_auto_test)
        bar.addWidget(self.cb_auto_test)

        btn_reload_nodes = QPushButton("刷新节点")
        btn_reload_nodes.clicked.connect(self._load_nodes)
        bar.addWidget(btn_reload_nodes)
        outer.addLayout(bar)

        split = QSplitter(Qt.Horizontal)
        self.lst_groups = QListWidget()
        self.lst_groups.setFixedWidth(190)
        self.lst_groups.currentRowChanged.connect(self._on_group_changed)
        split.addWidget(self.lst_groups)

        self.tbl_nodes = QTableWidget(0, 4)
        self.tbl_nodes.setHorizontalHeaderLabels(["节点", "类型", "延迟", "状态"])
        self.tbl_nodes.verticalHeader().setVisible(False)
        self.tbl_nodes.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_nodes.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_nodes.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_nodes.setShowGrid(False)
        hh = self.tbl_nodes.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setMinimumSectionSize(64)
        for i, w in ((1, 98), (2, 92), (3, 88)):
            hh.setSectionResizeMode(i, QHeaderView.Fixed)
            hh.resizeSection(i, w)
        self.tbl_nodes.doubleClicked.connect(lambda *_: self._switch_node())
        split.addWidget(self.tbl_nodes)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        outer.addWidget(split, 1)

        self.lab_nodes = QLabel("")
        self.lab_nodes.setObjectName("sub")
        foot = QHBoxLayout()
        foot.addWidget(self.lab_nodes, 1)
        self.btn_test_url = QPushButton("测速源…")
        self.btn_test_url.setObjectName("ghost")
        self.btn_test_url.clicked.connect(self._set_test_url)
        foot.addWidget(self.btn_test_url)
        outer.addLayout(foot)

        self._sync_test_url_hint()
        self._load_nodes()
        return page

    @property
    def _api(self) -> Api:
        return Api(self.cfg["controller_port"], self.cfg.get("secret", ""))

    def _load_nodes(self):
        if not getattr(self, "tbl_nodes", None):
            return
        keep = self.lst_groups.currentItem().text() if self.lst_groups.currentItem() else ""
        self._groups = []
        if self.core.is_running():
            try:
                self._groups = nodes.groups(self._api, hide_info=bool(self.cb_hide_info.isChecked()))
            except (ApiError, Exception) as e:
                self.log(f"[ERR] 读节点失败（内核在跑吗？）：{e}")
        if not self._groups:
            self._groups = nodes.local_groups(self.cfg, self.root, hide_info=bool(self.cb_hide_info.isChecked()))
            if self._groups:
                self.lab_nodes.setText("内核未运行：显示的是订阅里的节点清单，测速与切换需要先启动内核。")
            else:
                self.lab_nodes.setText("没有节点。先到「订阅」页导入订阅。")
        else:
            self.lab_nodes.setText("双击节点即可切换为当前节点；延迟越低越绿。")

        self.lst_groups.blockSignals(True)
        self.lst_groups.clear()
        for g in self._groups:
            self.lst_groups.addItem(f"{g['name']}  ({g['count']})")
        self.lst_groups.blockSignals(False)

        idx = 0
        for i, g in enumerate(self._groups):
            if keep and keep.split("  (")[0] == g["name"]:
                idx = i
                break
        if self._groups:
            self.lst_groups.setCurrentRow(idx)
            self._on_group_changed(idx)
        else:
            self.tbl_nodes.setRowCount(0)

    def _on_group_changed(self, row: int):
        if row < 0 or row >= len(self._groups):
            return
        self._fill_nodes(self._groups[row])

    def _selected_group(self):
        row = self.lst_groups.currentRow()
        if 0 <= row < len(self._groups):
            return self._groups[row]
        return None

    def _refill_nodes(self, *_):
        g = self._selected_group()
        if g:
            self._fill_nodes(g)

    def _fill_nodes(self, group: dict):
        members = list(group.get("all") or [])
        mode = self.node_sort.currentData() if hasattr(self, "node_sort") else "default"
        if mode == "name":
            members.sort(key=str.lower)
        self._node_rows = {}
        self.tbl_nodes.setRowCount(0)
        now = str(group.get("now") or "")

        for name in members:
            row = self.tbl_nodes.rowCount()
            self.tbl_nodes.insertRow(row)
            item = QTableWidgetItem(name)
            item.setData(Qt.UserRole, name)
            self.tbl_nodes.setItem(row, 0, item)
            self.tbl_nodes.setItem(row, 1, QTableWidgetItem("-"))
            d = QTableWidgetItem("—")
            d.setForeground(QColor("#6b7688"))
            self.tbl_nodes.setItem(row, 2, d)
            cur = "当前" if name == now else ""
            ci = QTableWidgetItem(cur)
            if cur:
                ci.setForeground(QColor("#3ba55d"))
            self.tbl_nodes.setItem(row, 3, ci)
            self._node_rows[name] = row
        self._filter_nodes(self.node_search.text() if hasattr(self, "node_search") else "")
        if not self._groups or group.get("type") == "local":
            pass
        # 离线兜底时把已知延迟（history）填一遍
        if self.core.is_running():
            try:
                data = self._api.call("/proxies").get("proxies") or {}
                for name, row in self._node_rows.items():
                    info = data.get(name) or {}
                    typ = str(info.get("type") or "-")
                    self.tbl_nodes.item(row, 1).setText(typ)
                    hist = info.get("history") or []
                    if hist:
                        last = hist[-1]
                        ms = last.get("delay")
                        if ms:
                            self._set_delay_row(row, name, int(ms))
            except Exception:
                pass

    def _filter_nodes(self, text: str):
        q = (text or "").strip().lower()
        for name, row in getattr(self, "_node_rows", {}).items():
            self.tbl_nodes.setRowHidden(row, bool(q) and q not in name.lower())

    def _switch_node(self):
        row = self.tbl_nodes.currentRow()
        if row < 0:
            return
        name = self.tbl_nodes.item(row, 0).text()
        group = self._selected_group()
        if not group:
            return
        if not self.core.is_running():
            QMessageBox.warning(self, "内核没运行", "切换节点需要先启动内核。")
            return
        try:
            nodes.select(self._api, group["name"], name)
        except Exception as e:
            self.log(f"[ERR] 切换失败：{e}")
            return
        self.log(f"{group['name']} → {name}")
        self._load_nodes()
        self._refresh_exit(force=True)     # 换了节点，出口 IP 立刻重查，别等 30 秒节流

    def _test_url_now(self) -> str:
        return str(self.cfg.get("test_url") or nodes.TEST_URL)

    def _sync_test_url_hint(self):
        if not hasattr(self, "btn_test_url"):
            return
        self.btn_test_url.setToolTip(
            f"当前测速地址：{self._test_url_now()}\n"
            "机场对这个地址不通时整组测速会全红，其实节点能用；\n"
            "换个 204 地址再测一次即可。"
        )

    def _set_test_url(self):
        cur = self._test_url_now()
        text, ok = QInputDialog.getText(
            self, "测速地址",
            "节点测速用的地址（一般取 HTTP 204，响应快、几乎不吃流量）：",
            text=cur,
        )
        text = (text or "").strip()
        if not ok or not text:
            return
        if not text.lower().startswith(("http://", "https://")):
            QMessageBox.warning(self, "地址不对", "要以 http:// 或 https:// 开头")
            return
        self.cfg["test_url"] = text
        C.save(self.cfg)
        self._sync_test_url_hint()
        self.log(f"测速地址改为 {text}，再点「测速整组」生效")

    def _test_group(self, auto: bool = False):
        if not self.core.is_running():
            if not auto:
                QMessageBox.warning(self, "内核没运行", "测速需要先启动内核。")
            return
        group = self._selected_group()
        if not group:
            return
        names = [self.tbl_nodes.item(r, 0).text() for r in range(self.tbl_nodes.rowCount())]
        if not names:
            return
        self.btn_test.setEnabled(False)
        self.btn_test.setText(f"测速中… 0/{len(names)}")
        self._pending_delays = len(names)
        self._delay_total = len(names)          # 按钮上的进度分母，切组也不跟着乱跳
        self._auto_test_last = time.time()      # 手动测速也重置定时器的计时
        self._speed_sig = _DelaySignals(self)
        self._speed_sig.one.connect(self._on_delay)
        self._speed_sig.done.connect(self._on_delay_done)
        for name in names:
            self._pool.start(_DelayTask(self._api, name, self._speed_sig, self._test_url_now()))
        self.log(f"开始测速：{len(names)} 个节点")

    def _set_delay_row(self, row: int, name: str, ms):
        d = self.tbl_nodes.item(row, 2)
        if not d:
            return
        d.setText(nodes.delay_text(ms))
        d.setForeground(QColor(nodes.delay_color(ms)))

    def _on_delay(self, name: str, ms):
        row = getattr(self, "_node_rows", {}).get(name)
        if row is not None:
            self._set_delay_row(row, name, ms)

    def _on_delay_done(self):
        self._pending_delays = max(0, self._pending_delays - 1)
        total = int(getattr(self, "_delay_total", 0) or 0) or self.tbl_nodes.rowCount()
        self.btn_test.setText(f"测速中… {total - self._pending_delays}/{total}")
        if self._pending_delays == 0:
            self.btn_test.setEnabled(True)
            self.btn_test.setText("测速整组")
            mode = self.node_sort.currentData() if hasattr(self, "node_sort") else "default"
            if mode == "delay":
                self._sort_by_delay()
            self.log("测速完成")

    def _sort_by_delay(self):
        """按当前表格里已测到的延迟重排（没测到的排最后）。"""
        g = self._selected_group()
        if not g:
            return

        def key(name: str):
            row = self._node_rows.get(name)
            if row is None:
                return 10 ** 6
            t = self.tbl_nodes.item(row, 2).text()
            num = t.replace(" ms", "").replace("—", "").strip()
            try:
                return int(num)
            except Exception:
                return 10 ** 6

        members = sorted(list(g.get("all") or []), key=key)
        self._fill_nodes({**g, "all": members})

    def _metric(self, row, title, value):
        box = QVBoxLayout()
        box.setSpacing(2)
        lab = QLabel(title)
        lab.setObjectName("sub")
        val = QLabel(value)
        val.setObjectName("metric")
        box.addWidget(lab)
        box.addWidget(val)
        row.addLayout(box)
        row.addSpacing(34)
        return val

    def _build_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self._tray = QSystemTrayIcon(app_icon(getattr(self, "theme", "dark")), self)
        self._tray.setToolTip("PigHoush Fly")
        menu = QMenu()

        act_show = QAction("显示窗口", self)
        act_show.triggered.connect(self._show)
        menu.addAction(act_show)

        self.act_info = QAction("当前节点：—", self)
        self.act_info.setEnabled(False)
        menu.addAction(self.act_info)
        menu.addSeparator()

        self.act_toggle = QAction("启动内核", self)
        self.act_toggle.triggered.connect(self._toggle_core)
        menu.addAction(self.act_toggle)

        # 出站模式：不用开主窗口就能切
        self._tray_mode_menu = menu.addMenu("出站模式")
        self._tray_mode_acts = {}
        for key, label in MODE_LABEL.items():
            act = QAction(label, self)
            act.setCheckable(True)
            act.triggered.connect(lambda _=False, m=key: self._set_mode_from_tray(m))
            self._tray_mode_menu.addAction(act)
            self._tray_mode_acts[key] = act

        # 开机自启：托盘里直接勾，不用开主窗口。勾上走计划任务（最高权限、开机即带 TUN）
        self.act_runlogin = QAction("开机自启", self)
        self.act_runlogin.setCheckable(True)
        self.act_runlogin.setToolTip(
            "勾上：改计划任务自启，开机即是管理员，TUN 直接可用。\n"
            "取消：注册表 Run 值与计划任务一起拆掉。\n"
            "建计划任务要管理员权限，失败不会偷偷降级成普通自启（那样 TUN 起不来）。"
            if IS_WIN else
            "勾上：写用户级 LaunchAgent，登录后自动拉起界面，不需要提权。\n"
            "取消：卸载并删除该 LaunchAgent（内核守护不受影响，它是系统级安装）。\n"
            "TUN 能否用取决于 root 内核守护是否已安装，和这个开关无关。"
        )
        self.act_runlogin.triggered.connect(self._toggle_runlogin_from_tray)
        menu.addAction(self.act_runlogin)

        # 启动即自动起内核：就是 config.json 的 autostart，原来只能手改配置
        self.act_core_auto = QAction("启动即自动起内核", self)
        self.act_core_auto.setCheckable(True)
        self.act_core_auto.setToolTip(
            "勾上：Fly 一启动（含开机自启拉起的那份）就自动启动内核，不用再点「启动内核」。\n"
            "取消：启动后停在内核停止状态，等手动启动。\n"
            "只影响以后启动，不会立刻起停当前内核。"
        )
        self.act_core_auto.triggered.connect(self._toggle_core_auto_from_tray)
        menu.addAction(self.act_core_auto)

        self.act_sysproxy = QAction("设为系统代理", self)
        self.act_sysproxy.setCheckable(True)
        self.act_sysproxy.triggered.connect(self._toggle_sysproxy_from_tray)
        menu.addAction(self.act_sysproxy)

        menu.addSeparator()
        act_open_cfg = QAction("打开程序目录", self)
        act_open_cfg.triggered.connect(lambda: self._open_dir(self.root))
        menu.addAction(act_open_cfg)
        act_open_logs = QAction("打开日志目录", self)
        act_open_logs.triggered.connect(lambda: self._open_dir(self.root / "logs"))
        menu.addAction(act_open_logs)

        menu.addSeparator()
        act_quit = QAction("退出", self)
        act_quit.triggered.connect(self._quit)
        menu.addAction(act_quit)

        # 每次右键前刷新一次，避免为了托盘状态去轮询
        menu.aboutToShow.connect(self._sync_tray)
        self._tray.setContextMenu(menu)
        self._tray.activated.connect(lambda r: self._show() if r == QSystemTrayIcon.Trigger else None)
        self._tray.show()
        self._sync_tray()

    def _sync_tray(self):
        if not self._tray:
            return
        running = self.core.is_running()
        self.act_toggle.setText(self._core_toggle_text(running))
        self.act_toggle.setEnabled(not self._core_busy)

        node = ""
        mode = ""
        if running:
            try:
                proxies = (self._api.call("/proxies") or {}).get("proxies") or {}
                node = resolve_proxy_leaf(
                    proxies, str(self.cfg.get("proxy_group") or "节点选择")
                )
            except Exception:
                node = ""
            mode = self.core.get_mode() or ""
        self.act_info.setText(f"当前节点：{node or '—'}")
        for key, act in getattr(self, "_tray_mode_acts", {}).items():
            act.setChecked(key == mode)
            act.setEnabled(running and not self._core_busy)

        # 自启勾：状态从系统回读（计划任务 / Run 键两边都看），文案跟着真实模式走，
        # 不认 config.json —— 手工删过任务时配置会和实况对不上
        try:
            real_login = autostart.mode()
        except Exception:                                  # noqa: BLE001
            real_login = "none"
        self.act_runlogin.blockSignals(True)
        self.act_runlogin.setChecked(real_login != "none")
        self.act_runlogin.setText(RUNLOGIN_TRAY_TEXT.get(real_login, "开机自启"))
        self.act_runlogin.blockSignals(False)

        # 启动即自动起内核：纯配置项，和系统状态无关，认 config.json 就行
        self.act_core_auto.blockSignals(True)
        self.act_core_auto.setChecked(bool(self.cfg.get("autostart")))
        self.act_core_auto.blockSignals(False)

        pointed = False
        try:
            st = winproxy.read()
            pointed = bool(int(st.get("ProxyEnable") or 0)) and \
                str(st.get("ProxyServer") or "") == f"127.0.0.1:{self.cfg['port']}"
        except Exception:
            pointed = False
        self.act_sysproxy.setChecked(pointed)
        self.act_sysproxy.setText("系统代理：已指向本程序" if pointed else "设为系统代理")

        # 托盘提示：悬停就能看当前节点、实时速率和剩余流量，不用开窗口
        left = ""
        try:
            info = (subs.meta(self.root, self.cfg) or {}).get("userinfo") or {}
            total = int(info.get("total") or 0)
            if total > 0:
                used = int(info.get("upload") or 0) + int(info.get("download") or 0)
                left = f" · 剩 {subs.fmt_size(max(0, total - used))}"
        except Exception:                                  # noqa: BLE001
            left = ""
        self._tray_node = node
        self._tray_left = left
        self._tray_tip()

    def _tray_tip(self, up: int = None, down: int = None):
        """组装托盘悬停文本。

        节点 / 剩余流量由 _sync_tray 缓存（要读文件，不适合每秒算）；
        速率由 _tick 每 2 秒送进来。文本没变就不 set，避免托盘提示闪烁。
        """
        if not self._tray:
            return
        running = self.core.is_running()
        txt = "PigHoush Fly" + ("（运行中）" if running else "")
        node = getattr(self, "_tray_node", "")
        if node:
            txt += f" · {node}"
        if running and up is not None and down is not None:
            txt += f" · ↓{self._rate(down)} ↑{self._rate(up)}"
        txt += getattr(self, "_tray_left", "")
        if txt != getattr(self, "_tray_tip_cache", None):
            self._tray.setToolTip(txt)
            self._tray_tip_cache = txt

    def _set_mode_from_tray(self, mode: str):
        if not self.core.is_running():
            self.log("内核没运行：先启动内核再切出站模式")
            self._sync_tray()
            return
        try:
            got = self.core.set_mode(mode)
            self.log(f"出站模式已切为 {MODE_LABEL.get(got, got)}")
            self.cfg["mode"] = str(got or mode or "rule")     # 记住，下次启动内核沿用
            C.save(self.cfg)
        except Exception as e:
            self.log(f"[ERR] 切出站模式失败: {e}")
        self._sync_mode_combo()
        self._sync_tray()

    def _toggle_runlogin_from_tray(self, checked=False):
        """托盘里开关开机自启：勾上 = 登录自启，取消 = 拆掉。

        Windows 走计划任务（最高权限，开机即带 TUN）：创建需要管理员，失败**不**静默降级成
        普通权限——那样 TUN 起不来、进程白名单整条失效，等于把「按进程放行」废掉——
        而是把原因弹在托盘气泡里，勾状态退回系统真实状态。
        macOS 只有用户级 LaunchAgent 一档，不需要提权；TUN 归 root 内核守护管。
        """
        want = ("task" if checked else "none") if IS_WIN else ("run" if checked else "none")
        root = str(self.root)
        try:
            msg = autostart.set_mode(want, root, autostart.current_python(self.cfg, root))
            self.log(msg)
            self._bubble("PigHoush Fly", msg.split("：")[0], QSystemTrayIcon.Information)
        except Exception as e:
            self.log(f"[ERR] 开机自启设置失败: {e}")
            self._bubble("开机自启设置失败", str(e)[:200], QSystemTrayIcon.Warning)
        real = self._sync_runlogin()
        self.cfg["run_at_login"] = real
        C.save(self.cfg)

    def _sync_runlogin(self) -> str:
        """回读系统里的真实自启状态，概览页下拉与托盘勾选一起对齐；返回回读到的模式。"""
        try:
            real = autostart.mode()
        except Exception:                                  # noqa: BLE001
            real = "none"
        idx = self.cb_runlogin.findData(real)
        self.cb_runlogin.blockSignals(True)
        self.cb_runlogin.setCurrentIndex(idx if idx >= 0 else 0)
        self.cb_runlogin.blockSignals(False)
        if self._tray is not None:
            self.act_runlogin.blockSignals(True)
            self.act_runlogin.setChecked(real != "none")
            self.act_runlogin.setText(RUNLOGIN_TRAY_TEXT.get(real, "开机自启"))
            self.act_runlogin.blockSignals(False)
        return real

    def _bubble(self, title, text, icon):
        """托盘气泡；托盘不可用（无桌面会话）时只走日志，不抛异常。"""
        if self._tray is not None:
            self._tray.showMessage(title, text, icon, 5000)

    def _toggle_core_auto_from_tray(self, checked=False):
        """托盘里开关「启动即自动起内核」，等价于改 config.json 的 autostart。

        只改下次启动的行为，不碰当前正在跑的内核——用户点这一下的时候可能正在用网，
        顺手把内核停了属于越权。要停当前内核，菜单里另有「停止内核」。
        """
        self.cfg["autostart"] = bool(checked)
        C.save(self.cfg)
        self.log(f"启动即自动起内核：{'开' if checked else '关'}")
        self._sync_core_auto()

    def _sync_core_auto(self):
        """把勾选对回 config.json（托盘与将来若在别处放同一个开关，都走这里）。"""
        if self._tray is not None:
            self.act_core_auto.blockSignals(True)
            self.act_core_auto.setChecked(bool(self.cfg.get("autostart")))
            self.act_core_auto.blockSignals(False)

    def _toggle_sysproxy_from_tray(self):
        pointed = False
        try:
            st = winproxy.read()
            pointed = bool(int(st.get("ProxyEnable") or 0)) and \
                str(st.get("ProxyServer") or "") == f"127.0.0.1:{self.cfg['port']}"
        except Exception:
            pointed = False
        if pointed:
            self._restore_system_proxy()
        else:
            self._set_system_proxy()
        self._sync_tray()

    # ---------------- 白名单 ----------------
    def refresh_processes(self):
        """重扫进程列表；每行在进程名后面带一个中文名（取不到就只显示进程名）。"""
        procs = running_processes()
        saved = [str(x) for x in (self.cfg.get("whitelist") or [])]
        extras = [s for s in saved if s not in procs]

        for row, _cb, _cn in list(self._rows.values())[:]:
            row.setParent(None)
            row.deleteLater()
        self._rows = {}

        for name in sorted(list(procs) + extras):
            path = procs.get(name, "")
            cn = appnames.name_for(self.root, path, name)
            cb = QCheckBox(name)
            cb.setChecked(name in saved)
            cb.stateChanged.connect(self._toggle_whitelist)
            cb.setObjectName("proc" if name in procs else "procdim")
            if path:
                cb.setToolTip(path)

            # QCheckBox 的文本不能分段变色，中文名单独用一个灰字 label 跟在后面
            row = QWidget()
            lay = QHBoxLayout(row)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(8)
            lay.addWidget(cb)
            lab = QLabel(cn)
            lab.setObjectName("sub")
            lab.setVisible(bool(cn))
            lay.addWidget(lab)
            lay.addStretch(1)

            self.host_layout.insertWidget(self.host_layout.count() - 1, row)
            self._rows[name] = (row, cb, cn)
        self._filter_rows(self.search.text())

    def _filter_rows(self, text: str):
        q = (text or "").strip().lower()
        for name, (row, _cb, cn) in self._rows.items():
            show = (not q) or (q in name) or bool(cn) and (q in str(cn).lower())
            row.setVisible(bool(show))

    def _toggle_whitelist(self):
        names = [n for n, (_row, cb, _cn) in self._rows.items() if cb.isChecked()]
        self.cfg["whitelist"] = sorted(names, key=str.lower)
        C.save(self.cfg)
        self.log(f"白名单更新（{len(names)} 项）")

    def _toggle_splitdom(self):
        on = bool(self.cb_splitdom.isChecked())
        self.cfg["split_domestic"] = on
        C.save(self.cfg)
        self.log("国内域名直连：" + ("开（进程内分流）" if on else "关（白名单进程全走代理）"))

    def _toggle_udp(self):
        on = bool(self.cb_udp.isChecked())
        self.cfg["udp_direct"] = on
        C.save(self.cfg)
        self.log("白名单进程 UDP 直连：" + (
            "开（QUIC / STUN / NTP 出国改直连，实时通道不再被节点 UDP 掐断）"
            if on else "关（UDP 跟随进程兜底走节点）"
        ))

    def _toggle_geo(self):
        on = bool(self.cb_geo.isChecked())
        self.cfg["geoip_direct"] = on
        C.save(self.cfg)
        self.log("国内 IP 直连：" + (
            "开（按 IP 归属判断，域名表没覆盖到的国内服务也兜住）"
            if on else "关（只按域名表直连）"
        ))

    # ---- 常用外网直通 ----
    def _sync_foreign_label(self):
        n = len(self.cfg.get("foreign_domains") or [])
        self.cb_foreign.setText(f"常用外网直通（{n} 个域名 → 节点）")

    def _toggle_foreign(self):
        on = bool(self.cb_foreign.isChecked())
        self.cfg["foreign_passthrough"] = on
        C.save(self.cfg)
        self.log("常用外网直通：" + (
            "开（按域名放行，git / pip / npm 等非白名单程序也能走节点）"
            if on else "关（回到只有白名单进程走代理）"
        ))

    def _edit_foreign_domains(self):
        """域名表直接给多行文本框改：一行一个后缀，留空 = 内置默认表。"""
        cur = "\n".join(self.cfg.get("foreign_domains") or [])
        text, ok = QInputDialog.getMultiLineText(
            self, "常用外网直通 · 编辑域名",
            "一行一个域名后缀（如 github.com、pypi.org）；\n"
            "留空保存 = 用内置默认表：", cur)
        if not ok:
            return
        items, seen = [], set()
        for line in text.splitlines():
            d = line.strip().lstrip(".").lower()
            if not d or d.startswith("#") or "," in d or " " in d:
                continue
            if d not in seen:
                seen.add(d)
                items.append(d)
        if not items:
            items = list(C.DEFAULT_FOREIGN_DOMAINS)
            self.log(f"域名表留空，回落到内置默认表（{len(items)} 条）")
        self.cfg["foreign_domains"] = items
        C.save(self.cfg)
        self._sync_foreign_label()
        self.log(f"外网直通域名更新（{len(items)} 条）；点「重载规则」生效")

    def _add_manual(self):
        name = self.new_name.text().strip().lower()
        if not name:
            return
        if name not in (self.cfg.get("whitelist") or []):
            self.cfg["whitelist"] = sorted(list(self.cfg.get("whitelist") or []) + [name], key=str.lower)
            C.save(self.cfg)
            self.log(f"新增白名单: {name}")
        self.new_name.clear()
        self.refresh_processes()

    # ---------------- 表单 ----------------
    _RESTART_ITEMS = {"policy": "出站策略", "port": "代理端口",
                      "controller_port": "控制端口", "tun": "TUN"}

    def _save_sys_exit(self, *_):
        on = bool(self.cb_sys_exit.isChecked())
        self.cfg["system_proxy_on_exit"] = "restore" if on else "off"
        C.save(self.cfg)
        self.log(
            "退出时系统代理：" + ("还原接管前的设置" if on else "关闭指向本程序的系统代理")
        )

    def _save_form(self, *_):
        before = {k: self.cfg.get(k) for k in self._RESTART_ITEMS}
        want_tun = bool(self.cb_tun.isChecked())
        # macOS 开 TUN 必须有 root 内核守护；没有守护内核根本起不来，当次就拦，
        # 不要等到下次点「启动内核」才抛错（2026-12-29 用户踩到：勾了 TUN 却以为已生效）
        if (not IS_WIN) and want_tun and not _daemon_ready():
            self.cb_tun.blockSignals(True)
            self.cb_tun.setChecked(False)
            self.cb_tun.blockSignals(False)
            QMessageBox.warning(
                self, "TUN 需要内核守护",
                "macOS 的 TUN 要 root 权限，而界面本身以普通用户运行。\n\n"
                "请先在终端执行一次：\n"
                "  sudo ~/PigHoush/tools/fly/install-core-daemon.sh\n\n"
                "装好后再勾选 TUN；只想用 HTTP 代理就不需要 TUN。")
            self.log("[拦下] 未安装内核守护，TUN 未开启")
            return
        self.cfg["policy"] = self.policy.currentData()
        self.cfg["port"] = int(self.sp_port.value())
        self.cfg["controller_port"] = int(self.sp_ctrl.value())
        self.cfg["tun"] = want_tun
        if hasattr(self, "cb_startmin"):
            self.cfg["start_min"] = bool(self.cb_startmin.isChecked())
        C.save(self.cfg)
        self._sync_labels()
        changed = [k for k in self._RESTART_ITEMS if before.get(k) != self.cfg.get(k)]
        if not changed:
            return
        names = "、".join(self._RESTART_ITEMS[k] for k in changed)
        if not self.core.is_running():
            self.log(f"已改动 {names}；下次启动内核时生效")
            return
        # 关键：这些项是内核启动参数，运行中的内核不会自己跟着变，必须重启
        self.log(f"[需重启内核] 已改动 {names}：对运行中的内核无效，"
                 "请点「停止内核」再「启动内核」；只改规则清单才用「重载规则」。")
        if any(k in ("tun", "policy") for k in changed):
            QMessageBox.information(
                self, "需重启内核才生效",
                f"已改动：{names}。\n\n"
                "这些是内核启动参数，正在运行的内核仍按旧配置工作，"
                "界面上显示的却是新值。\n\n"
                "请依次点击「停止内核」→「启动内核」；"
                "只改白名单/规则清单时才会用到「重载规则」。")

    def _sync_labels(self):
        if hasattr(self, "side_addr"):
            self.side_addr.setText(f"127.0.0.1:{self.cfg['port']}")
        self.addr.setText(f"本地代理  127.0.0.1:{self.cfg['port']}")
        if self.cfg.get("tun"):
            # TUN 的权限归属按平台不同：Windows 是界面自己提权，macOS 是 root 内核守护
            if IS_WIN and not winproxy.is_admin():
                self.addr.setText("TUN 需管理员权限，请用管理员身份运行 PigHoush Fly.exe")
                return
            if not IS_WIN and not _daemon_ready():
                self.addr.setText("TUN 需内核守护，请先执行 sudo tools/fly/install-core-daemon.sh")
                return
        # 系统代理指向别的软件时，Electron 类客户端（豆包/夸克）会把流量交给它，
        # 根本不进 TUN —— 进程白名单和「国内域名直连」都不会生效。
        try:
            wp = winproxy.read()
            on = bool(wp.get("ProxyEnable"))
            server = str(wp.get("ProxyServer") or "")
            mine = str(self.cfg.get("port"))
            if on and server and mine not in server:
                self.addr.setText(
                    f"系统代理正指向 {server}，会抢走豆包/夸克流量；"
                    "进程规则需关掉它、只走 TUN 才生效"
                )
                self._note_foreign_proxy(server)
            else:
                self._foreign_last = ""      # 收回了/关掉了，下次再被抢要重新提示
        except Exception:
            pass

    def _note_foreign_proxy(self, server: str):
        """系统代理被别家改写时，日志和托盘各提示一次（同一地址不重复刷屏）。

        这种状态是静默失效：豆包/夸克从 HTTP 代理口进内核，拿不到进程名，
        白名单和「国内域名直连」全部不命中，界面上却看不出错。
        """
        if server == self._foreign_last:
            return
        self._foreign_last = server
        self.log(
            f"[WARN] 系统代理被改到 {server}（不是本程序的 127.0.0.1:{self.cfg['port']}）："
            "豆包/夸克的流量会绕开 TUN，进程规则暂时不生效"
        )
        if self._tray:
            self._tray.showMessage(
                "PigHoush Fly",
                f"系统代理被改到 {server}，进程规则暂时不生效",
            )

    # ---------------- 动作 ----------------
    def _core_busy_text(self) -> str:
        return {
            "start": "启动中…", "stop": "停止中…", "reload": "重载中…",
        }.get(self._core_op, "处理中…")

    def _core_toggle_text(self, running: bool) -> str:
        if self._core_busy:
            return self._core_busy_text()
        return "停止内核" if running else "启动内核"

    def _run_core_op(self, op: str, reason: str = "") -> bool:
        if self._core_busy:
            self.log("[提示] 内核操作还在收尾，稍等一下")
            return False
        self._core_busy = True
        self._core_op = op
        self._sync_state()
        self._sync_dash_core()
        sig = _CoreSignals(self)
        sig.done.connect(self._on_core_done)
        self._core_sig = sig
        self._pool.start(_CoreTask(op, self.core, sig, reason))
        return True

    def _on_core_done(self, op: str, ok: bool, err: str):
        self._core_busy = False
        self._core_op = ""
        self._core_sig = None
        if op == "start":
            if ok:
                self._clear_reload_pending()      # 启动就是按新配置重新生成，不必再提示重载
                self._exit_last = 0.0             # 清掉出口查询的节流，立刻查一次
                self._ver_cache = ""              # 内核（重）启动后版本号重新读一次
                self._run_start = time.time() if self.core.is_running() else 0.0
                self._run_up = 0
                self._run_down = 0
            else:
                self.log(f"[ERR] 启动失败: {err}")
                if not self._quit_requested:
                    QMessageBox.critical(self, "启动失败", err or "启动内核失败")
            if not self._quit_requested:
                self._refresh_exit(force=True)
        elif op == "stop":
            if ok:
                self._run_start = 0.0
            else:
                self.log(f"[ERR] 停止内核失败: {err}")
            if not self._quit_requested:
                self._refresh_exit(force=True)
        elif op == "reload":
            if ok:
                try:
                    self.log(f"规则条数 {len(self.core.rules)}")
                except Exception:                          # noqa: BLE001
                    pass
                self._clear_reload_pending()
            else:
                self.log(f"[ERR] 重载失败: {err}")
        self._sync_state()
        self._sync_dash_core()
        if self._quit_requested:
            QTimer.singleShot(0, self._quit)

    def _toggle_core(self):
        now = time.time()
        if now - self._toggle_at < 1.5:    # 防连点；真正在跑的操作还有 _core_busy 挡着
            return
        self._toggle_at = now
        if self._core_busy:
            return
        if self.core.is_running():
            self._run_core_op("stop", "界面按钮「停止内核」")
        else:
            self._start_core()

    def _start_core(self):
        if self._run_core_op("start"):
            self.log("正在启动内核…")

    def _reload(self):
        if self._run_core_op("reload"):
            self.log("正在应用新配置…")

    def _sync_state(self):
        running = self.core.is_running()
        busy = self._core_busy
        self.state_lab.setText(self._core_busy_text() if busy else ("运行中" if running else "已停止"))
        self.dot.setObjectName("dot_on" if running else "dot_off")
        self.dot.setStyleSheet("")  # 让 objectName 样式生效
        toggle_text = self._core_toggle_text(running)
        self.btn_toggle.setText(toggle_text)
        self.btn_toggle.setObjectName("danger" if running else "primary")
        self.btn_toggle.setStyleSheet("")  # 让 objectName 样式生效
        self.btn_toggle.setEnabled(not busy)
        if hasattr(self, "btn_dash_toggle"):
            self.btn_dash_toggle.setText(toggle_text)
            self.btn_dash_toggle.setObjectName("danger" if running else "primary")
            self.btn_dash_toggle.setStyleSheet("")  # 同上：换 objectName 后要重刷一次
            self.btn_dash_toggle.setEnabled(not busy)
        if hasattr(self, "btn_reload"):
            self.btn_reload.setText("重载中…" if busy and self._core_op == "reload" else "重载规则")
            self.btn_reload.setEnabled(not busy)
        if self._tray:
            self.act_toggle.setText(toggle_text)
            self.act_toggle.setEnabled(not busy)
        # /version 不必每秒查一次：状态切换或首次连上时读一次，之后走缓存
        if not running:
            self._ver_cache = ""
            if self._reload_pending:      # 内核没跑，「点重载生效」的提示没有意义
                self._clear_reload_pending()
        elif not getattr(self, "_ver_cache", ""):
            try:
                self._ver_cache = self.core.version()
            except Exception:                                # noqa: BLE001
                self._ver_cache = ""
        ver = self._ver_cache if running else ""
        self.sub.setText("mihomo 内核 · 按进程放行" + (f" · {ver}" if ver else ""))

    def _set_system_proxy(self):
        if not self.core.is_running():
            QMessageBox.warning(self, "先启动内核", "内核没运行，设系统代理会立刻断网。")
            return
        ok = QMessageBox.question(
            self, "改写系统代理",
            (f"将把 Windows 系统代理指向 127.0.0.1:{self.cfg['port']}。\n"
             "如果其它代理软件正在用系统代理，会被覆盖。继续？" if IS_WIN else
             f"将把当前 Wi-Fi/USB 网络服务的 HTTP 与 HTTPS 代理指向 127.0.0.1:{self.cfg['port']}。\n"
             "改动前的设置会先备份，退出或点「还原系统代理」可原样恢复。继续？"),
        )
        if ok != QMessageBox.Yes:
            return
        winproxy.snapshot(self.root, f"127.0.0.1:{self.cfg['port']}")
        winproxy.enable(f"127.0.0.1:{self.cfg['port']}")
        self.log("系统代理已设为 127.0.0.1:%s" % self.cfg["port"])

    def _restore_system_proxy(self):
        p = self.root / "runtime" / "system_proxy_backup.json"
        if not p.exists():
            st = winproxy.read()
            on = int(st.get("ProxyEnable") or 0)
            cur = str(st.get("ProxyServer") or "")
            if not on:
                self.log("系统代理当前是关着的，没有可还原的设置")
                return
            ok = QMessageBox.question(
                self, "没有备份可还原",
                f"本程序没改过系统代理，但系统代理现在是开着的（{cur}）。\n"
                "这多半来自别的软件。\n\n要先把它关掉吗？",
            )
            if ok != QMessageBox.Yes:
                return
            winproxy.disable()
            self.log("已关闭系统代理（原本由其它软件设置）")
            return
        self.log(winproxy.restore(self.root))

    def _toggle_theme(self):
        self._apply_theme("light" if self.theme == "dark" else "dark", save=True)

    def _apply_theme(self, theme: str, save: bool = False):
        self.theme = theme if theme in ("dark", "light") else "dark"
        app = QApplication.instance()
        if app:
            app.setStyleSheet(style_for(self.theme))
        if hasattr(self, "btn_theme"):
            self.btn_theme.setToolTip(
                "切换到深色皮肤" if self.theme == "light" else "切换到浅色皮肤"
            )
        if hasattr(self, "logo_lab"):
            self.logo_lab.setPixmap(icon_pixmap(self.logo_lab.width() or 72, self.theme, dy=0))
        self.setWindowIcon(app_icon(self.theme))
        if hasattr(self, "graph"):
            self.graph.set_theme(self.theme)
        if hasattr(self, "graph_dash"):
            self.graph_dash.set_theme(self.theme)
        if self._tray:
            self._tray.setIcon(app_icon(self.theme))
        for wd in self.findChildren(QWidget):
            try:
                wd.style().unpolish(wd)
                wd.style().polish(wd)
            except Exception:
                pass
        self.update()
        if save:
            self.cfg["theme"] = self.theme
            C.save(self.cfg)
            self.log("皮肤已切换为" + ("浅色" if self.theme == "light" else "深色"))

    def _tick_conn_page(self, conns=None):
        if not hasattr(self, "page_conn"):
            return
        if self.tabs.currentWidget() is not self.page_conn:
            return
        if not self.cb_conn_auto.isChecked():
            return
        # 复用 _tick 刚拉到的那一份，别再单独请求一次 /connections
        self.refresh_connections(conns)

    def _tick(self):
        # 跟随日志不依赖内核状态（内核刚停时还有尾部行要收），放最前面
        self._follow_cnt = getattr(self, "_follow_cnt", 0) + 1
        if self._follow_cnt % 2 == 0:
            self._tick_follow()
        if getattr(self, "_names_ready", False):
            # 后台把中文名缓存建好了，重画一次白名单（只在主线程里做）
            self._names_ready = False
            self.refresh_processes()
        running = self.core.is_running()
        if not running:
            self._tick_conn_page()
            self._sync_state()
            self._update_dash(0, 0, 0)
            if self._tray:
                self._tray_tip()      # 内核停了也把速率从托盘提示里撤掉
            return
        conns = self.core.connections()
        self._tick_conn_page(conns)
        up = sum(int(c.get("upload") or 0) for c in conns)
        down = sum(int(c.get("download") or 0) for c in conns)
        self.lab_conn.setText(str(len(conns)))
        d_up = max(0, up - self._last_up)
        d_down = max(0, down - self._last_down)
        self.lab_up.setText(self._rate(d_up))
        self.lab_down.setText(self._rate(d_down))
        self.graph.push(d_up, d_down)
        self._last_up, self._last_down = up, down
        self._update_dash(d_up, d_down, len(conns))
        # 托盘提示里的实时速率：2 秒一次足够，太勤会让系统托盘的提示反复重绘
        self._tray_cnt = getattr(self, "_tray_cnt", 0) + 1
        if self._tray and self._tray_cnt % 2 == 0:
            self._tray_tip(d_up, d_down)
        self._refresh_exit()
        self._sync_state()
        self._auto_test_tick()
        self._mode_cnt = getattr(self, "_mode_cnt", 0) + 1
        if self._mode_cnt % 5 == 0:
            self._sync_mode_combo()

    @staticmethod
    def _rate(delta: int) -> str:
        v = max(0, int(delta))
        if v < 1024:
            return f"{v} B/s"
        if v < 1024 * 1024:
            return f"{v / 1024:.1f} KB/s"
        return f"{v / 1024 / 1024:.2f} MB/s"

    def log(self, text: str):
        line = f"[{time.strftime('%H:%M:%S')}] {text}"
        self._log_lines.append(line)
        if self._log_pass(line):
            self._append_log(line)

    def _append_log(self, text: str):
        """追加一行；只有滚动条原本就在底部才跟着滚，用户往上翻历史时不抢。"""
        box = getattr(self, "logbox", None)
        if box is None:
            return
        sb = box.verticalScrollBar()
        at_bottom = sb.value() >= sb.maximum() - 4
        pos = sb.value()
        box.appendPlainText(text)
        sb.setValue(sb.maximum() if at_bottom else pos)

    def _log_pass(self, line: str) -> bool:
        """过滤规则：关键字包含 + 可选的「只看规则命中」。"""
        filt = getattr(self, "ed_log_filter", None)
        q = (filt.text() if filt is not None else "").strip().lower()
        only_match = bool(getattr(self, "cb_log_match", None) and self.cb_log_match.isChecked())
        if only_match and "match " not in line.lower():
            return False
        return (not q) or (q in line.lower())

    def _redraw_log(self, *_):
        box = getattr(self, "logbox", None)
        if box is None:
            return
        box.clear()
        for line in self._log_lines:
            if self._log_pass(line):
                box.appendPlainText(line)
        box.verticalScrollBar().setValue(box.verticalScrollBar().maximum())

    def _clear_log(self, *_):
        self._log_lines.clear()
        if hasattr(self, "logbox"):
            self.logbox.clear()

    def _tail_kernel_log(self):
        """把当天内核日志的尾部拉进日志框（过滤照样生效）。"""
        p = self.root / "logs" / f"core-{time.strftime('%Y%m%d')}.log"
        if not p.exists():
            self.log("今天还没有内核日志（内核还没启动过？）")
            return
        try:
            size = p.stat().st_size
            with p.open("rb") as f:        # 只读尾部：一天的 debug 日志可能几十上百 MB
                if size > 256 * 1024:
                    f.seek(size - 256 * 1024)
                raw = f.read()
        except Exception as e:
            self.log(f"[ERR] 读内核日志失败：{e}")
            return
        text = raw.decode("utf-8", errors="ignore")
        lines = text.splitlines()[-200:]
        if size > 256 * 1024 and lines:
            lines = lines[1:]              # 首行是从中间切进去的，丢掉
            self.log(f"内核日志 {size / 1048576:.1f} MB，只读尾部 256 KB")
        if not lines:
            self.log("内核日志是空的")
            return
        self._log_lines.append(f"—— 内核日志 {p.name} 尾部 {len(lines)} 行 ——")
        self._log_lines.extend(lines)
        self._redraw_log()
        self.log(f"已载入内核日志尾部 {len(lines)} 行（可配合「只看规则命中」）")

    # ---------------- 出口信息 ----------------
    def _refresh_exit(self, force: bool = False):
        if self._exit_busy:
            return
        now = time.time()
        if not force and now - self._exit_last < 30:
            return
        if not self.core.is_running():
            self._exit_last = now
            if hasattr(self, "lab_exit"):
                self.lab_exit.setText("出口：内核未运行")
            if hasattr(self, "lab_d_exit"):
                self.lab_d_exit.setText("内核未运行")
            return
        self._exit_busy = True
        self._exit_last = now
        if hasattr(self, "lab_exit"):
            self.lab_exit.setText("出口：查询中…")
        if hasattr(self, "lab_d_exit"):
            self.lab_d_exit.setText("查询中…")
        sig = _ExitSignals(self)
        sig.done.connect(self._on_exit_done)
        self._exit_sig = sig
        self._pool.start(_ExitTask(
            self._api, int(self.cfg["port"]),
            str(self.cfg.get("proxy_group") or "节点选择"), sig,
        ))

    def _on_exit_done(self, node, ip, place, err):
        self._exit_busy = False
        if not hasattr(self, "lab_exit"):
            return
        if err or not ip:
            msg = f"{node or '—'} · IP 查询失败" + (f"（{err}）" if err else "")
            self.lab_exit.setText("出口：" + msg)
            if hasattr(self, "lab_d_exit"):
                self.lab_d_exit.setText(msg)
            return
        msg = f"{node or '—'} · {ip}" + (f"（{place}）" if place else "")
        self.lab_exit.setText("出口：" + msg)
        if hasattr(self, "lab_d_exit"):
            self.lab_d_exit.setText(msg)

    # ---------------- 跟随内核日志 / 定时测速 ----------------
    def _kernel_log_path(self) -> pathlib.Path:
        return self.root / "logs" / f"core-{time.strftime('%Y%m%d')}.log"

    # ---------------- 日志级别 ----------------
    def _on_log_level_changed(self, _idx=0):
        lv = str(self.cb_log_level.currentData() or "info")
        self.cfg["log_level"] = lv
        C.save(self.cfg)
        if not self.core.is_running():
            self.log(f"日志级别已设为 {lv}，下次启动内核生效")
            return
        try:
            got = self.core.set_log_level(lv)
            self.log(f"内核日志级别已切为 {got}（不用重启）")
        except Exception as e:
            self.log(f"[ERR] 切日志级别失败: {e}（重启内核后按新级别生效）")

    def _save_log_follow(self, on: bool):
        self.cfg["log_follow"] = bool(on)
        C.save(self.cfg)
        self._follow_reset = True      # 重新对接：从文件末尾开始，不补历史
        self.log("日志跟随内核日志：" + ("开" if on else "关"))

    def _tick_follow(self):
        if not getattr(self, "cb_log_follow", None) or not self.cb_log_follow.isChecked():
            return
        if self.tabs.currentWidget() is not getattr(self, "page_overview_scroll", None):
            return
        self._follow_once()

    def _follow_once(self):
        """把内核日志自 _follow_pos 之后的增量追加进日志框（过滤照样生效）。"""
        p = self._kernel_log_path()
        if not p.exists():
            return
        key = str(p)
        if getattr(self, "_follow_path", "") != key:
            self._follow_path = key
            self._follow_pos = 0
            self._follow_reset = True      # 换天/首次：不灌历史，只跟新行
        try:
            size = p.stat().st_size
        except OSError:
            return
        pos = int(getattr(self, "_follow_pos", 0) or 0)
        if getattr(self, "_follow_reset", False):
            self._follow_pos = size
            self._follow_reset = False
            return
        if size < pos:                     # 文件被截断或重建
            pos = 0
        if size == pos:
            return
        MAX_CHUNK = 512 * 1024
        if size - pos > MAX_CHUNK:         # 落后太多就只跟最近一段，别一口气灌满界面
            pos = size - MAX_CHUNK
        try:
            with p.open("rb") as f:        # 二进制读：偏移与 stat 大小同单位，且能卡在整行上
                f.seek(pos)
                raw = f.read(MAX_CHUNK + 1)
        except OSError as e:
            self.log(f"[ERR] 跟随内核日志失败：{e}")
            return
        cut = raw.rfind(b"\n")
        if cut < 0:                        # 只有半行：内核还在写，等换行再来取
            return
        raw = raw[: cut + 1]
        self._follow_pos = pos + len(raw)
        chunk = raw.decode("utf-8", errors="ignore")
        new = [ln for ln in chunk.splitlines() if ln.strip()]
        if not new:
            return
        self._log_lines.extend(new)
        for ln in new:
            if self._log_pass(ln):
                self._append_log(ln)

    def _save_auto_test(self, *_):
        val = int(self.cb_auto_test.currentData() or 0)
        self.cfg["auto_test_min"] = val
        C.save(self.cfg)
        self._auto_test_last = time.time()
        self.log("节点定时测速：" + (f"每 {val} 分钟" if val else "关闭"))

    def _auto_test_tick(self):
        mins = int(self.cfg.get("auto_test_min") or 0)
        if mins <= 0 or not hasattr(self, "cb_auto_test"):
            return
        if self.tabs.currentWidget() is not getattr(self, "page_nodes", None):
            return
        if not self.core.is_running() or getattr(self, "_pending_delays", 0) > 0:
            return
        now = time.time()
        if now - getattr(self, "_auto_test_last", 0) < mins * 60:
            return
        self._auto_test_last = now
        self.log(f"定时测速：每 {mins} 分钟一次，开始整组测速")
        self._test_group(auto=True)

    def _open_dir(self, path):
        try:
            path = pathlib.Path(path)
            path.mkdir(parents=True, exist_ok=True)
            if IS_WIN:
                os.startfile(str(path))    # noqa: S606 - Windows 直接交给资源管理器
            else:
                subprocess.run(["open", str(path)], check=False)   # macOS 用 open 调 Finder
        except Exception as e:             # noqa: BLE001
            self.log(f"[ERR] 打开目录失败：{e}")

    # ---------------- 版本与更新 ----------------
    def _save_update_auto(self, *_):
        self.cfg["check_update_on_start"] = bool(self.cb_update_auto.isChecked())
        C.save(self.cfg)
        self.log("启动时自动检查更新：" + ("开" if self.cfg["check_update_on_start"] else "关"))

    def _update_set_status(self, text: str, tone: str = ""):
        """tone: "" 普通灰字 / "warn" 橙色（有新版本）/ "err" 红色（失败）。"""
        color = {"warn": "#d99b2b", "err": "#e05561"}.get(tone, "")
        self.lab_update_status.setStyleSheet(f"color:{color};" if color else "")
        self.lab_update_status.setText(text)

    def _check_update(self, manual: bool = False):
        if self._update_busy:
            return
        self._update_busy = True
        self.btn_update_check.setEnabled(False)
        self.btn_update_check.setText("检查中…")
        self.btn_update_go.setEnabled(False)
        if manual:
            self._update_set_status("正在检查 GitHub 最新版本…")
        sig = _UpdateCheckSignals(self)
        sig.done.connect(lambda rel, err: self._on_update_checked(manual, rel, err))
        self._update_check_sig = sig      # 留引用，否则信号对象被 GC 掉就收不到回调
        port = int(self.cfg.get("port", 7899)) if self.core.is_running() else 0
        self._pool.start(_UpdateCheckTask(port, sig))

    def _on_update_checked(self, manual: bool, rel, err: str):
        self._update_busy = False
        self.btn_update_check.setEnabled(True)
        self.btn_update_check.setText("检查更新")
        self.btn_update_go.setEnabled(True)
        cur = C.VERSION
        if err or not rel:
            msg = f"检查更新失败：{err or '未知错误'}"
            if manual:
                self._update_set_status(msg, "err")
                self.log("[WARN] " + msg)
            else:
                self.log("[WARN] 自动检查更新失败：" + (err or "未知错误"))
            return
        ver = str(rel.get("version") or "")
        if not updater.is_newer(ver, cur):
            self._update_info = None
            self.btn_update_go.setVisible(False)
            self._update_set_status(f"已是最新版本 v{cur}")
            if manual:
                self.log(f"[UPD] 已是最新版本 v{cur}（仓库最新 v{ver}）")
            return
        self._update_info = rel
        if updater.SUPPORTED:
            self._update_set_status(f"发现新版本 v{ver}（当前 v{cur}）", "warn")
            self.btn_update_go.setText(f"立即更新到 v{ver}")
            self.btn_update_go.setVisible(True)
        else:
            # macOS 等平台只查不替：.app 的替换流程没在真机验证过，给发布页手动下载
            self.btn_update_go.setVisible(False)
            self._update_set_status(
                f"发现新版本 v{ver}（当前 v{cur}）；当前系统请到发布页手动下载："
                f"{rel.get('html_url', '')}",
                "warn",
            )
        self.log(f"[UPD] 发现新版本 v{ver}（当前 v{cur}）")
        if not manual:
            tip = (f"发现新版本 v{ver}，可在「概览 → 版本与更新」一键更新"
                   if updater.SUPPORTED else f"发现新版本 v{ver}，请到 GitHub 发布页下载")
            self._bubble("PigHoush Fly", tip)

    def _start_update(self):
        rel = self._update_info
        if not rel or self._update_busy:
            return
        ver = str(rel.get("version") or "")
        cur = C.VERSION
        ans = QMessageBox.question(
            self, "更新 PigHoush Fly",
            f"将把 PigHoush Fly 从 v{cur} 更新到 v{ver}。\n\n"
            f"更新包来自 GitHub 仓库 {updater.REPO} 的 Release，下载后会校验 SHA256。\n"
            "下载期间内核照常运行；下载完成后会停止内核、还原系统代理、替换程序文件并自动重启。\n"
            "config.json、profiles\\、logs\\ 等个人数据不会被覆盖。\n\n现在开始下载并更新？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
        )
        if ans != QMessageBox.Yes:
            return
        self._update_busy = True
        self.btn_update_check.setEnabled(False)
        self.btn_update_go.setEnabled(False)
        self.pb_update.setVisible(True)
        self.pb_update.setValue(0)
        self._update_set_status(f"正在下载更新包 v{ver}…")
        sig = _UpdateDownloadSignals(self)
        sig.progress.connect(self._on_update_progress)
        sig.done.connect(self._on_update_downloaded)
        self._update_dl_sig = sig
        port = int(self.cfg.get("port", 7899)) if self.core.is_running() else 0
        self._pool.start(_UpdateDownloadTask(rel, port, updater.update_dir_of(self.root), sig))

    def _on_update_progress(self, done: int, total: int):
        if not self._update_busy:
            return
        if total > 0:
            self.pb_update.setValue(max(0, min(1000, int(done * 1000 / total))))
            self._update_set_status(
                f"正在下载更新包… {done // 1048576} / {total // 1048576} MB"
            )
        else:
            self._update_set_status(f"正在下载更新包… {done // 1048576} MB")

    def _on_update_downloaded(self, info, err: str):
        self._update_busy = False
        if err or not info:
            self.pb_update.setVisible(False)
            self.btn_update_check.setEnabled(True)
            self.btn_update_go.setEnabled(True)
            msg = f"下载更新失败：{err or '未知错误'}"
            self._update_set_status(msg, "err")
            self.log("[ERR] " + msg)
            return
        ver = str(info.get("version") or "")
        self._update_set_status(f"v{ver} 已下载并通过 SHA256 校验，正在替换程序…")
        self.log(f"[UPD] 更新包就绪：{info.get('payload')}")
        self._apply_update(info)

    def _apply_update(self, info: dict) -> bool:
        """停内核/还原系统代理 → 写替换脚本并脱离启动 → 退出自己（新版本由脚本拉起）。

        任何一步没起来就恢复界面、不退出，保证用户不会落到「程序退了又没人拉起来」。
        """
        ver = str(info.get("version") or "")
        core_pid = 0
        try:
            proc = getattr(self.core, "proc", None)
            if proc is not None:
                core_pid = int(proc.pid)
        except Exception:                                      # noqa: BLE001
            core_pid = 0
        try:
            if self.cfg.get("system_proxy_on_exit") == "restore":
                try:
                    winproxy.restore(self.root)
                except Exception:                              # noqa: BLE001
                    pass
            try:
                self.core.stop("自动更新")
            except Exception:                                  # noqa: BLE001
                pass
            script = updater.write_apply_script(
                self.root, info["payload"], info["zip"], info["stage"],
                wait_pid=os.getpid(), wait_core_pid=core_pid, version=ver,
            )
            updater.launch_apply(script)
        except Exception as e:                                 # noqa: BLE001
            self.pb_update.setVisible(False)
            self.btn_update_check.setEnabled(True)
            self.btn_update_go.setEnabled(True)
            msg = f"启动更新失败：{str(e)[:200]}"
            self._update_set_status(msg, "err")
            self.log("[ERR] " + msg)
            return False
        self.log(f"[UPD] 正在更新到 v{ver}：替换脚本 {script} 已启动，程序退出后自动替换并重启")
        self._quit()
        return True

    def _show(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit(self):
        for name in ("timer", "upd_timer"):   # 轮询和自动更新都要停，否则退出瞬间还可能起后台任务
            t = getattr(self, name, None)
            try:
                if t is not None:
                    t.stop()
            except Exception:                                # noqa: BLE001
                pass
        if self._core_busy:
            # 启动/重载还在后台跑，先别和它抢 Core.proc / 端口；等完成信号回来再收尾
            if not self._quit_requested:
                self._quit_requested = True
                self.log("内核操作还在收尾，完成后自动退出…")
            return
        if self.cfg.get("system_proxy_on_exit") == "restore":
            try:
                winproxy.restore(self.root)
            except Exception:
                pass
        try:
            self.core.stop("退出程序")
        except Exception:
            pass
        try:                           # 丢掉排队的后台任务，最多等 1.5 秒，别让退出被下载拖住
            self._pool.clear()
            if not self._pool.waitForDone(1500):
                self.log("[WARN] 后台任务未及时结束，强制退出")
        except Exception:                                    # noqa: BLE001
            pass
        QApplication.quit()

    def closeEvent(self, event):
        if self._tray and self._tray.isVisible():
            event.ignore()
            self.hide()
            if not self._quit_hinted:
                self._tray.showMessage("PigHoush Fly", "已缩到托盘，右键图标可退出")
                self._quit_hinted = True
            return
        super().closeEvent(event)


def _install_crash_log(root) -> None:
    """pythonw 没有 stderr：未捕获异常写进 logs\\app-*.log，别无声消失。"""
    logdir = pathlib.Path(root) / "logs"

    def hook(exc_type, exc, tb):
        try:
            logdir.mkdir(parents=True, exist_ok=True)
            path = logdir / f"app-{time.strftime('%Y%m%d')}.log"
            with path.open("a", encoding="utf-8") as f:
                f.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
                f.write("".join(traceback.format_exception(exc_type, exc, tb)))
        except Exception:                                    # noqa: BLE001
            pass
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = hook


def main() -> int:
    # 独立任务栏身份：不设的话 Windows 会把窗口归到 python.exe 名下，
    # 任务栏 / Alt-Tab 显示的是解释器图标，看着不像一个独立程序。
    # 必须在 QApplication 之前设置才生效。
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PigHoush.Fly")
        except Exception:                                    # noqa: BLE001
            pass
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    _c = C.load()
    _install_crash_log(C.ROOT)
    _theme = str(_c.get("theme") or "dark")
    app.setStyleSheet(style_for(_theme))
    # 应用级图标：托盘/任务栏/弹窗都取它，避免有的地方露出默认图标
    app.setWindowIcon(app_icon(_theme))
    w = MainWindow()
    # 启动即缩到托盘：开机自启（计划任务）不该弹窗打断；托盘不可用就照常显示，
    # 不然会出现「程序起来了但界面上什么都没有」
    if bool(_c.get("start_min")) and QSystemTrayIcon.isSystemTrayAvailable():
        w.hide()
    else:
        w.show()

    # macOS/终端里发 SIGTERM（kill、注销、脚本收尾）默认会直接终结进程，
    # 内核会变成孤儿、系统代理也留在「开着」的状态。挂个处理器转成正常退出，
    # 让 _quit 里的「还原系统代理 + 停内核」真正跑到。
    try:
        import signal
        signal.signal(signal.SIGTERM, lambda *_: QTimer.singleShot(0, w._quit))
        signal.signal(signal.SIGINT, lambda *_: QTimer.singleShot(0, w._quit))
    except Exception:                                        # noqa: BLE001
        pass
    return app.exec()

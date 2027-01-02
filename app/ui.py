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

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, QRunnable, Qt, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import (QAction, QBrush, QColor, QCursor, QDesktopServices, QFont, QIcon, QKeySequence, QLinearGradient,
                              QPainter, QPainterPath, QPen, QPixmap, QShortcut)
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
from ui_shell import (ClickableFrame, CommandPalette, InspectorDrawer, OverlayPopover,
                      ToastManager, TrayQuickPanel)

IS_WIN = os.name == "nt"

# 字体：Windows 用雅黑 / Bahnschrift / Cascadia Mono，macOS 用苹方 / Menlo；QSS 用带兜底的字体栈。
FONT_UI = "Microsoft YaHei UI" if IS_WIN else "PingFang SC"
FONT_MONO = "Cascadia Mono" if IS_WIN else "Menlo"
FONT_NUM = "Bahnschrift" if IS_WIN else "Menlo"
FONT_STACK = ('"Microsoft YaHei UI","Segoe UI","Microsoft YaHei",sans-serif' if IS_WIN
              else '"PingFang SC","Helvetica Neue","Hiragino Sans GB",sans-serif')
FONT_MONO_STACK = ('"Cascadia Mono","Consolas",monospace' if IS_WIN
                   else '"SF Mono",Menlo,monospace')
FONT_NUM_STACK = ('"Bahnschrift","Cascadia Mono","Consolas",monospace' if IS_WIN
                  else '"DIN Alternate",Menlo,monospace')

import string

# 色板两套：「墨光 Inklight」结构 + 回用原版蓝调主色——深蓝石墨 + 雾白底 + #4E9BE8 强调蓝。
# 纪律：界面里所有颜色都从 _PALETTES 取；QSS 模板、自绘控件、表格前景一律不写死色值。
_PALETTES = {
    "dark": {
        "name": "墨夜",
        "bg": "#0D1117",
        "sidebar": "#0B1017",
        "surface1": "#161D28",
        "surface2": "#1E2836",
        "surface3": "#263447",
        "border": "#283446",
        "border_strong": "#35465C",
        "text1": "#EEF5FF",
        "text2": "#9FB1C7",
        "text3": "#72849B",
        "accent": "#4E9BE8",
        "accent_hover": "#63A9EE",
        "accent_pressed": "#3F8BDB",
        "on_accent": "#FFFFFF",
        "accent_soft": "#1B2D43",
        "success": "#3DBB86",
        "success_soft": "rgba(61,187,134,0.16)",
        "warning": "#F2C66D",
        "warning_soft": "rgba(242,198,109,0.14)",
        "danger": "#F87171",
        "danger_soft": "rgba(248,113,113,0.16)",
        "graph_down": "#4E9BE8",
        "graph_up": "#4ADE80",
        "grid": "rgba(159,177,199,0.12)",
        "scroll": "rgba(160,177,199,0.50)",
        "sel": "#22344B",
        "hero_glow": "rgba(78,155,232,0.20)",
        "hero_highlight": "rgba(255,255,255,0.06)",
        "shadow": "rgba(0,0,0,0.35)",
    },
    "light": {
        "name": "宣纸",
        "bg": "#F4F8FD",
        "sidebar": "#F8FBFF",
        "surface1": "#FFFFFF",
        "surface2": "#F7FBFF",
        "surface3": "#EEF5FD",
        "border": "#DCE8F5",
        "border_strong": "#C3D9EE",
        "text1": "#1C2E42",
        "text2": "#5F748A",
        "text3": "#93A7BB",
        "accent": "#4E9BE8",
        "accent_hover": "#3F8BDB",
        "accent_pressed": "#3577C2",
        "on_accent": "#FFFFFF",
        "accent_soft": "#E4F0FC",
        "success": "#1F8F64",
        "success_soft": "rgba(31,143,100,0.10)",
        "warning": "#A66300",
        "warning_soft": "rgba(166,99,0,0.10)",
        "danger": "#C5304E",
        "danger_soft": "rgba(197,48,78,0.10)",
        "graph_down": "#4E9BE8",
        "graph_up": "#22A55B",
        "grid": "rgba(28,46,66,0.08)",
        "scroll": "rgba(120,150,175,0.45)",
        "sel": "#E1EEFB",
        "hero_glow": "rgba(78,155,232,0.14)",
        "hero_highlight": "rgba(255,255,255,0.65)",
        "shadow": "rgba(40,70,110,0.10)",
    },
}


def pal(theme: str = "dark") -> dict:
    return _PALETTES.get(theme) or _PALETTES["dark"]


def qcolor(value: str, alpha: int = None) -> QColor:
    """把 _PALETTES 里的 #RRGGBB 或 rgba(r,g,b,a) 解析成 QColor。"""
    v = str(value or "").strip()
    if v.lower().startswith("rgba(") and v.endswith(")"):
        try:
            parts = [x.strip() for x in v[5:-1].split(",")]
            c = QColor(int(float(parts[0])), int(float(parts[1])), int(float(parts[2])))
            c.setAlphaF(max(0.0, min(1.0, float(parts[3]))))
            if alpha is not None:
                c.setAlpha(alpha)
            return c
        except Exception:                                    # noqa: BLE001
            return QColor(v)
    c = QColor(v)
    if alpha is not None:
        c.setAlpha(alpha)
    return c


def tk(theme: str, key: str, alpha: int = None) -> QColor:
    """取当前主题 token 对应的 QColor；自绘控件一律走这里，不写死色值。"""
    return qcolor(pal(theme).get(key, "#000000"), alpha)


# 复选框对勾与下拉/微调箭头：Qt6 的 QSS 不能用 border 画三角，运行时在 runtime/ui 下生成小 PNG 引用。
_UI_ASSET_DIR = pathlib.Path(__file__).resolve().parent.parent / "runtime" / "ui"


def _draw_glyph_png(path: pathlib.Path, w: int, h: int, color: str, pts: list, width: float = 1.6):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QImage, QPainter, QPainterPath, QPen
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(qcolor(color), width)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    path_ = QPainterPath(QPointF(*pts[0]))
    for x, y in pts[1:]:
        path_.lineTo(QPointF(x, y))
    p.drawPath(path_)
    p.end()
    img.save(str(path))


def _ensure_ui_assets(theme: str) -> dict:
    """生成当前主题的 QSS 小图并返回 url("...") 片段；失败时给 none（控件仍有底色兜底）。"""
    p = pal(theme)
    out = {"check": "none", "chevron": "none", "chev_up": "none", "chev_down": "none"}
    try:
        _UI_ASSET_DIR.mkdir(parents=True, exist_ok=True)
        specs = {
            "check": ("check_%s.png" % theme, 11, 11, p["on_accent"],
                      [(2.2, 5.9), (4.6, 8.3), (8.8, 2.8)], 1.8),
            "chevron": ("chevron_%s.png" % theme, 10, 6, p["text2"],
                        [(1.2, 1.4), (5.0, 4.8), (8.8, 1.4)], 1.5),
            "chev_up": ("chev_up_%s.png" % theme, 8, 5, p["text2"],
                        [(1.0, 4.0), (4.0, 1.0), (7.0, 4.0)], 1.4),
            "chev_down": ("chev_down_%s.png" % theme, 8, 5, p["text2"],
                          [(1.0, 1.0), (4.0, 4.0), (7.0, 1.0)], 1.4),
        }
        for key, (fname, w, h, color, pts, lw) in specs.items():
            f = _UI_ASSET_DIR / fname
            _draw_glyph_png(f, w, h, color, pts, lw)
            out[key] = 'url("%s")' % f.as_posix()
    except Exception:                                        # noqa: BLE001
        pass
    return out


_STYLE_TPL = string.Template("""/* PigHoush Fly · 墨光 Inklight —— FlClash 式侧栏/卡片；色板集中在 _PALETTES */
QWidget { background:$bg; color:$text1; font-family:$fontstack; font-size:13px; }
QToolTip { background:$surface2; color:$text1; border:1px solid $border_strong; border-radius:8px; padding:6px 8px; font-size:12px; }

QFrame#card { background:transparent; border:none; }
QFrame#hero { background:transparent; border:none; }
QFrame#sidebar { background:$sidebar; border:none; border-right:1px solid $border; }
QFrame#sidecard { background:$surface1; border:1px solid $border; border-radius:12px; }
QFrame#statusPill { background:$surface2; border:1px solid $border; border-radius:12px; }
QFrame#statusPill[state="running"] { background:$success_soft; border:1px solid $success_soft; }
QFrame#statusPill[state="busy"] { background:$accent_soft; border:1px solid $accent_soft; }
QFrame#statusPill[state="failed"] { background:$danger_soft; border:1px solid $danger_soft; }
QFrame#pagehead { background:transparent; border:none; }
QWidget#brandText { background:transparent; }

QLabel { background:transparent; }
QLabel#title { font-size:18px; font-weight:700; color:$text1; background:transparent; }
QLabel#brandSub { color:$text3; font-size:11.5px; background:transparent; }
QLabel#sub { color:$text2; font-size:12px; background:transparent; }
QLabel#navGroup { color:$text3; font-size:11px; font-weight:600; background:transparent; }
QLabel#sec { color:$text1; font-size:13px; font-weight:600; background:transparent; }
QLabel#pageTitle { font-size:22px; font-weight:700; color:$text1; background:transparent; }
QLabel#pageSub { color:$text2; font-size:12px; background:transparent; }
QLabel#sideCap { color:$text3; font-size:11px; font-weight:600; background:transparent; }
QLabel#sideValue { color:$text1; font-size:13px; background:transparent; font-family:$fontmono; }
QLabel#statusText { color:$text2; font-size:12px; font-weight:600; background:transparent; }
QLabel#statusText[state="running"] { color:$success; }
QLabel#statusText[state="busy"] { color:$accent; }
QLabel#statusText[state="failed"] { color:$danger; }
QLabel#metricLabel { color:$text2; font-size:12px; font-weight:600; background:transparent; }
QLabel#metric { font-size:32px; font-weight:700; color:$text1; background:transparent; font-family:$fontnum; }
QLabel#warnText { color:$warning; font-size:12px; background:transparent; }
QLabel#dangerText { color:$danger; font-size:12px; background:transparent; }
QLabel#updateOk { color:$success; font-size:12px; background:transparent; }
QLabel#updateWarn { color:$warning; font-size:12px; background:transparent; }
QLabel#updateErr { color:$danger; font-size:12px; background:transparent; }
QCheckBox#proc { color:$text1; }
QCheckBox#procdim { color:$text3; }

QPushButton { background:$surface2; border:1px solid $border; border-radius:10px; padding:8px 14px; color:$text1; font-size:13px; }
QPushButton:hover { background:$surface3; border-color:$border_strong; }
QPushButton:pressed { background:$surface3; border-color:$border_strong; color:$text2; }
QPushButton:focus { border-color:$accent; }
QPushButton:disabled { color:$text3; background:$surface2; border-color:$border; }
QPushButton#primary { background:$accent; border:1px solid $accent; color:$on_accent; font-weight:600; }
QPushButton#primary:hover { background:$accent_hover; border-color:$accent_hover; color:$on_accent; }
QPushButton#primary:pressed { background:$accent_pressed; border-color:$accent_pressed; color:$on_accent; }
QPushButton#primary:focus { border:1px solid $on_accent; }
QPushButton#primary:disabled { background:$surface3; border-color:$border; color:$text3; }
QPushButton#ghost { background:transparent; border:1px solid transparent; color:$text2; font-weight:600; }
QPushButton#ghost:hover { background:$surface3; border-color:transparent; color:$text1; }
QPushButton#ghost:checked { background:$accent_soft; border-color:$accent; color:$accent; }
QPushButton#ghost:pressed { background:$surface3; color:$text2; }
QPushButton#ghost:focus { border-color:$accent; }
QPushButton#ghost:disabled { color:$text3; }
QPushButton#icon { background:transparent; border:1px solid transparent; border-radius:16px; padding:0; color:$text2; font-size:15px; }
QPushButton#icon:hover { background:$surface3; color:$text1; }
QPushButton#icon:pressed { background:$surface3; color:$text2; }
QPushButton#icon:focus { border-color:$accent; }
QPushButton#danger { background:$surface2; border:1px solid $border; color:$text1; font-weight:600; }
QPushButton#danger:hover { background:$danger_soft; border-color:$danger_soft; color:$danger; }
QPushButton#danger:pressed { background:$danger_soft; border-color:$danger_soft; color:$danger; }
QPushButton#danger:focus { border-color:$danger; }
QPushButton#danger:disabled { background:$surface2; border-color:$border; color:$text3; }
QPushButton#nav { background:transparent; border:none; border-radius:12px; padding:0; color:$text2; text-align:left; font-weight:600; }
QPushButton#nav:hover { background:$surface3; color:$text1; }
QPushButton#nav:checked { background:$accent_soft; color:$text1; }
QPushButton#nav[compact="true"] { text-align:center; padding-left:0; }

QLineEdit, QSpinBox, QComboBox { background:$surface2; border:1px solid $border; border-radius:10px; padding:8px 10px; color:$text1; selection-background-color:$sel; selection-color:$text1; }
QLineEdit:hover, QSpinBox:hover, QComboBox:hover { border-color:$border_strong; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border:1px solid $accent; }
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled { color:$text3; background:$surface2; border-color:$border; }
QSpinBox { padding-right:24px; }
QSpinBox::up-button, QSpinBox::down-button { width:20px; border:none; background:transparent; subcontrol-origin:border; }
QSpinBox::up-button { subcontrol-position:top right; margin:4px 4px 0 0; }
QSpinBox::down-button { subcontrol-position:bottom right; margin:0 4px 4px 0; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover { background:$surface3; border-radius:4px; }
QSpinBox::up-arrow { image:$chev_up; width:8px; height:5px; }
QSpinBox::down-arrow { image:$chev_down; width:8px; height:5px; }
QComboBox::drop-down { border:none; width:26px; subcontrol-origin:padding; subcontrol-position:center right; }
QComboBox::down-arrow { image:$chevron; width:10px; height:6px; }
QComboBox QAbstractItemView { background:$surface1; border:1px solid $border_strong; padding:4px; selection-background-color:$accent_soft; selection-color:$text1; color:$text1; outline:0; }

QPlainTextEdit { background:$surface2; border:1px solid $border; border-radius:12px; color:$text2; font-family:$fontmono; font-size:12px; padding:8px 10px; selection-background-color:$sel; selection-color:$text1; }
QPlainTextEdit#logView { background:transparent; border:none; border-radius:0; padding:2px 2px; }

QTableWidget { background:$surface1; alternate-background-color:$surface2; border:1px solid $border; border-radius:12px; gridline-color:$border; selection-background-color:$accent_soft; selection-color:$text1; color:$text1; outline:0; }
QTableWidget::item { padding:6px 8px; border:none; }
QTableWidget::item:hover { background:$surface3; }
QTableWidget::item:selected { background:$accent_soft; color:$text1; }
QHeaderView::section { background:$surface2; color:$text3; border:none; border-bottom:1px solid $border; padding:8px 8px; font-size:11px; font-weight:600; }
QHeaderView::up-arrow { image:$chev_up; width:8px; height:5px; subcontrol-origin:padding; subcontrol-position:center right; }
QHeaderView::down-arrow { image:$chev_down; width:8px; height:5px; subcontrol-origin:padding; subcontrol-position:center right; }
QTableCornerButton::section { background:$surface2; border:none; border-bottom:1px solid $border; }
QListWidget { background:$surface1; border:1px solid $border; border-radius:12px; color:$text1; outline:0; padding:4px; }
QListWidget::item { padding:8px 8px; border-radius:8px; color:$text2; }
QListWidget::item:hover { background:$surface3; color:$text1; }
QListWidget::item:selected { background:$accent_soft; color:$text1; }

QTabWidget::pane { border:none; background:$bg; }
QTabBar::tab { background:transparent; color:$text2; padding:8px 18px; border:none; border-bottom:2px solid transparent; }
QTabBar::tab:selected { color:$text1; border-bottom:2px solid $accent; }
QTabBar::tab:hover { color:$text1; }

QCheckBox { padding:3px 2px; color:$text2; spacing:8px; background:transparent; }
QCheckBox:hover { color:$text1; }
QCheckBox:disabled { color:$text3; }
QCheckBox::indicator { width:16px; height:16px; border:1px solid $border_strong; border-radius:4px; background:$surface2; }
QCheckBox::indicator:hover { border-color:$accent; }
QCheckBox::indicator:checked { background:$accent; border-color:$accent; image:$check_img; }
QCheckBox::indicator:checked:hover { background:$accent_hover; border-color:$accent_hover; image:$check_img; }
QCheckBox::indicator:disabled { background:$surface2; border-color:$border; }
QCheckBox::indicator:checked:disabled { background:$border_strong; border-color:$border_strong; image:$check_img; }

QProgressBar { background:$surface3; border:none; border-radius:7px; min-height:14px; max-height:14px; text-align:center; color:$text2; font-size:10px; }
QProgressBar::chunk { background:$accent; border-radius:6px; }
QMenu { background:$surface1; border:1px solid $border_strong; border-radius:10px; color:$text1; padding:6px; }
QMenu::item { padding:6px 22px 6px 14px; border-radius:6px; }
QMenu::item:selected { background:$surface3; color:$text1; }
QMenu::separator { height:1px; background:$border; margin:4px 8px; }
QScrollArea { border:none; background:transparent; }
QScrollBar:vertical { background:transparent; width:10px; margin:2px; }
QScrollBar::handle:vertical { background:$scroll; border-radius:3px; min-height:32px; }
QScrollBar::handle:vertical:hover { background:$text3; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:transparent; }
QScrollBar:horizontal { background:transparent; height:10px; margin:2px; }
QScrollBar::handle:horizontal { background:$scroll; border-radius:3px; min-width:32px; }
QScrollBar::handle:horizontal:hover { background:$text3; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width:0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background:transparent; }
QSplitter::handle { background:$border; }
QMessageBox { background:$surface1; }
QMessageBox QLabel { color:$text1; background:transparent; }

/* —— 新交互外壳（v0.10 阶段 1+2）：常驻顶栏 / 浮层 / Toast / 抽屉 / 命令面板 —— */
QFrame#topbar { background:$sidebar; border:none; border-bottom:1px solid $border; }
QFrame#segWrap { background:$surface2; border:1px solid $border; border-radius:9px; }
QPushButton#topPrimary { background:$accent; border:1px solid $accent; border-radius:8px; padding:0 12px; color:$on_accent; font-size:12px; font-weight:700; }
QPushButton#topPrimary:hover { background:$accent_hover; border-color:$accent_hover; }
QPushButton#topPrimary:pressed { background:$accent_pressed; border-color:$accent_pressed; }
QPushButton#topPrimary:disabled { background:$surface3; border-color:$border; color:$text3; }
QPushButton#topDanger { background:$danger_soft; border:1px solid $danger_soft; border-radius:8px; padding:0 12px; color:$danger; font-size:12px; font-weight:700; }
QPushButton#topDanger:hover { border-color:$danger; }
QPushButton#topDanger:pressed { background:$surface3; }
QPushButton#topDanger:disabled { background:$surface2; border-color:$border; color:$text3; }
QPushButton#topBtn { background:$surface2; border:1px solid $border; border-radius:8px; padding:0 10px; color:$text2; font-size:12px; font-weight:600; }
QPushButton#topBtn:hover { background:$surface3; border-color:$border_strong; color:$text1; }
QPushButton#topBtn:pressed { background:$surface3; color:$text2; }
QPushButton#topBtn[busy="true"] { border-color:$accent; color:$accent; background:$accent_soft; }
QPushButton#topBtn:disabled { color:$text3; }
QPushButton#topIcon { background:transparent; border:1px solid transparent; border-radius:16px; padding:0; color:$text2; font-size:15px; }
QPushButton#topIcon:hover { background:$surface3; color:$text1; }
QPushButton#topIcon:pressed { background:$surface3; color:$text2; }
QPushButton#topIcon:focus { border-color:$accent; }
QPushButton#seg { background:transparent; border:1px solid transparent; border-radius:7px; padding:0 8px; color:$text2; font-size:11.5px; font-weight:600; }
QPushButton#seg:hover { background:$surface3; color:$text1; }
QPushButton#seg:checked { background:$accent; border-color:$accent; color:$on_accent; }
QPushButton#seg:disabled { color:$text3; }
QPushButton#seg:checked:disabled { background:$surface3; border-color:$border; color:$text3; }

QFrame#popover { background:$surface1; border:1px solid $border_strong; border-radius:12px; }
QWidget#popupBody { background:transparent; }
QScrollArea#popupScroll { background:transparent; border:none; }
QScrollArea#popupScroll QWidget { background:transparent; }
QWidget#drawerBody { background:transparent; }
QFrame#popupCard { background:$surface2; border:1px solid $border; border-radius:10px; }
QPushButton#popupRow { background:transparent; border:1px solid transparent; border-radius:8px; padding:6px 8px; color:$text1; text-align:left; font-size:12.5px; font-weight:500; }
QPushButton#popupRow:hover { background:$surface3; border-color:$border; }
QPushButton#popupRow:disabled { color:$text3; background:transparent; }
QPushButton#popupRow[active="true"] { background:$accent_soft; color:$text1; }
QLabel#popupHdr { color:$text3; font-size:11px; font-weight:700; padding:4px 4px 0 4px; }
QLabel#popoverTitle { color:$text1; font-size:14px; font-weight:700; }
QLabel#popoverKey { color:$text2; font-size:12px; }
QLabel#popoverVal { color:$text1; font-size:12px; font-weight:600; }

/* —— 阶段 3：托盘快面板 —— */
QFrame#trayPanel { background:transparent; border:none; }
QFrame#trayBody { background:$surface1; border:1px solid $border_strong; border-radius:14px; }
QFrame#trayHead { background:transparent; border:none; }
QLabel#trayBrand { color:$text1; font-size:13px; font-weight:700; background:transparent; }
QLabel#traySection { color:$text3; font-size:11px; font-weight:600; background:transparent; }
QLabel#trayHint { color:$text3; font-size:11px; background:transparent; }
QFrame#trayPill { background:$surface2; border:1px solid $border; border-radius:11px; }
QFrame#trayPill[state="running"] { background:$success_soft; border:1px solid $success_soft; }
QFrame#trayPill[state="busy"] { background:$accent_soft; border:1px solid $accent_soft; }
QFrame#trayPill[state="failed"] { background:$danger_soft; border:1px solid $danger_soft; }
QLabel#trayDot { color:$text3; font-size:9px; background:transparent; }
QLabel#trayDot[state="running"] { color:$success; }
QLabel#trayDot[state="busy"] { color:$accent; }
QLabel#trayDot[state="failed"] { color:$danger; }
QLabel#trayStatusText { color:$text2; font-size:12px; font-weight:600; background:transparent; }
QLabel#trayStatusText[state="running"] { color:$success; }
QLabel#trayStatusText[state="busy"] { color:$accent; }
QLabel#trayStatusText[state="failed"] { color:$danger; }
QPushButton#trayPrimary { background:$accent; border:1px solid $accent; border-radius:10px; padding:0 12px; color:$on_accent; font-size:13px; font-weight:700; }
QPushButton#trayPrimary:hover { background:$accent_hover; border-color:$accent_hover; }
QPushButton#trayPrimary:pressed { background:$accent_pressed; border-color:$accent_pressed; }
QPushButton#trayDanger { background:$danger_soft; border:1px solid $danger_soft; border-radius:10px; padding:0 12px; color:$danger; font-size:13px; font-weight:700; }
QPushButton#trayDanger:hover { border-color:$danger; }
QPushButton#trayDanger:pressed { background:$surface3; }
QPushButton#trayPrimary:disabled, QPushButton#trayDanger:disabled { background:$surface3; border-color:$border; color:$text3; }
QPushButton#trayChip { background:$surface2; border:1px solid $border; border-radius:9px; padding:0 10px; color:$text1; text-align:left; font-size:12.5px; font-weight:600; }
QPushButton#trayChip:hover { background:$surface3; border-color:$border_strong; }
QPushButton#trayChip:pressed { background:$surface3; }
QPushButton#trayChip:disabled { color:$text3; background:$surface2; border-color:$border; }
QFrame#trayExitBox { background:$surface2; border:1px solid $border; border-radius:10px; }
QFrame#traySegWrap { background:$surface2; border:1px solid $border; border-radius:9px; }
QLabel#trayRateDown { color:$graph_down; font-family:$fontmono; font-size:12px; font-weight:600; background:transparent; }
QLabel#trayRateUp { color:$graph_up; font-family:$fontmono; font-size:12px; font-weight:600; background:transparent; }
QPushButton#trayAction { background:$surface2; border:1px solid $border; border-radius:8px; padding:0; color:$text2; font-size:11.5px; font-weight:600; }
QPushButton#trayAction:hover { background:$surface3; border-color:$border_strong; color:$text1; }
QPushButton#trayAction:pressed { color:$text2; }
QPushButton#trayAction[kind="quit"]:hover { background:$danger_soft; border-color:$danger; color:$danger; }

QFrame#toast { background:$surface2; border:1px solid $border_strong; border-radius:10px; }
QFrame#toast[kind="success"] { border-color:$success; }
QFrame#toast[kind="error"] { border-color:$danger; }
QFrame#toast[kind="warning"] { border-color:$warning; }
QLabel#toastText { color:$text1; font-size:12.5px; }
QLabel#toastIcon { color:$accent; font-size:13px; font-weight:700; }
QLabel#toastIcon[kind="success"] { color:$success; }
QLabel#toastIcon[kind="error"] { color:$danger; }
QLabel#toastIcon[kind="warning"] { color:$warning; }
QPushButton#toastAction { background:transparent; border:none; border-radius:6px; padding:2px 6px; color:$accent; font-size:12px; font-weight:700; }
QPushButton#toastAction:hover { color:$accent_hover; background:$surface3; }
QPushButton#toastClose { background:transparent; border:none; border-radius:11px; padding:0; color:$text3; font-size:14px; }
QPushButton#toastClose:hover { background:$surface3; color:$text1; }

QFrame#drawer { background:$surface1; border:none; border-left:1px solid $border_strong; }
QFrame#drawerHead { background:transparent; border:none; }
QFrame#drawerLine { background:$border; border:none; }
QLabel#drawerTitle { color:$text1; font-size:15px; font-weight:700; }
QLabel#nodeDrawerName { color:$text1; font-size:18px; font-weight:700; }
QLabel#nodeDrawerDelay { color:$text1; font-size:30px; font-weight:700; font-family:$fontnum; }
QLabel#chip { background:$accent_soft; color:$accent; font-size:11px; font-weight:600; border-radius:8px; padding:3px 8px; }
QLabel#chipGreen { background:$success_soft; color:$success; font-size:11px; font-weight:600; border-radius:8px; padding:3px 8px; }
QLabel#chipDim { background:$surface2; color:$text2; font-size:11px; font-weight:600; border-radius:8px; padding:3px 8px; }

QDialog#paletteDialog { background:$surface1; border:1px solid $border_strong; }
QLineEdit#paletteSearch { background:$surface2; border:1px solid $border; border-radius:10px; padding:10px 12px; font-size:14px; }
QLineEdit#paletteSearch:focus { border:1px solid $accent; }
QListWidget#paletteList { background:transparent; border:none; border-radius:0; padding:2px; }
QListWidget#paletteList::item { padding:8px 10px; border-radius:8px; color:$text1; font-size:12.5px; }
QListWidget#paletteList::item:hover { background:$surface3; }
QListWidget#paletteList::item:selected { background:$accent_soft; color:$text1; }
QLabel#paletteHint { color:$text3; font-size:11px; padding:2px 6px 4px 6px; }

QLabel#homeTitle { color:$text1; font-size:21px; font-weight:700; }
QLabel#homeTitle[state="failed"] { color:$danger; }
QLabel#homeTitle[state="busy"] { color:$accent; }
QLabel#homeSub { color:$text2; font-size:12px; }
QLabel#homeErr { color:$danger; font-size:12px; }
QLabel#homeAttn { color:$warning; font-size:12px; }
QLabel#homeEvent { color:$text2; font-size:12px; }
QLabel#homeEventTime { color:$text3; font-size:11px; font-family:$fontmono; }

/* —— 阶段 4：连接抽屉/诊断/订阅卡片/设置分组/引导 —— */
QFrame#setRow { background:transparent; border:none; border-bottom:1px solid $border; }
QFrame#setRow[flash="true"] { background:$accent_soft; border:1px solid $accent; border-radius:8px; }
QLabel#setName { color:$text1; font-size:13px; font-weight:600; }
QLabel#setDesc { color:$text3; font-size:12px; }
QLabel#badge { background:$surface2; color:$text2; font-size:10.5px; font-weight:600; border-radius:8px; padding:2px 7px; }
QLabel#badgeWarn { background:$warning_soft; color:$warning; font-size:10.5px; font-weight:600; border-radius:8px; padding:2px 7px; }
QLabel#subCardTitle { color:$text1; font-size:15px; font-weight:700; }
QLabel#subUrl { color:$text2; font-family:$fontmono; font-size:11.5px; }
QLabel#subErr { color:$danger; font-size:12px; }
QLabel#connSummary { color:$text2; font-size:12px; }
QLabel#connPaused { color:$warning; font-size:12px; font-weight:600; }
QFrame#hintBar { background:$accent_soft; border:1px solid $accent_soft; border-radius:8px; }
QLabel#hintText { color:$text2; font-size:12px; }
QFrame#emptyCard { background:$surface2; border:1px dashed $border_strong; border-radius:12px; }
QLabel#emptyTitle { color:$text1; font-size:14px; font-weight:700; }
QLabel#emptyText { color:$text2; font-size:12px; }
QPushButton#logNewBar { background:$accent; border:1px solid $accent; border-radius:14px; padding:5px 14px; color:$on_accent; font-size:12px; font-weight:700; }
QPushButton#logNewBar:hover { background:$accent_hover; }
QPushButton#levelChip { background:$surface2; border:1px solid $border; border-radius:12px; padding:3px 10px; color:$text2; font-size:11.5px; font-weight:600; }
QPushButton#levelChip:checked { background:$accent_soft; border-color:$accent; color:$accent; }
QPushButton#ghost[danger="true"] { color:$danger; }
QPushButton#ghost[danger="true"]:hover { background:$danger_soft; border-color:$danger_soft; }
QPushButton#rowDisconnect { background:transparent; border:1px solid $border; border-radius:6px; padding:0 6px; color:$text3; font-size:11px; }
QPushButton#rowDisconnect:hover { background:$danger_soft; border-color:$danger_soft; color:$danger; }
QWidget#diagTabs QTabBar::tab { padding:7px 16px; font-weight:600; }
QFrame#guideCard { background:$surface1; border:1px solid $accent_soft; border-radius:14px; }
QLabel#guideTitle { color:$text1; font-size:16px; font-weight:700; }
QLabel#guideStep { color:$text2; font-size:12.5px; }
QLabel#guideStepTitle { color:$text1; font-size:13px; font-weight:700; }
""")


def style_for(theme: str = "dark") -> str:
    theme = theme if theme in _PALETTES else "dark"
    p = dict(pal(theme))
    p["fontstack"] = FONT_STACK
    p["fontmono"] = FONT_MONO_STACK
    p["fontnum"] = FONT_NUM_STACK
    imgs = _ensure_ui_assets(theme)
    p["check_img"] = imgs["check"]
    p["chevron"] = imgs["chevron"]
    p["chev_up"] = imgs["chev_up"]
    p["chev_down"] = imgs["chev_down"]
    return _STYLE_TPL.substitute(p)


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
    p.setBrush(tk(theme, "accent"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, size - 4, size - 4, 14, 14)
    p.setPen(tk(theme, "on_accent"))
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


def _repolish(w):
    """动态属性/objectName 变了以后让 QSS 重新生效。"""
    try:
        w.style().unpolish(w)
        w.style().polish(w)
        w.update()
    except Exception:                                        # noqa: BLE001
        pass


def set_dwm_dark_titlebar(hwnd: int, dark: bool) -> bool:
    """Windows 10/11：跟随应用主题切换系统标题栏深浅。

    DWMWA_USE_IMMERSIVE_DARK_MODE 在 20H1 及以后是 20，旧版是 19，按序尝试；
    非 Windows / 调用失败一律静默降级，不影响界面功能。
    """
    if not IS_WIN or not hwnd:
        return False
    try:
        dwmapi = ctypes.windll.dwmapi
        val = ctypes.c_int(1 if dark else 0)
        for attr in (20, 19):
            try:
                res = dwmapi.DwmSetWindowAttribute(
                    wintypes.HWND(hwnd), ctypes.c_uint(attr), ctypes.byref(val), ctypes.sizeof(val)
                )
                if res == 0:
                    return True
            except Exception:                                # noqa: BLE001
                continue
    except Exception:                                        # noqa: BLE001
        pass
    return False


class Card(QFrame):
    """卡片三型：surface（普通内容卡）/ hero（仪表盘主卡，极淡 accent 渐变）/ inset（日志、内嵌块）。

    背景、圆角、描边全部自绘并从 _PALETTES 取色；业务代码只管往里塞布局。
    """

    SPEC = {
        "surface": {"radius": 16, "margins": (20, 18, 20, 20), "spacing": 12},
        "hero": {"radius": 18, "margins": (22, 20, 22, 20), "spacing": 12},
        "inset": {"radius": 12, "margins": (14, 12, 14, 12), "spacing": 8},
    }

    def __init__(self, variant: str = "surface", parent=None):
        super().__init__(parent)
        self.variant = variant if variant in self.SPEC else "surface"
        self._theme = "dark"
        self.setObjectName("hero" if self.variant == "hero" else "card")
        self.setAttribute(Qt.WA_StyledBackground, False)
        spec = self.SPEC[self.variant]
        l, t, r, b = spec["margins"]
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(l, t, r, b)
        self.layout_.setSpacing(spec["spacing"])

    def set_theme(self, theme: str):
        self._theme = theme
        self.update()

    def section(self, text: str):
        lab = QLabel(text)
        lab.setObjectName("sec")
        self.layout_.addWidget(lab)
        return lab

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        theme = self._theme
        p.fillRect(self.rect(), tk(theme, "bg"))
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = self.SPEC[self.variant]["radius"]
        path = QPainterPath()
        path.addRoundedRect(r, radius, radius)
        if self.variant == "inset":
            fill = tk(theme, "surface2")
            border = tk(theme, "border")
        else:
            fill = tk(theme, "surface1")
            border = tk(theme, "border_strong") if self.variant == "hero" else tk(theme, "border")
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawPath(path)
        if self.variant == "hero":
            # 顶部/左上极淡 accent 渐变（≤10%）+ 顶部 1px 高光
            p.save()
            p.setClipPath(path)
            edge = tk(theme, "accent")
            edge.setAlpha(0)
            g = QLinearGradient(r.left(), r.top(), r.left() + r.width() * 0.55, r.top() + r.height() * 1.15)
            g.setColorAt(0.0, tk(theme, "hero_glow"))
            g.setColorAt(0.55, edge)
            g.setColorAt(1.0, edge)
            p.fillRect(r, g)
            p.setPen(QPen(tk(theme, "hero_highlight"), 1))
            p.drawLine(QPointF(r.left() + radius, r.top() + 0.5),
                       QPointF(r.right() - radius, r.top() + 0.5))
            p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(border, 1))
        p.drawPath(path)
        p.end()


class StatusDot(QWidget):
    """状态胶囊里的 6px 小圆点：运行中=success，忙碌=accent，已停止=text3。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(8, 8)
        self._theme = "dark"
        self._state = "stopped"

    def set_theme(self, theme: str):
        self._theme = theme
        self.update()

    def set_state(self, state: str):
        if self._state != state:
            self._state = state
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        key = {"running": "success", "busy": "accent", "failed": "danger"}.get(self._state, "text3")
        p.setBrush(tk(self._theme, key))
        d = 6
        p.drawEllipse((self.width() - d) // 2, (self.height() - d) // 2, d, d)
        p.end()


def _polyline(pts: list) -> QPainterPath:
    path = QPainterPath(QPointF(*pts[0]))
    for x, y in pts[1:]:
        path.lineTo(QPointF(x, y))
    return path


def _paint_nav_icon(p: QPainter, name: str, rect: QRectF, color: QColor):
    """侧栏单色线性图标：18px 画布、线宽 1.6、圆头圆角，颜色跟文本走。"""
    p.save()
    p.translate(rect.left(), rect.top())
    p.scale(rect.width() / 18.0, rect.height() / 18.0)
    pen = QPen(color, 1.6)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    if name == "dash":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(2.2, 4.6, 13.6, 13.6), 200 * 16, -220 * 16)
        p.drawLine(QPointF(9.0, 11.4), QPointF(12.8, 7.2))
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawEllipse(QPointF(9.0, 11.4), 1.3, 1.3)
    elif name == "overview":
        for y, kx in ((4.5, 5.8), (9.0, 12.2), (13.5, 7.6)):
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawLine(QPointF(2.6, y), QPointF(15.4, y))
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(QPointF(kx, y), 1.9, 1.9)
    elif name == "subs":
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawEllipse(QPointF(4.4, 13.8), 1.5, 1.5)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(4.4 - 5.2, 13.8 - 5.2, 10.4, 10.4), 0, 90 * 16)
        p.drawArc(QRectF(4.4 - 10.0, 13.8 - 10.0, 20.0, 20.0), 0, 90 * 16)
    elif name == "nodes":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        for cx, cy in ((4.3, 4.4), (4.3, 13.6), (13.7, 9.0)):
            p.drawEllipse(QPointF(cx, cy), 2.1, 2.1)
        p.drawLine(QPointF(6.2, 5.4), QPointF(11.8, 8.0))
        p.drawLine(QPointF(6.2, 12.6), QPointF(11.8, 10.0))
    elif name == "conn":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(13.2, 5.3), QPointF(4.6, 5.3))
        p.drawPath(_polyline([(7.4, 2.5), (4.6, 5.3), (7.4, 8.1)]))
        p.drawLine(QPointF(4.8, 12.7), QPointF(13.4, 12.7))
        p.drawPath(_polyline([(10.6, 9.9), (13.4, 12.7), (10.6, 15.5)]))
    elif name == "rules":
        for y in (4.5, 9.0, 13.5):
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(QPointF(3.4, y), 1.1, 1.1)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawLine(QPointF(6.6, y), QPointF(15.0, y))
    p.restore()


class NavButton(QPushButton):
    """侧栏导航项：自绘圆角底 + 选中态 accent-soft 底与左侧 3px accent 指示条。

    仍是普通可选中 QPushButton（checkable、点击信号、QButtonGroup 互斥都不变），
    只是外观由 paintEvent 接管，颜色从 _PALETTES 取。
    """

    HEIGHT = 42

    def __init__(self, icon_name: str, label: str, parent=None):
        super().__init__(parent)
        self.icon_name = icon_name
        self.label = label
        self.compact = False
        self._theme = "dark"
        self._hover = False
        self._down = False
        self.setObjectName("nav")
        self.setCheckable(True)
        self.setFixedHeight(self.HEIGHT)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(label)
        self.setFocusPolicy(Qt.StrongFocus)
        self.toggled.connect(lambda *_: self.update())

    def set_theme(self, theme: str):
        self._theme = theme
        self.update()

    def set_compact(self, compact: bool):
        self.compact = bool(compact)
        self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self._down = False
        self.update()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        self._down = True
        self.update()
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        self._down = False
        self.update()
        super().mouseReleaseEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0, 0, -0.5, -0.5)
        theme = self._theme
        checked = self.isChecked()
        enabled = self.isEnabled()
        if checked:
            p.setPen(Qt.NoPen)
            p.setBrush(tk(theme, "accent_soft"))
            p.drawRoundedRect(r, 12, 12)
            p.setPen(Qt.NoPen)
            p.setBrush(tk(theme, "accent"))
            p.drawRoundedRect(QRectF(r.left(), r.top() + 10, 3, r.height() - 20), 1.5, 1.5)
            icon_col = tk(theme, "accent")
            text_col = tk(theme, "text1")
        elif self._hover and enabled:
            p.setPen(Qt.NoPen)
            p.setBrush(tk(theme, "surface3"))
            p.drawRoundedRect(r, 12, 12)
            icon_col = tk(theme, "text1")
            text_col = tk(theme, "text1")
        else:
            icon_col = tk(theme, "text2" if enabled else "text3")
            text_col = tk(theme, "text2" if enabled else "text3")
        if self._down and enabled:
            p.setPen(QPen(tk(theme, "border_strong"), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 11.5, 11.5)
        ix = (self.width() - 18) / 2.0 if self.compact else r.left() + 14
        iy = (self.height() - 18) / 2.0
        _paint_nav_icon(p, self.icon_name, QRectF(ix, iy, 18, 18), icon_col)
        if not self.compact:
            f = QFont(self.font())
            f.setPixelSize(13)
            f.setWeight(QFont.Weight.DemiBold)
            p.setFont(f)
            p.setPen(text_col)
            tr = QRectF(ix + 18 + 10, 0, max(1, self.width() - (ix + 18 + 10) - 8), self.height())
            p.drawText(tr, Qt.AlignVCenter | Qt.AlignLeft, self.label)
        if self.hasFocus():
            p.setPen(QPen(tk(theme, "accent"), 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 11, 11)
        p.end()


class RateGraph(QWidget):
    """速率趋势曲线：向下填充面积 + 描边，滚动 60 秒。

    颜色跟主题走：下行 graph_down、上行 graph_up、网格 grid；完整重绘在阶段 3。
    """

    N = 60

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
        self.bg = tk(self.theme, "surface2")
        self.grid_color = tk(self.theme, "grid")
        self.label_color = tk(self.theme, "text3")
        self.down_color = tk(self.theme, "graph_down")
        self.up_color = tk(self.theme, "graph_up")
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

        curve(self.down, self.down_color)
        curve(self.up, self.up_color)

        # 标题与当前读数
        p.setPen(self.label_color)
        p.setFont(QFont(FONT_UI, 8))
        p.drawText(r.adjusted(12, 7, 0, 0), Qt.AlignTop | Qt.AlignLeft, "速率趋势 · 近 60 秒")
        p.setFont(QFont(FONT_MONO, 8))
        p.setPen(self.down_color)
        p.drawText(r.adjusted(0, 7, -12, 0), Qt.AlignTop | Qt.AlignRight,
                   f"↓ {self._fmt(self.down[-1])}   ↑ {self._fmt(self.up[-1])}")
        p.end()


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
    PAGE_HOME, PAGE_NODES, PAGE_CONN, PAGE_SUBS, PAGE_DIAG, PAGE_SETTINGS = range(6)
    PAGE_DESCS = (
        "状态、出口与流量一览；启动后在这里看运行情况",
        "策略组、节点与延迟测速",
        "实时连接、进程带宽与单条排查",
        "订阅源、流量与自动更新",
        "运行日志与当前生效的分流规则",
        "所有开关与说明：常规、网络、分流放行、更新与关于",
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
        self._tray_panel = None
        self._quit_hinted = False
        self._groups = []
        self._node_rows = {}
        self._node_delays = {}
        self._pending_delays = 0
        self._single_sigs = []
        self._core_failed = ""            # 最近一次启动失败原因；再次启动前保留给首页失败态
        self._current_node = ""           # 当前策略组实际选中的叶子节点（顶栏出口 chip）
        self._exit_chip_at = 0.0
        self._mode_now = str(self.cfg.get("mode") or "rule")
        self._activities = {}             # aid -> {title, detail, ts}
        self._events = collections.deque(maxlen=10)
        self._popover_kind = ""
        self._popover_anchor = None
        self._drawer_node_name = ""
        self._sidebar_collapsed_manual = bool(self.cfg.get("sidebar_collapsed"))
        self._fav_nodes = set(str(x) for x in (self.cfg.get("favorite_nodes") or []))
        self._recent_nodes = [str(x) for x in (self.cfg.get("recent_nodes") or [])]
        self._sub_notice_text = ""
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
        """FlClash 式侧栏：品牌 + 分组导航 + 本地代理小卡。窄窗口收成 68px 图标栏。"""
        side = QFrame()
        side.setObjectName("sidebar")
        self.sidebar = side
        side.setFixedWidth(224)
        outer = QVBoxLayout(side)
        outer.setContentsMargins(10, 14, 6, 12)
        outer.setSpacing(4)

        brand = QHBoxLayout()
        brand.setContentsMargins(0, 0, 0, 10)
        brand.setSpacing(6)
        logo = QLabel()
        self.logo_lab = logo
        # 新版图标是 1:1 方形画布，Fly 的墨迹本身是 2.29:1 的宽扁形；
        # 48px 方框里可见高度只剩约 19px，侧栏里像一条细线，所以放大到 72px 方框（可见约 66×29px）。
        logo.setPixmap(icon_pixmap(72, getattr(self, "theme", "dark"), dy=0))
        logo.setFixedSize(72, 72)
        logo.setStyleSheet("background:transparent;")
        brand.addWidget(logo, 0, Qt.AlignVCenter)
        self.brand_text = QWidget()
        self.brand_text.setObjectName("brandText")
        bt = QVBoxLayout(self.brand_text)
        bt.setContentsMargins(0, 0, 0, 0)
        bt.setSpacing(1)
        # 标题与介绍小字作为一个紧凑文字块，相对左侧 72px logo 垂直居中；
        # 不让两个 QLabel 各自拉伸吃满 72px 高度，否则上下两行之间会被撑出大空隙。
        bt.addStretch(1)
        self.brand_title = QLabel()
        self.brand_title.setObjectName("title")
        self.brand_title.setTextFormat(Qt.RichText)
        bt.addWidget(self.brand_title)
        self.sub = QLabel("mihomo 内核 · 按进程放行")
        self.sub.setObjectName("brandSub")
        self.sub.setWordWrap(False)
        self.sub.setMaximumWidth(130)
        self.sub.setToolTip("mihomo 内核 · 按进程放行")
        bt.addWidget(self.sub)
        bt.addStretch(1)
        brand.addWidget(self.brand_text, 1)
        outer.addLayout(brand)
        self._apply_brand_title()

        # 分组标签只做视觉分组，不改导航顺序与页面绑定
        self.nav_section = QLabel("总览")
        self.nav_section.setObjectName("navGroup")
        self.nav_section.setContentsMargins(10, 6, 0, 2)
        outer.addWidget(self.nav_section)

        nav_specs = [
            ("dash", "首页"), ("nodes", "节点"), ("conn", "连接"),
            ("subs", "订阅"), ("rules", "诊断"), ("overview", "设置"),
        ]
        self.nav_buttons = []
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for i, (icon, label) in enumerate(nav_specs):
            if i == 3:
                grp = QLabel("网络")
                grp.setObjectName("navGroup")
                grp.setContentsMargins(10, 12, 0, 2)
                outer.addWidget(grp)
            btn = NavButton(icon, label)
            btn.setCheckable(True)
            btn.setFixedHeight(NavButton.HEIGHT)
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
        cap.setObjectName("sideCap")
        sl.addWidget(cap)
        self.side_addr = QLabel(f"127.0.0.1:{self.cfg.get('port', 7899)}")
        self.side_addr.setObjectName("sideValue")
        self.side_addr.setWordWrap(False)
        sl.addWidget(self.side_addr)
        outer.addWidget(self.sidecard)
        self.btn_sidebar_toggle = QPushButton("‹  折叠侧栏")
        self.btn_sidebar_toggle.setObjectName("ghost")
        self.btn_sidebar_toggle.setFixedHeight(30)
        self.btn_sidebar_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_sidebar_toggle.setToolTip("折叠 / 展开侧栏（Ctrl+B）")
        self.btn_sidebar_toggle.clicked.connect(self._toggle_sidebar)
        outer.addWidget(self.btn_sidebar_toggle)
        return side

    def _apply_brand_title(self):
        """品牌名随主题换色：PigHoush 用 text1，Fly 用 accent。"""
        if not hasattr(self, "brand_title"):
            return
        p = pal(getattr(self, "theme", "dark"))
        self.brand_title.setText(
            f'<span style="color:{p["text1"]};">PigHoush</span> '
            f'<span style="color:{p["accent"]};">Fly</span>'
        )

    def _set_brand_sub(self, text: str):
        """侧栏副标题单行不折行：放不下时尾部省略，悬停看全文。"""
        if not hasattr(self, "sub"):
            return
        avail = max(40, self.sub.maximumWidth())
        elided = self.sub.fontMetrics().elidedText(text, Qt.ElideRight, avail)
        self.sub.setText(elided)
        self.sub.setToolTip(text)

    def _build_page_header(self) -> QFrame:
        """页面标题区：只保留页面标题 + 一句说明；全局状态/主题已搬到常驻顶栏。"""
        bar = QFrame()
        bar.setObjectName("pagehead")
        row = QHBoxLayout(bar)
        row.setContentsMargins(24, 14, 24, 0)
        row.setSpacing(12)
        tbox = QVBoxLayout()
        tbox.setSpacing(2)
        self.page_title = QLabel("首页")
        self.page_title.setObjectName("pageTitle")
        tbox.addWidget(self.page_title)
        self.page_sub = QLabel("状态、出口与流量一览；启动后在这里看运行情况")
        self.page_sub.setObjectName("pageSub")
        tbox.addWidget(self.page_sub)
        row.addLayout(tbox)
        row.addStretch(1)
        return bar

    # ---------------- 常驻顶栏（v0.10 阶段 1） ----------------
    def _build_topbar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("topbar")
        bar.setFixedHeight(48)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(12, 0, 12, 0)
        lay.setSpacing(8)

        pill = ClickableFrame()
        pill.setObjectName("statusPill")
        pill.setFixedHeight(26)
        pill.setProperty("state", "stopped")
        pill.setCursor(Qt.PointingHandCursor)
        pill.setToolTip("查看内核状态详情")
        self.status_pill = pill
        pl = QHBoxLayout(pill)
        pl.setContentsMargins(10, 0, 12, 0)
        pl.setSpacing(6)
        self.dot = StatusDot()
        self.dot.set_state("stopped")
        pl.addWidget(self.dot, 0, Qt.AlignVCenter)
        self.state_lab = QLabel("已停止")
        self.state_lab.setObjectName("statusText")
        self.state_lab.setProperty("state", "stopped")
        pl.addWidget(self.state_lab)
        pill.clicked.connect(lambda: self._toggle_popover("status", self.status_pill))
        lay.addWidget(pill, 0, Qt.AlignVCenter)

        self.btn_top_toggle = QPushButton("启动并连接")
        self.btn_top_toggle.setObjectName("topPrimary")
        self.btn_top_toggle.setFixedHeight(30)
        self.btn_top_toggle.setMinimumWidth(84)
        self.btn_top_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_top_toggle.setToolTip("启动 / 断开内核（等同概览页的启停按钮）")
        self.btn_top_toggle.clicked.connect(self._toggle_core)
        lay.addWidget(self.btn_top_toggle, 0, Qt.AlignVCenter)

        self.btn_exit_chip = QPushButton("出口 —  ▾")
        self.btn_exit_chip.setObjectName("topBtn")
        self.btn_exit_chip.setFixedHeight(30)
        self.btn_exit_chip.setMinimumWidth(76)
        self.btn_exit_chip.setMaximumWidth(148)
        self.btn_exit_chip.setCursor(Qt.PointingHandCursor)
        self.btn_exit_chip.setToolTip("当前出口节点 · 点击快速切换")
        self.btn_exit_chip.clicked.connect(
            lambda: self._toggle_popover("exit", self.btn_exit_chip))
        lay.addWidget(self.btn_exit_chip, 0, Qt.AlignVCenter)

        seg = QFrame()
        seg.setObjectName("segWrap")
        seg.setFixedHeight(30)
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(2, 1, 2, 1)
        sl.setSpacing(0)
        self.seg_group = QButtonGroup(self)
        self.seg_group.setExclusive(True)
        self.seg_buttons = {}
        for key, label in (("rule", "规则"), ("global", "全局"), ("direct", "直连")):
            b = QPushButton(label)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setFixedHeight(26)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(f"出站模式：{label}（运行中切换立即生效，不重启内核）")
            b.clicked.connect(lambda _=False, k=key: self._set_mode_from_top(k))
            self.seg_group.addButton(b)
            self.seg_buttons[key] = b
            sl.addWidget(b)
        self.btn_seg_wrap = seg
        lay.addWidget(seg, 0, Qt.AlignVCenter)

        lay.addStretch(1)

        self.btn_top_search = QPushButton("搜索  Ctrl K")
        self.btn_top_search.setObjectName("topBtn")
        self.btn_top_search.setFixedHeight(30)
        self.btn_top_search.setMinimumWidth(54)
        self.btn_top_search.setCursor(Qt.PointingHandCursor)
        self.btn_top_search.setToolTip("命令面板（Ctrl+K）：启动、切页、切节点、开设置")
        self.btn_top_search.clicked.connect(self._open_palette)
        lay.addWidget(self.btn_top_search, 0, Qt.AlignVCenter)

        self.btn_activity = QPushButton("活动")
        self.btn_activity.setObjectName("topBtn")
        self.btn_activity.setFixedHeight(30)
        self.btn_activity.setCursor(Qt.PointingHandCursor)
        self.btn_activity.setToolTip("进行中的任务与最近活动")
        self.btn_activity.clicked.connect(
            lambda: self._toggle_popover("activity", self.btn_activity))
        lay.addWidget(self.btn_activity, 0, Qt.AlignVCenter)

        self.btn_theme = QPushButton("浅色")
        self.btn_theme.setObjectName("topIcon")
        self.btn_theme.setFixedSize(44, 32)
        self.btn_theme.setCursor(Qt.PointingHandCursor)
        self.btn_theme.setToolTip("切换到浅色皮肤")
        self.btn_theme.clicked.connect(self._toggle_theme)
        lay.addWidget(self.btn_theme, 0, Qt.AlignVCenter)

        self.btn_more = QPushButton("···")
        self.btn_more.setObjectName("topBtn")
        self.btn_more.setFixedHeight(30)
        self.btn_more.setMinimumWidth(36)
        self.btn_more.setCursor(Qt.PointingHandCursor)
        self.btn_more.setToolTip("更多：重载配置 / 检查更新 / 快捷键 / 关于")
        self.btn_more.clicked.connect(self._show_more_menu)
        lay.addWidget(self.btn_more, 0, Qt.AlignVCenter)
        return bar

    def _sync_topbar_width(self):
        if not hasattr(self, "btn_top_search"):
            return
        narrow = self.width() < 920
        self.btn_top_search.setText("搜索" if narrow else "搜索  Ctrl K")
        self.btn_exit_chip.setMaximumWidth(104 if narrow else 148)
        self._update_exit_chip_text()

    def _show_more_menu(self):
        menu = QMenu(self)
        menu.addAction("重载配置", self._reload)
        menu.addAction("检查更新", lambda: self._check_update(manual=True))
        menu.addSeparator()
        menu.addAction("快捷键说明", self._show_shortcuts_help)
        menu.addAction("关于 PigHoush Fly", self._show_about)
        menu.addAction("打开运行日志", self._goto_log)
        menu.addSeparator()
        menu.addAction("退出 Fly", self._quit)
        pos = self.btn_more.mapToGlobal(QPoint(0, self.btn_more.height() + 4))
        menu.exec(pos)

    def _show_shortcuts_help(self):
        QMessageBox.information(
            self, "快捷键",
            "Ctrl+K        打开命令面板（搜索操作、页面、节点、设置）\n"
            "Ctrl+1…6     切换页面：首页 / 节点 / 连接 / 订阅 / 诊断 / 设置\n"
            "Ctrl+B        折叠 / 展开侧栏\n"
            "Ctrl+F        聚焦当前页搜索框\n"
            "F5             刷新当前页\n"
            "Esc            关闭浮层 / 抽屉 / 命令面板\n"
            "↑ ↓ Enter     命令面板内选择与执行",
        )

    def _show_about(self):
        QMessageBox.about(
            self, "关于 PigHoush Fly",
            f"<div style='font-size:16px;font-weight:700'>PigHoush Fly v{C.VERSION}</div>"
            "<div style='margin-top:6px'>mihomo 内核 · 按进程放行</div>"
            f"<div style='margin-top:10px;color:#72849B'>仓库：{updater.REPO}</div>",
        )

    # ---------------- 浮层（状态 / 出口 / 活动） ----------------
    def _toggle_popover(self, kind: str, anchor):
        if self.popover.isVisible() and self._popover_kind == kind:
            self._close_popover()
            return
        builders = {
            "status": self._build_status_popover,
            "exit": self._build_exit_popover,
            "activity": self._build_activity_popover,
        }
        builder = builders.get(kind)
        if builder is None:
            return
        self._close_popover()
        widget = builder()
        if widget is None:
            return
        self.popover.set_content(widget)
        width = {"status": 344, "exit": 372, "activity": 392}.get(kind, 360)
        align = "right" if kind == "activity" else "left"
        self.popover.show_below(anchor, width=width, max_height=470, align=align)
        self._popover_kind = kind
        self._popover_anchor = anchor

    def _close_popover(self):
        if hasattr(self, "popover"):
            self.popover.hide()
        self._popover_kind = ""
        self._popover_anchor = None

    def _popover_row(self, key: str, value: str, wcolor: str = "") -> QWidget:
        row = QWidget()
        row.setObjectName("popupBody")
        h = QHBoxLayout(row)
        h.setContentsMargins(4, 2, 4, 2)
        h.setSpacing(10)
        k = QLabel(key)
        k.setObjectName("popoverKey")
        k.setFixedWidth(76)
        h.addWidget(k, 0, Qt.AlignTop)
        v = QLabel(value)
        v.setObjectName("popoverVal")
        v.setWordWrap(True)
        v.setTextInteractionFlags(Qt.TextSelectableByMouse)
        if wcolor:
            v.setStyleSheet(f"color:{wcolor};")
        h.addWidget(v, 1)
        return row

    def _sysproxy_summary(self) -> str:
        try:
            wp = winproxy.read()
            on = int(wp.get("ProxyEnable") or 0)
            server = str(wp.get("ProxyServer") or "")
            if on and server:
                if str(self.cfg.get("port")) in server:
                    return "已指向本程序"
                return f"指向 {server}"
            return "未设置"
        except Exception:                                    # noqa: BLE001
            return "读取失败"

    def _build_status_popover(self):
        p = pal(self.theme)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(6)
        title = QLabel("内核状态")
        title.setObjectName("popoverTitle")
        lay.addWidget(title)
        running = self.core.is_running()
        kstate = self._core_busy_text() if self._core_busy else ("运行中" if running else "已停止")
        uptime = "—"
        if running and self._run_start:
            sec = max(0, int(time.time() - self._run_start))
            h, m = sec // 3600, (sec % 3600) // 60
            uptime = f"{h}h{m:02d}m" if h else f"{m}m{sec % 60:02d}s"
        lay.addWidget(self._popover_row("内核", kstate,
                                        p["success"] if running and not self._core_busy else ""))
        lay.addWidget(self._popover_row("运行时长", uptime))
        lay.addWidget(self._popover_row("TUN", self._tun_state_text()))
        lay.addWidget(self._popover_row("系统代理", self._sysproxy_summary()))
        lay.addWidget(self._popover_row("当前出口", self._current_node or "—"))
        if self._core_failed and not running:
            err = QLabel("最近错误：" + self._core_failed)
            err.setObjectName("homeErr")
            err.setWordWrap(True)
            lay.addWidget(err)
        brow = QHBoxLayout()
        brow.setSpacing(6)
        b_reload = QPushButton("重载配置")
        b_reload.setObjectName("ghost")
        b_reload.clicked.connect(lambda: (self._close_popover(), self._reload()))
        brow.addWidget(b_reload)
        b_copy = QPushButton("复制状态")
        b_copy.setObjectName("ghost")
        b_copy.clicked.connect(self._copy_status_summary)
        brow.addWidget(b_copy)
        b_log = QPushButton("打开日志")
        b_log.setObjectName("ghost")
        b_log.clicked.connect(lambda: (self._close_popover(), self._goto_log()))
        brow.addWidget(b_log)
        brow.addStretch(1)
        lay.addLayout(brow)
        return w

    def _copy_status_summary(self):
        running = self.core.is_running()
        txt = "\n".join([
            f"PigHoush Fly v{C.VERSION}",
            "内核：" + ("运行中" if running else "已停止"),
            "TUN：" + self._tun_state_text(),
            "系统代理：" + self._sysproxy_summary(),
            "当前出口：" + (self._current_node or "—"),
        ])
        QApplication.clipboard().setText(txt)
        self._toast("状态已复制到剪贴板", "success")

    # ---------------- 出口快切浮层 ----------------
    def _exit_group(self):
        gname = str(self.cfg.get("proxy_group") or "节点选择")
        cur = self._selected_group() if hasattr(self, "lst_groups") else None
        if cur:
            return cur
        for g in getattr(self, "_groups", []):
            if g.get("name") == gname:
                return g
        return self._groups[0] if getattr(self, "_groups", None) else None

    def _build_exit_popover(self):
        w = QWidget()
        w.setObjectName("popupBody")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(6)
        head = QHBoxLayout()
        title = QLabel("切换出口节点")
        title.setObjectName("popoverTitle")
        head.addWidget(title)
        head.addStretch(1)
        group = self._exit_group()
        gcap = QLabel(str(group.get("name")) if group else "未选择策略组")
        gcap.setObjectName("popoverKey")
        head.addWidget(gcap)
        lay.addLayout(head)
        running = self.core.is_running()
        if not running:
            tip = QLabel("先启动内核，才能切换节点")
            tip.setObjectName("popoverKey")
            lay.addWidget(tip)
        search = QLineEdit()
        search.setPlaceholderText("搜索节点…")
        search.setClearButtonEnabled(True)
        lay.addWidget(search)
        scroll = QScrollArea()
        scroll.setObjectName("popupScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setMinimumHeight(190)
        scroll.setMaximumHeight(300)
        inner = QWidget()
        inner.setObjectName("popupBody")
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(2)
        scroll.setWidget(inner)
        lay.addWidget(scroll)
        self._exit_search = search
        self._exit_list_lay = il
        search.textChanged.connect(lambda *_: self._fill_exit_list(search.text()))
        self._fill_exit_list("")
        return w

    def _fill_exit_list(self, query: str = ""):
        il = getattr(self, "_exit_list_lay", None)
        if il is None:
            return
        while il.count():
            item = il.takeAt(0)
            w0 = item.widget()
            if w0 is not None:
                w0.hide()
                w0.setParent(None)
                w0.deleteLater()
        q = (query or "").strip().lower()
        running = self.core.is_running()
        group = self._exit_group()
        if not group:
            lab = QLabel("没有节点。先到「订阅」页导入订阅。")
            lab.setObjectName("popoverKey")
            lab.setWordWrap(True)
            il.addWidget(lab)
            il.addStretch(1)
            return
        members = [str(x) for x in (group.get("all") or []) if q in str(x).lower()]
        now = str(group.get("now") or "")
        favs = set(self._fav_nodes)
        shown = set()

        def add_section(title, names):
            names = [n for n in names if n not in shown]
            if not names:
                return
            hdr = QLabel(title)
            hdr.setObjectName("popupHdr")
            il.addWidget(hdr)
            for nm in names:
                shown.add(nm)
                ms = self._node_delays.get(nm)
                delay = nodes.delay_text(ms) if ms is not None else "—"
                mark = "● " if nm == now else ("★ " if nm in favs else "")
                text = f"{mark}{nm}      {delay}" if nm != now else f"{mark}{nm}  · 当前      {delay}"
                b = QPushButton(text)
                b.setObjectName("popupRow")
                b.setProperty("active", nm == now)
                b.setEnabled(running)
                b.setToolTip("当前节点" if nm == now else f"切换到 {nm}")
                b.clicked.connect(lambda _=False, n=nm, g=group["name"]: self._choose_exit(n, g))
                il.addWidget(b)

        add_section("最近使用", [n for n in self._recent_nodes if n in members])
        add_section("收藏", [n for n in members if n in favs])
        add_section("全部节点", members if q else [n for n in members if n not in shown])
        if not members:
            lab = QLabel("没有匹配的节点")
            lab.setObjectName("popoverKey")
            il.addWidget(lab)
        il.addStretch(1)

    def _choose_exit(self, name: str, group_name: str):
        self._close_popover()
        self._switch_node_by_name(name, group_name)

    # ---------------- 活动中心 ----------------
    def _activity_start(self, aid: str, title: str, detail: str = ""):
        self._activities[aid] = {"title": title, "detail": detail, "ts": time.time()}
        self._update_activity_badge()

    def _activity_update(self, aid: str, detail: str):
        if aid in self._activities:
            self._activities[aid]["detail"] = detail

    def _activity_done(self, aid: str, ok: bool = True, text: str = ""):
        self._activities.pop(aid, None)
        if text:
            self._event(text, "success" if ok else "error")
        self._update_activity_badge()

    def _event(self, text: str, kind: str = "info"):
        self._events.append({"ts": time.time(), "text": str(text), "kind": kind})
        self._render_home_events()

    def _update_activity_badge(self):
        if not hasattr(self, "btn_activity"):
            return
        n = len(getattr(self, "_activities", {}))
        self.btn_activity.setText("活动" if n <= 0 else f"活动 · {n}")
        self.btn_activity.setProperty("busy", "true" if n > 0 else "false")
        _repolish(self.btn_activity)

    def _build_activity_popover(self):
        w = QWidget()
        w.setObjectName("popupBody")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(6)
        title = QLabel("活动中心")
        title.setObjectName("popoverTitle")
        lay.addWidget(title)
        acts = getattr(self, "_activities", {})
        h1 = QLabel("进行中")
        h1.setObjectName("popupHdr")
        lay.addWidget(h1)
        if acts:
            for a in acts.values():
                row = QWidget()
                row.setObjectName("popupBody")
                rl = QVBoxLayout(row)
                rl.setContentsMargins(4, 2, 4, 2)
                rl.setSpacing(1)
                t = QLabel(str(a.get("title") or ""))
                t.setObjectName("homeEvent")
                rl.addWidget(t)
                if a.get("detail"):
                    d = QLabel(str(a.get("detail")))
                    d.setObjectName("popoverKey")
                    d.setWordWrap(True)
                    rl.addWidget(d)
                lay.addWidget(row)
        else:
            empty = QLabel("暂无进行中的任务")
            empty.setObjectName("popoverKey")
            lay.addWidget(empty)
        h2 = QLabel("最近活动")
        h2.setObjectName("popupHdr")
        lay.addWidget(h2)
        evs = list(getattr(self, "_events", []))[-6:]
        if evs:
            for ev in reversed(evs):
                row = QWidget()
                row.setObjectName("popupBody")
                rl = QHBoxLayout(row)
                rl.setContentsMargins(4, 1, 4, 1)
                rl.setSpacing(8)
                tm = QLabel(time.strftime("%H:%M:%S", time.localtime(float(ev.get("ts") or 0))))
                tm.setObjectName("homeEventTime")
                rl.addWidget(tm, 0, Qt.AlignTop)
                tx = QLabel(str(ev.get("text") or ""))
                tx.setObjectName("homeEvent")
                tx.setWordWrap(True)
                rl.addWidget(tx, 1)
                lay.addWidget(row)
        else:
            empty = QLabel("暂无最近活动")
            empty.setObjectName("popoverKey")
            lay.addWidget(empty)
        return w

    # ---------------- Toast / 事件记录 ----------------
    def _toast(self, text: str, kind: str = "info", action: str = "", callback=None,
               sticky: bool = False):
        mgr = getattr(self, "toasts", None)
        if mgr is None:
            return None
        return mgr.show_toast(text, kind=kind, action=action, callback=callback, sticky=sticky)

    # ---------------- 快捷键 / 命令面板 ----------------
    def _install_shortcuts(self):
        self._shortcuts = []

        def add(seq, fn):
            sc = QShortcut(QKeySequence(seq), self)
            sc.setContext(Qt.ApplicationShortcut)
            sc.activated.connect(fn)
            self._shortcuts.append(sc)

        add("Ctrl+K", self._open_palette)
        add("Ctrl+B", self._toggle_sidebar)
        add("Ctrl+F", self._focus_current_search)
        add("F5", self._refresh_current_page)
        for i in range(6):
            add(f"Ctrl+{i + 1}", lambda idx=i: self.tabs.setCurrentIndex(idx))

    def _focus_current_search(self):
        idx = self.tabs.currentIndex() if hasattr(self, "tabs") else -1
        target = {
            self.PAGE_NODES: getattr(self, "node_search", None),
            self.PAGE_CONN: getattr(self, "ed_conn", None),
            self.PAGE_SUBS: getattr(self, "ed_sub_search", None),
            self.PAGE_DIAG: (getattr(self, "ed_rule", None)
                             if self._diag_is_rules() else getattr(self, "ed_log_filter", None)),
            self.PAGE_SETTINGS: getattr(self, "ed_set_search", None),
        }.get(idx)
        if target is not None:
            target.setFocus()
            target.selectAll()

    def _refresh_current_page(self):
        idx = self.tabs.currentIndex() if hasattr(self, "tabs") else 0
        if idx == self.PAGE_HOME:
            self._refresh_exit_chip(force=True)
            self._sync_sub_label()
            self._sync_home()
        elif idx == self.PAGE_NODES:
            self._load_nodes()
        elif idx == self.PAGE_CONN:
            self.refresh_connections()
        elif idx == self.PAGE_SUBS:
            self._sync_sub_label()
        elif idx == self.PAGE_DIAG:
            if self._diag_is_rules():
                self._load_rules()
            else:
                self._redraw_log()
        elif idx == self.PAGE_SETTINGS:
            self._sync_labels()

    def _goto_page(self, idx: int):
        if not hasattr(self, "tabs"):
            return
        if 0 <= idx < self.tabs.count():
            self.tabs.setCurrentIndex(idx)

    def _goto_log(self):
        self._goto_diag_tab(0)
        box = getattr(self, "ed_log_filter", None)
        if box is not None:
            box.setFocus()

    def _diag_is_rules(self) -> bool:
        tabs = getattr(self, "diag_tabs", None)
        return bool(tabs is not None and tabs.currentIndex() == 1)

    def _goto_diag_tab(self, idx: int):
        self._goto_page(self.PAGE_DIAG)
        tabs = getattr(self, "diag_tabs", None)
        if tabs is not None:
            tabs.setCurrentIndex(idx)
        if idx == 1:
            self._load_rules()

    def _goto_rule_search(self, payload: str = ""):
        self._goto_diag_tab(1)
        box = getattr(self, "ed_rule", None)
        if box is not None:
            box.setText(payload or "")
            box.setFocus()
            box.selectAll()
            self._filter_rules(box.text())
            self._flash_widget(box)

    def _open_palette(self):
        if not hasattr(self, "palette"):
            return
        self._close_popover()
        self._close_drawer()
        cmds = self._palette_commands()
        self.palette.open_with(cmds, pal(self.theme))

    def _flash_widget(self, widget):
        """切到控件所在页并滚到它，短暂描边提示位置。"""
        if widget is None:
            return
        scroll = getattr(self, "page_settings_scroll", None)
        try:
            # 只负责在设置页内滚动；订阅/诊断等其它页的控件不能因此被拽回设置页
            if scroll is not None and scroll.isAncestorOf(widget):
                scroll.ensureWidgetVisible(widget, 20, 140)
        except Exception:                                    # noqa: BLE001
            pass
        try:
            widget.setFocus()
        except Exception:                                    # noqa: BLE001
            pass
        try:
            widget.setProperty("flash", True)
            _repolish(widget)
            QTimer.singleShot(900, lambda w=widget: (w.setProperty("flash", False), _repolish(w)))
        except Exception:                                    # noqa: BLE001
            pass

    def _set_mode_from_top(self, mode: str, undo: bool = False):
        if not self.core.is_running():
            self._sync_mode_controls()
            self._toast("先启动内核，再切出站模式", "warning")
            return
        prev = self._mode_now or self.cb_mode.currentData()
        if mode == prev:
            self._sync_mode_controls()
            return
        try:
            got = self.core.set_mode(mode)
        except Exception as e:                               # noqa: BLE001
            self.log(f"[ERR] 切出站模式失败: {e}")
            self._toast(f"切换出站模式失败：{e}", "error")
            self._sync_mode_combo()
            return
        self._mode_now = str(got or mode)
        self.cfg["mode"] = self._mode_now
        try:
            C.save(self.cfg)
        except Exception:                                    # noqa: BLE001
            pass
        label = MODE_LABEL.get(self._mode_now, self._mode_now)
        self.log(f"出站模式已切为 {label}")
        self._event(f"出站模式 → {label}")
        self._sync_mode_combo()
        self._sync_mode_controls()
        self._sync_home()
        if undo:
            self._toast(f"已撤销：回到{label}模式", "info")
        else:
            self._toast(f"出站模式已切为{label}", "success",
                        action="撤销", callback=lambda k=prev: self._set_mode_from_top(k, undo=True))

    def _sync_mode_controls(self, probe: bool = True):
        if not hasattr(self, "seg_buttons"):
            return
        cur = self._mode_now
        if self.core.is_running() and probe:
            try:
                got = self.core.get_mode()
                if got:
                    cur = str(got)
                    self._mode_now = cur
            except Exception:                                # noqa: BLE001
                pass
        running = self.core.is_running()
        for key, btn in self.seg_buttons.items():
            btn.blockSignals(True)
            btn.setChecked(key == cur)
            btn.blockSignals(False)
            btn.setEnabled(running and not self._core_busy)
        if hasattr(self, "btn_seg_wrap"):
            self.btn_seg_wrap.setToolTip("" if running else "内核未运行：先启动，再切换出站模式")
        if self._tray_panel is not None:
            self._tray_panel.set_mode(cur)

    def _palette_commands(self) -> list:
        running = self.core.is_running()
        busy = self._core_busy
        cmds = []

        def add(group, title, sub="", cb=None, enabled=True, reason="", shortcut="", keywords=""):
            cmds.append({"group": group, "title": title, "sub": sub, "callback": cb,
                         "enabled": bool(enabled), "reason": reason,
                         "shortcut": shortcut, "keywords": keywords})

        add("操作", "断开内核" if running else "启动并连接",
            "停止内核并恢复系统代理" if running else "按当前配置启动 mihomo",
            self._toggle_core, enabled=not busy,
            reason="内核操作进行中" if busy else "", shortcut="")
        add("操作", "重载配置", "应用新订阅 / 规则 / 白名单", self._reload,
            enabled=not busy, reason="内核操作进行中" if busy else "")
        add("操作", "切换主题", "深色 ⇄ 浅色", self._toggle_theme)
        sub_busy = bool(self._manual_busy or getattr(self, "_auto_upd_busy", False))
        has_url = bool(str(self.cfg.get("subscription_url") or "").strip())
        add("操作", "更新订阅", "拉取最新订阅并更新节点", self._update_subscription,
            enabled=(not sub_busy) and has_url,
            reason="正在更新订阅" if sub_busy else ("还没有订阅地址" if not has_url else ""))
        add("操作", "测速整组", "给当前策略组的所有节点测延迟", lambda: self._test_group(),
            enabled=running and not bool(self._pending_delays),
            reason="先启动内核" if not running else ("测速进行中" if self._pending_delays else ""))
        add("操作", "暂停 / 继续连接刷新", "切换连接页的每秒自动刷新",
            lambda: self._palette_toggle_conn_auto(),
            enabled=True)
        add("操作", "断开全部连接", "危险：所有正在用的连接会立刻重连",
            lambda: self._goto_page(self.PAGE_CONN) or self._close_all_conns(),
            enabled=running, reason="先启动内核" if not running else "")
        add("操作", "清空运行日志", "危险：清空界面上的日志缓冲",
            self._confirm_clear_log, enabled=True)
        add("操作", "检查更新", "查询 GitHub 最新 Release", lambda: self._check_update(manual=True))

        page_names = ["首页", "节点", "连接", "订阅", "诊断", "设置"]
        for i, nm in enumerate(page_names):
            add("页面", f"切页：{nm}", "跳转到 " + nm, lambda idx=i: self._goto_page(idx),
                shortcut=f"Ctrl+{i + 1}")
        add("页面", "打开运行日志", "去诊断 → 日志过滤 / 读内核日志", self._goto_log)
        add("页面", "打开分流规则", "去诊断 → 规则搜索 / 刷新", lambda: self._goto_diag_tab(1))

        for key, label in (("rule", "规则"), ("global", "全局"), ("direct", "直连")):
            add("模式", f"出站模式：{label}", "运行中立即生效",
                lambda k=key: self._set_mode_from_top(k),
                enabled=running and not busy,
                reason="先启动内核" if not running else ("内核操作进行中" if busy else ""))

        group = self._exit_group()
        if group:
            now = str(group.get("now") or "")
            for nm in list(group.get("all") or []):
                ms = self._node_delays.get(nm)
                delay = nodes.delay_text(ms) if ms is not None else ""
                sub = "当前节点" if nm == now else (delay or str(group.get("name") or ""))
                add("节点", f"节点：{nm}", sub,
                    lambda n=nm, g=group["name"]: self._switch_node_by_name(n, g),
                    enabled=running and nm != now,
                    reason="先启动内核" if not running else ("已是当前节点" if nm == now else ""))
        else:
            add("节点", "节点列表为空", "先导入订阅", None, enabled=False, reason="没有订阅节点")

        settings = [
            ("开机自启", "runlogin"),
            ("启动时缩到托盘", "startmin"),
            ("退出时还原系统代理", "sys_exit"),
            ("TUN 模式", "tun"),
            ("系统代理设为本程序", "sysproxy"),
            ("放行白名单", "whitelist"),
            ("国内域名直连（进程内分流）", "splitdom"),
            ("白名单进程 UDP 直连", "udp"),
            ("白名单访问国内 IP 直连", "geo"),
            ("常用外网直通", "foreign"),
            ("自动更新订阅", "autoupd"),
            ("启动时自动检查更新", "update_auto"),
        ]
        for title, key in settings:
            add("设置", title, "跳到设置对应分组并高亮", lambda k=key: self._goto_setting(k),
                keywords="设置 偏好")
        return cmds

    def _palette_toggle_conn_auto(self):
        if hasattr(self, "cb_conn_auto"):
            self.cb_conn_auto.setChecked(not self.cb_conn_auto.isChecked())
            self._sync_conn_pause_button()
            self._goto_page(self.PAGE_CONN)

    def _confirm_clear_log(self):
        ans = QMessageBox.question(self, "清空日志", "清空界面上的运行日志缓冲？")
        if ans == QMessageBox.Yes:
            self._clear_log()
            self._toast("日志已清空", "info")
            self._event("已清空运行日志")

    # ---------------- 全局事件过滤（点外关闭浮层/抽屉、Esc 关闭） ----------------
    def eventFilter(self, obj, event):
        et = event.type()
        if et == QEvent.MouseButtonPress:
            if not isinstance(obj, QWidget):
                return False
            gp = obj.mapToGlobal(QPoint(0, 0)) if hasattr(obj, "mapToGlobal") else QPoint(0, 0)
            # 用全局鼠标位置判断，避免点在浮层子控件上被误判
            try:
                gp = event.globalPosition().toPoint()
            except Exception:                                # noqa: BLE001
                pass
            if getattr(self, "popover", None) is not None and self.popover.isVisible():
                if not self.popover.geometry().contains(self.popover.mapFromGlobal(gp)):
                    anchor = self._popover_anchor
                    inside_anchor = False
                    if anchor is not None:
                        try:
                            ar = anchor.rect()
                            inside_anchor = ar.contains(anchor.mapFromGlobal(gp))
                        except Exception:                    # noqa: BLE001
                            inside_anchor = False
                    if not inside_anchor:
                        self._close_popover()
            if getattr(self, "drawer", None) is not None and self.drawer.isVisible():
                if not self.drawer.geometry().contains(self.drawer.mapFromGlobal(gp)):
                    self._close_drawer()
            panel = getattr(self, "_tray_panel", None)
            if panel is not None and panel.isVisible():
                if not panel.geometry().contains(panel.mapFromGlobal(gp)):
                    panel.hide()
        elif et == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            panel = getattr(self, "_tray_panel", None)
            if panel is not None and panel.isVisible():
                panel.hide()
                return True
            if getattr(self, "popover", None) is not None and self.popover.isVisible():
                self._close_popover()
                return True
            if getattr(self, "drawer", None) is not None and self.drawer.isVisible():
                self._close_drawer()
                return True
        return super().eventFilter(obj, event)

    def _close_drawer(self):
        if getattr(self, "drawer", None) is None:
            return
        if self.drawer.isVisible():
            self.drawer.close_drawer()
        self._drawer_node_name = ""
        self._drawer_conn_id = ""
        if getattr(self, "_conn_auto_paused_by_drawer", False):
            self._conn_auto_paused_by_drawer = False
            if hasattr(self, "cb_conn_auto"):
                self.cb_conn_auto.blockSignals(True)
                self.cb_conn_auto.setChecked(bool(getattr(self, "_conn_auto_before_drawer", True)))
                self.cb_conn_auto.blockSignals(False)
                self._sync_conn_pause_button()
        if hasattr(self, "toasts"):
            self.toasts.set_right_inset(0)

    def _position_overlays(self):
        if not hasattr(self, "centralWidget") or self.centralWidget() is None:
            return
        root = self.centralWidget()
        if getattr(self, "drawer", None) is not None and self.drawer.isVisible():
            top = self.topbar.height() if hasattr(self, "topbar") else 48
            self.drawer.setGeometry(root.width() - self.drawer.width(), top,
                                    self.drawer.width(), max(100, root.height() - top))
            self.drawer.raise_()

    def _set_status_pill(self, state: str):
        """状态胶囊三态：running / busy / stopped；只在变化时 repolish。"""
        if getattr(self, "_pill_state", None) == state:
            return
        self._pill_state = state
        for wd in (getattr(self, "status_pill", None), getattr(self, "state_lab", None)):
            if wd is not None:
                wd.setProperty("state", state)
                _repolish(wd)
        if hasattr(self, "dot") and hasattr(self.dot, "set_state"):
            self.dot.set_state(state)

    def _sync_sidebar_width(self):
        if not hasattr(self, "sidebar"):
            return
        # 宽 < 1040 自动收起（72px 图标栏）；宽屏下听从 Ctrl+B / 底部按钮的手动选择
        auto_compact = self.width() < 1040
        manual_compact = bool(getattr(self, "_sidebar_collapsed_manual", False))
        compact = auto_compact or manual_compact
        self._sidebar_compact = compact
        self.sidebar.setFixedWidth(72 if compact else 224)
        if hasattr(self, "logo_lab"):
            sz = 40 if compact else 72
            self.logo_lab.setPixmap(icon_pixmap(sz, getattr(self, "theme", "dark"), dy=0))
            self.logo_lab.setFixedSize(sz, sz)
        if hasattr(self, "brand_text"):
            self.brand_text.setVisible(not compact)
        if hasattr(self, "nav_section"):
            self.nav_section.setVisible(not compact)
        for grp in self.sidebar.findChildren(QLabel, "navGroup"):
            grp.setVisible(not compact)
        if hasattr(self, "sidecard"):
            self.sidecard.setVisible(not compact)
        for btn, icon, label in getattr(self, "nav_buttons", []):
            btn.setText("" if compact else label)
            if hasattr(btn, "set_compact"):
                btn.set_compact(compact)
            btn.setProperty("compact", bool(compact))
            btn.setToolTip(label)
            _repolish(btn)
        if hasattr(self, "btn_sidebar_toggle"):
            self.btn_sidebar_toggle.setText("›" if compact else "‹  折叠侧栏")
            self.btn_sidebar_toggle.setToolTip("展开侧栏（Ctrl+B）" if compact else "折叠侧栏（Ctrl+B）")
        if hasattr(self, "btn_sidebar_toggle"):
            self.btn_sidebar_toggle.setVisible(True)

    def _toggle_sidebar(self):
        # 当前实际状态取反：宽屏时是手动收起/展开；窄屏被自动收起时点一下只记手动偏好，仍保持图标栏
        self._sidebar_collapsed_manual = not bool(self._sidebar_compact)
        self.cfg["sidebar_collapsed"] = bool(self._sidebar_collapsed_manual)
        try:
            C.save(self.cfg)
        except Exception:                                    # noqa: BLE001
            pass
        self._sync_sidebar_width()

    def _sync_nav(self, index: int):
        for i, item in enumerate(getattr(self, "nav_buttons", [])):
            item[0].setChecked(i == index)

    def _sync_page_header(self, index: int):
        if not hasattr(self, "page_title"):
            return
        self.page_title.setText(self.tabs.tabText(index))
        subs = self.PAGE_DESCS
        self.page_sub.setText(subs[index] if 0 <= index < len(subs) else "")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync_sidebar_width()
        if hasattr(self, "_sync_topbar_width"):
            self._sync_topbar_width()
        self._position_overlays()
        if hasattr(self, "toasts"):
            self.toasts.reposition()
        if hasattr(self, "popover") and self.popover.isVisible() and self._popover_anchor is not None:
            try:
                self.popover.show_below(
                    self._popover_anchor,
                    width=self.popover.width(),
                    max_height=470,
                    align="right" if self._popover_kind == "activity" else "left")
            except Exception:                              # noqa: BLE001
                pass

    def showEvent(self, event):
        super().showEvent(event)
        # 窗口真出现后再设一次 DWM 深色标题栏，避免某些系统版本在 show 前不认
        self._set_dwm_titlebar()

    def _set_dwm_titlebar(self):
        if not IS_WIN:
            return False
        try:
            hwnd = int(self.winId())
        except Exception:                                    # noqa: BLE001
            return False
        return set_dwm_dark_titlebar(hwnd, getattr(self, "theme", "dark") == "dark")

    def _build(self):
        self.tabs = QTabWidget()
        self.page_dash = self._build_dash_page()
        self.page_nodes = self._build_nodes_page()
        self.page_conn = self._build_connections_page()
        self.page_subs = self._build_subs_page()
        self.page_diag = self._build_diag_page()
        self.page_settings_scroll = self._build_settings_page()
        # 兼容旧引用：概览已拆到设置页；page_overview 指向设置内层容器
        self.page_overview_scroll = self.page_settings_scroll
        self.page_overview = self.page_settings_inner
        self.tabs.addTab(self.page_dash, "首页")
        self.tabs.addTab(self.page_nodes, "节点")
        self.tabs.addTab(self.page_conn, "连接")
        self.tabs.addTab(self.page_subs, "订阅")
        self.tabs.addTab(self.page_diag, "诊断")
        self.tabs.addTab(self.page_settings_scroll, "设置")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.tabs.tabBar().hide()      # 导航改走侧栏，保留 QTabWidget 供页面切换逻辑使用

        root = QWidget()
        root.setObjectName("rootView")
        outer_root = QVBoxLayout(root)
        outer_root.setContentsMargins(0, 0, 0, 0)
        outer_root.setSpacing(0)
        self.topbar = self._build_topbar()
        outer_root.addWidget(self.topbar)
        body = QWidget()
        row = QHBoxLayout(body)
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
        outer_root.addWidget(body, 1)
        self.setCentralWidget(root)
        self._central_root = root
        self._content_widget = content
        # 浮层（父控件都是内容根，坐标与布局一致，窗内截图能直接抓到）
        self.toasts = ToastManager(root)
        self.popover = OverlayPopover(root)
        self.drawer = InspectorDrawer(root)
        self.drawer.closeRequested.connect(self._close_drawer)
        self.palette = CommandPalette(self)
        self._install_shortcuts()
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        self._sync_sub_label()
        self._build_tray_panel()
        self._build_tray()
        self._sync_labels()
        self._refresh_exit()
        self._sync_sidebar_width()
        self._sync_nav(self.tabs.currentIndex())
        self._sync_page_header(self.tabs.currentIndex())
        self._sync_state()
        self._sync_mode_controls()
        self._sync_topbar_width()
        self._render_home_events()
        self._sync_home_guide()
        self._update_home_attention()

    # ---------------- 设置页（阶段 4：集中分组 + 页内搜索 + 解释/徽标） ----------------
    def _setting_row(self, key: str, title: str, desc: str, control=None,
                     badges=(), keywords: str = ""):
        row = QFrame()
        row.setObjectName("setRow")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(2, 8, 2, 8)
        lay.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(2)
        trow = QHBoxLayout()
        trow.setSpacing(6)
        lab = QLabel(title)
        lab.setObjectName("setName")
        trow.addWidget(lab)
        for text in badges:
            b = QLabel(text)
            b.setObjectName("badgeWarn" if any(x in text for x in ("管理员", "重启")) else "badge")
            trow.addWidget(b)
        trow.addStretch(1)
        left.addLayout(trow)
        d = QLabel(desc)
        d.setObjectName("setDesc")
        d.setWordWrap(True)
        left.addWidget(d)
        lay.addLayout(left, 1)
        if control is not None:
            if isinstance(control, (list, tuple)):
                box = QWidget()
                bl = QHBoxLayout(box)
                bl.setContentsMargins(0, 0, 0, 0)
                bl.setSpacing(6)
                for w in control:
                    bl.addWidget(w)
                lay.addWidget(box, 0, Qt.AlignVCenter)
            else:
                lay.addWidget(control, 0, Qt.AlignVCenter)
        hay = (" ".join((key, title, desc, keywords))).lower()
        self._setting_rows[key] = (row, control, hay)
        return row

    def _build_settings_page(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        page = QWidget()
        page.setObjectName("settingsPage")
        outer = QVBoxLayout(page)
        outer.setContentsMargins(24, 14, 24, 24)
        outer.setSpacing(12)
        self._setting_rows = {}
        self._setting_groups = []

        sbar = QHBoxLayout()
        sbar.setSpacing(8)
        self.ed_set_search = QLineEdit()
        self.ed_set_search.setPlaceholderText("搜索设置项…（例如 自启 / TUN / 白名单 / 更新）")
        self.ed_set_search.setClearButtonEnabled(True)
        self.ed_set_search.textChanged.connect(self._filter_settings)
        sbar.addWidget(self.ed_set_search, 1)
        self.lab_set_count = QLabel("")
        self.lab_set_count.setObjectName("sub")
        sbar.addWidget(self.lab_set_count)
        outer.addLayout(sbar)

        # —— 常规 ——
        g1 = Card()
        g1.section("常规")
        self.btn_set_theme = QPushButton("切换为浅色")
        self.btn_set_theme.setObjectName("ghost")
        self.btn_set_theme.clicked.connect(self._toggle_theme)
        g1.layout_.addWidget(self._setting_row(
            "theme", "主题", "深色 / 浅色切换，立即生效并记住选择", self.btn_set_theme))

        self.cb_runlogin = QComboBox()
        for m in autostart.MODES:
            self.cb_runlogin.addItem(autostart.MODE_LABEL.get(m, m), m)
        if IS_WIN:
            self.cb_runlogin.setToolTip(
                "普通：写 HKCU\\...\\Run，登录后拉起界面，但 TUN 起不来。\\n"
                "计划任务：ONLOGON + 最高权限，开机即是管理员，TUN 直接可用；创建需管理员权限。")
        else:
            self.cb_runlogin.setToolTip(
                "写用户级 LaunchAgent，登录后自动拉起界面，不需要提权；带 TUN 的档需要 root 内核守护。")
        try:
            cur_mode = autostart.mode()
        except Exception:
            cur_mode = "run" if bool(self.cfg.get("run_at_login")) else "none"
        idx = self.cb_runlogin.findData(cur_mode)
        self.cb_runlogin.setCurrentIndex(idx if idx >= 0 else 0)
        self.cb_runlogin.activated.connect(self._on_runlogin_changed)
        g1.layout_.addWidget(self._setting_row(
            "runlogin", "开机自启", "登录系统后自动拉起 Fly；计划任务档开机即带管理员权限，TUN 可用",
            self.cb_runlogin, badges=("需管理员",)))

        self.cb_startmin = QCheckBox("启用")
        self.cb_startmin.setToolTip("开机自启时不弹窗口，只在托盘待命；双击托盘图标再打开")
        self.cb_startmin.setChecked(bool(self.cfg.get("start_min")))
        self.cb_startmin.stateChanged.connect(self._save_form)
        g1.layout_.addWidget(self._setting_row(
            "startmin", "启动时缩到托盘", "开机自启后不弹主窗，只在托盘待命", self.cb_startmin))

        close_chip = QLabel("关闭窗口 → 缩到托盘")
        close_chip.setObjectName("badge")
        g1.layout_.addWidget(self._setting_row(
            "close", "关闭行为", "点窗口关闭按钮只收进托盘，内核与代理继续运行；退出请用托盘右键或顶栏菜单",
            close_chip))
        outer.addWidget(g1)
        self._setting_groups.append(g1)

        # —— 网络与代理 ——
        g2 = Card()
        g2.section("网络与代理")
        self.cb_tun = QCheckBox("启用 TUN")
        self.cb_tun.setToolTip(
            "系统代理入站时内核拿不到进程名，PROCESS 规则会被跳过；\\n"
            "开启 TUN 后流量从虚拟网卡进入，进程白名单才真正生效。")
        self.cb_tun.setChecked(bool(self.cfg.get("tun")))
        self.cb_tun.stateChanged.connect(self._save_form)
        g2.layout_.addWidget(self._setting_row(
            "tun", "TUN 模式", "虚拟网卡接管流量，按进程白名单/进程规则才能拿到进程名；改完要重启内核",
            self.cb_tun, badges=("需管理员", "重启内核生效")))

        self.btn_sysproxy = QPushButton("设为系统代理")
        self.btn_sysproxy.clicked.connect(self._set_system_proxy)
        self.btn_restore = QPushButton("还原系统代理")
        self.btn_restore.setObjectName("danger")
        self.btn_restore.clicked.connect(self._restore_system_proxy)
        g2.layout_.addWidget(self._setting_row(
            "sysproxy", "系统代理", "把 Windows/macOS 的系统代理指向本地端口，或按备份恢复原设置",
            [self.btn_sysproxy, self.btn_restore]))

        self.cb_sys_exit = QCheckBox("启用")
        self.cb_sys_exit.setToolTip("勾选：退出时按备份恢复接管前的系统代理；取消：退出时只关闭指向本程序的代理")
        self.cb_sys_exit.setChecked(
            str(self.cfg.get("system_proxy_on_exit") or "restore") == "restore")
        self.cb_sys_exit.stateChanged.connect(self._save_sys_exit)
        g2.layout_.addWidget(self._setting_row(
            "sys_exit", "退出时还原系统代理", "退出时按接管前的备份恢复系统代理，避免端口没人听后断网",
            self.cb_sys_exit))

        self.sp_port = QSpinBox()
        self.sp_port.setRange(1024, 65535)
        self.sp_port.setValue(int(self.cfg.get("port", 7899)))
        self.sp_port.valueChanged.connect(self._save_form)
        self.sp_ctrl = QSpinBox()
        self.sp_ctrl.setRange(1024, 65535)
        self.sp_ctrl.setValue(int(self.cfg.get("controller_port", 9099)))
        self.sp_ctrl.valueChanged.connect(self._save_form)
        self.btn_copy_proxy = QPushButton("复制地址")
        self.btn_copy_proxy.setObjectName("ghost")
        self.btn_copy_proxy.setToolTip("复制本地代理地址 127.0.0.1:端口")
        self.btn_copy_proxy.clicked.connect(self._copy_proxy_addr)
        g2.layout_.addWidget(self._setting_row(
            "ports", "本地端口", "代理端口给浏览器/工具手动填；控制端口给界面读状态与规则，避免与其它程序冲突",
            [self.sp_port, self.sp_ctrl, self.btn_copy_proxy], badges=("重启内核生效",)))
        self.addr = QLabel("")
        self.addr.setObjectName("sub")
        g2.layout_.addWidget(self.addr)
        outer.addWidget(g2)
        self._setting_groups.append(g2)

        # —— 分流与放行 ——
        g3 = Card()
        g3.section("分流与放行")
        self.policy = QComboBox()
        self.policy.addItem("严格白名单（只有勾选的进程走代理）", "whitelist")
        self.policy.addItem("透传订阅（按订阅规则分流）", "passthrough")
        idx = 0 if str(self.cfg.get("policy")) == "whitelist" else 1
        self.policy.setCurrentIndex(idx)
        self.policy.currentIndexChanged.connect(self._save_form)
        g3.layout_.addWidget(self._setting_row(
            "policy", "出站策略", "只有白名单进程走代理，或把订阅里的分流规则原样透传给内核",
            self.policy, badges=("重启内核生效",)))
        mode_hint = QLabel("出站模式（规则 / 全局 / 直连）请在顶栏切换")
        mode_hint.setObjectName("sub")
        g3.layout_.addWidget(self._setting_row(
            "mode", "出站模式", "顶栏的分段选择器可直接切换，运行中立即生效；这里只做说明",
            mode_hint))
        self.cb_mode = QComboBox()
        self.cb_mode.addItem("规则（按订阅规则分流）", "rule")
        self.cb_mode.addItem("全局（全部走代理）", "global")
        self.cb_mode.addItem("直连（不走代理）", "direct")
        self.cb_mode.setToolTip("切的是内核运行态（PATCH /configs 的 mode），不重启内核")
        self.cb_mode.activated.connect(self._on_mode_changed)
        _m = self.cb_mode.findData(str(self.cfg.get("mode") or "rule"))
        self.cb_mode.setCurrentIndex(_m if _m >= 0 else 0)
        self.cb_mode.setVisible(False)
        g3.layout_.addWidget(self.cb_mode)

        # 白名单编辑器
        wlbox = QWidget()
        wll = QVBoxLayout(wlbox)
        wll.setContentsMargins(0, 4, 0, 8)
        wll.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索进程名…")
        self.search.textChanged.connect(self._filter_rows)
        self.btn_refresh = QPushButton("刷新进程")
        self.btn_refresh.clicked.connect(self.refresh_processes)
        self.btn_wl_clear = QPushButton("清空已选")
        self.btn_wl_clear.setObjectName("ghost")
        self.btn_wl_clear.setToolTip("清空白名单（需在弹窗确认）")
        self.btn_wl_clear.clicked.connect(self._clear_whitelist)
        wlrow = QHBoxLayout()
        wlrow.setSpacing(6)
        wlrow.addWidget(self.search, 1)
        wlrow.addWidget(self.btn_refresh)
        wlrow.addWidget(self.btn_wl_clear)
        wll.addLayout(wlrow)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.NoFrame)
        self.host = QWidget()
        self.host_layout = QVBoxLayout(self.host)
        self.host_layout.setContentsMargins(0, 0, 6, 0)
        self.host_layout.setSpacing(2)
        self.host_layout.addStretch(1)
        self.area.setWidget(self.host)
        self.area.setMinimumHeight(170)
        self.area.setMaximumHeight(210)
        wll.addWidget(self.area)
        addrow = QHBoxLayout()
        addrow.setSpacing(6)
        self.new_name = QLineEdit()
        self.new_name.setPlaceholderText(
            "手动添加：chrome.exe 或 re:^firefox" if IS_WIN
            else "手动添加：Doubao 或 re:^firefox")
        addrow.addWidget(self.new_name, 1)
        btn_add = QPushButton("添加")
        btn_add.clicked.connect(self._add_manual)
        addrow.addWidget(btn_add)
        wll.addLayout(addrow)
        self.lab_wl_empty = QLabel("白名单为空时不会放行任何进程；勾选上方进程或手动添加，改完点「重载配置」生效。")
        self.lab_wl_empty.setObjectName("sub")
        self.lab_wl_empty.setWordWrap(True)
        wll.addWidget(self.lab_wl_empty)
        g3.layout_.addWidget(self._setting_row(
            "whitelist", "放行白名单", "勾选的进程走代理，其余直连（严格白名单策略）；需 TUN 才能按进程识别",
            None, badges=("需 TUN", "重载后生效"), keywords="进程 白名单 whitelist"))
        g3.layout_.addWidget(wlbox)

        self.cb_splitdom = QCheckBox("启用")
        self.cb_splitdom.setToolTip(
            "勾上：白名单进程访问国内域名走直连，只有境外目的地才走节点；必须开 TUN 才生效。")
        self.cb_splitdom.setChecked(bool(self.cfg.get("split_domestic")))
        self.cb_splitdom.stateChanged.connect(self._toggle_splitdom)
        g3.layout_.addWidget(self._setting_row(
            "splitdom", "进程内分流 · 国内域名直连",
            "白名单进程访问国内域名（豆包同步、夸克网盘等）直连，境外才走节点",
            self.cb_splitdom, badges=("需 TUN",)))
        self.cb_udp = QCheckBox("启用")
        self.cb_udp.setToolTip("勾上：白名单进程发出的 UDP 一律直连，只有 TCP 的境外目的地走节点。")
        self.cb_udp.setChecked(bool(self.cfg.get("udp_direct", True)))
        self.cb_udp.stateChanged.connect(self._toggle_udp)
        g3.layout_.addWidget(self._setting_row(
            "udp", "白名单进程 UDP 直连",
            "QUIC / STUN / NTP 等 UDP 直连，避免实时通道被节点 UDP 掐断、NTP 把时钟带偏",
            self.cb_udp, badges=("需 TUN",)))
        self.cb_geo = QCheckBox("启用")
        self.cb_geo.setToolTip("勾上：白名单进程连到国内 IP 走直连，不送出国。")
        self.cb_geo.setChecked(bool(self.cfg.get("geoip_direct", True)))
        self.cb_geo.stateChanged.connect(self._toggle_geo)
        g3.layout_.addWidget(self._setting_row(
            "geo", "白名单访问国内 IP 直连",
            "按 IP 归属判断，域名表没覆盖到的国内服务也能兜住", self.cb_geo, badges=("需 TUN",)))
        self.cb_foreign = QCheckBox("")
        self.cb_foreign.setToolTip(
            "勾上：外网域名不管哪个程序访问都走节点；关掉就回到只有白名单进程走代理。")
        self.cb_foreign.setChecked(bool(self.cfg.get("foreign_passthrough", True)))
        self.cb_foreign.stateChanged.connect(self._toggle_foreign)
        self.btn_foreign = QPushButton("编辑域名…")
        self.btn_foreign.setObjectName("ghost")
        self.btn_foreign.setToolTip("一行一个域名后缀；留空保存 = 用内置默认表")
        self.btn_foreign.clicked.connect(self._edit_foreign_domains)
        self._sync_foreign_label()
        g3.layout_.addWidget(self._setting_row(
            "foreign", "常用外网直通",
            "git / pip / npm 等非白名单程序访问指定外网域名时也走节点", [self.cb_foreign, self.btn_foreign]))
        outer.addWidget(g3)
        self._setting_groups.append(g3)

        # —— 更新与关于 ——
        g4 = Card()
        g4.section("更新与关于")
        self.upcard = g4
        self.lab_update_ver = QLabel(f"v{C.VERSION}")
        self.lab_update_ver.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lab_repo = QLabel(f"仓库 {updater.REPO}")
        lab_repo.setObjectName("sub")
        verbox = QWidget()
        vl = QHBoxLayout(verbox)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(8)
        vl.addWidget(self.lab_update_ver)
        vl.addWidget(lab_repo)
        g4.layout_.addWidget(self._setting_row(
            "version", "当前版本", "从 GitHub 仓库最新 Release 检查版本；下载后校验 SHA256 再替换自身",
            verbox))
        self.btn_update_check = QPushButton("检查更新")
        self.btn_update_check.setObjectName("ghost")
        self.btn_update_check.setToolTip("读取 GitHub 仓库最新 Release 的版本号")
        self.btn_update_check.clicked.connect(lambda: self._check_update(manual=True))
        g4.layout_.addWidget(self._setting_row(
            "update_check", "检查更新", "只查不装；发现新版本会显示「立即更新」按钮", self.btn_update_check))
        self.lab_update_status = QLabel("尚未检查更新")
        self.lab_update_status.setObjectName("sub")
        self.lab_update_status.setWordWrap(True)
        self.lab_update_status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        g4.layout_.addWidget(self.lab_update_status)
        self.pb_update = QProgressBar()
        self.pb_update.setRange(0, 1000)
        self.pb_update.setTextVisible(False)
        self.pb_update.setVisible(False)
        g4.layout_.addWidget(self.pb_update)
        urow2 = QHBoxLayout()
        urow2.setSpacing(8)
        self.btn_update_go = QPushButton("立即更新")
        self.btn_update_go.setObjectName("primary")
        self.btn_update_go.setVisible(False)
        self.btn_update_go.clicked.connect(self._start_update)
        urow2.addWidget(self.btn_update_go)
        self.cb_update_auto = QCheckBox("启动时自动检查更新")
        self.cb_update_auto.setToolTip("启动 6 秒后在后台查一次 GitHub 最新版本；只检查、不自动安装")
        self.cb_update_auto.setChecked(bool(self.cfg.get("check_update_on_start", True)))
        self.cb_update_auto.stateChanged.connect(self._save_update_auto)
        urow2.addWidget(self.cb_update_auto)
        urow2.addStretch(1)
        g4.layout_.addLayout(urow2)

        pathbox = QWidget()
        pv = QVBoxLayout(pathbox)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(4)
        lab_cfg = QLabel(f"配置：{self.root / 'config.json'}")
        lab_cfg.setObjectName("sub")
        lab_cfg.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lab_cfg.setWordWrap(True)
        lab_logs = QLabel(f"日志：{self.root / 'logs'}")
        lab_logs.setObjectName("sub")
        lab_logs.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lab_logs.setWordWrap(True)
        pv.addWidget(lab_cfg)
        pv.addWidget(lab_logs)
        drow = QHBoxLayout()
        drow.setSpacing(6)
        btn_open_cfg = QPushButton("打开配置目录")
        btn_open_cfg.setObjectName("ghost")
        btn_open_cfg.clicked.connect(lambda: self._open_dir(self.root))
        btn_open_logs = QPushButton("打开日志目录")
        btn_open_logs.setObjectName("ghost")
        btn_open_logs.clicked.connect(lambda: self._open_dir(self.root / "logs"))
        drow.addWidget(btn_open_cfg)
        drow.addWidget(btn_open_logs)
        pv.addLayout(drow)
        g4.layout_.addWidget(self._setting_row(
            "paths", "配置与日志目录", "配置文件与运行日志的存放位置，排错时从这里取日志",
            pathbox, keywords="目录 配置 日志"))

        btn_short = QPushButton("查看快捷键")
        btn_short.setObjectName("ghost")
        btn_short.clicked.connect(self._show_shortcuts_help)
        g4.layout_.addWidget(self._setting_row(
            "shortcuts", "快捷键", "Ctrl+K 命令面板、Ctrl+1…6 切页、Ctrl+B 侧栏、Ctrl+F 页内搜索", btn_short))
        btn_guide = QPushButton("重新运行引导")
        btn_guide.setObjectName("ghost")
        btn_guide.clicked.connect(self._restart_home_guide)
        g4.layout_.addWidget(self._setting_row(
            "guide", "首次使用引导", "重新显示首页的新手三步引导（添加订阅 → 选择启动方式 → 启动内核）", btn_guide))
        outer.addWidget(g4)
        self._setting_groups.append(g4)
        outer.addStretch(1)

        # 兼容旧状态机的隐藏控件：内核主操作已上移顶栏/首页，指标已上移首页
        legacy = QWidget(page)
        legacy.setVisible(False)
        ll = QVBoxLayout(legacy)
        self.btn_toggle = QPushButton("启动内核", legacy)
        self.btn_toggle.clicked.connect(self._toggle_core)
        self.btn_reload = QPushButton("重载规则", legacy)
        self.btn_reload.clicked.connect(self._reload)
        self.lab_conn = QLabel("0", legacy)
        self.lab_up = QLabel("0 B/s", legacy)
        self.lab_down = QLabel("0 B/s", legacy)
        self.graph = RateGraph(legacy)
        self.lab_exit = QLabel("出口：—", legacy)
        self.lab_reload = QLabel("", legacy)
        self.lab_notice = QLabel("", legacy)
        for w in (self.btn_toggle, self.btn_reload, self.lab_conn, self.lab_up,
                  self.lab_down, self.graph, self.lab_exit, self.lab_reload, self.lab_notice):
            ll.addWidget(w)

        self._setting_empty = QLabel("没有匹配的设置项，换个关键词试试。")
        self._setting_empty.setObjectName("sub")
        self._setting_empty.setVisible(False)
        outer.addWidget(self._setting_empty)
        self._sync_settings_theme_button()
        self._filter_settings("")
        scroll.setWidget(page)
        self.page_settings_inner = page
        return scroll

    def _filter_settings(self, text: str):
        rows = getattr(self, "_setting_rows", {})
        q = (text or "").strip().lower()
        shown = 0
        for key, (row, _ctl, hay) in rows.items():
            ok = (not q) or all(part in hay for part in q.split())
            row.setVisible(ok)
            shown += 1 if ok else 0
        if hasattr(self, "lab_set_count"):
            self.lab_set_count.setText(f"显示 {shown} / {len(rows)} 项" if q else f"共 {len(rows)} 项")
        if hasattr(self, "_setting_empty"):
            self._setting_empty.setVisible(bool(q) and shown == 0)

    def _sync_settings_theme_button(self):
        btn = getattr(self, "btn_set_theme", None)
        if btn is not None:
            btn.setText("切换为浅色" if getattr(self, "theme", "dark") == "dark" else "切换为深色")

    def _goto_setting(self, key: str):
        if key in ("autoupd", "sub_auto"):
            self._goto_page(self.PAGE_SUBS)
            self._flash_widget(getattr(self, "cb_upd_hours", None))
            return
        self._goto_page(self.PAGE_SETTINGS)
        if hasattr(self, "ed_set_search") and self.ed_set_search.text():
            self.ed_set_search.clear()
        row = getattr(self, "_setting_rows", {}).get(key)
        if not row:
            return
        frame, ctl, _hay = row
        try:
            self.page_settings_scroll.ensureWidgetVisible(frame, 20, 120)
        except Exception:
            pass
        self._flash_widget(ctl if isinstance(ctl, QWidget) else frame)
        target = ctl if isinstance(ctl, QWidget) else frame
        try:
            target.setFocus()
        except Exception:
            pass

    def _copy_proxy_addr(self):
        addr = f"127.0.0.1:{self.cfg.get('port', 7899)}"
        QApplication.clipboard().setText(addr)
        self._toast(f"已复制本地代理地址 {addr}", "success")

    def _open_dir(self, path):
        try:
            pathlib.Path(path).mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        except Exception as e:
            self._toast(f"打开目录失败：{e}", "error")

    def _clear_whitelist(self):
        if not (self.cfg.get("whitelist") or []):
            return
        if QMessageBox.question(self, "清空白名单", "清空白名单？所有进程都会回到直连。") != QMessageBox.Yes:
            return
        self.cfg["whitelist"] = []
        C.save(self.cfg)
        self.refresh_processes()
        self.log("白名单已清空")
        self._toast("白名单已清空，重载配置后生效" if self.core.is_running() else "白名单已清空", "info",
                    action="重载配置" if self.core.is_running() else "", callback=self._reload)

    def _restart_home_guide(self):
        self._guide_dismissed = False
        self._guide_force = True
        self._goto_page(self.PAGE_HOME)
        self._sync_home_guide()
        self._toast("已重新打开新手引导", "info")

    # ---------------- 诊断页（阶段 4：二级页签 日志 / 规则） ----------------
    def _build_diag_page(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(24, 12, 24, 18)
        outer.setSpacing(10)
        self.diag_tabs = QTabWidget()
        self.diag_tabs.setObjectName("diagTabs")
        self.diag_tabs.setDocumentMode(True)
        self.page_log = self._build_log_tab()
        self.page_rules = self._build_rules_tab()
        self.diag_tabs.addTab(self.page_log, "日志")
        self.diag_tabs.addTab(self.page_rules, "规则")
        self.diag_tabs.currentChanged.connect(self._on_diag_tab_changed)
        outer.addWidget(self.diag_tabs, 1)
        return page

    def _on_diag_tab_changed(self, idx: int):
        if idx == 1:
            self._load_rules()
        else:
            self._redraw_log()

    def _build_log_tab(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 12, 0, 0)
        outer.setSpacing(8)

        logcard = Card(variant="inset")
        head = QHBoxLayout()
        head.setSpacing(6)
        self.ed_log_filter = QLineEdit()
        self.ed_log_filter.setPlaceholderText("过滤关键字…")
        self.ed_log_filter.setClearButtonEnabled(True)
        self.ed_log_filter.textChanged.connect(self._redraw_log)
        head.addWidget(self.ed_log_filter, 1)
        self.btn_klog = QPushButton("读内核日志")
        self.btn_klog.setObjectName("ghost")
        self.btn_klog.setToolTip("把当天 core-*.log 的尾部拉进当前日志并应用过滤")
        self.btn_klog.clicked.connect(self._tail_kernel_log)
        head.addWidget(self.btn_klog)
        btn_copy = QPushButton("复制")
        btn_copy.setObjectName("ghost")
        btn_copy.setToolTip("复制当前过滤后的日志到剪贴板")
        btn_copy.clicked.connect(self._copy_log_view)
        head.addWidget(btn_copy)
        btn_export = QPushButton("导出…")
        btn_export.setObjectName("ghost")
        btn_export.clicked.connect(self._export_log_view)
        head.addWidget(btn_export)
        btn_clear = QPushButton("清空")
        btn_clear.setObjectName("ghost")
        btn_clear.clicked.connect(self._clear_log)
        head.addWidget(btn_clear)
        logcard.layout_.addLayout(head)

        chips = QHBoxLayout()
        chips.setSpacing(6)
        lab_lv = QLabel("级别")
        lab_lv.setObjectName("sub")
        chips.addWidget(lab_lv)
        self._log_chip_group = QButtonGroup(self)
        self._log_chip_group.setExclusive(True)
        self._log_level_filter = "all"
        for text, key in (("全部", "all"), ("普通", "info"), ("调试", "debug"),
                          ("警告", "warning"), ("错误", "error")):
            b = QPushButton(text)
            b.setObjectName("levelChip")
            b.setCheckable(True)
            b.setChecked(key == "all")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._set_log_level_filter(k))
            self._log_chip_group.addButton(b)
            chips.addWidget(b)
        chips.addSpacing(10)
        self.cb_log_match = QCheckBox("只看规则命中")
        self.cb_log_match.setToolTip("只保留带 match 的行：内核日志里每条规则的命中记录")
        self.cb_log_match.stateChanged.connect(self._redraw_log)
        chips.addWidget(self.cb_log_match)
        self.cb_log_follow = QCheckBox("跟随内核日志")
        self.cb_log_follow.setToolTip("每 2 秒把 logs\\core-今天.log 的新增行追加到下面，过滤照样生效")
        self.cb_log_follow.blockSignals(True)
        self.cb_log_follow.setChecked(bool(self.cfg.get("log_follow")))
        self.cb_log_follow.blockSignals(False)
        self.cb_log_follow.toggled.connect(self._save_log_follow)
        chips.addWidget(self.cb_log_follow)
        chips.addStretch(1)
        lab_out = QLabel("内核输出")
        lab_out.setObjectName("sub")
        chips.addWidget(lab_out)
        self.cb_log_level = QComboBox()
        self.cb_log_level.addItem("普通日志", "info")
        self.cb_log_level.addItem("调试日志", "debug")
        self.cb_log_level.addItem("只看警告", "warning")
        self.cb_log_level.addItem("只看错误", "error")
        self.cb_log_level.setToolTip("内核输出级别；排查规则不命中时切「调试日志」，日志会明显变多")
        self.cb_log_level.setFixedWidth(96)
        _lv = str(self.cfg.get("log_level") or "info")
        _li = self.cb_log_level.findData(_lv)
        self.cb_log_level.setCurrentIndex(_li if _li >= 0 else 0)
        self.cb_log_level.activated.connect(self._on_log_level_changed)
        chips.addWidget(self.cb_log_level)
        logcard.layout_.addLayout(chips)

        self.log_new_bar = QPushButton("")
        self.log_new_bar.setObjectName("logNewBar")
        self.log_new_bar.setCursor(Qt.PointingHandCursor)
        self.log_new_bar.setVisible(False)
        self.log_new_bar.clicked.connect(self._log_jump_bottom)
        bar_wrap = QHBoxLayout()
        bar_wrap.addStretch(1)
        bar_wrap.addWidget(self.log_new_bar)
        bar_wrap.addStretch(1)
        logcard.layout_.addLayout(bar_wrap)

        self.logbox = QPlainTextEdit()
        self.logbox.setObjectName("logView")
        self.logbox.setReadOnly(True)
        self.logbox.setMaximumBlockCount(600)
        self.logbox.setMinimumHeight(300)
        self.logbox.setPlaceholderText("暂无日志：启动内核或操作后会在这里输出运行日志")
        logcard.layout_.addWidget(self.logbox, 1)
        sb = self.logbox.verticalScrollBar()
        sb.valueChanged.connect(self._on_log_scroll)
        self._log_pending = 0
        outer.addWidget(logcard, 1)
        return page

    def _build_rules_tab(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 12, 0, 0)
        outer.setSpacing(8)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.ed_rule = QLineEdit()
        self.ed_rule.setPlaceholderText("搜索规则类型 / 内容 / 策略…")
        self.ed_rule.setClearButtonEnabled(True)
        self.ed_rule.textChanged.connect(self._filter_rules)
        bar.addWidget(self.ed_rule, 1)
        self.cb_rule_type = QComboBox()
        self.cb_rule_type.addItem("全部类型", "")
        self.cb_rule_type.currentIndexChanged.connect(lambda *_: self._filter_rules(self.ed_rule.text()))
        bar.addWidget(self.cb_rule_type)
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
        self.tbl_rules.setToolTip("单击某行打开详情抽屉，可复制完整规则或去连接里搜索")
        self.tbl_rules.cellClicked.connect(self._on_rule_clicked)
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
        self._rule_rows = []
        return page

    # ---------------- 仪表盘页 ----------------
    def _build_dash_page(self):
        """首页（v0.10 阶段 2）：状态驱动三态（运行中 / 已停止 / 启动失败）+ 指标、出口、订阅与最近事件。"""
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        page = QWidget()
        page.setObjectName("homePage")
        outer = QVBoxLayout(page)
        outer.setContentsMargins(24, 14, 24, 24)
        outer.setSpacing(14)

        self.home_guide = self._build_home_guide_widget()
        outer.addWidget(self.home_guide)

        top = Card(variant="hero")
        hero_top = QHBoxLayout()
        hero_top.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(4)
        self.home_title = QLabel("内核未运行")
        self.home_title.setObjectName("homeTitle")
        self.home_title.setProperty("state", "stopped")
        left.addWidget(self.home_title)
        self.home_sub = QLabel("")
        self.home_sub.setObjectName("homeSub")
        self.home_sub.setWordWrap(True)
        left.addWidget(self.home_sub)
        self.home_err = QLabel("")
        self.home_err.setObjectName("homeErr")
        self.home_err.setWordWrap(True)
        self.home_err.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.home_err.setVisible(False)
        left.addWidget(self.home_err)
        hero_top.addLayout(left, 1)

        btns = QHBoxLayout()
        btns.setSpacing(8)
        self.btn_dash_toggle = QPushButton("启动并连接")
        self.btn_dash_toggle.setObjectName("primary")
        self.btn_dash_toggle.setFixedHeight(32)
        self.btn_dash_toggle.setMinimumWidth(96)
        self.btn_dash_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_dash_toggle.setToolTip("启动 / 断开内核（等同顶栏主操作）")
        self.btn_dash_toggle.clicked.connect(self._toggle_core)
        btns.addWidget(self.btn_dash_toggle)
        self.btn_home_retry = QPushButton("重试")
        self.btn_home_retry.setObjectName("ghost")
        self.btn_home_retry.setFixedHeight(32)
        self.btn_home_retry.setCursor(Qt.PointingHandCursor)
        self.btn_home_retry.clicked.connect(self._start_core)
        self.btn_home_retry.setVisible(False)
        btns.addWidget(self.btn_home_retry)
        self.btn_home_secondary = QPushButton("打开订阅")
        self.btn_home_secondary.setObjectName("ghost")
        self.btn_home_secondary.setFixedHeight(32)
        self.btn_home_secondary.setCursor(Qt.PointingHandCursor)
        self.btn_home_secondary.clicked.connect(self._home_secondary_clicked)
        btns.addWidget(self.btn_home_secondary)
        hero_top.addLayout(btns)
        top.layout_.addLayout(hero_top)

        mrow = QHBoxLayout()
        self.lab_d_dn = self._metric(mrow, "下行", "0 B/s")
        self.lab_d_up = self._metric(mrow, "上行", "0 B/s")
        self.lab_d_conn = self._metric(mrow, "活跃连接", "0")
        self.lab_d_total = self._metric(mrow, "本次累计", "↓0 B ↑0 B")
        mrow.addStretch(1)
        top.layout_.addLayout(mrow)

        irow = QHBoxLayout()
        irow.setSpacing(16)
        lexit = QVBoxLayout()
        lexit.setSpacing(2)
        erow = QHBoxLayout()
        erow.setSpacing(6)
        lab_exit_t = QLabel("当前出口")
        lab_exit_t.setObjectName("sub")
        erow.addWidget(lab_exit_t)
        self.btn_home_exit = QPushButton("切换")
        self.btn_home_exit.setObjectName("ghost")
        self.btn_home_exit.setCursor(Qt.PointingHandCursor)
        self.btn_home_exit.setToolTip("打开出口快切（同顶栏出口 chip）")
        self.btn_home_exit.clicked.connect(
            lambda: self._toggle_popover("exit", getattr(self, "btn_exit_chip", self.btn_home_exit)))
        erow.addWidget(self.btn_home_exit)
        erow.addStretch(1)
        lexit.addLayout(erow)
        self.lab_d_exit = QLabel("—")
        self.lab_d_exit.setWordWrap(True)
        self.lab_d_exit.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lexit.addWidget(self.lab_d_exit)
        irow.addLayout(lexit, 3)

        lcore = QVBoxLayout()
        lcore.setSpacing(2)
        lab_core_t = QLabel("内核")
        lab_core_t.setObjectName("sub")
        lcore.addWidget(lab_core_t)
        self.lab_d_core = QLabel("未运行")
        self.lab_d_core.setWordWrap(True)
        lcore.addWidget(self.lab_d_core)
        irow.addLayout(lcore, 2)
        top.layout_.addLayout(irow)
        outer.addWidget(top)

        gcard = Card()
        ghead = QHBoxLayout()
        gtitle = QLabel("实时速率 · 近 60 秒")
        gtitle.setObjectName("sec")
        ghead.addWidget(gtitle)
        ghead.addStretch(1)
        self.lab_home_graph_hint = QLabel("")
        self.lab_home_graph_hint.setObjectName("sub")
        ghead.addWidget(self.lab_home_graph_hint)
        gcard.layout_.addLayout(ghead)
        self.graph_dash = RateGraph()
        self.graph_dash.setMinimumHeight(150)
        self.graph_dash.setMaximumHeight(190)
        self.graph_dash.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        gcard.layout_.addWidget(self.graph_dash)
        outer.addWidget(gcard)

        lower = QHBoxLayout()
        lower.setSpacing(14)
        scard = Card()
        scard.section("订阅流量")
        srow = QHBoxLayout()
        self.pb_dash = QProgressBar()
        self.pb_dash.setRange(0, 1000)
        self.pb_dash.setTextVisible(False)
        srow.addWidget(self.pb_dash, 1)
        scard.layout_.addLayout(srow)
        self.lab_d_sub = QLabel("—")
        self.lab_d_sub.setObjectName("sub")
        self.lab_d_sub.setWordWrap(True)
        scard.layout_.addWidget(self.lab_d_sub)
        self.home_attn_wrap = QWidget()
        self.home_attn_wrap.setObjectName("popupBody")
        al = QVBoxLayout(self.home_attn_wrap)
        al.setContentsMargins(0, 6, 0, 0)
        al.setSpacing(4)
        self.home_attn_title = QLabel("需要关注")
        self.home_attn_title.setObjectName("sec")
        al.addWidget(self.home_attn_title)
        self.home_attn_box = QLabel("")
        self.home_attn_box.setObjectName("homeAttn")
        self.home_attn_box.setWordWrap(True)
        al.addWidget(self.home_attn_box)
        self.home_attn_wrap.setVisible(False)
        scard.layout_.addWidget(self.home_attn_wrap)
        btn_manage_sub = QPushButton("管理订阅")
        btn_manage_sub.setObjectName("ghost")
        btn_manage_sub.setCursor(Qt.PointingHandCursor)
        btn_manage_sub.clicked.connect(lambda: self._goto_page(self.PAGE_SUBS))
        scard.layout_.addWidget(btn_manage_sub, 0, Qt.AlignLeft)
        scard.layout_.addStretch(1)
        lower.addWidget(scard, 1)

        ecard = Card()
        ecard.section("最近事件")
        self.home_events_box = QWidget()
        self.home_events_box.setObjectName("popupBody")
        self._home_events_lay = QVBoxLayout(self.home_events_box)
        self._home_events_lay.setContentsMargins(0, 0, 0, 0)
        self._home_events_lay.setSpacing(6)
        ecard.layout_.addWidget(self.home_events_box, 1)
        ecard.layout_.addStretch(1)
        lower.addWidget(ecard, 1)
        outer.addLayout(lower)
        outer.addStretch(1)

        scroll.setWidget(page)
        self.page_home_inner = page
        return scroll

    def _build_home_guide_widget(self):
        g = QFrame()
        g.setObjectName("guideCard")
        gl = QVBoxLayout(g)
        gl.setContentsMargins(18, 14, 18, 14)
        gl.setSpacing(8)
        title = QLabel("欢迎使用 PigHoush Fly")
        title.setObjectName("guideTitle")
        gl.addWidget(title)
        sub = QLabel("按进程放行 · 订阅规则分流 · 实时连接排查。三步就能开始，已经配置过的用户可以点「稍后再说」。")
        sub.setObjectName("guideStep")
        sub.setWordWrap(True)
        gl.addWidget(sub)

        # 第 1 步：添加订阅
        s1t = QLabel("① 添加订阅")
        s1t.setObjectName("guideStepTitle")
        gl.addWidget(s1t)
        r1 = QHBoxLayout()
        r1.setSpacing(6)
        self.guide_url = QLineEdit()
        self.guide_url.setPlaceholderText("粘贴订阅链接（Clash / mihomo 格式）…")
        r1.addWidget(self.guide_url, 1)
        btn_clip = QPushButton("读取剪贴板")
        btn_clip.setObjectName("ghost")
        btn_clip.clicked.connect(self._guide_use_clipboard)
        r1.addWidget(btn_clip)
        btn_imp = QPushButton("导入并保存")
        btn_imp.setObjectName("primary")
        btn_imp.clicked.connect(self._guide_import_url)
        r1.addWidget(btn_imp)
        gl.addLayout(r1)
        self.lab_guide_sub = QLabel("尚未添加订阅")
        self.lab_guide_sub.setObjectName("guideStep")
        self.lab_guide_sub.setWordWrap(True)
        gl.addWidget(self.lab_guide_sub)

        # 第 2 步：启动方式
        s2t = QLabel("② 选择启动方式")
        s2t.setObjectName("guideStepTitle")
        gl.addWidget(s2t)
        r2 = QHBoxLayout()
        r2.setSpacing(6)
        self.guide_mode_proxy = QPushButton("仅系统代理（不需要管理员）")
        self.guide_mode_proxy.setObjectName("ghost")
        self.guide_mode_proxy.setCheckable(True)
        self.guide_mode_proxy.clicked.connect(lambda: self._guide_choose_mode(False))
        r2.addWidget(self.guide_mode_proxy)
        self.guide_mode_tun = QPushButton("TUN 按进程放行（需管理员）")
        self.guide_mode_tun.setObjectName("ghost")
        self.guide_mode_tun.setCheckable(True)
        self.guide_mode_tun.clicked.connect(lambda: self._guide_choose_mode(True))
        r2.addWidget(self.guide_mode_tun)
        r2.addStretch(1)
        gl.addLayout(r2)
        mode_tip = QLabel("TUN 才能拿到进程名，让白名单和进程规则真正生效；勾选后需要重启内核，Windows 还要以管理员身份运行。")
        mode_tip.setObjectName("guideStep")
        mode_tip.setWordWrap(True)
        gl.addWidget(mode_tip)

        # 第 3 步：启动
        s3t = QLabel("③ 启动内核")
        s3t.setObjectName("guideStepTitle")
        gl.addWidget(s3t)
        r3 = QHBoxLayout()
        r3.setSpacing(6)
        self.btn_guide_start = QPushButton("启动并连接")
        self.btn_guide_start.setObjectName("primary")
        self.btn_guide_start.clicked.connect(self._guide_start)
        r3.addWidget(self.btn_guide_start)
        btn_later = QPushButton("稍后再说")
        btn_later.setObjectName("ghost")
        btn_later.clicked.connect(self._guide_dismiss)
        r3.addWidget(btn_later)
        r3.addStretch(1)
        gl.addLayout(r3)
        self.lab_guide_state = QLabel("")
        self.lab_guide_state.setObjectName("guideStep")
        self.lab_guide_state.setWordWrap(True)
        gl.addWidget(self.lab_guide_state)
        g.setVisible(False)
        return g

    def _guide_use_clipboard(self):
        txt = QApplication.clipboard().text().strip()
        if txt:
            self.guide_url.setText(txt)
            self.lab_guide_sub.setText("已从剪贴板填入地址，点「导入并保存」开始下载")
        else:
            self.lab_guide_sub.setText("剪贴板是空的：先复制订阅链接")

    def _guide_import_url(self):
        url = self.guide_url.text().strip()
        if not subs.looks_like_url(url):
            self.lab_guide_sub.setText("地址要以 http:// 或 https:// 开头（要 Clash / mihomo 格式订阅）")
            return
        if self._manual_busy or getattr(self, "_auto_upd_busy", False):
            self.lab_guide_sub.setText("已经有一个订阅下载在进行，稍等它结束")
            return
        self._guide_added_session = True
        self.lab_guide_sub.setText("正在下载订阅…（后台进行，不会卡住界面）")
        self.cfg["subscription_label"] = self.cfg.get("subscription_label") or ""
        C.save(self.cfg)
        self._import_subscription(url_override=url)

    def _guide_choose_mode(self, tun: bool):
        if hasattr(self, "cb_tun"):
            self.cb_tun.blockSignals(True)
            self.cb_tun.setChecked(bool(tun))
            self.cb_tun.blockSignals(False)
        self.cfg["tun"] = bool(tun)
        C.save(self.cfg)
        self.log("启动方式：" + ("TUN 按进程放行（需管理员，重启内核生效）" if tun else "仅系统代理"))
        if hasattr(self, "lab_guide_state"):
            self.lab_guide_state.setText(
                "已选 TUN：点「启动并连接」后如果失败，多为未以管理员运行，可看日志或改用仅系统代理。"
                if tun else "已选仅系统代理：不需要管理员，但拿不到进程名，白名单按进程放行不会生效。")
        self._sync_home_guide()

    def _guide_dismiss(self):
        self._guide_dismissed = True
        self._guide_force = False
        self._guide_added_session = False
        if hasattr(self, "home_guide"):
            self.home_guide.setVisible(False)
        self._update_home_attention()

    def _guide_start(self):
        if getattr(self, "_core_busy", False):
            return
        if self.core.is_running():
            self._guide_dismiss()
            return
        if hasattr(self, "lab_guide_state"):
            self.lab_guide_state.setText("正在启动内核…")
        self._start_core()
        QTimer.singleShot(600, self._sync_home_guide)

    def _sync_home_guide(self):
        g = getattr(self, "home_guide", None)
        if g is None:
            return
        m = subs.meta(self.root, self.cfg)
        has_sub = bool(m.get("exists"))
        # 默认白名单自带两条示例进程，不能算「已配置」；有订阅源/订阅文件才算
        configured = has_sub or bool(str(self.cfg.get("subscription_url") or ""))
        force = bool(getattr(self, "_guide_force", False))
        added = bool(getattr(self, "_guide_added_session", False))
        running = bool(self.core and self.core.is_running())
        show = (not bool(getattr(self, "_guide_dismissed", False))) and (
            force or (not running and (not configured or added)))
        if not show:
            g.setVisible(False)
            if running and not force:
                self._guide_force = False
                self._guide_added_session = False
            return
        g.setVisible(True)
        if has_sub:
            self.lab_guide_sub.setText(
                f"已就绪：节点 {m.get('proxies', 0)} 个 · 策略组 {m.get('groups', 0)} 个；可以直接点下一步启动。")
        else:
            self.lab_guide_sub.setText(
                "尚未添加订阅：粘贴地址后点「导入并保存」，也可以点「稍后再说」直接进入空状态。")
        tun = bool(self.cfg.get("tun"))
        self.guide_mode_proxy.setChecked(not tun)
        self.guide_mode_tun.setChecked(tun)
        busy = bool(getattr(self, "_core_busy", False))
        self.btn_guide_start.setEnabled(not busy)
        self.btn_guide_start.setText(("启动中…" if busy else "启动并连接") if not running else "正在运行")

    def _home_secondary_clicked(self):
        if self.core.is_running():
            self._reload()
        elif self._core_failed and not self._core_busy:
            self._goto_log()
        else:
            self._goto_page(self.PAGE_SUBS)

    def _sync_home(self):
        if not hasattr(self, "home_title"):
            return
        running = self.core.is_running()
        busy = self._core_busy
        failed = (not running) and (not busy) and bool(self._core_failed)
        state = "busy" if busy else ("running" if running else ("failed" if failed else "stopped"))
        if busy:
            title = self._core_busy_text()
            sub = "正在处理后端操作，可以继续浏览其它页面"
        elif running:
            title = "正在运行"
            mode = MODE_LABEL.get(str(self._mode_now or ""), str(self._mode_now or "规则"))
            node = self._current_node or "查询中…"
            up = ""
            if self._run_start:
                sec = max(0, int(time.time() - self._run_start))
                h, m = sec // 3600, (sec % 3600) // 60
                up = f" · 已运行 {h}h{m:02d}m" if h else f" · 已运行 {m}m{sec % 60:02d}s"
            sub = f"当前出口 {node} · {mode}模式{up}"
        elif failed:
            title = "启动失败"
            sub = "内核没有起来。看下面原因处理，或直接重试；详细过程已写进运行日志"
        else:
            title = "内核未运行"
            sub = f"启动后按白名单分流，当前代理端口 127.0.0.1:{self.cfg.get('port', 7899)}"
        if getattr(self, "_home_state", None) != state:
            self._home_state = state
            self.home_title.setText(title)
            self.home_title.setProperty("state", state)
            _repolish(self.home_title)
        else:
            self.home_title.setText(title)
        self.home_sub.setText(sub)
        self.home_err.setVisible(failed)
        if failed:
            self.home_err.setText("原因：" + str(self._core_failed))
        # 主按钮
        if busy:
            btext, bname, enabled = self._core_busy_text(), "primary", False
        elif running:
            btext, bname, enabled = "断开", "danger", True
        else:
            btext, bname, enabled = "启动并连接", "primary", True
        self.btn_dash_toggle.setText(btext)
        if self.btn_dash_toggle.objectName() != bname:
            self.btn_dash_toggle.setObjectName(bname)
            self.btn_dash_toggle.setStyleSheet("")
            _repolish(self.btn_dash_toggle)
        self.btn_dash_toggle.setEnabled(enabled)
        self.btn_home_retry.setVisible(failed)
        self.btn_home_secondary.setText("重载配置" if running else ("查看日志" if failed else "打开订阅"))
        self.btn_home_exit.setEnabled(running)
        if not running:
            self.lab_d_exit.setText("—")
        elif self._current_node and self.lab_d_exit.text() in ("—", "内核未运行", ""):
            self.lab_d_exit.setText(self._current_node)
        if failed:
            self.lab_d_core.setText("启动失败")
        self.lab_home_graph_hint.setText(
            "实时 · 每 2 秒更新" if running else "内核运行后开始绘图")
        self._update_exit_chip_text()
        self._sync_home_guide()
        self._update_home_attention()

    def _update_home_attention(self):
        if not hasattr(self, "home_attn_wrap"):
            return
        items = []
        running = self.core.is_running()
        if self._core_failed and not running:
            items.append("上次启动失败：" + str(self._core_failed)[:120])
        if self._sub_notice_text:
            items.append(self._sub_notice_text)
        if self._reload_pending:
            items.append("订阅已更新但内核还在用旧配置，点「重载配置」生效")
        if running and (not bool(self.cfg.get("tun"))) and (self.cfg.get("whitelist") or []):
            items.append("TUN 未开启：进程白名单不会生效（到「设置 → 网络与代理」开启 TUN 并重启内核）")
        if running and self._update_info:
            items.append(f"发现新版本 v{self._update_info.get('version')}（去「设置 → 更新与关于」立即更新）")
        shown = bool(items)
        self.home_attn_wrap.setVisible(shown)
        if shown:
            self.home_attn_box.setText("\n".join("· " + x for x in items))

    def _render_home_events(self):
        lay = getattr(self, "_home_events_lay", None)
        if lay is None:
            return
        while lay.count():
            it = lay.takeAt(0)
            w0 = it.widget()
            if w0 is not None:
                w0.hide()
                w0.setParent(None)
                w0.deleteLater()
        evs = list(getattr(self, "_events", []))[-5:]
        if not evs:
            lab = QLabel("暂无活动")
            lab.setObjectName("homeEvent")
            lay.addWidget(lab)
            lab.show()
            return
        for ev in reversed(evs):
            row = QWidget()
            row.setObjectName("popupBody")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(8)
            tm = QLabel(time.strftime("%H:%M:%S", time.localtime(float(ev.get("ts") or 0))))
            tm.setObjectName("homeEventTime")
            rl.addWidget(tm, 0, Qt.AlignTop)
            tx = QLabel(str(ev.get("text") or ""))
            tx.setObjectName("homeEvent")
            tx.setWordWrap(True)
            rl.addWidget(tx, 1)
            lay.addWidget(row)
            row.show()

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
        if self._tray_panel is not None:
            self._tray_panel.push_rate(up_bps, down_bps)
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
            self.lab_d_core.setText("启动失败" if self._core_failed else "未运行")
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
        outer.setContentsMargins(24, 14, 24, 24)
        outer.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addStretch(1)
        self.btn_sub_add = QPushButton("＋ 添加订阅")
        self.btn_sub_add.setObjectName("primary")
        self.btn_sub_add.setCursor(Qt.PointingHandCursor)
        self.btn_sub_add.clicked.connect(self._open_sub_add_drawer)
        head.addWidget(self.btn_sub_add)
        outer.addLayout(head)

        # 兼容旧代码的隐藏控件（旧输入框与导入按钮）
        self.ed_url = QLineEdit(page)
        self.ed_url.setVisible(False)
        self.ed_url.textEdited.connect(self._on_url_typed)
        self.btn_import = QPushButton(page)
        self.btn_import.setVisible(False)
        self.btn_paste = QPushButton(page)
        self.btn_paste.setVisible(False)

        # 无订阅空状态
        self.sub_empty = QFrame()
        self.sub_empty.setObjectName("emptyCard")
        el = QVBoxLayout(self.sub_empty)
        el.setContentsMargins(24, 26, 24, 26)
        el.setSpacing(8)
        et = QLabel("还没有订阅")
        et.setObjectName("emptyTitle")
        el.addWidget(et, 0, Qt.AlignHCenter)
        ed = QLabel("粘贴机场给的 Clash / mihomo 订阅链接，导入后就能选节点、启动内核。")
        ed.setObjectName("emptyText")
        ed.setWordWrap(True)
        ed.setAlignment(Qt.AlignCenter)
        el.addWidget(ed)
        erow = QHBoxLayout()
        erow.addStretch(1)
        btn_empty_add = QPushButton("添加订阅")
        btn_empty_add.setObjectName("primary")
        btn_empty_add.setCursor(Qt.PointingHandCursor)
        btn_empty_add.clicked.connect(self._open_sub_add_drawer)
        erow.addWidget(btn_empty_add)
        btn_empty_proxy = QPushButton("先看看本地代理")
        btn_empty_proxy.setObjectName("ghost")
        btn_empty_proxy.setCursor(Qt.PointingHandCursor)
        btn_empty_proxy.clicked.connect(lambda: self._goto_setting("ports"))
        erow.addWidget(btn_empty_proxy)
        erow.addStretch(1)
        el.addLayout(erow)
        outer.addWidget(self.sub_empty)

        # 订阅卡片
        self.sub_card = Card()
        crow = QHBoxLayout()
        self.lab_sub = QLabel("当前订阅")
        self.lab_sub.setObjectName("subCardTitle")
        crow.addWidget(self.lab_sub)
        self.lab_sub_state = QLabel("")
        self.lab_sub_state.setObjectName("chipGreen")
        self.lab_sub_state.setVisible(False)
        crow.addWidget(self.lab_sub_state)
        crow.addStretch(1)
        self.btn_sub_edit = QPushButton("编辑")
        self.btn_sub_edit.setObjectName("ghost")
        self.btn_sub_edit.setCursor(Qt.PointingHandCursor)
        self.btn_sub_edit.clicked.connect(self._open_sub_edit_drawer)
        crow.addWidget(self.btn_sub_edit)
        self.btn_sub_delete = QPushButton("删除")
        self.btn_sub_delete.setObjectName("ghost")
        self.btn_sub_delete.setProperty("danger", True)
        self.btn_sub_delete.setCursor(Qt.PointingHandCursor)
        self.btn_sub_delete.clicked.connect(self._delete_subscription)
        crow.addWidget(self.btn_sub_delete)
        self.sub_card.layout_.addLayout(crow)

        urow = QHBoxLayout()
        urow.setSpacing(6)
        self.lab_sub_url = QLabel("—")
        self.lab_sub_url.setObjectName("subUrl")
        self.lab_sub_url.setTextInteractionFlags(Qt.TextSelectableByMouse)
        urow.addWidget(self.lab_sub_url, 1)
        self.btn_sub_copy = QPushButton("复制")
        self.btn_sub_copy.setObjectName("ghost")
        self.btn_sub_copy.setToolTip("复制完整订阅地址")
        self.btn_sub_copy.clicked.connect(self._copy_url)
        urow.addWidget(self.btn_sub_copy)
        self.btn_sub_reveal = QPushButton("显示")
        self.btn_sub_reveal.setObjectName("ghost")
        self.btn_sub_reveal.setCheckable(True)
        self.btn_sub_reveal.setToolTip("在卡片上显示 / 隐藏完整地址（含 token）")
        self.btn_sub_reveal.toggled.connect(self._toggle_sub_url_reveal)
        urow.addWidget(self.btn_sub_reveal)
        self.sub_card.layout_.addLayout(urow)

        self.lab_sub_meta = QLabel("")
        self.lab_sub_meta.setObjectName("sub")
        self.lab_sub_meta.setWordWrap(True)
        self.sub_card.layout_.addWidget(self.lab_sub_meta)

        self.pb_traffic = QProgressBar()
        self.pb_traffic.setRange(0, 1000)
        self.pb_traffic.setValue(0)
        self.pb_traffic.setFormat("机场未返回流量信息")
        self.sub_card.layout_.addWidget(self.pb_traffic)
        self.lab_traffic = QLabel("")
        self.lab_traffic.setObjectName("sub")
        self.lab_traffic.setWordWrap(True)
        self.lab_traffic.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.sub_card.layout_.addWidget(self.lab_traffic)

        self.sub_err_row = QWidget()
        sel = QHBoxLayout(self.sub_err_row)
        sel.setContentsMargins(0, 0, 0, 0)
        sel.setSpacing(6)
        self.lab_sub_err = QLabel("")
        self.lab_sub_err.setObjectName("subErr")
        self.lab_sub_err.setWordWrap(True)
        sel.addWidget(self.lab_sub_err, 1)
        self.btn_sub_retry = QPushButton("重试")
        self.btn_sub_retry.setObjectName("ghost")
        self.btn_sub_retry.clicked.connect(self._update_subscription)
        sel.addWidget(self.btn_sub_retry)
        btn_sub_err_log = QPushButton("查看日志")
        btn_sub_err_log.setObjectName("ghost")
        btn_sub_err_log.clicked.connect(self._goto_log)
        sel.addWidget(btn_sub_err_log)
        self.sub_err_row.setVisible(False)
        self.sub_card.layout_.addWidget(self.sub_err_row)

        credit = QLabel("导入后订阅落盘到 profiles\\subscription.yaml（旧文件自动存 .bak-时间戳）；要让内核用上新订阅，点「重载配置」。")
        credit.setObjectName("sub")
        credit.setWordWrap(True)
        self.sub_card.layout_.addWidget(credit)

        foot = QHBoxLayout()
        foot.setSpacing(6)
        auto_lab = QLabel("自动更新")
        auto_lab.setObjectName("sub")
        foot.addWidget(auto_lab)
        self.cb_autoupd = QCheckBox("开启")
        self.cb_autoupd.setChecked(int(self.cfg.get("auto_update_hours") or 0) > 0)
        self.cb_autoupd.setToolTip("启动后检查一次，之后到点自动拉一次；失败只写日志，不弹窗")
        self.cb_autoupd.stateChanged.connect(self._save_auto_update)
        foot.addWidget(self.cb_autoupd)
        self.cb_upd_hours = QComboBox()
        for h in (6, 12, 24, 48):
            self.cb_upd_hours.addItem(f"每 {h} 小时", h)
        _hours = int(self.cfg.get("auto_update_hours") or 0)
        _hi = self.cb_upd_hours.findData(_hours if _hours > 0 else 12)
        self.cb_upd_hours.setCurrentIndex(_hi if _hi >= 0 else 1)
        self.cb_upd_hours.activated.connect(self._save_auto_update)
        foot.addWidget(self.cb_upd_hours)
        foot.addStretch(1)
        self.lab_upd = QLabel("")
        self.lab_upd.setObjectName("sub")
        foot.addWidget(self.lab_upd)
        self.btn_update = QPushButton("更新订阅")
        self.btn_update.setObjectName("primary")
        self.btn_update.setCursor(Qt.PointingHandCursor)
        self.btn_update.setToolTip("立即按当前地址拉取最新订阅（后台进行，不冻结界面）")
        self.btn_update.clicked.connect(self._update_subscription)
        foot.addWidget(self.btn_update)
        self.sub_card.layout_.addLayout(foot)
        outer.addWidget(self.sub_card)
        outer.addStretch(1)
        self._sub_url_shown = False
        self.page_subs_inner = page
        return page

    def _sub_form_widget(self, name_val: str, url_val: str, save_text: str,
                          on_save, on_save_update=None, show_import_file: bool = False):
        w = QWidget()
        w.setObjectName("drawerBody")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(8)
        l1 = QLabel("名称")
        l1.setObjectName("sub")
        lay.addWidget(l1)
        ed_name = QLineEdit(name_val)
        ed_name.setPlaceholderText("给这份订阅起个名字（可选）")
        lay.addWidget(ed_name)
        l2 = QLabel("订阅地址")
        l2.setObjectName("sub")
        lay.addWidget(l2)
        ed_link = QLineEdit(url_val)
        ed_link.setPlaceholderText("https://…/subscribe?token=…  （Clash / mihomo 格式）")
        lay.addWidget(ed_link)
        brow = QHBoxLayout()
        brow.setSpacing(6)
        btn_paste = QPushButton("从剪贴板读取")
        btn_paste.setObjectName("ghost")
        def _paste():
            txt = QApplication.clipboard().text().strip()
            if txt:
                ed_link.setText(txt)
            else:
                err.setText("剪贴板是空的")
        btn_paste.clicked.connect(_paste)
        brow.addWidget(btn_paste)
        if show_import_file:
            btn_file = QPushButton("从本地文件导入")
            btn_file.setObjectName("ghost")
            def _file():
                self._close_drawer()
                self._import_file()
            btn_file.clicked.connect(_file)
            brow.addWidget(btn_file)
        brow.addStretch(1)
        lay.addLayout(brow)
        err = QLabel("")
        err.setObjectName("subErr")
        err.setWordWrap(True)
        lay.addWidget(err)
        lay.addStretch(1)
        btns = QHBoxLayout()
        btns.addStretch(1)
        btn_cancel = QPushButton("取消")
        btn_cancel.setObjectName("ghost")
        btn_cancel.clicked.connect(self._close_drawer)
        btns.addWidget(btn_cancel)
        if on_save_update is not None:
            btn_su = QPushButton("保存并更新")
            btn_su.setObjectName("primary")
            def _do_su():
                link = ed_link.text().strip()
                name = ed_name.text().strip()
                if link and not subs.looks_like_url(link):
                    err.setText("地址要以 http:// 或 https:// 开头")
                    return
                if on_save_update(name, link):
                    self._close_drawer()
            btn_su.clicked.connect(_do_su)
            btns.addWidget(btn_su)
        btn_s = QPushButton(save_text)
        btn_s.setObjectName("primary" if on_save_update is None else "ghost")
        def _do_s():
            link = ed_link.text().strip()
            name = ed_name.text().strip()
            if link and not subs.looks_like_url(link):
                err.setText("地址要以 http:// 或 https:// 开头")
                return
            if on_save(name, link):
                self._close_drawer()
        btn_s.clicked.connect(_do_s)
        btns.addWidget(btn_s)
        lay.addLayout(btns)
        return w

    def _open_sub_add_drawer(self):
        def _save(name, link):
            if not link:
                return False
            self.cfg["subscription_label"] = name
            C.save(self.cfg)
            self._import_subscription(url_override=link)
            return True
        w = self._sub_form_widget("", "", "导入并保存", _save, on_save_update=None, show_import_file=True)
        # 添加抽屉：只有一个主动作按钮，去掉重复的「导入并保存」旁路
        self.drawer.open_drawer("添加订阅", w)

    def _open_sub_edit_drawer(self):
        url = str(self.cfg.get("subscription_url") or "")
        name = str(self.cfg.get("subscription_label") or "")
        def _save_only(new_name, new_link):
            self.cfg["subscription_label"] = new_name
            if new_link:
                self.cfg["subscription_url"] = new_link
            C.save(self.cfg)
            self._sync_sub_label()
            self._toast("订阅信息已保存", "success")
            self._event("已编辑订阅信息")
            return True
        def _save_update(new_name, new_link):
            self.cfg["subscription_label"] = new_name
            if new_link:
                self.cfg["subscription_url"] = new_link
            C.save(self.cfg)
            self._sync_sub_label()
            if new_link:
                self._import_subscription(url_override=new_link)
                return True
            return _save_only(new_name, new_link)
        w = self._sub_form_widget(name, url, "仅保存", _save_only, on_save_update=_save_update)
        self.drawer.open_drawer("编辑订阅", w)

    def _toggle_sub_url_reveal(self, checked: bool):
        self._sub_url_shown = bool(checked)
        if hasattr(self, "btn_sub_reveal"):
            self.btn_sub_reveal.setText("隐藏" if checked else "显示")
        self._sync_sub_label()

    def _delete_subscription(self):
        if not subs.meta(self.root, self.cfg).get("exists") and not str(self.cfg.get("subscription_url") or ""):
            return
        ans = QMessageBox.question(
            self, "删除订阅",
            "删除当前订阅？\n\n只删除订阅地址与本地订阅文件（旧文件会改名保留 .bak-deleted 备份），"
            "不会修改系统代理、TUN、白名单或开机自启设置。")
        if ans != QMessageBox.Yes:
            return
        self.cfg["subscription_url"] = ""
        self.cfg["subscription_label"] = ""
        C.save(self.cfg)
        try:
            for fn in (subs.meta(self.root, self.cfg).get("path"),):
                pass
            prof = self.root / "profiles" / "subscription.yaml"
            if prof.exists():
                bak = prof.with_name(f"subscription.yaml.bak-deleted-{time.strftime('%Y%m%d-%H%M%S')}")
                prof.replace(bak)
            mp = subs.meta_path(self.root, self.cfg)
            if mp.exists():
                mp.unlink()
        except Exception as e:
            self.log(f"[ERR] 删除订阅文件失败: {e}")
        self._sync_sub_label()
        self._load_nodes()
        self._toast("订阅已删除（本地文件已改名备份）", "success")
        self._event("已删除订阅")

    def _sync_sub_busy(self):
        busy = bool(getattr(self, "_manual_busy", False))
        btn = getattr(self, "btn_update", None)
        if btn is not None:
            btn.setEnabled(not busy)
            btn.setText("更新中…" if busy else "更新订阅")
        if hasattr(self, "lab_upd") and busy:
            self.lab_upd.setText("更新中…")
        if hasattr(self, "btn_sub_add"):
            self.btn_sub_add.setEnabled(True)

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
            self._sub_notice_text = ""
            self.lab_notice.setText("")
            self.lab_notice.setVisible(False)
            self._update_home_attention()
            return
        text = " · ".join(msgs) + "，记得续费或换订阅"
        self._sub_notice_text = text
        self.lab_notice.setText(text)
        self.lab_notice.setVisible(True)
        self._update_home_attention()
        if not getattr(self, "_notice_shown", False):
            self._notice_shown = True
            if self._tray:
                self._tray.showMessage("PigHoush Fly", text, QSystemTrayIcon.Warning, 6000)
            self.log(text)

    def _sync_sub_label(self):
        self._check_sub_notice()
        m = subs.meta(self.root, self.cfg)
        ui = m.get("userinfo") or {}
        has_sub = bool(m.get("exists")) or bool(str(self.cfg.get("subscription_url") or ""))
        if hasattr(self, "sub_card"):
            self.sub_card.setVisible(has_sub)
            self.sub_empty.setVisible(not has_sub)
        if hasattr(self, "btn_sub_delete"):
            self.btn_sub_delete.setVisible(has_sub)
            self.btn_sub_edit.setVisible(has_sub)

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
            tone = "sub"
            if total > 0 and used / total >= 0.90:
                tone = "dangerText"
            elif total > 0 and used / total >= 0.75:
                tone = "warnText"
            exp = int(ui.get("expire") or 0)
            if exp > 0 and (exp - time.time()) / 86400 < 7:
                tone = "dangerText" if (exp - time.time()) < 0 else "warnText"
            if self.lab_traffic.objectName() != tone:
                self.lab_traffic.setObjectName(tone)
                _repolish(self.lab_traffic)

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

        if not has_sub:
            if hasattr(self, "lab_sub"):
                self.lab_sub.setText("当前订阅")
            return
        t = m.get("mtime")
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else "—"
        name = m.get("label") or "当前订阅"
        if hasattr(self, "lab_sub"):
            self.lab_sub.setText(name)
        url = str(m.get("url") or "")
        if hasattr(self, "lab_sub_url"):
            if not url:
                self.lab_sub_url.setText("（本地文件导入，无订阅地址）")
            elif getattr(self, "_sub_url_shown", False):
                self.lab_sub_url.setText(url)
            else:
                self.lab_sub_url.setText(self._mask_url(url))
        if hasattr(self, "lab_sub_meta"):
            if m.get("error"):
                self.lab_sub_meta.setText(
                    f"读取失败；上次成功更新：{when}（下方保留上次成功的数据）")
            else:
                self.lab_sub_meta.setText(
                    f"节点 {m.get('proxies', 0)} 个 · 策略组 {m.get('groups', 0)} 个 · "
                    f"规则 {m.get('rules', 0)} 条 · 上次更新：{when}")
        if hasattr(self, "lab_sub_state"):
            busy = bool(getattr(self, "_manual_busy", False))
            self.lab_sub_state.setVisible(busy or bool(m.get("error")))
            self.lab_sub_state.setText("更新中…" if busy else "读取异常")
        if hasattr(self, "sub_err_row"):
            err = m.get("error") or getattr(self, "_sub_last_err", "")
            self.sub_err_row.setVisible(bool(err))
            if err and hasattr(self, "lab_sub_err"):
                self.lab_sub_err.setText(f"错误：{err}（保留上次成功数据，更新于 {when}）")
        if hasattr(self, "ed_url") and url:
            self._url_masked = True
            self.ed_url.setText(self._mask_url(url))
        self._sync_home_guide()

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
        self._toast("订阅地址已复制到剪贴板", "success")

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
        self._sub_last_err = ""
        for btn in (getattr(self, "btn_import", None), getattr(self, "btn_update", None)):
            if btn is not None:
                btn.setEnabled(False)
        self._sync_sub_busy()
        if hasattr(self, "lab_upd"):
            self.lab_upd.setText("更新中…")
        if hasattr(self, "lab_sub_state"):
            self.lab_sub_state.setVisible(True)
            self.lab_sub_state.setText("更新中…")
        self.log(f"开始下载订阅（后台）：{self._mask_url(url)}")
        self._activity_start("sub", "导入 / 更新订阅", self._mask_url(url))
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
        self._sync_sub_busy()
        if hasattr(self, "lab_upd"):
            self.lab_upd.setText("")
        url = self._manual_url or ""
        self._manual_url = ""
        if err or not got:
            msg = err or "没有拿到内容"
            self._sub_last_err = str(msg)
            self.log(f"[ERR] 下载失败：{msg}")
            self._activity_done("sub", False, f"订阅下载失败：{str(msg)[:80]}")
            self._toast(f"订阅下载失败：{str(msg)[:160]}", "error",
                        action="查看日志", callback=self._goto_log, sticky=True)
            self._sync_sub_label()
            return
        try:
            stats = subs.save(self.root, self.cfg, got["text"], url=url,
                              userinfo=got.get("userinfo"))
        except subs.SubsError as e:
            self.log(f"[ERR] {e}")
            self._activity_done("sub", False, f"订阅格式不对：{str(e)[:80]}")
            self._toast(f"订阅格式不对：{str(e)[:160]}", "error",
                        action="查看日志", callback=self._goto_log, sticky=True)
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
        self._sub_last_err = ""
        self._sync_sub_label()
        self._load_nodes()
        note = f"节点 {stats['proxies']} 个 / 组 {stats['groups']} 个"
        self._activity_done("sub", True, f"订阅已导入（{note}）")
        if self.core.is_running():
            self.log("新订阅已落盘；点「重载规则」让内核生效")
            self._toast(f"订阅已更新：{note}，内核还在用旧配置", "success",
                        action="重载配置", callback=self._reload, sticky=True)
        else:
            self._toast(f"订阅已更新：{note}", "success")

    def _update_subscription(self):
        url = str(self.cfg.get("subscription_url") or "")
        if not subs.looks_like_url(url):
            url = "" if self._url_masked else self.ed_url.text().strip()
        if not subs.looks_like_url(url):
            self._toast("没有订阅地址：先导入一次订阅，或把地址填进输入框", "warning")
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
        self._activity_start("autosub", "自动更新订阅")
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
            msg = err or "没有拿到内容"
            self.log(f"[ERR] 订阅自动更新失败：{msg}（10 分钟后再试）")
            self._activity_done("autosub", False, "订阅自动更新失败")
            self._toast(f"订阅自动更新失败：{str(msg)[:120]}（稍后重试）", "warning",
                        action="查看日志", callback=self._goto_log)
            return
        try:
            stats = subs.save(self.root, self.cfg, got["text"],
                              userinfo=got.get("userinfo"))
        except Exception as e:
            self.log(f"[ERR] 订阅自动更新落盘失败：{e}")
            self._activity_done("autosub", False, "订阅自动更新落盘失败")
            self._toast(f"订阅自动更新落盘失败：{str(e)[:120]}", "error",
                        action="查看日志", callback=self._goto_log, sticky=True)
            return
        self.log(f"订阅已自动更新：节点 {stats['proxies']} 个 / 组 {stats['groups']} 个")
        self._sync_sub_label()
        note = f"节点 {stats['proxies']} 个 / 组 {stats['groups']} 个"
        self._activity_done("autosub", True, f"订阅已自动更新（{note}）")
        if self.core.is_running():
            self._mark_reload_pending(note)
            self._toast("订阅已自动更新，可点「重载配置」生效", "info")
        else:
            self.log("自动更新只换了订阅文件；内核没跑，下次启动自然用新的")
            self._toast("订阅已自动更新", "success")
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
        self._update_home_attention()

    def _clear_reload_pending(self):
        self._reload_pending = False
        if hasattr(self, "lab_reload"):
            self.lab_reload.setVisible(False)
            self.lab_reload.setText("")
        self._update_home_attention()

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
        outer.setContentsMargins(24, 12, 24, 18)
        outer.setSpacing(8)

        sumcard = Card(variant="inset")
        srow = QHBoxLayout()
        srow.setSpacing(8)
        self.lab_conn_summary = QLabel("活跃连接 0")
        self.lab_conn_summary.setObjectName("connSummary")
        srow.addWidget(self.lab_conn_summary)
        self.lab_conn_paused = QLabel("实时刷新 · 每 1 秒")
        self.lab_conn_paused.setObjectName("connSummary")
        srow.addWidget(self.lab_conn_paused)
        srow.addStretch(1)
        self.btn_conn_refresh = QPushButton("刷新")
        self.btn_conn_refresh.setObjectName("ghost")
        self.btn_conn_refresh.setToolTip("立即刷新一次连接列表")
        self.btn_conn_refresh.clicked.connect(lambda: self.refresh_connections())
        srow.addWidget(self.btn_conn_refresh)
        self.btn_conn_pause = QPushButton("暂停刷新")
        self.btn_conn_pause.setObjectName("ghost")
        self.btn_conn_pause.setToolTip("暂停 / 继续每秒自动刷新（抽屉打开时会自动暂停）")
        self.btn_conn_pause.clicked.connect(self._toggle_conn_pause)
        srow.addWidget(self.btn_conn_pause)
        self.btn_conn_all = QPushButton("全部断开")
        self.btn_conn_all.setObjectName("ghost")
        self.btn_conn_all.setProperty("danger", True)
        self.btn_conn_all.setToolTip("危险：断开当前所有连接（正在用的会立刻重连）")
        self.btn_conn_all.clicked.connect(self._close_all_conns)
        srow.addWidget(self.btn_conn_all)
        sumcard.layout_.addLayout(srow)
        outer.addWidget(sumcard)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.cb_conn_view = QComboBox()
        self.cb_conn_view.addItem("明细", "list")
        self.cb_conn_view.addItem("按进程汇总", "proc")
        self.cb_conn_view.setVisible(False)
        self.cb_conn_view.activated.connect(lambda *_: self._fill_connections())
        segwrap = QFrame()
        segwrap.setObjectName("segWrap")
        segwrap.setFixedHeight(30)
        sl = QHBoxLayout(segwrap)
        sl.setContentsMargins(2, 2, 2, 2)
        sl.setSpacing(2)
        self._conn_view_btns = {}
        for text, key in (("明细", "list"), ("按进程汇总", "proc")):
            b = QPushButton(text)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setChecked(key == "list")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._set_conn_view_mode(k))
            sl.addWidget(b)
            self._conn_view_btns[key] = b
        bar.addWidget(segwrap)

        self.ed_conn = QLineEdit()
        self.ed_conn.setPlaceholderText("搜索目标主机 / 进程 / PID / 规则 / 链路…")
        self.ed_conn.setClearButtonEnabled(True)
        self.ed_conn.textChanged.connect(lambda *_: self._fill_connections())
        bar.addWidget(self.ed_conn, 1)

        self.cb_conn_auto = QCheckBox("自动刷新 1s")
        self.cb_conn_auto.setChecked(True)
        self.cb_conn_auto.setVisible(False)
        self.cb_conn_auto.toggled.connect(self._on_conn_auto_toggled)
        outer.addLayout(bar)

        self.conn_tun_hint = QFrame()
        self.conn_tun_hint.setObjectName("hintBar")
        hl = QHBoxLayout(self.conn_tun_hint)
        hl.setContentsMargins(10, 6, 10, 6)
        ht = QLabel("")
        ht.setObjectName("hintText")
        ht.setWordWrap(True)
        hl.addWidget(ht, 1)
        self.conn_tun_hint_lab = ht
        self.conn_tun_hint.setVisible(False)
        outer.addWidget(self.conn_tun_hint)

        self.tbl_conn = QTableWidget(0, 7)
        self.tbl_conn.setHorizontalHeaderLabels(["目标", "进程", "规则", "链路", "上传", "下载", "时长"])
        self.tbl_conn.verticalHeader().setVisible(False)
        self.tbl_conn.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_conn.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_conn.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_conn.setShowGrid(False)
        self.tbl_conn.setToolTip("单击某行打开右侧详情；行尾「断开」可单独断开这条连接")
        hc = self.tbl_conn.horizontalHeader()
        hc.setSectionResizeMode(0, QHeaderView.Stretch)
        hc.setMinimumSectionSize(48)
        for i, w in ((1, 104), (2, 116), (3, 140), (4, 78), (5, 78), (6, 64)):
            hc.setSectionResizeMode(i, QHeaderView.Fixed)
            hc.resizeSection(i, w)
        hc.setSortIndicatorShown(True)
        hc.sectionClicked.connect(self._sort_conn_table)
        self.tbl_conn.cellClicked.connect(self._on_conn_cell_clicked)
        outer.addWidget(self.tbl_conn, 1)

        self.lab_conn_page = QLabel("")
        self.lab_conn_page.setObjectName("sub")
        self.lab_conn_page.setWordWrap(True)
        outer.addWidget(self.lab_conn_page)
        self._conns = []
        self._drawer_conn_id = ""
        self._conn_auto_paused_by_drawer = False
        self._conn_last_refresh_ts = time.time()
        return page

    def _set_conn_view_mode(self, mode: str):
        if hasattr(self, "cb_conn_view"):
            idx = self.cb_conn_view.findData(mode)
            if idx >= 0:
                self.cb_conn_view.setCurrentIndex(idx)
        for key, b in getattr(self, "_conn_view_btns", {}).items():
            b.setChecked(key == mode)
        if hasattr(self, "drawer") and self.drawer.is_open() and getattr(self, "_drawer_conn_id", ""):
            self._close_drawer()
        self._fill_connections()

    def _toggle_conn_pause(self):
        if not hasattr(self, "cb_conn_auto"):
            return
        self.cb_conn_auto.setChecked(not self.cb_conn_auto.isChecked())
        self._sync_conn_pause_button()

    def _on_conn_auto_toggled(self, _on=False):
        self._conn_auto_paused_by_drawer = False
        self._sync_conn_pause_button()

    def _sync_conn_pause_button(self):
        auto = bool(getattr(self, "cb_conn_auto", None) and self.cb_conn_auto.isChecked())
        if hasattr(self, "btn_conn_pause"):
            self.btn_conn_pause.setText("暂停刷新" if auto else "继续刷新")
        if hasattr(self, "lab_conn_paused"):
            if auto:
                self.lab_conn_paused.setText("实时刷新 · 每 1 秒")
                self.lab_conn_paused.setObjectName("connSummary")
            else:
                age = max(0, int(time.time() - getattr(self, "_conn_last_refresh_ts", time.time())))
                self.lab_conn_paused.setText(f"已暂停 · {age} 秒前更新")
                self.lab_conn_paused.setObjectName("connPaused")
            _repolish(self.lab_conn_paused)

    def _on_conn_cell_clicked(self, row: int, col: int):
        if col == 7:
            return
        item = self.tbl_conn.item(row, 0)
        cid = item.data(Qt.UserRole) if item else ""
        if cid:
            self._open_conn_drawer(str(cid))

    def _conn_by_id(self, cid: str):
        for c in self._conns:
            if str(c.get("id") or "") == cid:
                return c
        return None

    def _open_conn_drawer(self, cid: str):
        if not hasattr(self, "drawer"):
            return
        if not getattr(self, "_drawer_conn_id", ""):
            self._drawer_node_name = ""
            was_auto = bool(self.cb_conn_auto.isChecked())
            self._conn_auto_before_drawer = was_auto
            if was_auto:
                self.cb_conn_auto.blockSignals(True)
                self.cb_conn_auto.setChecked(False)
                self.cb_conn_auto.blockSignals(False)
                self._conn_auto_paused_by_drawer = True
                self._sync_conn_pause_button()
        self._drawer_conn_id = str(cid)
        self._render_conn_drawer()
        self._position_overlays()
        self.toasts.set_right_inset(380)
        self.drawer.raise_()

    def _render_conn_drawer(self):
        cid = getattr(self, "_drawer_conn_id", "")
        if not cid:
            return
        c = self._conn_by_id(cid)
        theme = getattr(self, "theme", "dark")
        body = QWidget()
        body.setObjectName("drawerBody")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(16, 12, 16, 16)
        lay.setSpacing(8)

        def kv(k, v, mono=False):
            row = QFrame()
            row.setObjectName("popupCard")
            rl = QVBoxLayout(row)
            rl.setContentsMargins(10, 8, 10, 8)
            rl.setSpacing(2)
            kl = QLabel(k)
            kl.setObjectName("popoverKey")
            rl.addWidget(kl)
            vl = QLabel(str(v))
            vl.setObjectName("popoverVal")
            vl.setWordWrap(True)
            vl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            rl.addWidget(vl)
            lay.addWidget(row)
            return vl

        if c is None:
            t = QLabel("这条连接已结束")
            t.setObjectName("emptyTitle")
            lay.addWidget(t)
            tip = QLabel("连接在刷新间隙断开或已重连，列表里已没有同一个 ID。")
            tip.setObjectName("emptyText")
            tip.setWordWrap(True)
            lay.addWidget(tip)
            lay.addStretch(1)
            self.drawer.open_drawer("连接详情", body)
            return

        m = c.get("metadata") or {}
        host = self._conn_host(c)
        port = m.get("destinationPort") or m.get("port") or ""
        target = f"{host}:{port}" if (host and port) else (host or "(无主机)")
        proc = self._conn_proc(c)
        pid = m.get("pid") or m.get("processPid") or m.get("processID") or m.get("process_id") or ""
        if proc:
            proc_txt = f"{proc} · PID {pid}" if pid else f"{proc} · PID 需管理员或已退出"
        else:
            proc_txt = "—（需开启 TUN 或未完成 socket 反查）"
        proc_path = str(m.get("processPath") or "")
        rule = str(c.get("rule") or "—")
        rule_payload = ""
        parts = [x.strip() for x in rule.split(",")]
        if len(parts) >= 3:
            rule_payload = ",".join(parts[1:-1])
        elif len(parts) == 2:
            rule_payload = parts[1]
        chain = " → ".join(c.get("chains") or []) or "—"
        up = int(c.get("upload") or 0)
        dn = int(c.get("download") or 0)
        start = str(c.get("start") or "")
        dur = "—"
        try:
            if start:
                dt = datetime.datetime.fromisoformat(start.replace("Z", "+00:00"))
                now = datetime.datetime.now(dt.tzinfo) if dt.tzinfo else datetime.datetime.now()
                s = max(0, int((now - dt).total_seconds()))
                dur = f"{s // 3600}h{(s % 3600) // 60:02d}m{s % 60:02d}s" if s >= 3600 else (
                    f"{s // 60}m{s % 60:02d}s" if s >= 60 else f"{s}s")
        except Exception:
            pass
        src = ""
        if m.get("sourceIP"):
            src = f"{m.get('sourceIP')}:{m.get('sourcePort') or ''}"
        nw = str(m.get("network") or m.get("type") or "")
        src_txt = " · ".join(x for x in (src, nw) if x) or "—"

        kv("目标", target)
        kv("进程", proc_txt + (f"\n{proc_path}" if proc_path else ""))
        kv("命中规则", rule)
        kv("链路（来源）", f"{chain}" + (f"\n连接来源：{src_txt}" if src_txt else ""))
        kv("流量", f"上传 {self._rate(up)} · 下载 {self._rate(dn)}")
        kv("时长 / 开始", f"{dur}" + (f" · 开始于 {start}" if start else ""))
        kv("连接 ID", cid)

        brow = QHBoxLayout()
        brow.setSpacing(6)
        btn_copy_t = QPushButton("复制目标")
        btn_copy_t.setObjectName("ghost")
        def _copy_txt(txt, msg):
            QApplication.clipboard().setText(txt)
            self._toast(msg, "success")
        btn_copy_t.clicked.connect(lambda: _copy_txt(target, "已复制目标"))
        brow.addWidget(btn_copy_t)
        btn_copy_all = QPushButton("复制详情")
        btn_copy_all.setObjectName("ghost")
        detail = (f"目标: {target}\n进程: {proc_txt}\n命中规则: {rule}\n链路: {chain}\n"
                  f"上传: {self._rate(up)}\n下载: {self._rate(dn)}\n时长: {dur}\n连接ID: {cid}")
        btn_copy_all.clicked.connect(lambda: _copy_txt(detail, "已复制连接详情"))
        brow.addWidget(btn_copy_all)
        brow.addStretch(1)
        lay.addLayout(brow)

        brow2 = QHBoxLayout()
        brow2.setSpacing(6)
        btn_rule = QPushButton("查看规则")
        btn_rule.setObjectName("ghost")
        btn_rule.setEnabled(bool(rule_payload))
        btn_rule.setToolTip("去「诊断 → 规则」并预填这条规则的匹配内容")
        btn_rule.clicked.connect(lambda: (self._close_drawer(), self._goto_rule_search(rule_payload)))
        brow2.addWidget(btn_rule)
        btn_disc = QPushButton("断开此连接")
        btn_disc.setObjectName("danger")
        btn_disc.clicked.connect(lambda: self._close_conn_by_id(cid, host))
        brow2.addWidget(btn_disc)
        brow2.addStretch(1)
        lay.addLayout(brow2)
        lay.addStretch(1)
        self.drawer.open_drawer("连接详情", body)

    def _update_conn_drawer_if_open(self):
        if getattr(self, "drawer", None) is None or not self.drawer.is_open():
            return
        if getattr(self, "_drawer_conn_id", ""):
            self._render_conn_drawer()

    def _close_conn_by_id(self, cid: str, host: str, confirm: bool = True):
        if confirm:
            if QMessageBox.question(self, "断开连接", f"断开到 {host or '该主机'} 这条连接？") != QMessageBox.Yes:
                return
        try:
            self.core.close_connection(cid)
            self.log(f"已断开：{host or cid}")
            self._toast(f"已断开 {host or '该连接'}", "success")
            self._event(f"已断开连接：{host or cid}")
        except Exception as e:
            self.log(f"[ERR] 断开失败: {e}")
            self._toast(f"断开失败：{e}", "error")
        if getattr(self, "_drawer_conn_id", "") == str(cid):
            self._close_drawer()
        self.refresh_connections()

    def _update_conn_summary(self, shown: int = -1):
        n = len(getattr(self, "_conns", []))
        up = sum(int(c.get("upload") or 0) for c in getattr(self, "_conns", []))
        dn = sum(int(c.get("download") or 0) for c in getattr(self, "_conns", []))
        tail = f" · 显示 {shown} 条" if shown >= 0 and shown != n else ""
        if hasattr(self, "lab_conn_summary"):
            self.lab_conn_summary.setText(
                f"活跃连接 {n}{tail} · 累计 ↓{self._rate(dn)} ↑{self._rate(up)}")
        self._sync_conn_pause_button()

    # ---------------- 规则页 ----------------
    def _build_rules_page(self):
        # 兼容旧引用：规则页已并入诊断页签
        return self._build_rules_tab()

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
        self._rule_rows = rows
        types = []
        for r in rows:
            t = str(r.get("type") or "")
            if t and t not in types:
                types.append(t)
        if hasattr(self, "cb_rule_type"):
            cur = str(self.cb_rule_type.currentData() or "")
            self.cb_rule_type.blockSignals(True)
            self.cb_rule_type.clear()
            self.cb_rule_type.addItem("全部类型", "")
            for t in types:
                self.cb_rule_type.addItem(t, t)
            idx = self.cb_rule_type.findData(cur)
            self.cb_rule_type.setCurrentIndex(idx if idx >= 0 else 0)
            self.cb_rule_type.blockSignals(False)
        self.tbl_rules.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for col, text in ((0, str(i + 1)), (1, r["type"]), (2, r["payload"]), (3, r["proxy"])):
                item = QTableWidgetItem(text)
                if col == 0:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            # 上面缩进错误修正：逐列写入
                self.tbl_rules.setItem(i, col, item)
        self._rules_src = "内核" if self.core.is_running() else "上次生成的配置"
        self._filter_rules(self.ed_rule.text() if hasattr(self, "ed_rule") else "")

    def _filter_rules(self, text: str):
        if not getattr(self, "tbl_rules", None):
            return
        q = (text or "").strip().lower()
        want_type = str(self.cb_rule_type.currentData() or "") if hasattr(self, "cb_rule_type") else ""
        shown = 0
        total = self.tbl_rules.rowCount()
        for r in range(total):
            cells = []
            for col in range(self.tbl_rules.columnCount()):
                it = self.tbl_rules.item(r, col)
                cells.append(it.text() if it else "")
            hit = (not q) or (q in " ".join(cells).lower())
            if hit and want_type:
                hit = bool(cells) and cells[1] == want_type
            self.tbl_rules.setRowHidden(r, not hit)
            shown += 1 if hit else 0
        if hasattr(self, "lab_rules"):
            if total == 0:
                self.lab_rules.setText(
                    "暂无规则：启动内核后点「刷新规则」读取；规则由白名单与订阅自动生成，不在这里手改。")
            elif q or want_type:
                self.lab_rules.setText(
                    f"匹配 {shown} 条 / 共 {total} 条（来源：{getattr(self, '_rules_src', '—')}）")
            else:
                self.lab_rules.setText(
                    f"共 {total} 条规则（来源：{getattr(self, '_rules_src', '—')}） · "
                    "规则由白名单自动生成，改完回「设置 → 放行白名单」再重载内核")

    def _on_rule_clicked(self, row: int, _col: int = 0):
        rows = getattr(self, "_rule_rows", [])
        if 0 <= row < len(rows):
            self._open_rule_drawer(rows[row], row + 1)

    def _open_rule_drawer(self, rule: dict, num: int):
        if not hasattr(self, "drawer"):
            return
        self._drawer_conn_id = ""
        self._drawer_node_name = ""
        theme = getattr(self, "theme", "dark")
        body = QWidget()
        body.setObjectName("drawerBody")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(16, 12, 16, 16)
        lay.setSpacing(8)
        t = QLabel(f"规则 #{num} · {rule.get('type', '')}")
        t.setObjectName("subCardTitle")
        lay.addWidget(t)
        full = f"{rule.get('type', '')},{rule.get('payload', '')},{rule.get('proxy', '')}".strip(",")
        for k, v in (("类型", rule.get("type") or "—"), ("内容", rule.get("payload") or "—"),
                     ("策略", rule.get("proxy") or "—")):
            card = QFrame()
            card.setObjectName("popupCard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 8, 10, 8)
            kl = QLabel(k)
            kl.setObjectName("popoverKey")
            cl.addWidget(kl)
            vl = QLabel(str(v))
            vl.setObjectName("popoverVal")
            vl.setWordWrap(True)
            vl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            cl.addWidget(vl)
            lay.addWidget(card)
        brow = QHBoxLayout()
        brow.setSpacing(6)
        btn_copy = QPushButton("复制完整规则")
        btn_copy.setObjectName("ghost")
        def _cp():
            QApplication.clipboard().setText(full)
            self._toast("已复制完整规则", "success")
        btn_copy.clicked.connect(_cp)
        brow.addWidget(btn_copy)
        btn_conn = QPushButton("在连接中查找")
        btn_conn.setObjectName("ghost")
        btn_conn.setToolTip("去连接页搜索这条规则的内容")
        btn_conn.clicked.connect(lambda: (self._close_drawer(),
                                          self._goto_page(self.PAGE_CONN),
                                          self.ed_conn.setText(str(rule.get("payload") or ""))))
        brow.addWidget(btn_conn)
        brow.addStretch(1)
        lay.addLayout(brow)
        lay.addStretch(1)
        self.drawer.open_drawer("规则详情", body)
        self._position_overlays()
        self.toasts.set_right_inset(380)
        self.drawer.raise_()

    def _on_tab_changed(self, idx: int):
        self._sync_nav(idx)
        self._sync_page_header(idx)
        if idx == self.PAGE_DIAG and self._diag_is_rules():
            self._load_rules()
        elif idx == self.PAGE_CONN:
            self.refresh_connections()
        elif idx == self.PAGE_SETTINGS:
            self._sync_labels()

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
        """明细 8 列（含行内断开）/ 按进程汇总 4 列，切换视图时重建表头与列宽。"""
        cur = [self.tbl_conn.horizontalHeaderItem(i).text()
               for i in range(self.tbl_conn.columnCount())]
        if self.tbl_conn.columnCount() == n and cur == labels:
            return
        self.tbl_conn.setColumnCount(n)
        self.tbl_conn.setHorizontalHeaderLabels(labels)
        hdr = self.tbl_conn.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        widths = ((1, 100), (2, 104), (3, 110), (4, 96), (5, 96), (6, 84), (7, 60)) if n == 8 \
            else ((1, 84), (2, 110), (3, 110), (4, 110))
        for i, w in widths:
            hdr.setSectionResizeMode(i, QHeaderView.Fixed)
            hdr.resizeSection(i, w)

    def refresh_connections(self, conns=None):
        self._conn_last_refresh_ts = time.time()
        if not self.core.is_running():
            self._conns = []
            self.tbl_conn.setRowCount(0)
            self.lab_conn_page.setText("内核未运行：启动内核后这里会显示实时连接。")
            if hasattr(self, "conn_tun_hint"):
                self.conn_tun_hint.setVisible(False)
            self._update_conn_summary(0)
            self._update_conn_drawer_if_open()
            return
        if conns is not None:
            self._conns = conns
        else:
            try:
                self._conns = self.core.connections() or []
            except Exception:
                self._conns = []
        self._fill_connections()
        self._update_conn_drawer_if_open()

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
        if mode == "list" and col > 6:
            return
        self._conn_sort = (mode, col, desc)
        self._fill_connections()

    def _fill_connections(self):
        q = (self.ed_conn.text() or "").strip().lower()
        mode = self.cb_conn_view.currentData() if hasattr(self, "cb_conn_view") else "list"
        sort = getattr(self, "_conn_sort", None)
        if not (sort and sort[0] == mode):
            sort = None
        self.tbl_conn.blockSignals(True)
        try:
            # —— 按进程汇总：谁在占带宽 ——
            if mode == "proc":
                agg = {}
                pids = {}
                for c in self._conns:
                    key = self._conn_proc(c) or "(未识别进程)"
                    a = agg.setdefault(key, {"n": 0, "up": 0, "dn": 0})
                    a["n"] += 1
                    a["up"] += int(c.get("upload") or 0)
                    a["dn"] += int(c.get("download") or 0)
                    m = c.get("metadata") or {}
                    pid = m.get("pid") or m.get("processPid") or m.get("processID") or ""
                    if pid:
                        pids.setdefault(key, pid)
                rows = [(k, v) for k, v in agg.items() if not q or q in k.lower()
                        or (str(pids.get(k, "")) and q in str(pids.get(k, "")).lower())]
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
                    disp = f"{name} · PID {pids[name]}" if name in pids else name
                    cells = [disp, str(a["n"]), self._rate(a["up"]), self._rate(a["dn"])]
                    for col, text in enumerate(cells):
                        item = QTableWidgetItem(text)
                        if col >= 1:
                            item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                        self.tbl_conn.setItem(r, col, item)
                self._update_conn_summary(len(rows))
                _, has_proc = self._conn_proc_stats()
                if self._conns and not has_proc:
                    self._set_conn_tun_hint(True)
                else:
                    self._set_conn_tun_hint(False)
                self.lab_conn_page.setText(
                    f"按进程汇总：{len(rows)} 个进程 · 共 {len(self._conns)} 条连接 · "
                    "切回「明细」查看单条或打开详情")
                return

            # —— 明细 ——
            rows = []
            for c in self._conns:
                host = self._conn_host(c)
                proc = self._conn_proc(c) or "—"
                m = c.get("metadata") or {}
                pid = str(m.get("pid") or m.get("processPid") or m.get("processID") or "")
                rule = str(c.get("rule") or "")
                chain = " → ".join(c.get("chains") or [])
                if q and q not in f"{host} {proc} {pid} {rule} {chain}".lower():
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

            self._set_conn_columns(8, ["目标", "进程", "规则", "链路", "上传", "下载", "时长", ""])
            self._conn_apply_sort_indicator("list")
            self.tbl_conn.setRowCount(len(rows))
            select_row = -1
            keep_id = getattr(self, "_drawer_conn_id", "") if getattr(self, "drawer", None) and self.drawer.is_open() else ""
            for r, (c, host, proc, rule, chain, up, dn, dur_s, dur) in enumerate(rows):
                cells = [host or "(无主机)", proc, rule or "—", chain or "—",
                         self._rate(up), self._rate(dn), dur]
                cid = str(c.get("id") or "")
                for col, text in enumerate(cells):
                    item = QTableWidgetItem(text)
                    item.setToolTip(text)
                    if col == 0:
                        item.setData(Qt.UserRole, cid)
                    if col >= 4:
                        item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    self.tbl_conn.setItem(r, col, item)
                btn = QPushButton("断开")
                btn.setObjectName("rowDisconnect")
                btn.setCursor(Qt.PointingHandCursor)
                btn.setToolTip("断开这条连接（会弹确认）")
                btn.clicked.connect(lambda _=False, i=cid, h=host: self._close_conn_by_id(i, h))
                cell = QWidget()
                cl = QHBoxLayout(cell)
                cl.setContentsMargins(2, 0, 2, 0)
                cl.addWidget(btn)
                self.tbl_conn.setCellWidget(r, 7, cell)
                if keep_id and cid == keep_id:
                    select_row = r
            if select_row >= 0:
                self.tbl_conn.selectRow(select_row)
            self._update_conn_summary(len(rows))
            _, has_proc = self._conn_proc_stats()
            if self._conns and not has_proc:
                self._set_conn_tun_hint(True)
            else:
                self._set_conn_tun_hint(False)
            total_up = sum(int(c.get("upload") or 0) for c in self._conns)
            total_dn = sum(int(c.get("download") or 0) for c in self._conns)
            if not self._conns:
                txt = "当前没有活跃连接：有程序走代理时这里会实时出现。"
            else:
                txt = (f"共 {len(self._conns)} 条连接（显示 {len(rows)} 条） · "
                       f"累计上传 {self._rate(total_up)} · 累计下载 {self._rate(total_dn)} · "
                       "单击行看详情，行尾「断开」单条断开")
            self.lab_conn_page.setText(txt)
        finally:
            self.tbl_conn.blockSignals(False)

    def _conn_proc_stats(self):
        n = sum(1 for c in getattr(self, "_conns", []) if self._conn_proc(c))
        return n, n > 0

    def _set_conn_tun_hint(self, show: bool):
        if not hasattr(self, "conn_tun_hint"):
            return
        if show:
            if IS_WIN:
                msg = ("进程列为空：系统代理入站拿不到进程名。到「设置 → 网络与代理」开启 TUN 并重启内核，"
                       "才能按进程白名单筛选并在这里看到进程名。")
            else:
                msg = "部分连接还没完成 socket→进程反查，稍等刷新或确认内核有足够权限。"
            self.conn_tun_hint_lab.setText(msg)
        self.conn_tun_hint.setVisible(bool(show))

    def _close_selected_conn(self):
        if hasattr(self, "cb_conn_view") and self.cb_conn_view.currentData() == "proc":
            return
        r = self.tbl_conn.currentRow()
        if r < 0:
            return
        item = self.tbl_conn.item(r, 0)
        cid = item.data(Qt.UserRole) if item else ""
        if cid:
            self._close_conn_by_id(str(cid), item.text())

    def _close_all_conns(self):
        if not self.core.is_running():
            self.log("内核没运行")
            self._toast("内核没运行，没有可断开的连接", "warning")
            return
        n = len(getattr(self, "_conns", []))
        ans = QMessageBox.question(
            self, "断开全部连接",
            f"断开当前全部 {n} 条连接？（正在用的程序会立刻重连）")
        if ans != QMessageBox.Yes:
            return
        try:
            self.core.close_all_connections()
            self.log(f"已断开全部连接（{n} 条）")
            self._toast(f"已断开全部连接（{n} 条）", "success")
            self._event(f"已断开全部连接（{n} 条）")
            self._activity_start("connclose", f"断开全部连接（{n} 条）")
            self._activity_done("connclose", True, f"已断开 {n} 条连接")
        except Exception as e:
            self.log(f"[ERR] 断开全部失败: {e}")
            self._toast(f"断开全部失败：{e}", "error")
        self.refresh_connections()

    # ---------------- 出站模式 / 开机自启 ----------------
    def _on_mode_changed(self, _idx=0):
        if not self.core.is_running():
            self._sync_mode_combo()
            self.log("内核没运行：先把内核起来再切出站模式")
            self._toast("先启动内核，再切出站模式", "warning")
            return
        mode = str(self.cb_mode.currentData() or "rule")
        self._set_mode_from_top(mode)

    def _sync_mode_combo(self):
        cur = self.core.get_mode() if self.core.is_running() else str(self.cfg.get("mode") or "")
        if not cur:
            return
        self._mode_now = str(cur)
        idx = self.cb_mode.findData(cur)
        if idx >= 0:
            self.cb_mode.blockSignals(True)
            self.cb_mode.setCurrentIndex(idx)
            self.cb_mode.blockSignals(False)
        self._sync_mode_controls(probe=False)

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
        outer.setContentsMargins(24, 12, 24, 18)
        outer.setSpacing(10)
        self._single_testing = set()
        self._single_sigs = []

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.node_search = QLineEdit()
        self.node_search.setPlaceholderText("搜索节点…")
        self.node_search.setClearButtonEnabled(True)
        self.node_search.setMinimumWidth(90)
        self.node_search.textChanged.connect(self._filter_nodes)
        bar.addWidget(self.node_search, 1)

        self.node_filter = QComboBox()
        self.node_filter.addItem("全部", "all")
        self.node_filter.addItem("收藏", "fav")
        self.node_filter.addItem("低延迟", "low")
        self.node_filter.addItem("可用", "ok")
        self.node_filter.setToolTip(
            "全部：所有节点\n收藏：仅收藏节点\n低延迟：延迟 < 100 ms\n可用：延迟 < 500 ms（未测/超时不计）")
        self.node_filter.currentIndexChanged.connect(self._refill_filter)
        bar.addWidget(self.node_filter)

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
        for label, val in (("不定时", 0), ("每 5 分钟", 5), ("每 15 分钟", 15), ("每 30 分钟", 30)):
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

        btn_reload_nodes = QPushButton("刷新")
        btn_reload_nodes.setToolTip("重新读取节点与延迟")
        btn_reload_nodes.clicked.connect(self._load_nodes)
        bar.addWidget(btn_reload_nodes)
        outer.addLayout(bar)

        split = QSplitter(Qt.Horizontal)
        self.lst_groups = QListWidget()
        self.lst_groups.setFixedWidth(168)
        self.lst_groups.currentRowChanged.connect(self._on_group_changed)
        split.addWidget(self.lst_groups)

        self.tbl_nodes = QTableWidget(0, 6)
        self.tbl_nodes.setHorizontalHeaderLabels(["收藏", "节点", "类型", "延迟", "状态", "详情"])
        self.tbl_nodes.verticalHeader().setVisible(False)
        self.tbl_nodes.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_nodes.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_nodes.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_nodes.setShowGrid(False)
        self.tbl_nodes.setContextMenuPolicy(Qt.CustomContextMenu)
        hh = self.tbl_nodes.horizontalHeader()
        hh.setMinimumSectionSize(38)
        hh.setStretchLastSection(False)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        for i, w in ((0, 46), (2, 72), (3, 82), (4, 62), (5, 58)):
            hh.setSectionResizeMode(i, QHeaderView.Fixed)
            hh.resizeSection(i, w)
        self.tbl_nodes.setToolTip("单击行切换为当前节点；点「详情 ›」或右键查看更多")
        self.tbl_nodes.cellClicked.connect(self._on_node_cell_clicked)
        self.tbl_nodes.cellDoubleClicked.connect(self._on_node_double_clicked)
        self.tbl_nodes.customContextMenuRequested.connect(self._node_context_menu)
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

        self._node_base_hint = ""
        self._sync_test_url_hint()
        self._load_nodes()
        return page

    @property
    def _api(self) -> Api:
        return Api(self.cfg["controller_port"], self.cfg.get("secret", ""))

    def _load_nodes(self, *_args):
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
                if self.core.is_running():
                    self._node_base_hint = "节点接口暂时读不到，显示订阅里的清单；可点「刷新」重试"
                else:
                    self._node_base_hint = "内核未运行：显示订阅里的节点清单，测速与切换需先启动内核"
            else:
                self._node_base_hint = "没有节点。先到「订阅」页导入订阅。"
        else:
            self._node_base_hint = "单击节点行设为当前 · 「详情 ›」或右键看更多 · ★ 收藏"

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
            self._node_rows = {}
            self._update_node_foot()
        self._update_exit_chip_text()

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

    def _refill_filter(self, *_):
        self._filter_nodes(self.node_search.text() if hasattr(self, "node_search") else "")

    def _fill_nodes(self, group: dict):
        members = list(group.get("all") or [])
        mode = self.node_sort.currentData() if hasattr(self, "node_sort") else "default"
        theme = getattr(self, "theme", "dark")
        if mode == "name":
            members.sort(key=str.lower)
        elif mode == "delay":
            def dkey(n):
                ms = self._node_delays.get(n)
                ok = isinstance(ms, (int, float)) and ms > 0
                return (0 if ok else 1, ms if ok else 0, str(n).lower())
            members.sort(key=dkey)
        self._node_rows = {}
        self.tbl_nodes.setRowCount(0)
        now = str(group.get("now") or "")
        fav = getattr(self, "_fav_nodes", set())
        for name in members:
            row = self.tbl_nodes.rowCount()
            self.tbl_nodes.insertRow(row)
            is_fav = name in fav
            star = QTableWidgetItem("★" if is_fav else "☆")
            star.setTextAlignment(Qt.AlignCenter)
            star.setForeground(tk(theme, "accent" if is_fav else "text3"))
            star.setData(Qt.UserRole + 1, "accent" if is_fav else "dim")
            star.setToolTip("取消收藏" if is_fav else "收藏节点")
            self.tbl_nodes.setItem(row, 0, star)

            item = QTableWidgetItem(name)
            item.setData(Qt.UserRole, name)
            item.setToolTip(name)
            if name == now:
                f = item.font()
                f.setBold(True)
                item.setFont(f)
            self.tbl_nodes.setItem(row, 1, item)

            self.tbl_nodes.setItem(row, 2, QTableWidgetItem("-"))

            d = QTableWidgetItem("—")
            d.setTextAlignment(Qt.AlignVCenter | Qt.AlignLeft)
            d.setForeground(tk(theme, "text3"))
            d.setData(Qt.UserRole + 1, "dim")
            self.tbl_nodes.setItem(row, 3, d)

            cur = "当前" if name == now else ""
            ci = QTableWidgetItem(cur)
            if cur:
                ci.setForeground(tk(theme, "success"))
                ci.setData(Qt.UserRole + 1, "success")
            self.tbl_nodes.setItem(row, 4, ci)

            dt = QTableWidgetItem("详情 ›")
            dt.setTextAlignment(Qt.AlignVCenter | Qt.AlignRight | Qt.AlignTrailing)
            dt.setForeground(tk(theme, "accent"))
            dt.setData(Qt.UserRole + 1, "accent")
            dt.setToolTip("打开节点详情（也可以右键）")
            self.tbl_nodes.setItem(row, 5, dt)
            self._node_rows[name] = row
        # 已测到的延迟先按缓存画一遍（切组 / 重排不丢）
        for name, row in self._node_rows.items():
            ms = self._node_delays.get(name)
            if ms is not None:
                self._paint_delay_cell(row, name, ms)
        # 内核在跑：补类型与历史延迟
        if self.core.is_running():
            try:
                data = self._api.call("/proxies").get("proxies") or {}
                for name, row in self._node_rows.items():
                    info = data.get(name) or {}
                    typ = str(info.get("type") or "-")
                    it2 = self.tbl_nodes.item(row, 2)
                    if it2 is not None:
                        it2.setText(typ)
                    hist = info.get("history") or []
                    if hist and name not in self._node_delays:
                        ms = hist[-1].get("delay")
                        if ms is not None:
                            self._node_delays[name] = int(ms) if ms and int(ms) > 0 else None
                            self._paint_delay_cell(row, name, self._node_delays[name])
            except Exception:
                pass
        self._filter_nodes(self.node_search.text() if hasattr(self, "node_search") else "")

    def _paint_delay_cell(self, row: int, name: str, ms):
        d = self.tbl_nodes.item(row, 3)
        if d is None:
            return
        theme = getattr(self, "theme", "dark")
        if ms is None:
            d.setText("超时")
            tag = "danger"
        elif ms < 100:
            d.setText(f"{int(ms)} ms")
            tag = "success"
        elif ms < 500:
            d.setText(f"{int(ms)} ms")
            tag = "warning"
        else:
            d.setText(f"{int(ms)} ms")
            tag = "danger"
        d.setForeground(tk(theme, tag))
        d.setData(Qt.UserRole + 1, tag)

    def _filter_nodes(self, text: str):
        q = (text or "").strip().lower()
        flt = self.node_filter.currentData() if hasattr(self, "node_filter") else "all"
        fav = getattr(self, "_fav_nodes", set())
        for name, row in getattr(self, "_node_rows", {}).items():
            hit = (not q) or (q in name.lower())
            if hit and flt == "fav":
                hit = name in fav
            elif hit and flt in ("low", "ok"):
                ms = self._node_delays.get(name)
                ok = isinstance(ms, (int, float)) and ms > 0
                hit = ok and ms < (100 if flt == "low" else 500)
            if row < self.tbl_nodes.rowCount():
                self.tbl_nodes.setRowHidden(row, not hit)
        self._update_node_foot()

    def _update_node_foot(self):
        if not hasattr(self, "lab_nodes"):
            return
        total = len(getattr(self, "_node_rows", {}))
        shown = 0
        for r in range(self.tbl_nodes.rowCount()):
            if not self.tbl_nodes.isRowHidden(r):
                shown += 1
        q = self.node_search.text().strip() if hasattr(self, "node_search") else ""
        flt = self.node_filter.currentData() if hasattr(self, "node_filter") else "all"
        base = getattr(self, "_node_base_hint", "")
        if (q or (flt and flt != "all")) and total:
            base = f"{base} · 显示 {shown}/{total}" if base else f"显示 {shown}/{total}"
        self.lab_nodes.setText(base)

    def _on_node_cell_clicked(self, row: int, col: int):
        if row < 0:
            return
        it = self.tbl_nodes.item(row, 1)
        if it is None:
            return
        name = it.text()
        if col == 0:
            self._toggle_favorite(name)
            return
        if col == 5:
            self._open_node_drawer(name)
            return
        g = self._selected_group()
        self._switch_node_by_name(name, g["name"] if g else "")

    def _on_node_double_clicked(self, row: int, col: int):
        if row < 0 or col in (0, 5):
            return
        it = self.tbl_nodes.item(row, 1)
        if it is not None:
            self._open_node_drawer(it.text())

    def _node_context_menu(self, pos):
        row = self.tbl_nodes.rowAt(pos.y())
        if row < 0:
            return
        it = self.tbl_nodes.item(row, 1)
        if it is None:
            return
        name = it.text()
        g = self._selected_group()
        gname = g["name"] if g else ""
        running = self.core.is_running()
        now = str((g or {}).get("now") or "")
        menu = QMenu(self)
        act_switch = menu.addAction("设为当前")
        act_switch.setEnabled(running and name != now)
        act_switch.triggered.connect(lambda *_: self._switch_node_by_name(name, gname))
        menu.addAction("查看详情", lambda *_: self._open_node_drawer(name))
        is_fav = name in getattr(self, "_fav_nodes", set())
        menu.addAction("取消收藏" if is_fav else "收藏", lambda *_: self._toggle_favorite(name))
        act_test = menu.addAction("单独测速")
        act_test.setEnabled(running)
        act_test.triggered.connect(lambda *_: self._test_single(name))
        menu.addSeparator()
        menu.addAction("复制名称", lambda *_: self._copy_node_name(name))
        menu.exec(self.tbl_nodes.viewport().mapToGlobal(pos))

    def _copy_node_name(self, name: str):
        QApplication.clipboard().setText(str(name))
        self._toast("节点名已复制", "success")

    def _switch_node(self):
        """兼容旧入口：切当前选中行。"""
        row = self.tbl_nodes.currentRow()
        if row < 0:
            return
        it = self.tbl_nodes.item(row, 1)
        if it is None:
            return
        g = self._selected_group()
        self._switch_node_by_name(it.text(), g["name"] if g else "")

    def _perform_node_select(self, group_name: str, name: str) -> bool:
        try:
            nodes.select(self._api, group_name, name)
        except Exception as e:                              # noqa: BLE001
            self.log(f"[ERR] 切换失败：{e}")
            self._toast(f"切换失败：{str(e)[:120]}", "error")
            return False
        self.log(f"{group_name} → {name}")
        self._current_node = str(name)
        rec = [name] + [x for x in self._recent_nodes if x != name]
        self._recent_nodes = rec[:8]
        self.cfg["recent_nodes"] = list(self._recent_nodes)
        try:
            C.save(self.cfg)
        except Exception:                                  # noqa: BLE001
            pass
        self._load_nodes()
        self._refresh_exit(force=True)
        self._refresh_exit_chip(force=True)
        self._sync_home()
        return True

    def _switch_node_by_name(self, name: str, group_name: str = ""):
        if not self.core.is_running():
            self._toast("先启动内核，再切换节点", "warning")
            return
        if not group_name:
            g = self._selected_group()
            group_name = g["name"] if g else ""
        if not group_name:
            return
        g = None
        for x in getattr(self, "_groups", []):
            if x.get("name") == group_name:
                g = x
                break
        if g is None:
            g = self._selected_group()
        now = str((g or {}).get("now") or "")
        if name == now:
            return
        prev = now
        if not self._perform_node_select(group_name, name):
            return
        self._event(f"切换节点：{group_name} → {name}")
        if prev:
            self._toast(f"已切换到 {name}", "success", action="撤销",
                        callback=lambda gname=group_name, p=prev: self._undo_node_switch(gname, p))
        else:
            self._toast(f"已切换到 {name}", "success")

    def _undo_node_switch(self, group_name: str, prev: str):
        if not prev or not self.core.is_running():
            return
        if self._perform_node_select(group_name, prev):
            self._event(f"撤销切换：回到 {prev}")
            self._toast(f"已撤销，回到 {prev}", "info")

    def _toggle_favorite(self, name: str):
        fav = self._fav_nodes
        if name in fav:
            fav.discard(name)
            msg = "已取消收藏"
        else:
            fav.add(name)
            msg = "已收藏"
        fav_list = sorted(fav)[:64]
        self.cfg["favorite_nodes"] = fav_list
        try:
            C.save(self.cfg)
        except Exception:                                  # noqa: BLE001
            pass
        row = getattr(self, "_node_rows", {}).get(name)
        if row is not None and row < self.tbl_nodes.rowCount():
            star = self.tbl_nodes.item(row, 0)
            if star is not None:
                is_fav = name in fav
                star.setText("★" if is_fav else "☆")
                star.setForeground(tk(self.theme, "accent" if is_fav else "text3"))
                star.setData(Qt.UserRole + 1, "accent" if is_fav else "dim")
                star.setToolTip("取消收藏" if is_fav else "收藏节点")
        flt = self.node_filter.currentData() if hasattr(self, "node_filter") else "all"
        if flt == "fav":
            self._filter_nodes(self.node_search.text())
        if getattr(self, "_drawer_node_name", "") == name and self.drawer.is_open():
            self._render_node_drawer()
        self._toast(f"{msg}：{name}" if len(name) <= 24 else msg, "info")

    def _test_single(self, name: str):
        if not self.core.is_running():
            self._toast("先启动内核，再测速", "warning")
            return
        if name in self._single_testing:
            return
        self._single_testing.add(name)
        row = getattr(self, "_node_rows", {}).get(name)
        if row is not None:
            it = self.tbl_nodes.item(row, 3)
            if it is not None:
                it.setText("测速中…")
                it.setForeground(tk(self.theme, "text3"))
                it.setData(Qt.UserRole + 1, "dim")
        sig = _DelaySignals(self)
        sig.one.connect(self._on_delay)
        sig.done.connect(lambda n=name: self._on_single_done(n))
        self._single_sigs.append((sig, name))
        self._pool.start(_DelayTask(self._api, name, sig, self._test_url_now()))
        self.log(f"单独测速：{name}")

    def _on_single_done(self, name: str):
        self._single_testing.discard(name)
        self._single_sigs = [(s, n) for s, n in self._single_sigs if n != name]
        ms = self._node_delays.get(name)
        if ms:
            self._toast(f"{name}：{int(ms)} ms", "success")
        else:
            self._toast(f"{name}：超时", "warning")
        if getattr(self, "_drawer_node_name", "") == name and self.drawer.is_open():
            self._render_node_drawer()

    # ----- 节点详情抽屉 -----
    def _find_node_info(self, name: str):
        g = self._selected_group()
        info = {"name": name, "type": "-", "group": g["name"] if g else "—",
                "current": bool(g and str(g.get("now") or "") == name),
                "delay": self._node_delays.get(name)}
        if self.core.is_running():
            try:
                data = self._api.call("/proxies").get("proxies") or {}
                p = data.get(name) or {}
                info["type"] = str(p.get("type") or "-")
                hist = p.get("history") or []
                if hist:
                    ms = hist[-1].get("delay")
                    if ms is not None:
                        info["delay"] = int(ms) if ms and int(ms) > 0 else None
            except Exception:                              # noqa: BLE001
                pass
        return info

    def _open_node_drawer(self, name: str):
        if not hasattr(self, "drawer"):
            return
        self._drawer_node_name = str(name)
        self._render_node_drawer()
        self._position_overlays()
        self.toasts.set_right_inset(380)
        self.drawer.raise_()

    def _refresh_drawer_if_open(self):
        if not hasattr(self, "drawer") or not self.drawer.is_open():
            return
        name = getattr(self, "_drawer_node_name", "")
        if name:
            self._render_node_drawer()

    def _render_node_drawer(self):
        name = getattr(self, "_drawer_node_name", "")
        if not name:
            return
        info = self._find_node_info(name)
        theme = getattr(self, "theme", "dark")
        body = QWidget()
        body.setObjectName("drawerBody")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(10)
        title = QLabel(name)
        title.setObjectName("nodeDrawerName")
        title.setWordWrap(True)
        title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(title)

        chips = QHBoxLayout()
        chips.setSpacing(6)
        for text, tone in ((info["type"], "dim"),
                           ("当前节点" if info["current"] else "未选中", "success" if info["current"] else "dim"),
                           ("已收藏" if name in self._fav_nodes else "未收藏", "accent" if name in self._fav_nodes else "dim")):
            ch = QLabel(text)
            ch.setObjectName("chip" if tone == "success" else ("chipDim" if tone == "dim" else "chip"))
            chips.addWidget(ch)
        chips.addStretch(1)
        lay.addLayout(chips)

        meta = QLabel(f"分组：{info['group']}")
        meta.setObjectName("sub")
        meta.setWordWrap(True)
        lay.addWidget(meta)

        delay = QLabel("—")
        delay.setObjectName("nodeDrawerDelay")
        ms = info.get("delay")
        if isinstance(ms, (int, float)) and ms > 0:
            delay.setText(f"最近延迟：{int(ms)} ms")
            delay.setStyleSheet(f"color:{tk(theme, 'success' if ms < 100 else ('warning' if ms < 500 else 'danger')).name()};")
        elif ms is None and name in getattr(self, "_node_delays", {}):
            delay.setText("最近延迟：超时")
        else:
            delay.setText("最近延迟：未测")
        lay.addWidget(delay)

        def act_btn(text, obj, cb, enabled=True):
            b = QPushButton(text)
            b.setObjectName(obj)
            b.setFixedHeight(30)
            b.setEnabled(enabled)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(cb)
            lay.addWidget(b)
            return b

        act_btn("设为当前节点", "primary",
                lambda *_: self._switch_node_by_name(name, info["group"])
                , enabled=self.core.is_running() and not info["current"])
        rrow = QHBoxLayout()
        rrow.setSpacing(8)
        b_test = QPushButton("单独测速")
        b_test.setFixedHeight(30)
        b_test.setEnabled(self.core.is_running() and name not in getattr(self, "_single_testing", set()))
        b_test.setCursor(Qt.PointingHandCursor)
        b_test.clicked.connect(lambda *_: self._test_single(name))
        rrow.addWidget(b_test)
        b_fav = QPushButton("取消收藏" if name in self._fav_nodes else "收藏")
        b_fav.setFixedHeight(30)
        b_fav.setCursor(Qt.PointingHandCursor)
        b_fav.clicked.connect(lambda *_: self._toggle_favorite(name))
        rrow.addWidget(b_fav)
        rrow.addStretch(1)
        lay.addLayout(rrow)
        act_btn("复制名称", "ghost", lambda *_: self._copy_node_name(name))
        lay.addStretch(1)

        self.drawer.open_drawer("节点详情", body)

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
                self._toast("先启动内核，再整组测速", "warning")
            return
        group = self._selected_group()
        if not group:
            return
        names = []
        for r in range(self.tbl_nodes.rowCount()):
            if auto and self.tbl_nodes.isRowHidden(r):
                continue
            it = self.tbl_nodes.item(r, 1)
            if it is None:
                continue
            name = it.text()
            # 公告板信息行没有测速意义
            if auto and ("剩余" in name or "到期" in name or "官网" in name or "流量" in name):
                continue
            names.append(name)
        if not names:
            self._toast("当前筛选下没有可测速的节点", "warning")
            return
        self.btn_test.setEnabled(False)
        self.btn_test.setText(f"测速中… 0/{len(names)}")
        self._pending_delays = len(names)
        self._delay_total = len(names)          # 按钮上的进度分母，切组也不跟着乱跳
        self._auto_test_last = time.time()      # 手动测速也重置定时器的计时
        self._speed_sig = _DelaySignals(self)
        self._speed_sig.one.connect(self._on_delay)
        self._speed_sig.done.connect(self._on_delay_done)
        self._activity_start("test", f"测速 {group['name']}")
        for r in range(self.tbl_nodes.rowCount()):
            it = self.tbl_nodes.item(r, 1)
            if it is not None and it.text() in names:
                d = self.tbl_nodes.item(r, 3)
                if d is not None:
                    d.setText("测速中…")
                    d.setForeground(tk(self.theme, "text3"))
                    d.setData(Qt.UserRole + 1, "dim")
        for name in names:
            self._pool.start(_DelayTask(self._api, name, self._speed_sig, self._test_url_now()))
        self.log(f"开始测速：{len(names)} 个节点")

    def _set_delay_row(self, row: int, name: str, ms):
        """兼容旧签名；延迟值统一记进 _node_delays 并按调色板重画第 3 列。"""
        if not isinstance(ms, (int, float)) or ms <= 0:
            val = None
        else:
            val = int(ms)
        self._node_delays[name] = val
        if row is not None and 0 <= row < self.tbl_nodes.rowCount():
            self._paint_delay_cell(row, name, val)

    def _on_delay(self, name: str, ms):
        val = int(ms) if isinstance(ms, (int, float)) and ms > 0 else None
        self._node_delays[name] = val
        row = getattr(self, "_node_rows", {}).get(name)
        if row is not None and row < self.tbl_nodes.rowCount():
            self._paint_delay_cell(row, name, val)
        if getattr(self, "_drawer_node_name", "") == name and hasattr(self, "drawer") and self.drawer.is_open():
            self._render_node_drawer()
        if getattr(self, "_testing_group", False) is False and hasattr(self, "_pending_delays"):
            pass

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
            else:
                self._filter_nodes(self.node_search.text())
            ok_n = sum(1 for n, r in getattr(self, "_node_rows", {}).items()
                       if isinstance(self._node_delays.get(n), (int, float)) and self._node_delays.get(n) > 0)
            self.log(f"测速完成：{ok_n}/{total} 个可用")
            msg = f"测速完成：{ok_n}/{total} 个可用"
            self._activity_done("test", bool(ok_n), msg)
            self._toast(msg, "success" if ok_n else "warning")
            self._refresh_drawer_if_open()

    def _sort_by_delay(self):
        """按已测到的延迟重排（没测到 / 超时排最后）。"""
        g = self._selected_group()
        if not g:
            return
        self._fill_nodes(g)

    def _metric(self, row, title, value):
        box = QVBoxLayout()
        box.setSpacing(4)
        lab = QLabel(title)
        lab.setObjectName("metricLabel")
        val = QLabel(value)
        val.setObjectName("metric")
        box.addWidget(lab)
        box.addWidget(val)
        row.addLayout(box)
        row.addSpacing(24)
        return val

    def _build_tray_panel(self):
        """托盘左键快面板：常驻创建、默认隐藏，系统托盘不可用时也不影响创建。"""
        if self._tray_panel is not None:
            return
        panel = TrayQuickPanel(pal(self.theme))
        panel.set_logo(icon_pixmap(40, self.theme, dy=0))
        panel.set_entries_provider(self._tray_exit_entries)
        panel.toggleRequested.connect(self._toggle_core)
        panel.nodeChosen.connect(self._on_tray_node_chosen)
        panel.modeRequested.connect(self._on_tray_mode_requested)
        panel.updateSubRequested.connect(self._on_tray_update_sub)
        panel.openMainRequested.connect(self._on_tray_open_main)
        panel.themeRequested.connect(self._toggle_theme)
        panel.quitRequested.connect(self._on_tray_quit)
        panel.layoutChanged.connect(self._reposition_tray_panel)
        self._tray_panel = panel

    def _tray_panel_anchor_rect(self) -> QRect:
        """取托盘图标几何；拿不到时退回光标附近（再由可用屏幕夹紧）。"""
        rect = QRect()
        if self._tray is not None:
            try:
                g = self._tray.geometry()
                if g is not None and g.isValid() and g.width() > 0 and g.height() > 0:
                    rect = QRect(g)
            except Exception:                                # noqa: BLE001
                rect = QRect()
        if rect.isNull():
            try:
                cur = QCursor.pos()
                rect = QRect(cur.x() - 12, cur.y() - 12, 24, 24)
            except Exception:                                # noqa: BLE001
                rect = QRect()
        return rect

    def _tray_panel_screen_geometry(self, anchor: QRect) -> QRect:
        """按锚点所在屏取可用区域；拿不到就退回主屏。"""
        screen = None
        try:
            if not anchor.isNull():
                screen = QApplication.screenAt(anchor.center())
            if screen is None:
                screen = QApplication.screenAt(QCursor.pos())
            if screen is None:
                screen = QApplication.primaryScreen()
        except Exception:                                    # noqa: BLE001
            screen = None
        if screen is None:
            return QRect(0, 0, 1920, 1080)
        return QRect(screen.availableGeometry())

    def _toggle_tray_panel(self):
        panel = self._tray_panel
        if panel is None:
            return
        if panel.isVisible():
            panel.hide()
        else:
            self._show_tray_panel()

    def _show_tray_panel(self):
        panel = self._tray_panel
        if panel is None:
            return
        self._sync_tray_panel()
        try:
            panel.layout().activate()
            panel.adjustSize()
            anchor = self._tray_panel_anchor_rect()
            avail = self._tray_panel_screen_geometry(anchor)
            panel.place_near(anchor, avail)
            panel.show()
            panel.raise_()
            # 部分 Windows 托盘在首次 show 后才给准屏幕信息，再钉一次位置
            panel.place_near(anchor, avail)
        except Exception:                                    # noqa: BLE001
            panel.show()

    def _hide_tray_panel(self):
        panel = self._tray_panel
        if panel is not None and panel.isVisible():
            panel.hide()

    def _reposition_tray_panel(self):
        panel = self._tray_panel
        if panel is None or not panel.isVisible():
            return
        try:
            anchor = self._tray_panel_anchor_rect()
            avail = self._tray_panel_screen_geometry(anchor)
            panel.place_near(anchor, avail)
            panel.raise_()
        except Exception:                                    # noqa: BLE001
            pass

    def _on_tray_activated(self, reason):
        """托盘左键打开快面板；双击打开主窗；右键走原有菜单。"""
        if reason == QSystemTrayIcon.DoubleClick:
            self._hide_tray_panel()
            self._show()
            return
        if reason == QSystemTrayIcon.Trigger:
            self._toggle_tray_panel()

    def _sync_tray_panel(self):
        panel = self._tray_panel
        if panel is None:
            return
        running = self.core.is_running()
        busy = self._core_busy
        failed = (not running) and (not busy) and bool(getattr(self, "_core_failed", ""))
        state = "busy" if busy else ("running" if running else ("failed" if failed else "stopped"))
        text = self._core_busy_text() if busy else (
            "运行中" if running else ("启动失败" if failed else "已停止"))
        panel.set_state(state, text, self._core_toggle_text(running), running, busy)
        panel.set_exit(self._current_node if running else "", running)
        panel.set_mode(self._mode_now)

    def _tray_exit_entries(self):
        """托盘出口列表：当前 / 最近使用 / 收藏 / 当前组前 10 个节点（都取自当前策略组）。"""
        group = self._exit_group()
        if not group:
            return []
        all_names = [str(x) for x in (group.get("all") or [])]
        if not all_names:
            return []
        now = self._current_node or str(group.get("now") or "")
        favs = set(self._fav_nodes)
        shown = set()
        sections = []

        def pack(title, names):
            picked = []
            for nm in names:
                nm = str(nm)
                if nm in shown or nm not in all_names:
                    continue
                shown.add(nm)
                ms = self._node_delays.get(nm)
                picked.append({
                    "name": nm,
                    "delay": nodes.delay_text(ms) if ms is not None else "—",
                    "active": nm == now,
                    "fav": nm in favs,
                })
            if picked:
                sections.append((title, picked))

        if now in all_names:
            pack("当前节点", [now])
        pack("最近使用", [n for n in self._recent_nodes if n in all_names][:4])
        pack("收藏", [n for n in all_names if n in favs][:8])
        pack("当前组前 10", [n for n in all_names[:10] if n != now])
        return sections

    def _on_tray_node_chosen(self, name: str):
        self._hide_tray_panel()
        name = str(name or "")
        if not name:
            return
        if not self.core.is_running():
            self._toast("先启动内核，再切换节点", "warning")
            return
        group = self._exit_group()
        self._switch_node_by_name(name, group["name"] if group else "")
        self._sync_tray_panel()

    def _on_tray_mode_requested(self, mode: str):
        if mode not in ("rule", "global", "direct"):
            return
        self._set_mode_from_top(mode)
        self._sync_tray_panel()

    def _on_tray_update_sub(self):
        self._hide_tray_panel()
        self._update_subscription()

    def _on_tray_open_main(self):
        self._hide_tray_panel()
        self._show()

    def _on_tray_quit(self):
        self._hide_tray_panel()
        self._quit()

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
        self._tray.activated.connect(self._on_tray_activated)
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
        if hasattr(self, "lab_wl_empty"):
            self.lab_wl_empty.setVisible(len(names) == 0)
        self._toast(f"白名单已保存（{len(names)} 项）" + ("，重载内核后生效" if self.core.is_running() else ""),
                    "success", action="重载配置" if self.core.is_running() else "", callback=self._reload)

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
            self._toast(f"已添加白名单：{name}" + ("，重载内核后生效" if self.core.is_running() else ""),
                        "success")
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
        if op == "start":
            self._core_failed = ""
        self._activity_start("core", {"start": "启动内核", "stop": "停止内核",
                                      "reload": "重载配置"}.get(op, op))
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
                self._core_failed = ""
                self._clear_reload_pending()      # 启动就是按新配置重新生成，不必再提示重载
                self._exit_last = 0.0             # 清掉出口查询的节流，立刻查一次
                self._ver_cache = ""              # 内核（重）启动后版本号重新读一次
                self._run_start = time.time() if self.core.is_running() else 0.0
                self._run_up = 0
                self._run_down = 0
                self._activity_done("core", True, "内核已启动")
                self._toast("内核已启动", "success")
            else:
                msg = err or "启动内核失败"
                self._core_failed = str(msg)
                self.log(f"[ERR] 启动失败: {err}")
                self._activity_done("core", False, f"启动失败：{str(msg)[:80]}")
                if not self._quit_requested:
                    self._toast(f"启动失败：{str(msg)[:160]}", "error",
                                action="查看日志", callback=self._goto_log, sticky=True)
            if not self._quit_requested:
                self._refresh_exit(force=True)
        elif op == "stop":
            if ok:
                self._run_start = 0.0
                self._core_failed = ""
                self._activity_done("core", True, "内核已停止")
                self._toast("内核已停止", "success")
            else:
                msg = err or "停止内核失败"
                self.log(f"[ERR] 停止内核失败: {err}")
                self._activity_done("core", False, f"停止失败：{str(msg)[:80]}")
                if not self._quit_requested:
                    self._toast(f"停止失败：{str(msg)[:160]}", "error",
                                action="查看日志", callback=self._goto_log, sticky=True)
            if not self._quit_requested:
                self._refresh_exit(force=True)
        elif op == "reload":
            if ok:
                try:
                    self.log(f"规则条数 {len(self.core.rules)}")
                except Exception:                          # noqa: BLE001
                    pass
                self._clear_reload_pending()
                self._activity_done("core", True, "配置已重载")
                self._toast("配置已重载", "success")
            else:
                self.log(f"[ERR] 重载失败: {err}")
                self._activity_done("core", False, f"重载失败：{str(err)[:80]}")
                if not self._quit_requested:
                    self._toast(f"重载失败：{str(err)[:160]}", "error",
                                action="查看日志", callback=self._goto_log, sticky=True)
        if not self._quit_requested:
            self._refresh_exit_chip(force=True)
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
        failed = (not running) and (not busy) and bool(getattr(self, "_core_failed", ""))
        state = "busy" if busy else ("running" if running else ("failed" if failed else "stopped"))
        self.state_lab.setText(self._core_busy_text() if busy else
                               ("运行中" if running else ("启动失败" if failed else "已停止")))
        self._set_status_pill(state)
        toggle_text = self._core_toggle_text(running)
        self.btn_toggle.setText(toggle_text)
        self.btn_toggle.setObjectName("danger" if running else "primary")
        self.btn_toggle.setStyleSheet("")  # 让 objectName 样式生效
        self.btn_toggle.setEnabled(not busy)
        if hasattr(self, "btn_top_toggle"):
            if busy:
                top_text = self._core_busy_text()
            else:
                top_text = "断开" if running else "启动并连接"
            self.btn_top_toggle.setText(top_text)
            self.btn_top_toggle.setObjectName("topDanger" if running and not busy else "topPrimary")
            self.btn_top_toggle.setStyleSheet("")
            self.btn_top_toggle.setEnabled(not busy)
            _repolish(self.btn_top_toggle)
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
        self._set_brand_sub("mihomo 内核 · 按进程放行" + (f" · {ver}" if ver else ""))
        self._sync_mode_controls(probe=False)
        self._sync_home()
        self._sync_tray_panel()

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
        prev = self.theme
        new = "light" if prev == "dark" else "dark"
        self._apply_theme(new, save=True)
        self._toast("已切换为" + ("浅色" if new == "light" else "深色") + "皮肤", "success",
                    action="撤销", callback=lambda t=prev: self._apply_theme(t, save=True))

    def _apply_table_colors(self):
        """主题切换后刷新表格里直接设过 QColor 的单元格（收藏星、延迟、状态、详情）。"""
        tbl = getattr(self, "tbl_nodes", None)
        if tbl is None:
            return
        theme = self.theme
        keys = {"dim": "text3", "success": "success", "warning": "warning",
                "danger": "danger", "accent": "accent"}
        for row in range(tbl.rowCount()):
            for col in range(tbl.columnCount()):
                item = tbl.item(row, col)
                if item is None:
                    continue
                tag = item.data(Qt.UserRole + 1)
                if tag in keys:
                    item.setForeground(tk(theme, keys[tag]))

    def _apply_theme(self, theme: str, save: bool = False):
        self.theme = theme if theme in ("dark", "light") else "dark"
        app = QApplication.instance()
        if app:
            app.setStyleSheet(style_for(self.theme))
        self._apply_brand_title()
        if hasattr(self, "btn_theme"):
            self.btn_theme.setToolTip(
                "切换到深色皮肤" if self.theme == "light" else "切换到浅色皮肤"
            )
            self.btn_theme.setText("深色" if self.theme == "light" else "浅色")
        if hasattr(self, "logo_lab"):
            self.logo_lab.setPixmap(icon_pixmap(self.logo_lab.width() or 72, self.theme, dy=0))
        self._sync_settings_theme_button()
        self.setWindowIcon(app_icon(self.theme))
        if hasattr(self, "graph"):
            self.graph.set_theme(self.theme)
        if hasattr(self, "graph_dash"):
            self.graph_dash.set_theme(self.theme)
        if self._tray:
            self._tray.setIcon(app_icon(self.theme))
        if self._tray_panel is not None:
            self._tray_panel.set_palette(pal(self.theme))
            self._tray_panel.set_logo(icon_pixmap(40, self.theme, dy=0))
            for wd in [self._tray_panel] + self._tray_panel.findChildren(QWidget):
                try:
                    wd.style().unpolish(wd)
                    wd.style().polish(wd)
                except Exception:                            # noqa: BLE001
                    pass
            self._tray_panel.update()
        for wd in self.findChildren(Card):
            wd.set_theme(self.theme)
        for wd in self.findChildren(NavButton):
            wd.set_theme(self.theme)
        if hasattr(self, "dot") and hasattr(self.dot, "set_theme"):
            self.dot.set_theme(self.theme)
        self._apply_table_colors()
        for wd in self.findChildren(QWidget):
            try:
                wd.style().unpolish(wd)
                wd.style().polish(wd)
            except Exception:
                pass
        for wd in (getattr(self, "status_pill", None), getattr(self, "state_lab", None)):
            if wd is not None:
                _repolish(wd)
        self._set_dwm_titlebar()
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
        auto = self.cb_conn_auto.isChecked()
        drawer_open = bool(getattr(self, "_drawer_conn_id", "")) and getattr(self, "drawer", None) and self.drawer.is_open()
        if not auto and not drawer_open:
            self._sync_conn_pause_button()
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
            self._refresh_exit_chip()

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
        """追加一行；只有滚动条原本就在底部才跟着滚，用户上翻时累计新日志浮条。"""
        box = getattr(self, "logbox", None)
        if box is None:
            return
        sb = box.verticalScrollBar()
        at_bottom = sb.value() >= sb.maximum() - 4
        pos = sb.value()
        box.appendPlainText(text)
        if at_bottom:
            sb.setValue(sb.maximum())
            self._log_pending = 0
            if hasattr(self, "log_new_bar"):
                self.log_new_bar.setVisible(False)
        else:
            sb.setValue(pos)
            self._log_pending = int(getattr(self, "_log_pending", 0)) + 1
            if hasattr(self, "log_new_bar"):
                self.log_new_bar.setText(f"有 {self._log_pending} 条新日志 · 回到底部")
                self.log_new_bar.setVisible(True)

    def _set_log_level_filter(self, key: str):
        self._log_level_filter = str(key or "all")
        self._redraw_log()

    def _log_pass(self, line: str) -> bool:
        """过滤规则：关键字包含 + 级别 + 可选的「只看规则命中」。"""
        filt = getattr(self, "ed_log_filter", None)
        q = (filt.text() if filt is not None else "").strip().lower()
        only_match = bool(getattr(self, "cb_log_match", None) and self.cb_log_match.isChecked())
        if only_match and "match " not in line.lower():
            return False
        if q and q not in line.lower():
            return False
        lv = getattr(self, "_log_level_filter", "all")
        if lv != "all":
            low = line.lower()
            if lv == "warning":
                return ("level=warning" in low or " warn " in low or low.startswith("warn")
                        or "[warn" in low or "warning" in low)
            if lv == "error":
                return ("level=error" in low or "[err]" in low or " error" in low
                        or low.startswith("error") or "fatal" in low)
            if lv == "debug":
                return "level=debug" in low or "debug" in low
            if lv == "info":
                return not any(x in low for x in ("level=debug", "level=warning", "level=error",
                                                  "[err]", " fatal"))
        return True

    def _redraw_log(self, *_):
        box = getattr(self, "logbox", None)
        if box is None:
            return
        box.clear()
        for line in self._log_lines:
            if self._log_pass(line):
                box.appendPlainText(line)
        box.verticalScrollBar().setValue(box.verticalScrollBar().maximum())
        self._log_pending = 0
        if hasattr(self, "log_new_bar"):
            self.log_new_bar.setVisible(False)

    def _on_log_scroll(self, _val=0):
        box = getattr(self, "logbox", None)
        if box is None:
            return
        sb = box.verticalScrollBar()
        if sb.value() >= sb.maximum() - 4:
            self._log_pending = 0
            if hasattr(self, "log_new_bar"):
                self.log_new_bar.setVisible(False)

    def _log_jump_bottom(self):
        box = getattr(self, "logbox", None)
        if box is not None:
            box.verticalScrollBar().setValue(box.verticalScrollBar().maximum())
        self._log_pending = 0
        if hasattr(self, "log_new_bar"):
            self.log_new_bar.setVisible(False)

    def _copy_log_view(self):
        box = getattr(self, "logbox", None)
        txt = box.toPlainText() if box is not None else ""
        if not txt:
            self._toast("当前日志为空", "info")
            return
        QApplication.clipboard().setText(txt)
        self._toast(f"已复制当前日志 {len(txt.splitlines())} 行", "success")

    def _export_log_view(self):
        box = getattr(self, "logbox", None)
        txt = box.toPlainText() if box is not None else ""
        if not txt:
            self._toast("当前日志为空，没什么可导出的", "info")
            return
        from PySide6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getSaveFileName(
            self, "导出当前日志", str(self.root / f"fly-log-{time.strftime('%Y%m%d-%H%M%S')}.txt"),
            "文本文件 (*.txt);;所有文件 (*)")
        if not path:
            return
        try:
            pathlib.Path(path).write_text(txt, encoding="utf-8")
            self._toast(f"日志已导出：{path}", "success")
        except Exception as e:
            self._toast(f"导出失败：{e}", "error")

    def _clear_log(self, *_):
        self._log_lines.clear()
        if hasattr(self, "logbox"):
            self.logbox.clear()
        self._log_pending = 0
        if hasattr(self, "log_new_bar"):
            self.log_new_bar.setVisible(False)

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

    def _refresh_exit_chip(self, force: bool = False):
        """轻量刷新顶栏「出口」chip：只读 /proxies 的当前选中叶子，不查出口 IP。"""
        now = time.time()
        if not force and now - getattr(self, "_exit_chip_at", 0.0) < 4:
            self._update_exit_chip_text()
            return
        self._exit_chip_at = now
        if not self.core.is_running():
            self._current_node = ""
            self._update_exit_chip_text()
            if hasattr(self, "lab_exit"):
                self.lab_exit.setText("出口：内核未运行")
            if hasattr(self, "lab_d_exit"):
                self.lab_d_exit.setText("—")
            return
        try:
            data = self._api.call("/proxies").get("proxies") or {}
            node = resolve_proxy_leaf(data, str(self.cfg.get("proxy_group") or "节点选择"))
            if node:
                self._current_node = str(node)
                if hasattr(self, "lab_d_exit") and self.lab_d_exit.text() in ("—", "内核未运行", ""):
                    self.lab_d_exit.setText(self._current_node)
        except Exception:                                    # noqa: BLE001
            pass
        self._update_exit_chip_text()

    def _update_exit_chip_text(self):
        btn = getattr(self, "btn_exit_chip", None)
        if btn is None:
            return
        running = self.core.is_running()
        node = self._current_node if running else ""
        if not running or not node:
            btn.setText("出口 —  ▾")
            btn.setToolTip("内核未运行" if not running else "当前出口查询中 · 点击快速切换节点")
            if self._tray_panel is not None:
                self._tray_panel.set_exit(node if running else "", running)
            return
        narrow = self.width() < 920
        avail = 58 if narrow else 100
        elided = btn.fontMetrics().elidedText(node, Qt.ElideMiddle, max(24, avail))
        btn.setText(f"出口 {elided}  ▾")
        btn.setToolTip(f"当前出口：{node}\n点击快速切换节点")
        if self._tray_panel is not None:
            self._tray_panel.set_exit(node, True)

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
        if node:
            self._current_node = str(node)
            self._update_exit_chip_text()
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
        if self.tabs.currentWidget() is not getattr(self, "page_diag", None):
            return
        if self._diag_is_rules():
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
        """tone: "" 普通灰字 / "warn" 橙色（有新版本）/ "err" 红色（失败）/ "ok" 绿色（已是最新）。"""
        name = {"warn": "updateWarn", "err": "updateErr", "ok": "updateOk"}.get(tone, "sub")
        if self.lab_update_status.objectName() != name:
            self.lab_update_status.setObjectName(name)
            _repolish(self.lab_update_status)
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
            self._activity_start("updchk", "检查更新")
            self._event("检查更新…")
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
                self._activity_done("updchk", False, "检查更新失败")
                self._toast(msg[:160], "error", action="查看日志", callback=self._goto_log)
            else:
                self.log("[WARN] 自动检查更新失败：" + (err or "未知错误"))
            self._update_home_attention()
            return
        ver = str(rel.get("version") or "")
        if not updater.is_newer(ver, cur):
            self._update_info = None
            self.btn_update_go.setVisible(False)
            self._update_set_status(f"已是最新版本 v{cur}")
            if manual:
                self.log(f"[UPD] 已是最新版本 v{cur}（仓库最新 v{ver}）")
                self._activity_done("updchk", True, f"已是最新版本 v{cur}")
                self._toast(f"已是最新版本 v{cur}", "success")
            self._update_home_attention()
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
        if manual:
            self._activity_done("updchk", True, f"发现新版本 v{ver}")
            self._toast(f"发现新版本 v{ver}（当前 v{cur}）", "success",
                        action="去更新", callback=lambda: self._goto_update_card())
        if not manual:
            tip = (f"发现新版本 v{ver}，可在「概览 → 版本与更新」一键更新"
                   if updater.SUPPORTED else f"发现新版本 v{ver}，请到 GitHub 发布页下载")
            self._bubble("PigHoush Fly", tip)
        self._update_home_attention()

    def _goto_update_card(self):
        self._goto_setting("update_check")
        btn = getattr(self, "btn_update_go", None)
        if btn is not None and btn.isVisible():
            self._flash_widget(btn)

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
        self._activity_start("upddl", f"下载更新包 v{ver}")
        self._event(f"开始下载更新 v{ver}…")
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
            self._activity_update("upddl", f"{min(100, int(done * 100 / total))}% · {done // 1048576}/{total // 1048576} MB")
        else:
            self._update_set_status(f"正在下载更新包… {done // 1048576} MB")
            self._activity_update("upddl", f"{done // 1048576} MB")

    def _on_update_downloaded(self, info, err: str):
        self._update_busy = False
        if err or not info:
            self.pb_update.setVisible(False)
            self.btn_update_check.setEnabled(True)
            self.btn_update_go.setEnabled(True)
            msg = f"下载更新失败：{err or '未知错误'}"
            self._update_set_status(msg, "err")
            self.log("[ERR] " + msg)
            self._activity_done("upddl", False, "下载更新失败")
            self._toast(msg[:160], "error", action="查看日志", callback=self._goto_log, sticky=True)
            return
        ver = str(info.get("version") or "")
        self._update_set_status(f"v{ver} 已下载并通过 SHA256 校验，正在替换程序…")
        self.log(f"[UPD] 更新包就绪：{info.get('payload')}")
        self._activity_done("upddl", True, f"v{ver} 更新包已就绪")
        self._toast(f"v{ver} 已下载并通过校验，正在替换并重启", "success")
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
            self._toast(msg[:160], "error", action="查看日志", callback=self._goto_log, sticky=True)
            return False
        self.log(f"[UPD] 正在更新到 v{ver}：替换脚本 {script} 已启动，程序退出后自动替换并重启")
        self._quit()
        return True

    def _show(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit(self):
        self._hide_tray_panel()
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

"""PigHoush Fly 主界面（PySide6，深色，与 PigHoush 其它工具同一套视觉）。"""
import collections
import csv
import pathlib
import subprocess
import sys

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import (QAction, QBrush, QColor, QFont, QIcon, QLinearGradient,
                              QPainter, QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QFrame, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QListWidget, QMainWindow, QMenu, QMessageBox,
    QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QSplitter,
    QSizePolicy, QSystemTrayIcon, QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

import cfg as C
import nodes
import subs
import winproxy
from core import Api, ApiError, Core

STYLE = """
/* PigHoush Fly —— 对齐 _PigHoush UI 基座 深色基准
   --bg #16181d / --card #1f2229 / --field #262a33 / --line #2e323c
   --text #e8eaef / --muted #9aa1ad / --violet #4E9BE8 */
QWidget { background:#16181d; color:#e8eaef; font-family:"Microsoft YaHei UI","Segoe UI"; font-size:13px; }
QFrame#card { background:#1f2229; border:1px solid #2e323c; border-radius:12px; }
QFrame#topbar { background:#0f1218; border:none; border-bottom:1px solid #2e323c; }
QLabel#title { font-size:19px; font-weight:700; color:#e8eaef; background:transparent; letter-spacing:0.3px; }
QLabel#sub { color:#7a828e; font-size:11.5px; background:transparent; letter-spacing:0.4px; }
QLabel#sec { color:#9aa1ad; font-size:11.5px; font-weight:600; letter-spacing:1.2px; background:transparent; }
QLabel { background:transparent; }
QPushButton { background:#262a33; border:1px solid #3a3f4a; border-radius:8px; padding:6px 14px; color:#e8eaef; }
QPushButton:hover { background:#2e323c; border-color:#4E9BE8; }
QPushButton:pressed { background:#22262e; }
QPushButton:disabled { color:#7a828e; border-color:#2e323c; }
QPushButton#primary { background:#4E9BE8; border:1px solid #4E9BE8; color:#fff; font-weight:600; }
QPushButton#primary:hover { background:#63a9ee; border-color:#63a9ee; }
QPushButton#danger { background:#2a1b1e; border:1px solid #6b2f36; color:#f87171; }
QPushButton#danger:hover { background:#332024; }
QLineEdit, QSpinBox, QComboBox { background:#262a33; border:1px solid #3a3f4a; border-radius:8px; padding:5px 8px; color:#e8eaef; selection-background-color:#4E9BE8; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border-color:#4E9BE8; }
QComboBox::drop-down { border:none; width:18px; }
QComboBox QAbstractItemView { background:#1f2229; border:1px solid #3a3f4a; selection-background-color:#2e323c; }
QPlainTextEdit { background:#1a1d23; border:1px solid #2e323c; border-radius:10px; color:#9aa1ad; font-family:Consolas,"JetBrains Mono"; font-size:12px; selection-background-color:#4E9BE8; }
QTableWidget { background:#1f2229; border:none; gridline-color:#2e323c; selection-background-color:#262a33; selection-color:#e8eaef; }
QTableWidget::item { padding:4px 6px; }
QHeaderView::section { background:#22262e; color:#9aa1ad; border:none; border-bottom:1px solid #2e323c; padding:6px; font-size:12px; }
QListWidget { background:#1f2229; border:1px solid #2e323c; border-radius:10px; }
QListWidget::item { padding:7px 6px; color:#9aa1ad; }
QListWidget::item:selected { background:#262a33; color:#e8eaef; border-left:2px solid #4E9BE8; }
QTabWidget::pane { border:none; background:#16181d; }
QTabBar::tab { background:transparent; color:#9aa1ad; padding:8px 18px; border:none; border-bottom:2px solid transparent; }
QTabBar::tab:selected { color:#e8eaef; border-bottom:2px solid #4E9BE8; }
QTabBar::tab:hover { color:#e8eaef; }
QCheckBox { padding:3px 4px; color:#e8eaef; }
QCheckBox::indicator { width:14px; height:14px; border:1px solid #3a3f4a; border-radius:4px; background:#262a33; }
QCheckBox::indicator:checked { background:#4E9BE8; border-color:#4E9BE8; }
QScrollArea { border:none; background:transparent; }
QScrollBar:vertical { background:transparent; width:9px; margin:0; }
QScrollBar::handle:vertical { background:rgba(148,163,184,0.22); border-radius:4px; min-height:28px; }
QScrollBar::handle:vertical:hover { background:rgba(148,163,184,0.34); }
QScrollBar::add-line, QScrollBar::sub-line { height:0; }
QSplitter::handle { background:#2e323c; }
"""

ASSETS = pathlib.Path(__file__).resolve().parent / "assets"


def icon_pixmap(size: int = 64) -> QPixmap:
    """品牌 logo（方形透明版）；读不到就退回字母 P，不影响启动。"""
    for name in ("logo.png", "logo-white.png"):
        f = ASSETS / name
        if f.exists():
            pm = QPixmap(str(f))
            if not pm.isNull():
                return pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#4E9BE8"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, size - 4, size - 4, 14, 14)
    p.setPen(QColor("#ffffff"))
    f = QFont("Microsoft YaHei UI", int(size * 0.42))
    f.setBold(True)
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, "P")
    p.end()
    return pm


def app_icon() -> QIcon:
    ico = ASSETS / "app.ico"
    if ico.exists():
        ic = QIcon(str(ico))
        if not ic.isNull():
            return ic
    return QIcon(icon_pixmap(64))


def running_processes() -> list[str]:
    try:
        out = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True, timeout=12,
        ).stdout.decode("gbk", "ignore")
        names = {row[0].strip().lower() for row in csv.reader(out.splitlines()) if row}
        return sorted(n for n in names if n.endswith(".exe"))
    except Exception:
        return []


class RateGraph(QWidget):
    """基座式速率趋势曲线：向下填充面积 + 描边，滚动 60 秒。

    视觉照 _PigHoush UI 基座 monitor.js 的曲线：深底 #1a1d23、淡网格、
    面积渐变由实到透、2px 描边；下行 #4E9BE8，上行 #4ade80。
    """

    N = 60
    DOWN = QColor("#4E9BE8")
    UP = QColor("#4ade80")

    def __init__(self):
        super().__init__()
        self.up = collections.deque([0.0] * self.N, maxlen=self.N)
        self.down = collections.deque([0.0] * self.N, maxlen=self.N)
        self.setMinimumHeight(108)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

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
        p.setBrush(QColor("#1a1d23"))
        p.drawRoundedRect(r, 10, 10)

        top = r.top() + 26
        bot = r.bottom() - 10
        h = max(1, bot - top)
        left = r.left() + 10
        right = r.right() - 10
        w = max(1, right - left)

        # 网格
        p.setPen(QPen(QColor(148, 163, 184, 26), 1))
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
        p.setPen(QColor("#9aa1ad"))
        f = QFont("Microsoft YaHei UI", 8)
        p.setFont(f)
        p.drawText(r.adjusted(12, 7, 0, 0), Qt.AlignTop | Qt.AlignLeft, "速率趋势 · 近 60 秒")
        p.setFont(QFont("Consolas", 8))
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

    def __init__(self, api, name: str, sig: _DelaySignals):
        super().__init__()
        self.api = api
        self.name = name
        self.sig = sig

    def run(self):
        try:
            ms = nodes.delay(self.api, self.name)
        except Exception:
            ms = None
        self.sig.one.emit(self.name, ms)
        self.sig.done.emit()


class MainWindow(QMainWindow):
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
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(8)

        self.setWindowTitle("PigHoush Fly")
        self.setWindowIcon(app_icon())
        self.resize(920, 720)
        self._build()

        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self.timer.start()
        self.refresh_processes()

        if self.cfg.get("autostart"):
            QTimer.singleShot(600, self._start_core)

    # ---------------- UI ----------------
    def _build_topbar(self) -> QFrame:
        """基座顶栏：品牌区（logo + 名称 + 副标题）+ 监控条 + 状态。"""
        bar = QFrame()
        bar.setObjectName("topbar")
        bar.setFixedHeight(66)
        row = QHBoxLayout(bar)
        row.setContentsMargins(18, 9, 18, 9)
        row.setSpacing(13)

        logo = QLabel()
        logo.setPixmap(icon_pixmap(42))
        logo.setFixedSize(42, 42)
        logo.setStyleSheet("background:transparent;")
        row.addWidget(logo)

        tbox = QVBoxLayout()
        tbox.setSpacing(1)
        t = QLabel('PigHoush <span style="color:#4E9BE8;">Fly</span>')
        t.setObjectName("title")
        tbox.addWidget(t)
        self.sub = QLabel("mihomo 内核 · 按进程放行")
        self.sub.setObjectName("sub")
        tbox.addWidget(self.sub)
        row.addLayout(tbox)
        row.addStretch(1)

        self.dot = QLabel("●")
        self.dot.setStyleSheet("color:#7a828e; font-size:16px; background:transparent;")
        row.addWidget(self.dot)
        self.state_lab = QLabel("已停止")
        self.state_lab.setObjectName("sub")
        row.addWidget(self.state_lab)
        return bar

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
        self.cb_tun = QCheckBox("TUN 模式（需管理员）")
        self.cb_tun.setToolTip(
            "系统代理入站时内核拿不到进程名，PROCESS 规则会被跳过；\n"
            "开启 TUN 后流量从虚拟网卡进入，进程白名单才真正生效。"
        )
        self.cb_tun.setChecked(bool(self.cfg.get("tun")))
        self.cb_tun.stateChanged.connect(self._save_form)
        row2.addSpacing(10)
        row2.addWidget(self.cb_tun)
        row2.addStretch(1)

        self.btn_sysproxy = QPushButton("设为系统代理")
        self.btn_sysproxy.clicked.connect(self._set_system_proxy)
        row2.addWidget(self.btn_sysproxy)
        self.btn_restore = QPushButton("还原系统代理")
        self.btn_restore.setObjectName("danger")
        self.btn_restore.clicked.connect(self._restore_system_proxy)
        row2.addWidget(self.btn_restore)
        ctl.layout_.addLayout(row2)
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
        self.new_name.setPlaceholderText("手动添加：chrome.exe 或 re:^firefox")
        addrow.addWidget(self.new_name, 1)
        btn_add = QPushButton("添加")
        btn_add.clicked.connect(self._add_manual)
        addrow.addWidget(btn_add)
        wl.layout_.addLayout(addrow)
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
        outer.addWidget(st)

        # 日志
        self.logbox = QPlainTextEdit()
        self.logbox.setReadOnly(True)
        self.logbox.setMaximumBlockCount(600)
        self.logbox.setFixedHeight(110)
        outer.addWidget(self.logbox)

        self.tabs.addTab(page_overview, "概览")
        self.tabs.addTab(self._build_subs_page(), "订阅")
        self.tabs.addTab(self._build_nodes_page(), "节点")

        root = QWidget()
        col = QVBoxLayout(root)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self._build_topbar())
        col.addWidget(self.tabs, 1)
        self.setCentralWidget(root)
        self._sync_sub_label()
        self._build_tray()
        self._sync_labels()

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
        btn_import = QPushButton("导入并启用")
        btn_import.setObjectName("primary")
        btn_import.clicked.connect(self._import_subscription)
        row.addWidget(btn_import)
        card.layout_.addLayout(row)

        row2 = QHBoxLayout()
        btn_copy = QPushButton("复制当前地址")
        btn_copy.clicked.connect(self._copy_url)
        row2.addWidget(btn_copy)
        btn_update = QPushButton("更新订阅")
        btn_update.clicked.connect(self._update_subscription)
        row2.addWidget(btn_update)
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
        outer.addWidget(card)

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

    def _sync_sub_label(self):
        m = subs.meta(self.root, self.cfg)
        if not m.get("exists"):
            self.lab_sub.setText("还没有订阅。粘贴地址后点「导入并启用」。")
            return
        t = m.get("mtime")
        import time as _t
        when = _t.strftime("%Y-%m-%d %H:%M", _t.localtime(t)) if t else "—"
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
        self.log("开始下载订阅…")
        try:
            text = subs.download(url)
        except subs.SubsError as e:
            self.log(f"[ERR] {e}")
            QMessageBox.critical(self, "下载失败", str(e))
            return
        try:
            stats = subs.save(self.root, self.cfg, text, url=url)
        except subs.SubsError as e:
            self.log(f"[ERR] {e}")
            QMessageBox.critical(self, "订阅格式不对", str(e))
            return
        self.cfg["subscription_label"] = self.cfg.get("subscription_label") or ""
        C.save(self.cfg)
        self.log(
            f"订阅已导入：节点 {stats['proxies']} 个 / 组 {stats['groups']} 个 / 规则 {stats['rules']} 条"
        )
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
            stats = subs.save(self.root, self.cfg, text, url="")
        except Exception as e:
            self.log(f"[ERR] 导入失败: {e}")
            QMessageBox.critical(self, "导入失败", str(e))
            return
        C.save(self.cfg)
        self.log(f"已从文件导入：节点 {stats['proxies']} 个 / 组 {stats['groups']} 个")
        self._sync_sub_label()
        self._load_nodes()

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
        self.btn_test.clicked.connect(self._test_group)
        bar.addWidget(self.btn_test)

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
        outer.addWidget(self.lab_nodes)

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

    def _test_group(self):
        if not self.core.is_running():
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
        self._speed_sig = _DelaySignals(self)
        self._speed_sig.one.connect(self._on_delay)
        self._speed_sig.done.connect(self._on_delay_done)
        for name in names:
            self._pool.start(_DelayTask(self._api, name, self._speed_sig))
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
        total = self.tbl_nodes.rowCount()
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
        val.setStyleSheet("font-size:18px; font-weight:600; color:#f2f6ff;")
        box.addWidget(lab)
        box.addWidget(val)
        row.addLayout(box)
        row.addSpacing(34)
        return val

    def _build_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self._tray = QSystemTrayIcon(QIcon(icon_pixmap(64)), self)
        self._tray.setToolTip("PigHoush Fly")
        menu = QMenu()
        act_show = QAction("显示窗口", self)
        act_show.triggered.connect(self._show)
        menu.addAction(act_show)
        self.act_toggle = QAction("启动内核", self)
        self.act_toggle.triggered.connect(self._toggle_core)
        menu.addAction(self.act_toggle)
        menu.addSeparator()
        act_quit = QAction("退出", self)
        act_quit.triggered.connect(self._quit)
        menu.addAction(act_quit)
        self._tray.setContextMenu(menu)
        self._tray.activated.connect(lambda r: self._show() if r == QSystemTrayIcon.Trigger else None)
        self._tray.show()

    # ---------------- 白名单 ----------------
    def refresh_processes(self):
        procs = running_processes()
        saved = [str(x) for x in (self.cfg.get("whitelist") or [])]
        extras = [s for s in saved if s not in procs]

        for cb, _ in list(self._rows.values())[:]:
            cb.setParent(None)
            cb.deleteLater()
        self._rows = {}

        for name in procs + extras:
            cb = QCheckBox(name)
            cb.setChecked(name in saved)
            cb.stateChanged.connect(self._toggle_whitelist)
            self.host_layout.insertWidget(self.host_layout.count() - 1, cb)
            self._rows[name] = (cb, name in procs)
            cb.setStyleSheet("color:#d8dee9;" if name in procs else "color:#6b7688;")
        self._filter_rows(self.search.text())

    def _filter_rows(self, text: str):
        q = (text or "").strip().lower()
        for name, (cb, _) in self._rows.items():
            cb.setVisible(not q or q in name)

    def _toggle_whitelist(self):
        names = [n for n, (cb, _) in self._rows.items() if cb.isChecked()]
        self.cfg["whitelist"] = sorted(names, key=str.lower)
        C.save(self.cfg)
        self.log(f"白名单更新（{len(names)} 项）")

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
    def _save_form(self, *_):
        self.cfg["policy"] = self.policy.currentData()
        self.cfg["port"] = int(self.sp_port.value())
        self.cfg["controller_port"] = int(self.sp_ctrl.value())
        self.cfg["tun"] = bool(self.cb_tun.isChecked())
        C.save(self.cfg)
        self._sync_labels()
        if self.core.is_running():
            self.log("配置已保存；点「重载规则」生效")

    def _sync_labels(self):
        self.addr.setText(f"本地代理  127.0.0.1:{self.cfg['port']}")
        if self.cfg.get("tun") and not winproxy.is_admin():
            self.addr.setText("TUN 需管理员权限，请用管理员身份运行 start.bat")

    # ---------------- 动作 ----------------
    def _toggle_core(self):
        if self.core.is_running():
            self.core.stop()
        else:
            self._start_core()
        self._sync_state()

    def _start_core(self):
        try:
            self.core.start()
        except Exception as e:
            self.log(f"[ERR] {e}")
            QMessageBox.critical(self, "启动失败", str(e))
        self._sync_state()

    def _reload(self):
        try:
            self.core.reload()
            self.log(f"规则条数 {len(self.core.rules)}")
        except Exception as e:
            self.log(f"[ERR] 重载失败: {e}")

    def _sync_state(self):
        running = self.core.is_running()
        self.state_lab.setText("运行中" if running else "已停止")
        self.dot.setStyleSheet(
            "color:#3ba55d; font-size:16px;" if running else "color:#5a6478; font-size:16px;"
        )
        self.btn_toggle.setText("停止内核" if running else "启动内核")
        self.btn_toggle.setObjectName("danger" if running else "primary")
        self.btn_toggle.setStyleSheet("")  # 让 objectName 样式生效
        if self._tray:
            self.act_toggle.setText("停止内核" if running else "启动内核")
        ver = self.core.version() if running else ""
        self.sub.setText("mihomo 内核 · 按进程放行" + (f" · {ver}" if ver else ""))

    def _set_system_proxy(self):
        if not self.core.is_running():
            QMessageBox.warning(self, "先启动内核", "内核没运行，设系统代理会立刻断网。")
            return
        ok = QMessageBox.question(
            self, "改写系统代理",
            f"将把 Windows 系统代理指向 127.0.0.1:{self.cfg['port']}。\n"
            "如果 FlClash 等其它代理软件正在用系统代理，会被覆盖。继续？",
        )
        if ok != QMessageBox.Yes:
            return
        winproxy.snapshot(self.root)
        winproxy.enable(f"127.0.0.1:{self.cfg['port']}")
        self.log("系统代理已设为 127.0.0.1:%s" % self.cfg["port"])

    def _restore_system_proxy(self):
        self.log(winproxy.restore(self.root))

    def _tick(self):
        running = self.core.is_running()
        if not running:
            self._sync_state()
            return
        conns = self.core.connections()
        up = sum(int(c.get("upload") or 0) for c in conns)
        down = sum(int(c.get("download") or 0) for c in conns)
        self.lab_conn.setText(str(len(conns)))
        d_up = max(0, up - self._last_up)
        d_down = max(0, down - self._last_down)
        self.lab_up.setText(self._rate(d_up))
        self.lab_down.setText(self._rate(d_down))
        self.graph.push(d_up, d_down)
        self._last_up, self._last_down = up, down
        self._sync_state()

    @staticmethod
    def _rate(delta: int) -> str:
        v = max(0, int(delta))
        if v < 1024:
            return f"{v} B/s"
        if v < 1024 * 1024:
            return f"{v / 1024:.1f} KB/s"
        return f"{v / 1024 / 1024:.2f} MB/s"

    def log(self, text: str):
        import time as _t
        self.logbox.appendPlainText(f"[{_t.strftime('%H:%M:%S')}] {text}")

    def _show(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit(self):
        if self.cfg.get("system_proxy_on_exit") == "restore":
            try:
                winproxy.restore(self.root)
            except Exception:
                pass
        try:
            self.core.stop()
        except Exception:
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


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(STYLE)
    w = MainWindow()
    w.show()
    return app.exec()

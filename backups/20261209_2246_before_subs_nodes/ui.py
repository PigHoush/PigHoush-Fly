"""PigHoush Proxy 主界面（PySide6，深色，与 PigHoush 其它工具同一套视觉）。"""
import csv
import pathlib
import subprocess
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea,
    QSpinBox, QSystemTrayIcon, QVBoxLayout, QWidget,
)

import cfg as C
import winproxy
from core import Api, ApiError, Core

STYLE = """
QWidget { background:#0b0e13; color:#d8dee9; font-family:"Microsoft YaHei UI","Segoe UI"; font-size:13px; }
QFrame#card { background:#121722; border:1px solid #1e2635; border-radius:10px; }
QLabel#title { font-size:20px; font-weight:600; color:#f2f6ff; }
QLabel#sub { color:#7b8798; font-size:12px; }
QLabel#sec { color:#8fa3c0; font-size:12px; font-weight:600; letter-spacing:1px; }
QPushButton { background:#1b2434; border:1px solid #2b3648; border-radius:7px; padding:6px 14px; }
QPushButton:hover { background:#233047; }
QPushButton#primary { background:#2f6df6; border:1px solid #2f6df6; color:#fff; font-weight:600; }
QPushButton#primary:hover { background:#3d7bff; }
QPushButton#danger { background:#3a1e22; border:1px solid #6b2f36; color:#ff9aa6; }
QLineEdit, QSpinBox, QComboBox { background:#0e131c; border:1px solid #232c3b; border-radius:7px; padding:5px 8px; }
QPlainTextEdit { background:#080b10; border:1px solid #1b2231; border-radius:8px; color:#8fa3c0; font-family:Consolas; font-size:12px; }
QScrollArea { border:none; }
QCheckBox { padding:3px 4px; }
QCheckBox::indicator { width:14px; height:14px; }
QComboBox QAbstractItemView { background:#121722; selection-background-color:#233047; }
"""


def icon_pixmap(size: int = 64) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#2f6df6"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, size - 4, size - 4, 14, 14)
    p.setPen(QColor("#ffffff"))
    f = QFont("Microsoft YaHei UI", int(size * 0.42))
    f.setBold(True)
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, "P")
    p.end()
    return pm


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

        self.setWindowTitle("PigHoush Proxy")
        self.setWindowIcon(QIcon(icon_pixmap(64)))
        self.resize(880, 700)
        self._build()

        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self.timer.start()
        self.refresh_processes()

        if self.cfg.get("autostart"):
            QTimer.singleShot(600, self._start_core)

    # ---------------- UI ----------------
    def _build(self):
        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(12)

        # 头部
        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(icon_pixmap(44))
        head.addWidget(logo)
        tbox = QVBoxLayout()
        tbox.setSpacing(0)
        t = QLabel("PigHoush Proxy")
        t.setObjectName("title")
        self.sub = QLabel("内核 mihomo · 按进程放行")
        self.sub.setObjectName("sub")
        tbox.addWidget(t)
        tbox.addWidget(self.sub)
        head.addLayout(tbox)
        head.addStretch(1)
        self.dot = QLabel("●")
        self.dot.setStyleSheet("color:#5a6478; font-size:16px;")
        head.addWidget(self.dot)
        self.state_lab = QLabel("已停止")
        self.state_lab.setObjectName("sub")
        head.addWidget(self.state_lab)
        outer.addLayout(head)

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
        outer.addWidget(st)

        # 日志
        self.logbox = QPlainTextEdit()
        self.logbox.setReadOnly(True)
        self.logbox.setMaximumBlockCount(600)
        self.logbox.setFixedHeight(110)
        outer.addWidget(self.logbox)

        self.setCentralWidget(central)
        self._build_tray()
        self._sync_labels()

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
        self._tray.setToolTip("PigHoush Proxy")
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
        self.sub.setText("内核 mihomo · 按进程放行" + (f" · {ver}" if ver else ""))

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
        self.lab_up.setText(self._rate(up - self._last_up))
        self.lab_down.setText(self._rate(down - self._last_down))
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
                self._tray.showMessage("PigHoush Proxy", "已缩到托盘，右键图标可退出")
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

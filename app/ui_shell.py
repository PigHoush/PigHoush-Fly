"""Fly 新交互外壳组件（阶段 1+2）：Toast、浮层、命令面板、右侧检查器抽屉。

只依赖 PySide6，不 import ui，避免循环依赖；所有颜色交给 app 级 QSS（style_for）里的
墨光蓝调令牌，本文件不写死色值。
"""
import collections
import traceback

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)


class ClickableFrame(QFrame):
    """可点击的 QFrame：状态胶囊用，QSS 仍按 QFrame#statusPill 命中。"""
    clicked = Signal()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class Toast(QFrame):
    """单条 Toast：默认 2.8 秒自动消失；sticky 用于错误。悬停暂停计时。"""
    closed = Signal(object)

    TIMEOUT_MS = 2800

    def __init__(self, parent, text: str, kind: str = "info", action: str = "",
                 callback=None, sticky: bool = False):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setProperty("kind", kind if kind in ("info", "success", "warning", "error") else "info")
        self.setFixedWidth(360)
        self._callback = callback
        self._closing = False
        self._sticky = bool(sticky)

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 10, 8, 10)
        row.setSpacing(8)
        icon = QLabel({"success": "✓", "error": "!", "warning": "!", "info": "i"}.get(kind, "i"))
        icon.setObjectName("toastIcon")
        icon.setProperty("kind", self.property("kind"))
        icon.setFixedWidth(16)
        icon.setAlignment(Qt.AlignCenter)
        row.addWidget(icon, 0, Qt.AlignTop)
        self.lab = QLabel(text)
        self.lab.setObjectName("toastText")
        self.lab.setWordWrap(True)
        self.lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row.addWidget(self.lab, 1)
        self.btn_action = QPushButton(action)
        self.btn_action.setObjectName("toastAction")
        self.btn_action.setCursor(Qt.PointingHandCursor)
        self.btn_action.setVisible(bool(action))
        self.btn_action.clicked.connect(self._on_action)
        row.addWidget(self.btn_action, 0, Qt.AlignVCenter)
        btn_close = QPushButton("×")
        btn_close.setObjectName("toastClose")
        btn_close.setFixedSize(22, 22)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.clicked.connect(self.close_toast)
        row.addWidget(btn_close, 0, Qt.AlignTop)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.close_toast)
        if not sticky:
            self._timer.start(self.TIMEOUT_MS)
        self.adjustSize()

    def _on_action(self):
        cb = self._callback
        self.close_toast()
        if cb is not None:
            QTimer.singleShot(0, cb)

    def close_toast(self):
        if self._closing:
            return
        self._closing = True
        self._timer.stop()
        self.closed.emit(self)

    def enterEvent(self, event):
        self._timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if not self._closing and not self._sticky:
            # 悬停后离开：重新给足一个完整窗口，不立刻消失
            self._timer.start(self.TIMEOUT_MS)
        super().leaveEvent(event)


class ToastManager(QObject):
    """管理右下角 Toast 栈；抽屉打开时 right_inset 右移，避免压住抽屉按钮。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.host = parent
        self._toasts = []
        self._right_inset = 0
        parent.installEventFilter(self)

    def show_toast(self, text: str, kind: str = "info", action: str = "",
                   callback=None, sticky: bool = False):
        t = Toast(self.host, str(text), kind=kind, action=action,
                  callback=callback, sticky=sticky)
        t.closed.connect(self._on_closed)
        self._toasts.append(t)
        t.show()
        t.raise_()
        self.reposition()
        return t

    def _on_closed(self, toast):
        try:
            self._toasts.remove(toast)
        except ValueError:
            pass
        toast.hide()
        toast.deleteLater()
        self.reposition()

    def set_right_inset(self, px: int):
        self._right_inset = max(0, int(px))
        self.reposition()

    def clear(self):
        for t in list(self._toasts):
            t.close_toast()

    def reposition(self):
        try:
            w, h = self.host.width(), self.host.height()
        except Exception:                                    # noqa: BLE001
            return
        y = h - 24
        for t in reversed(self._toasts):
            t.adjustSize()
            x = w - 24 - self._right_inset - t.width()
            y -= t.height()
            t.move(max(8, x), max(8, y))
            y -= 10

    def eventFilter(self, obj, event):
        if obj is self.host and event.type() == QEvent.Resize:
            self.reposition()
        return False


class OverlayPopover(QFrame):
    """挂在主窗口内容根上的浮层（状态/出口/活动共用），跟随锚点控件定位。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("popover")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setVisible(False)
        self.anchor_widget = None
        self.kind = ""
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(12, 12, 12, 12)
        self._lay.setSpacing(8)
        self._content = None

    def set_content(self, widget):
        if self._content is not None:
            self._content.hide()
            self._content.setParent(None)
            self._content.deleteLater()
        self._content = widget
        self._lay.addWidget(widget)

    def show_below(self, anchor, width: int = 360, max_height: int = 480, align: str = "left"):
        self.anchor_widget = anchor
        self.setFixedWidth(int(width))
        self._lay.activate()
        hint = self.sizeHint()
        h = min(max(64, hint.height()), int(max_height))
        self.setFixedHeight(h)
        root = self.parentWidget()
        pos = anchor.mapTo(root, QPoint(0, anchor.height() + 6))
        x = pos.x()
        if align == "right":
            x = pos.x() + anchor.width() - width
        x = max(8, min(x, max(8, root.width() - width - 8)))
        y = pos.y()
        if y + h > root.height() - 8:
            y = max(8, root.height() - h - 8)
        self.move(x, y)
        self.show()
        self.raise_()


class CommandPalette(QDialog):
    """Ctrl+K 命令面板：分组结果 + 模糊匹配 + ↑↓/Enter/Esc。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("paletteDialog")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setWindowModality(Qt.WindowModal)
        self.setFixedWidth(620)
        self._commands = []
        self._rows = []
        self._colors = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 6)
        outer.setSpacing(6)
        self.search = QLineEdit()
        self.search.setObjectName("paletteSearch")
        self.search.setPlaceholderText("搜索操作、页面、节点或设置…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._refresh)
        self.search.installEventFilter(self)
        outer.addWidget(self.search)
        self.list = QListWidget()
        self.list.setObjectName("paletteList")
        self.list.setFocusPolicy(Qt.NoFocus)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setMinimumHeight(180)
        self.list.setMaximumHeight(390)
        self.list.itemClicked.connect(self._on_item_clicked)
        outer.addWidget(self.list, 1)
        hint = QLabel("↑↓ 选择 · Enter 执行 · Esc 关闭")
        hint.setObjectName("paletteHint")
        outer.addWidget(hint)

    def open_with(self, commands: list, colors: dict):
        self._commands = list(commands or [])
        self._colors = dict(colors or {})
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self._refresh("")
        self.adjustSize()
        self.setFixedWidth(620)
        self.setFixedHeight(480)
        par = self.parent()
        if par is not None:
            pg = par.mapToGlobal(QPoint(0, 0))
            x = pg.x() + max(0, (par.width() - 620) // 2)
            y = pg.y() + 76
            self.move(x, y)
        self.open()
        self.raise_()
        self.activateWindow()
        self.search.setFocus()

    @staticmethod
    def _matches(cmd: dict, q: str) -> bool:
        if not q:
            return True
        hay = " ".join(str(cmd.get(k, "")) for k in ("group", "title", "sub", "keywords")).lower()
        if q in hay:
            return True
        it = iter(hay)
        return all(ch in it for ch in q)

    def _refresh(self, query: str = ""):
        q = (query or "").strip().lower()
        self.list.clear()
        self._rows = []
        groups = {}
        for c in self._commands:
            if self._matches(c, q):
                groups.setdefault(str(c.get("group") or "操作"), []).append(c)
        dim = QColor(self._colors.get("text3") or "#72849B")
        order = ["操作", "页面", "模式", "节点", "设置"]
        for g in order + [x for x in groups if x not in order]:
            if g not in groups:
                continue
            hdr = QListWidgetItem(g)
            hdr.setFlags(Qt.NoItemFlags)
            hdr.setForeground(dim)
            self.list.addItem(hdr)
            for c in groups[g][:30]:
                text = str(c.get("title") or "")
                if c.get("shortcut"):
                    text += f"    {c['shortcut']}"
                if c.get("sub"):
                    text += f"   {c['sub']}"
                enabled = bool(c.get("enabled", True))
                if not enabled and c.get("reason"):
                    text += f"   （{c['reason']}）"
                item = QListWidgetItem(text)
                item.setData(Qt.UserRole, c)
                if not enabled:
                    item.setFlags(Qt.ItemIsEnabled)
                    item.setForeground(dim)
                self.list.addItem(item)
                self._rows.append((self.list.count() - 1, c))
        if not self._rows:
            empty = QListWidgetItem("没有匹配的命令")
            empty.setFlags(Qt.NoFlags)
            empty.setForeground(dim)
            self.list.addItem(empty)
            return
        for idx, c in self._rows:
            if c.get("enabled", True):
                self.list.setCurrentRow(idx)
                break
        else:
            self.list.setCurrentRow(-1)

    def _move(self, delta: int):
        selectable = [idx for idx, c in self._rows if c.get("enabled", True)]
        if not selectable:
            return
        cur = self.list.currentRow()
        if cur in selectable:
            pos = selectable.index(cur) + delta
        else:
            pos = 0 if delta > 0 else len(selectable) - 1
        pos = max(0, min(len(selectable) - 1, pos))
        self.list.setCurrentRow(selectable[pos])
        self.list.scrollToItem(self.list.item(selectable[pos]))

    def _activate(self, item):
        if item is None:
            return
        c = item.data(Qt.UserRole)
        if not isinstance(c, dict) or not c.get("enabled", True):
            return
        self.accept()
        QTimer.singleShot(0, lambda cmd=c: self._run(cmd))

    @staticmethod
    def _run(cmd: dict):
        cb = cmd.get("callback")
        if cb is None:
            return
        try:
            cb()
        except Exception:                                    # noqa: BLE001
            traceback.print_exc()

    def _on_item_clicked(self, item):
        self._activate(item)

    def eventFilter(self, obj, event):
        if obj is self.search and event.type() == QEvent.KeyPress:
            key = event.key()
            if key == Qt.Key_Down:
                self._move(1)
                return True
            if key == Qt.Key_Up:
                self._move(-1)
                return True
            if key in (Qt.Key_Return, Qt.Key_Enter):
                self._activate(self.list.currentItem())
                return True
            if key == Qt.Key_Escape:
                self.reject()
                return True
        return super().eventFilter(obj, event)


class InspectorDrawer(QFrame):
    """右侧检查器抽屉：宽屏浮在主内容右缘，不重建导航/筛选/滚动位置。"""
    closeRequested = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("drawer")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(380)
        self.setVisible(False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QFrame()
        head.setObjectName("drawerHead")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(16, 12, 10, 10)
        hl.setSpacing(8)
        self.title = QLabel("详情")
        self.title.setObjectName("drawerTitle")
        hl.addWidget(self.title, 1)
        btn = QPushButton("×")
        btn.setObjectName("icon")
        btn.setFixedSize(28, 28)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setToolTip("关闭（Esc）")
        btn.clicked.connect(self.closeRequested.emit)
        hl.addWidget(btn)
        lay.addWidget(head)
        line = QFrame()
        line.setObjectName("drawerLine")
        line.setFixedHeight(1)
        lay.addWidget(line)
        self.body = QScrollArea()
        self.body.setWidgetResizable(True)
        self.body.setFrameShape(QFrame.NoFrame)
        self.body.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lay.addWidget(self.body, 1)

    def open_drawer(self, title: str, content):
        self.title.setText(str(title))
        old = self.body.takeWidget()
        if old is not None:
            old.deleteLater()
        self.body.setWidget(content)
        self.show()
        self.raise_()

    def close_drawer(self):
        self.hide()
        w = self.body.takeWidget()
        if w is not None:
            w.deleteLater()

    def is_open(self) -> bool:
        return self.isVisible()


def _repolish_local(w):
    try:
        w.style().unpolish(w)
        w.style().polish(w)
        w.update()
    except Exception:                                        # noqa: BLE001
        pass


class Sparkline(QWidget):
    """托盘快面板里的 60 秒迷你速率曲线：只画下行/上行两条面积线，不画坐标文字。"""

    N = 60

    def __init__(self, palette: dict = None):
        super().__init__()
        self.up = collections.deque([0.0] * self.N, maxlen=self.N)
        self.down = collections.deque([0.0] * self.N, maxlen=self.N)
        self._pal = dict(palette or {})
        self.setFixedHeight(46)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_palette(self, palette: dict):
        self._pal = dict(palette or {})
        self.update()

    def push(self, up_bps, down_bps):
        self.up.append(max(0.0, float(up_bps or 0)))
        self.down.append(max(0.0, float(down_bps or 0)))
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        bg = QColor(self._pal.get("surface2") or "#1E2836")
        border = QColor(self._pal.get("border") or "#283446")
        body = QPainterPath()
        body.addRoundedRect(r, 8, 8)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawPath(body)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(border, 1))
        p.drawPath(body)
        grid = QColor(self._pal.get("text3") or "#72849B")
        grid.setAlpha(42)
        p.setPen(QPen(grid, 1))
        p.drawLine(QPointF(r.left() + 8, r.center().y()),
                   QPointF(r.right() - 8, r.center().y()))
        peak = max(max(self.up), max(self.down), 1.0)
        scale = max(peak * 1.25, 64 * 1024)
        left = r.left() + 8
        right = r.right() - 8
        top = r.top() + 6
        bot = r.bottom() - 6
        w = max(1.0, right - left)
        h = max(1.0, bot - top)
        step = w / (self.N - 1)

        def draw(data, key, fallback):
            color = QColor(self._pal.get(key) or fallback)
            pts = []
            for i, v in enumerate(data):
                x = left + i * step
                y = bot - min(1.0, float(v) / scale) * h
                pts.append((x, y))
            line = QPainterPath(QPointF(*pts[0]))
            for x, y in pts[1:]:
                line.lineTo(QPointF(x, y))
            fill = QPainterPath(line)
            fill.lineTo(QPointF(pts[-1][0], bot))
            fill.lineTo(QPointF(pts[0][0], bot))
            fill.closeSubpath()
            fill_color = QColor(color)
            fill_color.setAlpha(46)
            p.setPen(Qt.NoPen)
            p.setBrush(fill_color)
            p.drawPath(fill)
            p.setPen(QPen(color, 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawPath(line)

        draw(self.down, "graph_down", "#4E9BE8")
        draw(self.up, "graph_up", "#4ADE80")
        p.end()


class TrayQuickPanel(QFrame):
    """阶段 3：托盘左键快面板（状态 / 主操作 / 出口 / 模式 / 速率曲线 / 快捷动作）。

    只负责展示与发信号，业务动作与状态全部回调 MainWindow 的既有方法，避免第二套状态源。
    用 Qt.Popup 处理失焦/点外关闭；WA_ShowWithoutActivating 避免把主窗焦点抢走。
    """

    WIDTH = 360
    MODES = (("rule", "规则"), ("global", "全局"), ("direct", "直连"))

    toggleRequested = Signal()
    nodeChosen = Signal(str)
    modeRequested = Signal(str)
    updateSubRequested = Signal()
    openMainRequested = Signal()
    themeRequested = Signal()
    quitRequested = Signal()
    layoutChanged = Signal()

    def __init__(self, palette: dict = None):
        super().__init__(None)
        self.setObjectName("trayPanel")
        self.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedWidth(self.WIDTH)
        self._running = False
        self._busy = False
        self._state = ""
        self._node = ""
        self._mode = "rule"
        self._entries_provider = None
        self._exit_list_open = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.body = QFrame(self)
        self.body.setObjectName("trayBody")
        self.body.setAttribute(Qt.WA_StyledBackground, True)
        outer.addWidget(self.body)
        root = QVBoxLayout(self.body)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(9)

        head = QFrame()
        head.setObjectName("trayHead")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(8)
        self.logo = QLabel()
        self.logo.setFixedSize(40, 40)
        self.logo.setStyleSheet("background:transparent;")
        hl.addWidget(self.logo)
        brand = QLabel("PigHoush Fly")
        brand.setObjectName("trayBrand")
        hl.addWidget(brand)
        hl.addStretch(1)
        self.pill = ClickableFrame()
        self.pill.setObjectName("trayPill")
        self.pill.setProperty("state", "stopped")
        self.pill.setFixedHeight(24)
        self.pill.setCursor(Qt.PointingHandCursor)
        self.pill.setToolTip("打开主窗查看状态详情")
        pl = QHBoxLayout(self.pill)
        pl.setContentsMargins(8, 0, 9, 0)
        pl.setSpacing(5)
        self.pill_dot = QLabel("●")
        self.pill_dot.setObjectName("trayDot")
        self.pill_dot.setProperty("state", "stopped")
        self.pill_dot.setFixedWidth(10)
        self.pill_dot.setAlignment(Qt.AlignCenter)
        pl.addWidget(self.pill_dot)
        self.pill_text = QLabel("已停止")
        self.pill_text.setObjectName("trayStatusText")
        self.pill_text.setProperty("state", "stopped")
        pl.addWidget(self.pill_text)
        self.pill.clicked.connect(self.openMainRequested.emit)
        hl.addWidget(self.pill)
        root.addWidget(head)

        self.btn_toggle = QPushButton("启动内核")
        self.btn_toggle.setObjectName("trayPrimary")
        self.btn_toggle.setFixedHeight(38)
        self.btn_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_toggle.clicked.connect(self.toggleRequested.emit)
        root.addWidget(self.btn_toggle)

        self.btn_exit = QPushButton("出口：—  ▾")
        self.btn_exit.setObjectName("trayChip")
        self.btn_exit.setFixedHeight(34)
        self.btn_exit.setCursor(Qt.PointingHandCursor)
        self.btn_exit.clicked.connect(self._toggle_exit_list)
        root.addWidget(self.btn_exit)

        self.lab_exit_hint = QLabel("先启动内核，再切换出口")
        self.lab_exit_hint.setObjectName("trayHint")
        self.lab_exit_hint.setVisible(False)
        root.addWidget(self.lab_exit_hint)

        self.exit_box = QFrame()
        self.exit_box.setObjectName("trayExitBox")
        ebl = QVBoxLayout(self.exit_box)
        ebl.setContentsMargins(6, 6, 6, 6)
        ebl.setSpacing(0)
        self.exit_scroll = QScrollArea()
        self.exit_scroll.setObjectName("popupScroll")
        self.exit_scroll.setWidgetResizable(True)
        self.exit_scroll.setFrameShape(QFrame.NoFrame)
        self.exit_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.exit_scroll.setFixedHeight(188)
        self.exit_inner = QWidget()
        self.exit_inner.setObjectName("popupBody")
        self.exit_list_lay = QVBoxLayout(self.exit_inner)
        self.exit_list_lay.setContentsMargins(0, 0, 0, 0)
        self.exit_list_lay.setSpacing(2)
        self.exit_scroll.setWidget(self.exit_inner)
        ebl.addWidget(self.exit_scroll)
        root.addWidget(self.exit_box)
        self.exit_box.setVisible(False)

        mode_row = QHBoxLayout()
        mode_row.setContentsMargins(0, 0, 0, 0)
        mode_row.setSpacing(8)
        mode_cap = QLabel("出站模式")
        mode_cap.setObjectName("traySection")
        mode_row.addWidget(mode_cap)
        mode_row.addStretch(1)
        seg = QFrame()
        seg.setObjectName("traySegWrap")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        self._mode_btns = {}
        for key, label in self.MODES:
            b = QPushButton(label)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setFixedHeight(26)
            b.setMinimumWidth(52)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._on_mode_click(k))
            sl.addWidget(b)
            self._mode_btns[key] = b
        mode_row.addWidget(seg)
        root.addLayout(mode_row)

        rate_row = QHBoxLayout()
        rate_row.setContentsMargins(0, 0, 0, 0)
        rate_row.setSpacing(10)
        self.lab_down = QLabel("↓ 0 B/s")
        self.lab_down.setObjectName("trayRateDown")
        rate_row.addWidget(self.lab_down)
        self.lab_up = QLabel("↑ 0 B/s")
        self.lab_up.setObjectName("trayRateUp")
        rate_row.addWidget(self.lab_up)
        rate_row.addStretch(1)
        cap = QLabel("近 60 秒")
        cap.setObjectName("trayHint")
        rate_row.addWidget(cap)
        root.addLayout(rate_row)
        self.spark = Sparkline(palette)
        root.addWidget(self.spark)

        acts = QHBoxLayout()
        acts.setContentsMargins(0, 0, 0, 0)
        acts.setSpacing(6)

        def mk_action(text, sig, kind=""):
            b = QPushButton(text)
            b.setObjectName("trayAction")
            if kind:
                b.setProperty("kind", kind)
            b.setFixedHeight(32)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(sig.emit)
            acts.addWidget(b, 1)
            return b

        self.btn_sub = mk_action("更新订阅", self.updateSubRequested)
        self.btn_open = mk_action("打开 Fly", self.openMainRequested)
        self.btn_theme = mk_action("切主题", self.themeRequested)
        self.btn_quit = mk_action("退出", self.quitRequested, "quit")
        root.addLayout(acts)
        self._sync_mode_checks("rule")

    # ---------- 供主窗同步 ----------
    def set_entries_provider(self, fn):
        self._entries_provider = fn

    def set_palette(self, palette: dict):
        self.spark.set_palette(palette)

    def set_logo(self, pixmap):
        self.logo.setPixmap(pixmap)

    def set_state(self, state: str, state_text: str, primary_text: str,
                  running: bool, busy: bool):
        state = state if state in ("running", "busy", "failed", "stopped") else "stopped"
        if state != self._state:
            self._state = state
            for w in (self.pill, self.pill_dot, self.pill_text):
                w.setProperty("state", state)
                _repolish_local(w)
        self._running = bool(running)
        self._busy = bool(busy)
        self.pill_text.setText(str(state_text))
        self.btn_toggle.setText(str(primary_text))
        obj = "trayDanger" if running else "trayPrimary"
        if self.btn_toggle.objectName() != obj:
            self.btn_toggle.setObjectName(obj)
            _repolish_local(self.btn_toggle)
        if self.btn_toggle.isEnabled() == busy:
            self.btn_toggle.setEnabled(not busy)
        can_switch = bool(running and not busy)
        if self.btn_exit.isEnabled() != can_switch:
            self.btn_exit.setEnabled(can_switch)
        self.btn_exit.setToolTip(
            "先启动内核，再切换出口" if not running
            else (f"当前出口：{self._node or '—'}\n点击查看最近 / 收藏 / 前 10 个节点")
        )
        self.lab_exit_hint.setVisible(not running)
        for b in self._mode_btns.values():
            if b.isEnabled() != can_switch:
                b.setEnabled(can_switch)
            b.setToolTip("" if can_switch else
                         ("内核操作进行中" if busy else "内核未运行：先启动，再切换出站模式"))
        if not self._running and self.exit_box.isVisible():
            self.exit_box.setVisible(False)
            self._exit_list_open = False
            self._relayout()
        self._refresh_exit_text()

    def set_exit(self, node: str, running: bool = None):
        self._node = str(node or "")
        if running is not None:
            self._running = bool(running)
        self._refresh_exit_text()

    def set_mode(self, mode: str):
        self._mode = str(mode or "rule")
        self._sync_mode_checks(self._mode)

    def push_rate(self, up_bps, down_bps):
        up = max(0.0, float(up_bps or 0))
        down = max(0.0, float(down_bps or 0))
        self.lab_down.setText("↓ " + self._fmt_rate(down))
        self.lab_up.setText("↑ " + self._fmt_rate(up))
        self.spark.push(up, down)

    @staticmethod
    def _fmt_rate(bps: float) -> str:
        v = max(0.0, float(bps or 0))
        if v < 1024:
            return f"{int(v)} B/s"
        if v < 1024 * 1024:
            return f"{v / 1024:.1f} KB/s"
        return f"{v / 1024 / 1024:.2f} MB/s"

    # ---------- 内部 ----------
    def _refresh_exit_text(self):
        node = self._node if self._running else ""
        if not node:
            text = "出口：—  ▾"
        else:
            avail = max(80, self.width() - 14 * 2 - 56)
            elided = self.btn_exit.fontMetrics().elidedText(node, Qt.ElideMiddle, avail)
            text = f"出口：{elided}  ▾"
        if self.btn_exit.text() != text:
            self.btn_exit.setText(text)
        self.btn_exit.setToolTip(
            "先启动内核，再切换出口" if not self._running
            else (f"当前出口：{node or '—'}\n点击查看最近 / 收藏 / 前 10 个节点")
        )

    def _sync_mode_checks(self, mode: str):
        for key, b in self._mode_btns.items():
            b.blockSignals(True)
            b.setChecked(key == mode)
            b.blockSignals(False)

    def _on_mode_click(self, key: str):
        if not (self._running and not self._busy):
            self._sync_mode_checks(self._mode)
            return
        self._mode = key
        self._sync_mode_checks(key)
        self.modeRequested.emit(key)

    def _relayout(self):
        self.layout().activate()
        self.adjustSize()

    def _clear_exit_list(self):
        while self.exit_list_lay.count():
            item = self.exit_list_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def set_exit_entries(self, sections: list):
        self._clear_exit_list()
        row_n = 0
        hdr_n = 0
        for title, rows in list(sections or []):
            rows = list(rows or [])
            if not rows:
                continue
            hdr = QLabel(str(title))
            hdr.setObjectName("popupHdr")
            self.exit_list_lay.addWidget(hdr)
            hdr_n += 1
            for row in rows:
                name = str(row.get("name") or "")
                if not name:
                    continue
                active = bool(row.get("active"))
                delay = str(row.get("delay") or "—")
                mark = "● " if active else ("★ " if row.get("fav") else "")
                tail = "  · 当前" if active else ""
                text = f"{mark}{name}{tail}    {delay}"
                b = QPushButton(text)
                b.setObjectName("popupRow")
                b.setProperty("active", active)
                b.setEnabled(self._running and not self._busy)
                b.setToolTip(name if len(text) < 30 else f"{name} · 延迟 {delay}")
                b.clicked.connect(lambda _=False, n=name: self.nodeChosen.emit(n))
                self.exit_list_lay.addWidget(b)
                row_n += 1
        if row_n == 0:
            lab = QLabel("没有可切换的节点，先导入订阅")
            lab.setObjectName("trayHint")
            lab.setWordWrap(True)
            self.exit_list_lay.addWidget(lab)
        self.exit_list_lay.addStretch(1)
        h = max(56, min(238, row_n * 30 + hdr_n * 22 + 14))
        self.exit_scroll.setFixedHeight(h)
        self._relayout()

    def _toggle_exit_list(self):
        if not (self._running and not self._busy):
            return
        if not self.exit_box.isVisible():
            sections = []
            if self._entries_provider is not None:
                try:
                    sections = self._entries_provider() or []
                except Exception:                            # noqa: BLE001
                    traceback.print_exc()
                    sections = []
            self.set_exit_entries(sections)
            self.exit_box.setVisible(True)
            self._exit_list_open = True
        else:
            self.exit_box.setVisible(False)
            self._exit_list_open = False
        self._relayout()
        self.layoutChanged.emit()

    def place_near(self, anchor, avail):
        """把面板放到托盘图标旁：下方任务栏→面板在托盘上方，顶部→下方，竖向任务栏→外侧；
        超出可用屏幕时向里/向上翻转并夹紧。anchor / avail 都是全局逻辑坐标 QRect。"""
        self._relayout()
        w, h = self.width(), self.height()
        if anchor is None or not anchor.isValid() or anchor.width() <= 0 or anchor.height() <= 0:
            anchor = QRect(avail.right() - 28, avail.bottom() - 28, 24, 24)
        vertical_tray = anchor.width() < 80 and anchor.height() > 80
        if vertical_tray:
            if anchor.center().x() > avail.center().x():
                x = anchor.left() - w - 8
            else:
                x = anchor.right() + 8
            y = anchor.center().y() - h // 2
        else:
            x = anchor.center().x() - w // 2
            if anchor.center().y() > avail.center().y():
                y = anchor.top() - h - 8
            else:
                y = anchor.bottom() + 8
        x = max(avail.left() + 8, min(int(x), avail.right() - w - 8))
        y = max(avail.top() + 8, min(int(y), avail.bottom() - h - 8))
        self.move(int(x), int(y))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.hide()
            event.accept()
            return
        super().keyPressEvent(event)

    def hideEvent(self, event):
        if self.exit_box.isVisible():
            self.exit_box.setVisible(False)
        self._exit_list_open = False
        super().hideEvent(event)

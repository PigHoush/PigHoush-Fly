#!/usr/bin/env python3
"""生成 macOS 风格的 App 图标（1024×1024 PNG）。

macOS 图标规范（Big Sur 起）：
  · 画布 1024×1024，内容为 824×824 的圆角方形，四周留 100px 透明边
  · 圆角半径约 185px（占内容 22.5%）
  · 图标自带渐变与内高光，不要直角、不要铺满整张画布

用法：
  python3 tools/mac/make_icon.py <输出.png> [dark|blue|light]

品牌 mark 取 app/assets/logo.png（白色线条）/ logo-dark.png（深色线条）。
"""
import pathlib
import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
    QRadialGradient,
)

REPO = pathlib.Path(__file__).resolve().parent.parent.parent
ASSETS = REPO / "app" / "assets"

CANVAS = 1024
MARGIN = 100
CONTENT = CANVAS - MARGIN * 2          # 824
RADIUS = 185
SS = 2                                  # 超采样倍数，2 倍后缩回 1024 更干净

PALETTES = {
    # 深色：接近界面深色皮肤，mark 用白
    "dark": dict(top="#39424F", bottom="#171B22", mark="logo.png",
                 glow=("#4E9BE8", 70), rim=(255, 255, 255, 46), shadow=120),
    # 品牌蓝：mark 用白
    "blue": dict(top="#63AEF5", bottom="#2C6FC4", mark="logo.png",
                 glow=("#FFFFFF", 55), rim=(255, 255, 255, 70), shadow=130),
    # 浅色：mark 用深
    "light": dict(top="#FDFDFE", bottom="#DDE3EC", mark="logo-dark.png",
                  glow=("#4E9BE8", 45), rim=(255, 255, 255, 200), shadow=90),
}


def squircle_rect() -> QRectF:
    return QRectF(MARGIN, MARGIN, CONTENT, CONTENT)


def load_mark(name: str) -> QPixmap:
    f = ASSETS / name
    pm = QPixmap(str(f)) if f.exists() else QPixmap()
    return pm


def render(theme: str, out: pathlib.Path) -> None:
    pal = PALETTES[theme]
    size = CANVAS * SS
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    p.scale(SS, SS)

    body = squircle_rect()

    # 1) 落地阴影（macOS 图标带轻微投影，透明度很低）
    sh = QColor(0, 0, 0, pal["shadow"])
    p.setPen(Qt.NoPen)
    for i, dy in enumerate((6, 4, 2)):
        p.setBrush(QColor(sh.red(), sh.green(), sh.blue(), int(pal["shadow"] * (0.35 - i * 0.1))))
        r = body.adjusted(-2, dy - 2, 2, dy + 2)
        path = QPainterPath()
        path.addRoundedRect(r, RADIUS + 2, RADIUS + 2)
        p.drawPath(path)

    # 2) 主体：竖向渐变
    grad = QLinearGradient(body.topLeft(), body.bottomRight())
    grad.setColorAt(0.0, QColor(pal["top"]))
    grad.setColorAt(1.0, QColor(pal["bottom"]))
    path = QPainterPath()
    path.addRoundedRect(body, RADIUS, RADIUS)
    p.setBrush(grad)
    p.drawPath(path)

    # 3) 中心柔光（品牌色，把 mark 从底色里托出来）
    glow_color, glow_alpha = pal["glow"]
    g = QRadialGradient(QPointF(body.center().x(), body.center().y() * 0.98), CONTENT * 0.52)
    gc = QColor(glow_color)
    g.setColorAt(0.0, QColor(gc.red(), gc.green(), gc.blue(), glow_alpha))
    g.setColorAt(1.0, QColor(gc.red(), gc.green(), gc.blue(), 0))
    p.setBrush(g)
    p.drawPath(path)

    # 4) 内高光描边（顶边亮、底边弱，模拟玻璃质感）
    rim = QColor(*pal["rim"])
    pen_grad = QLinearGradient(body.topLeft(), body.bottomLeft())
    pen_grad.setColorAt(0.0, rim)
    pen_grad.setColorAt(1.0, QColor(rim.red(), rim.green(), rim.blue(), 10))
    p.setBrush(Qt.NoBrush)
    p.setPen(Qt.NoPen)
    inner = QPainterPath()
    inner.addRoundedRect(body.adjusted(1.5, 1.5, -1.5, -1.5), RADIUS - 1.5, RADIUS - 1.5)
    p.strokePath(inner, _pen(pen_grad))

    # 5) 品牌 mark：按可视边界裁切后等比放进内容区，宽度占内容 66%
    mark = load_mark(pal["mark"])
    if not mark.isNull():
        mark = mark.scaled(mark.width() * 2, mark.height() * 2,
                           Qt.KeepAspectRatio, Qt.SmoothTransformation)
        bb = _visible_bbox(mark)
        if bb is not None:
            mark = mark.copy(bb)
        target_w = CONTENT * 0.66
        target_h = target_w * mark.height() / max(1, mark.width())
        if target_h > CONTENT * 0.66:
            target_h = CONTENT * 0.66
            target_w = target_h * mark.width() / max(1, mark.height())
        mark = mark.scaled(int(target_w), int(target_h),
                           Qt.KeepAspectRatio, Qt.SmoothTransformation)
        p.drawPixmap(int(body.center().x() - mark.width() / 2),
                     int(body.center().y() - mark.height() / 2), mark)

    p.end()
    img.scaled(CANVAS, CANVAS, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(str(out))


def _pen(grad) -> "QPen":
    from PySide6.QtGui import QPen
    pen = QPen(grad, 3.0)
    pen.setCapStyle(Qt.RoundCap)
    return pen


def _visible_bbox(pm: QPixmap):
    img = pm.toImage()
    w, h = img.width(), img.height()
    minx, miny, maxx, maxy = w, h, -1, -1
    step = 2
    for y in range(0, h, step):
        for x in range(0, w, step):
            if img.pixelColor(x, y).alpha() > 16:
                if x < minx:
                    minx = x
                if x > maxx:
                    maxx = x
                if y < miny:
                    miny = y
                if y > maxy:
                    maxy = y
    if maxx < 0:
        return None
    return QRectF(minx, miny, maxx - minx + 1, maxy - miny + 1).toRect()


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    out = pathlib.Path(sys.argv[1])
    theme = sys.argv[2] if len(sys.argv) > 2 else "dark"
    if theme not in PALETTES:
        print(f"未知主题 {theme}，可选：{', '.join(PALETTES)}")
        return 2
    from PySide6.QtGui import QGuiApplication
    _app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    out.parent.mkdir(parents=True, exist_ok=True)
    render(theme, out)
    print(f"已生成 {out}（{theme}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

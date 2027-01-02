"""从基座 brand-icons\\fly 生成 Fly 的桌面/窗口/托盘 ICO（v0.9.9 起）。

思路：应用内顶栏/侧栏继续用透明墨线 logo；而 exe / 任务栏 / 托盘这类
"系统级"小图标换成带圆角底的 App 图标，保证在深色任务栏、浅色桌面和
16–32px 小尺寸下都看得清，不再靠裁剪或放大墨迹去凑大小。

- app.ico      深色圆角底 + 白墨：深色皮肤窗口/托盘 + exe 内嵌图标
- app-dark.ico 浅色圆角底 + 黑墨：浅色皮肤窗口/托盘

墨迹仍按 brand-icons 母版的 92% 长边、居中、等比放入圆角底内，不裁剪、
不拉伸、不改 alpha。生成 ICO 九档：16/20/24/32/40/48/64/128/256。

用法（需要 Pillow，可用 PigHoush Cut 的 editor-python）：
    python tools/make_app_icons.py
    python tools/make_app_icons.py --brand-dir "D:\\...\\brand-icons\\fly" --out-dir app\\assets
"""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageChops

SIZES = [(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64), (128, 128), (256, 256)]
MASTER = 1024          # 先在 1024 画，再交给 Pillow 输出各档，边缘更干净
TILE_MARGIN = 0.055    # 圆角底四周留白（占成品边长）
TILE_RADIUS = 0.23     # 圆角半径（占圆角底边长）
OUTLINE = 0.012        # 细描边宽度（占成品边长）

# (输出文件名, 底墨源文件, 圆角底颜色, 描边颜色, 墨迹颜色覆盖/None)
VARIANTS = [
    ("app.ico", "icon-white.png", (27, 31, 39, 255), (52, 59, 72, 255), None),
    ("app-dark.ico", "icon.png", (242, 244, 248, 255), (203, 210, 221, 255), None),
]


def _rounded_mask(size: int, box: tuple[int, int, int, int], radius: int, outline: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle(box, radius=radius, fill=255, outline=255, width=outline)
    return mask


def build_icon(src: Path, tile_color, outline_color, tint=None) -> Image.Image:
    m = MASTER
    margin = round(m * TILE_MARGIN)
    tile_box = (margin, margin, m - margin - 1, m - margin - 1)
    tile_w = tile_box[2] - tile_box[0] + 1
    radius = round(tile_w * TILE_RADIUS)
    outline = max(2, round(m * OUTLINE))

    tile_mask = _rounded_mask(m, tile_box, radius, 0)
    tile = Image.new("RGBA", (m, m), (0, 0, 0, 0))
    tile.paste(Image.new("RGBA", (m, m), tile_color), (0, 0), tile_mask)

    if outline > 0:
        ring = Image.new("RGBA", (m, m), (0, 0, 0, 0))
        ring_mask = Image.new("L", (m, m), 0)
        rd = ImageDraw.Draw(ring_mask)
        rd.rounded_rectangle(tile_box, radius=radius, fill=255, outline=255, width=outline)
        inner_mask = Image.new("L", (m, m), 0)
        rd2 = ImageDraw.Draw(inner_mask)
        rd2.rounded_rectangle(
            (tile_box[0] + outline, tile_box[1] + outline, tile_box[2] - outline, tile_box[3] - outline),
            radius=max(1, radius - outline), fill=255,
        )
        ring_alpha = ImageChops.subtract(ring_mask, inner_mask)
        ring.paste(Image.new("RGBA", (m, m), outline_color), (0, 0), ring_alpha)
        tile = Image.alpha_composite(tile, ring)

    mark = Image.open(src).convert("RGBA")
    # 母版整张方形画布等比缩到圆角底大小；墨迹自带 4% 呼吸边，保持不动
    mark = mark.resize((tile_w, tile_w), Image.LANCZOS)
    if tint is not None:
        r, g, b, a = mark.split()
        mark = Image.merge("RGBA", (r.point(lambda _: tint[0]), g.point(lambda _: tint[1]), b.point(lambda _: tint[2]), a))

    layer = Image.new("RGBA", (m, m), (0, 0, 0, 0))
    layer.paste(mark, (margin, margin))
    # 只让圆角底范围内的墨迹露出来，四角保持干净
    alpha = ImageChops.multiply(layer.getchannel("A"), tile_mask)
    layer.putalpha(alpha)
    return Image.alpha_composite(tile, layer)


def main():
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--brand-dir", default=r"D:\PigHoush Studio WebUI\_PigHoush UI 基座\brand-icons\fly")
    ap.add_argument("--out-dir", default=str(here.parent / "app" / "assets"))
    args = ap.parse_args()
    brand = Path(args.brand_dir)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name, src_name, tile_color, outline_color, tint in VARIANTS:
        src = brand / src_name
        if not src.exists():
            raise SystemExit(f"missing source: {src}")
        master = build_icon(src, tile_color, outline_color, tint)
        master = master.resize((256, 256), Image.LANCZOS)
        dst = out / name
        master.save(dst, format="ICO", sizes=SIZES)
        check = Image.open(dst)
        print(f"{dst.name}: {dst.stat().st_size} B, frames={sorted(check.ico.sizes())}")


if __name__ == "__main__":
    main()

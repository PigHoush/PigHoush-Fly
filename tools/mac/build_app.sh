#!/bin/bash
# 在工程根目录生成 macOS 应用包「PigHoush Fly.app」。
# 用法：bash tools/mac/build_app.sh            只打包到工程根
#       bash tools/mac/build_app.sh --install  再装一份到 ~/Applications（启动台可直接双击）
# 产物：<repo>/PigHoush Fly.app（脚本用相对路径找 runtime/python 与 app/main.pyw，
#       整个目录拷走即可运行，符合可搬迁口径）
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
APP="$REPO/PigHoush Fly.app"
BIN="$APP/Contents/MacOS/PigHoushFly"
PLIST="$APP/Contents/Info.plist"
PY="$REPO/runtime/python/bin/python3"

[ -x "$PY" ] || { echo "缺少自带运行时：$PY" >&2; exit 1; }

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

# 1) 启动器：定位到工程根再交给自带 python
#    顺序：PIGHOUSH_FLY_HOME 环境变量 → 包内相对上溯三级 → 安装指针文件
#    相对优先，便携包（自带 runtime 的那种）才不会被本机的安装指针抢走；
#    ~/Applications 那份相对上溯会落到 /，校验不过自然落到指针。
cat > "$BIN" <<'LAUNCH'
#!/bin/sh
# PigHoush Fly macOS 启动器
POINTER="$HOME/Library/Application Support/PigHoush Fly/install.path"

HERE=$(cd "$(dirname "$0")/../../.." 2>/dev/null && pwd)

find_root() {
    for c in "$PIGHOUSH_FLY_HOME" "$HERE" "$( [ -f "$POINTER" ] && head -n 1 "$POINTER" )"; do
        [ -n "$c" ] || continue
        if [ -x "$c/runtime/python/bin/python3" ] && [ -f "$c/app/main.pyw" ]; then
            printf '%s' "$c"
            return 0
        fi
    done
    return 1
}

ROOT=$(find_root)
if [ -z "$ROOT" ]; then
    osascript -e 'display alert "PigHoush Fly 找不到运行环境" message "启动器没找到工程目录（runtime/python 与 app/main.pyw）。请把应用包放回 PigHoush-Fly 工程根目录，或重新执行 tools/mac/build_app.sh --install。" as critical' >/dev/null 2>&1
    exit 1
fi

exec "$ROOT/runtime/python/bin/python3" "$ROOT/app/main.pyw" "$@"
LAUNCH
chmod 755 "$BIN"

# 2) Info.plist
VER=$("$PY" - <<'PYV'
import sys, pathlib
sys.path.insert(0, str(pathlib.Path.cwd() / "app"))
import cfg
print(cfg.VERSION)
PYV
)
cat > "$PLIST" <<PLISTEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>PigHoush Fly</string>
    <key>CFBundleDisplayName</key><string>PigHoush Fly</string>
    <key>CFBundleExecutable</key><string>PigHoushFly</string>
    <key>CFBundleIdentifier</key><string>com.pighoush.fly</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleShortVersionString</key><string>${VER}</string>
    <key>CFBundleVersion</key><string>${VER}</string>
    <key>CFBundleIconFile</key><string>AppIcon</string>
    <key>LSMinimumSystemVersion</key><string>11.0</string>
    <key>NSHighResolutionCapable</key><true/>
    <key>LSApplicationCategoryType</key><string>public.app-category.utilities</string>
</dict>
</plist>
PLISTEOF

# 3) 图标：macOS 风格（圆角方形 + 品牌 mark），用 tools/mac/make_icon.py 渲染 1024 再转 icns
#    主题可用 FLY_ICON_THEME 指定：blue（默认）/ dark / light
TMP=$(mktemp -d "$TMPDIR/flyicon.XXXXXX")
trap 'rm -rf "$TMP"' EXIT
QT_QPA_PLATFORM=offscreen "$PY" "$REPO/tools/mac/make_icon.py" "$TMP/icon_1024.png" "${FLY_ICON_THEME:-blue}"
ICONSET="$TMP/AppIcon.iconset"
mkdir -p "$ICONSET"
for s in 16 32 64 128 256 512; do
  sips -z $s $s "$TMP/icon_1024.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  d=$((s * 2))
  sips -z $d $d "$TMP/icon_1024.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
cp "$TMP/icon_1024.png" "$ICONSET/icon_512x512@2x.png"
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"

# 4) 本地自签（ad-hoc）：只求本机运行与 Gatekeeper 不拦，不做公证
codesign --force --deep --sign - "$APP" 2>/dev/null || echo "[提示] ad-hoc 签名跳过（不影响本机运行）"

echo "已生成：$APP  版本 $VER"

# 5) 可选安装：把应用包装进 ~/Applications，并写安装指针指向本工程
#    用法：bash tools/mac/build_app.sh --install
#    效果：启动台/访达里双击「PigHoush Fly」即可，改代码不用重新安装（跑的是工程里的 python 与 app/）
if [ "${1:-}" = "--install" ] || [ "${1:-}" = "-i" ]; then
  DEST="$HOME/Applications/PigHoush Fly.app"
  POINTER="$HOME/Library/Application Support/PigHoush Fly/install.path"
  mkdir -p "$HOME/Applications" "$(dirname "$POINTER")"
  rm -rf "$DEST"
  cp -R "$APP" "$DEST"
  codesign --force --deep --sign - "$DEST" 2>/dev/null || true
  printf '%s\n' "$REPO" > "$POINTER"
  echo "已安装：$DEST"
  echo "安装指针：$POINTER -> $REPO"
fi

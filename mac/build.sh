#!/bin/sh
# 构建 RootSSH.app（编译 SwiftUI + 打包脚本/依赖 + ad-hoc 签名）
set -e
cd "$(dirname "$0")"
APP="app/RootSSH.app"
BIN="app/RootSSH/main.swift"
SCRIPTS="$APP/Contents/Resources/scripts"

echo "[1/5] 编译 SwiftUI ..."
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
swiftc -swift-version 5 -parse-as-library -O \
    -target arm64-apple-macosx26.0 -sdk "$(xcrun --show-sdk-path)" \
    -framework SwiftUI -framework AppKit \
    "$BIN" -o "$APP/Contents/MacOS/RootSSH"

echo "[2/5] 拷贝后端脚本 ..."
mkdir -p "$SCRIPTS"
cp agent_server.py rev_ssh_server.py ssh_bridge_server.py fixip.template.sh a.sh fixip_qemu.sh \
   usbdisk.py netinfo.py make_fixip.py make_usb.py car_config.py catalog.tsv "$SCRIPTS/"
cp -R ssh "$SCRIPTS/"
chmod 600 "$SCRIPTS/ssh/id_"* 2>/dev/null || true

echo "[3/5] 安装运行依赖到 _vendor ..."
if [ ! -x ".venv/bin/pip" ]; then
    echo "未检测到虚拟环境，正在自动创建 .venv ..."
    python3 -m venv .venv
fi
.venv/bin/pip install -q --target "$SCRIPTS/_vendor" asyncssh
find "$SCRIPTS/_vendor" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
which python3 > "$SCRIPTS/python_runtime.txt" 2>/dev/null || true

echo "[4/5] Info.plist + 图标 ..."
cp app/RootSSH/Info.plist "$APP/Contents/Info.plist"
cp ../assets/mac-AppIcon.icns "$APP/Contents/Resources/AppIcon.icns" 2>/dev/null || cp AppIcon.icns "$APP/Contents/Resources/AppIcon.icns" 2>/dev/null || true

echo "[5/5] ad-hoc 签名 ..."
codesign --force --deep --sign - "$APP"
codesign --verify --verbose=2 "$APP" 2>&1 | tail -2

echo "[✓] 构建完成: $APP"
du -sh "$APP"

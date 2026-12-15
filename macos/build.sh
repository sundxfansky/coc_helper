#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="/opt/homebrew/opt/rustup/bin:$HOME/.cargo/bin:$PATH"
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$PWD/target}"
cargo build --locked --release
mkdir -p bin
cp "$CARGO_TARGET_DIR/release/mac-check" bin/
name="Clash Playground"
identifier="local.playground.mac"
swiftflags=()
if [[ ${CN_PROFILE:-0} == 1 ]]; then
  name="Clash Playground CN"
  identifier="local.playground.mac.cn"
  swiftflags=(-D CN_PROFILE)
  /usr/bin/python3 -B ../tools/village-viewer/cn_profile.py
fi
app="${1:-$PWD/$name.app}"
contents="$app/Contents"
res="$contents/Resources"
mkdir -p "$contents/MacOS" "$res/macos/bin" "$res/tools/village-viewer" "$res/examples"
cp ../LICENSE "$res/"
cp lab.html lab.py server.py "$res/macos/"
if [[ ${CN_PROFILE:-0} == 1 ]]; then
  cp ../tools/village-viewer/cn_profile.py "$res/tools/village-viewer/"
  cp builds/cn/profile.json "$res/macos/"
fi
cp bin/mac-check "$res/macos/bin/"
cp ../tools/village-viewer/{offline_host.py,preview.py,preview-types.json,localization.py,public_layouts.py} "$res/tools/village-viewer/"
cp -R ../tools/village-viewer/web "$res/tools/village-viewer/"
cp -R ../examples/villages "$res/examples/"
cat > "$contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>Playground</string>
<key>CFBundleIdentifier</key><string>$identifier</string>
<key>CFBundleName</key><string>$name</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSMinimumSystemVersion</key><string>14.0</string>
<key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
PLIST
xcrun swiftc "${swiftflags[@]}" -target "$(uname -m)-apple-macos14.0" -O App.swift -o "$contents/MacOS/Playground"
codesign --force --sign - "$app"
codesign --verify --strict --deep "$app"

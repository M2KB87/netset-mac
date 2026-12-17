#!/bin/zsh
# Builds NetSet.app. Needs Apple's command line tools (swiftc).
#   ./build.sh --install   build and put it in ~/Applications
#   ./build.sh --release   build build/NetSet.zip to hand out (no .env, finds Python on the Mac it runs on)
set -e
cd "$(dirname "$0")"
PYTHON=$(command -v python3)
[ "$1" = "--release" ] && PYTHON=""
APP=build/NetSet.app
rm -rf $APP build/NetSet.zip && mkdir -p $APP/Contents/MacOS $APP/Contents/Resources
for arch in arm64 x86_64; do   # one app for Apple Silicon and Intel Macs
  swiftc -O -swift-version 5 -target $arch-apple-macos13 app/main.swift -o build/NetSet-$arch
done
lipo -create build/NetSet-arm64 build/NetSet-x86_64 -output $APP/Contents/MacOS/NetSet && rm build/NetSet-*
cp backend.py network.py presets.py app/askpass.sh app/icon/NetSet.icns $APP/Contents/Resources/
[ -f .env ] && [ "$1" != "--release" ] && cp .env $APP/Contents/Resources/.env
cat > $APP/Contents/Info.plist <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>NetSet</string>
  <key>CFBundleIdentifier</key><string>com.boitnott.netset</string>
  <key>CFBundleExecutable</key><string>NetSet</string>
  <key>CFBundleIconFile</key><string>NetSet</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.1</string>
  <key>CFBundleVersion</key><string>2</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>LSUIElement</key><true/>
  <key>NetSetPython</key><string>$PYTHON</string>
</dict></plist>
PLIST
codesign --force -s - $APP
echo "Menu check:"; $APP/Contents/MacOS/NetSet --selftest
if [ "$1" = "--install" ]; then
  pkill -x NetSet || true
  rm -rf ~/Applications/NetSet.app && cp -R $APP ~/Applications/
  echo "Installed: ~/Applications/NetSet.app"
fi
if [ "$1" = "--release" ]; then
  ditto -c -k --keepParent $APP build/NetSet.zip
  echo "Release: build/NetSet.zip"
fi

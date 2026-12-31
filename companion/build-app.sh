#!/bin/bash
# Local ad-hoc signing. No provisioning, installation, network or launch.
set -euo pipefail
cd "$(dirname "$0")"
./swiftpm.sh build -c release -j "${JOBS:-3}" --product LightRing
bin="$(./swiftpm.sh build -c release --show-bin-path)"
test -x "$bin/LightRing"
# Build a fresh bundle so removed resources cannot survive an incremental upgrade.
mkdir -p dist
target="$PWD/dist/Light Ring.app"
stage="$(mktemp -d "$PWD/dist/.staging.XXXXXXXX")"
app="$stage/Light Ring.app"
cleanup() {
    if [[ -e "$stage/previous.app" && ! -e "$target" ]]; then
        mv "$stage/previous.app" "$target" || return
    fi
    rm -rf "$stage"
}
trap cleanup EXIT
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources" .build/AppIcon.iconset
plutil -lint Info.plist
install -m 644 Info.plist "$app/Contents/Info.plist"
install -m 755 "$bin/LightRing" "$app/Contents/MacOS/LightRing"
# SwiftPM's Release link can retain absolute paths to the builder's source
# and object files in the Mach-O debug map. Strip the copy before signing it.
xcrun strip -S "$app/Contents/MacOS/LightRing"
# Shipping the observer does not install it or modify any client settings.
mkdir -p "$app/Contents/Resources/Codex"
install -m 644 Integration/Codex/bridge.py "$app/Contents/Resources/Codex/bridge.py"
xcrun swift -module-cache-path "$PWD/.build/modules" Scripts/Icon.swift .build/AppIcon.iconset
iconutil -c icns .build/AppIcon.iconset -o "$app/Contents/Resources/AppIcon.icns"
codesign --force --sign - --timestamp=none "$app"
codesign --verify --strict "$app"
if [[ -e "$target" ]]; then
    test -d "$target" && test ! -L "$target" && test -f "$target/Contents/MacOS/LightRing" || exit 1
    mv "$target" "$stage/previous.app"
fi
mv "$app" "$target"
printf 'Built %s\n' "$target"

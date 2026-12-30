#!/bin/bash
# Local ad-hoc signing. No provisioning, installation, network or launch.
set -euo pipefail
cd "$(dirname "$0")"
./swiftpm.sh build -c release -j "${JOBS:-3}" --product LightRing
bin="$(./swiftpm.sh build -c release --show-bin-path)"
test -x "$bin/LightRing"
app="$PWD/dist/Light Ring.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources" .build/AppIcon.iconset
plutil -lint Info.plist
install -m 644 Info.plist "$app/Contents/Info.plist"
install -m 755 "$bin/LightRing" "$app/Contents/MacOS/LightRing"
# Keep opt-in integrations next to the signed app. No config is installed and
# the app only displays commands. Only copy the four runtime inputs.
mod="$app/Contents/Resources/ClaudeMod"
mkdir -p "$mod/.claude-plugin" "$mod/hooks"
for file in .claude-plugin/plugin.json hooks/hooks.json hooks/register.js bridge.py; do
    install -m 644 "Integration/ClaudeMod/$file" "$mod/$file"
done
xcrun swift -module-cache-path "$PWD/.build/modules" Scripts/Icon.swift .build/AppIcon.iconset
iconutil -c icns .build/AppIcon.iconset -o "$app/Contents/Resources/AppIcon.icns"
codesign --force --sign - --timestamp=none "$app"
codesign --verify --strict "$app"
printf 'Built %s\n' "$app"

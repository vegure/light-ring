#!/bin/bash
# Local build and test entry. Do not change the installed Command Line Tools.
set -euo pipefail
cd "$(dirname "$0")"
root="$PWD/.build"
mkdir -p "$root"
export CLANG_MODULE_CACHE_PATH="$root/clang-cache"
export SWIFTPM_MODULECACHE_OVERRIDE="$root/modules"
toolchain="$(dirname "$(xcrun --find swiftc)")/../lib/swift/pm"
api="$toolchain/ManifestAPI"
pd="PackageDescription.swiftmodule"
arch="$(uname -m)-apple-macos"
old="$api/$pd/$arch.private.swiftinterface"
current="$api/$pd/$arch.swiftinterface"
# Some upgraded CLT installations retain a Swift 5.10 private interface
# alongside a 6.x manifest library. Use only the matching public interface.
if [[ -f "$old" && -f "$current" ]] && grep -q 'Apple Swift version 5\.' "$old" &&
    grep -q 'Apple Swift version 6\.' "$current"; then
    lib="$root/toolchain/ManifestAPI"
    mkdir -p "$lib/$pd"
    ln -sfn "$api/$pd/$arch.swiftinterface" "$lib/$pd/$arch.swiftinterface"
    ln -sfn "$api/libPackageDescription.dylib" "$lib/libPackageDescription.dylib"
    ln -sfn "$api/CompilerPluginSupport.swiftmodule" "$lib/CompilerPluginSupport.swiftmodule"
    ln -sfn "$toolchain/PluginAPI" "$root/toolchain/PluginAPI"
    export SWIFTPM_CUSTOM_LIBS_DIR="$root/toolchain"
fi
macros="$toolchain/../host/plugins/testing"
if [[ "${1:-}" == test && -f "$macros/libTestingMacros.dylib" ]]; then
    # Swift Testing is shipped separately from XCTest in Command Line Tools.
    set -- "$@" --disable-xctest -Xswiftc -plugin-path -Xswiftc "$macros"
fi
exec xcrun swift "$@"

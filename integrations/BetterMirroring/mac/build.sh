#!/bin/sh
# Build privately and replace the single per-user installation after verification.
set -eu
cd "$(dirname "$0")/../../.."
apps="$HOME/Applications"
target="$apps/BetterMirroring.app"
mkdir -p "$apps"
stage=$(mktemp -d "$apps/.bettermirroring.XXXXXXXX")
cleanup() {
    if [ -d "$stage/previous" ] && [ ! -e "$target" ]; then
        mv "$stage/previous" "$target" || return 1
    fi
    rm -rf "$stage"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

mkdir "$stage/build"
sips -s format png integrations/BetterMirroring/mac/icon.svg --out "$stage/build/icon.png"
uv run --isolated --no-project --python 3.12 --with 'pyinstaller==6.22.3' \
    --with 'pylibairplay[net]==0.2.0' --with av==19.1.0 --with 'pillow==13.0.0' \
    --with 'pyobjc-framework-CoreBluetooth==13.1' --with 'pyobjc-framework-Quartz==13.1' \
    python -m PyInstaller --noconfirm --distpath "$stage" --workpath "$stage/build" \
    integrations/BetterMirroring/mac/preview.spec
bundle="$stage/BetterMirroring.app"
codesign --verify --deep --strict "$bundle"
"$bundle/Contents/MacOS/BetterMirroring" --self-test

if pgrep -x BetterMirroring >/dev/null; then
    echo "Build verified. Quit BetterMirroring to finish installing, or press Ctrl-C to cancel."
    while pgrep -x BetterMirroring >/dev/null; do sleep 1; done
fi
if [ -e "$target" ] || [ -L "$target" ]; then
    if [ -L "$target" ] || [ "$(plutil -extract CFBundleIdentifier raw "$target/Contents/Info.plist")" != com.phone-harness.iphone-preview ]; then
        echo "Unexpected app or link at $target. Leaving it untouched." >&2
        exit 1
    fi
    mv "$target" "$stage/previous"
fi
mv "$bundle" "$target"
echo "Installed $target"

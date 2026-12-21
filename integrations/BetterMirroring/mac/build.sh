#!/bin/sh
# Build a standalone, locally signed app. No change to the installed CLI.
set -eu
cd "$(dirname "$0")/../../.."
mkdir -p dist/build
sips -s format png integrations/BetterMirroring/mac/icon.svg --out dist/build/icon.png
uv run --isolated --no-project --python 3.12 --with 'pyinstaller==6.22.3' \
    --with 'pylibairplay[net]==0.2.0' --with 'av==19.1.0' --with 'pillow==13.0.0' \
    --with 'pyobjc-framework-CoreBluetooth==13.1' --with 'pyobjc-framework-Quartz==13.1' \
    python -m PyInstaller --noconfirm --workpath dist/build integrations/BetterMirroring/mac/preview.spec
codesign --verify --deep --strict "dist/BetterMirroring.app"
"dist/BetterMirroring.app/Contents/MacOS/BetterMirroring" --self-test

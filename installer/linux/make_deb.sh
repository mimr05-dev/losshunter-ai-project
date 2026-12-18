#!/usr/bin/env bash
# Wraps the PyInstaller folder (build/pyinstaller/LossHunterAI) into a .deb package.
set -euo pipefail

VERSION="${1:-1.0.0}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APP="$ROOT/build/pyinstaller/LossHunterAI"
STAGE="$ROOT/build/deb/losshunter-ai"
OUT="$ROOT/dist/LossHunterAI-$VERSION.deb"

[ -x "$APP/LossHunterAI" ] || { echo "Run PyInstaller first (see installer/build_linux.sh)"; exit 1; }

rm -rf "$STAGE"
mkdir -p "$STAGE/DEBIAN" "$STAGE/opt/losshunter-ai" "$STAGE/usr/bin" \
         "$STAGE/usr/share/applications" "$STAGE/usr/share/icons/hicolor/256x256/apps"

cp -a "$APP/." "$STAGE/opt/losshunter-ai/"
install -m 644 "$ROOT/installer/assets/icon.png" "$STAGE/usr/share/icons/hicolor/256x256/apps/losshunter-ai.png"
install -m 644 "$ROOT/installer/linux/losshunter-ai.desktop" "$STAGE/usr/share/applications/losshunter-ai.desktop"

cat > "$STAGE/usr/bin/losshunter-ai" <<'LAUNCH'
#!/bin/sh
exec /opt/losshunter-ai/LossHunterAI "$@"
LAUNCH
chmod 755 "$STAGE/usr/bin/losshunter-ai"

SIZE="$(du -sk "$STAGE/opt" | cut -f1)"
sed -e "s/@VERSION@/$VERSION/" -e "s/@SIZE@/$SIZE/" "$ROOT/installer/linux/control" > "$STAGE/DEBIAN/control"
install -m 755 "$ROOT/installer/linux/postrm" "$STAGE/DEBIAN/postrm"

find "$STAGE" -type d -exec chmod 755 {} +
mkdir -p "$ROOT/dist"
dpkg-deb --root-owner-group --build "$STAGE" "$OUT"
echo "Built $OUT"

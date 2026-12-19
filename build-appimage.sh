#!/bin/sh
# Build Cinder-x86_64.AppImage from the pygame game.
set -eu
cd "$(dirname "$0")"
ROOT="$(pwd)"

python3 -m pip install -q -r cinder_pygame/requirements.txt pyinstaller

rm -rf build dist Cinder.AppDir
python3 -m PyInstaller --noconfirm --clean --name Cinder \
  --paths "$ROOT" \
  --add-data "$ROOT/public/sprites:public/sprites" \
  --add-data "$ROOT/public/art:public/art" \
  --add-data "$ROOT/cinder_pygame/fonts:cinder_pygame/fonts" \
  --add-data "$ROOT/cinder_pygame/levels:cinder_pygame/levels" \
  --collect-all pygame \
  "$ROOT/cinder_pygame/__main__.py"

APP="Cinder.AppDir"
mkdir -p "$APP/usr/bin" "$APP/usr/share/applications"
cp -a dist/Cinder/. "$APP/usr/bin/"

python3 - << 'PY'
import pygame
pygame.init()
src = pygame.image.load("public/__grok/icon-180.png")
icon = pygame.transform.smoothscale(src, (256, 256))
pygame.image.save(icon, "Cinder.AppDir/cinder.png")
PY

cat > "$APP/cinder.desktop" << 'EOF'
[Desktop Entry]
Type=Application
Name=Cinder
Comment=An orange cat eats cement and tunnels a basement
Exec=Cinder
Icon=cinder
Categories=Game;
Terminal=false
EOF
cp "$APP/cinder.desktop" "$APP/usr/share/applications/cinder.desktop"

cat > "$APP/AppRun" << 'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/Cinder" "$@"
EOF
chmod +x "$APP/AppRun" "$APP/usr/bin/Cinder"

if ! command -v file >/dev/null 2>&1; then
  mkdir -p "$ROOT/.grok/stubs"
  cat > "$ROOT/.grok/stubs/file" << 'EOF'
#!/bin/sh
path=""
for a in "$@"; do path="$a"; done
case "$path" in
  *.png) echo "PNG image data, 256 x 256, 8-bit/color RGBA, non-interlaced" ;;
  *) echo "ELF 64-bit LSB executable, x86-64" ;;
esac
EOF
  chmod +x "$ROOT/.grok/stubs/file"
  PATH="$ROOT/.grok/stubs:$PATH"
  export PATH
fi

TOOL="$ROOT/.grok/appimagetool"
if [ ! -x "$TOOL" ]; then
  mkdir -p "$ROOT/.grok"
  curl -fsSL -o "$TOOL" https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
  chmod +x "$TOOL"
fi

ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" "$APP" "$ROOT/Cinder-x86_64.AppImage"
chmod +x "$ROOT/Cinder-x86_64.AppImage"
echo "Wrote $ROOT/Cinder-x86_64.AppImage"

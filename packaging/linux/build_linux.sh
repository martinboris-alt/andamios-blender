#!/usr/bin/env bash
# Construye Andamios para Linux x86_64:
#   dist/linux/Andamios/                         carpeta ejecutable (PyInstaller)
#   dist/linux/Andamios-<v>-linux-x86_64.tar.gz  portable (descomprimir y ./Andamios/Andamios)
#   dist/linux/andamios_<v>_amd64.deb            paquete Debian/Ubuntu (/opt/andamios + menú)
#   dist/linux/Andamios-<v>-x86_64.AppImage      sólo si `appimagetool` está en el PATH
#
#   bash packaging/linux/build_linux.sh [carpeta-venv]
#
# El binario hereda la glibc de la máquina donde se compila: para repartirlo
# compílalo en la distribución más antigua que quieras soportar (la GitHub
# Action usa Ubuntu 22.04).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VENV="${1:-$HOME/.venvs/andamios-build}"
cd "$ROOT"
DIST="dist/linux"
mkdir -p "$DIST"

if [ ! -x "$VENV/bin/python" ]; then
    python3 -m venv "$VENV"
fi
PY="$VENV/bin/python"
"$PY" -m pip install -q --upgrade pip
"$PY" -m pip install -q -r requirements-app.txt pyinstaller

VERSION="$("$PY" -c 'import andamios_core; print(andamios_core.__version__)')"
echo "Andamios $VERSION"

"$PY" -m PyInstaller packaging/andamios.spec --noconfirm --distpath "$DIST" --workpath build/pyinstaller-linux

# Autotest sin pantalla (Qt offscreen) si no hay DISPLAY
ST="$ROOT/build/selftest-linux"
if [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then export QT_QPA_PLATFORM=offscreen; fi
"$DIST"/Andamios/Andamios --selftest "$ST" || { cat "$ST/selftest.log"; exit 1; }
cat "$ST/selftest.log"

# --- tar.gz portable
tar -C "$DIST" -czf "$DIST/Andamios-$VERSION-linux-x86_64.tar.gz" Andamios

# --- .deb
PKG="build/deb/andamios_${VERSION}_amd64"
rm -rf "$PKG"
mkdir -p "$PKG/DEBIAN" "$PKG/opt/andamios" "$PKG/usr/bin" \
         "$PKG/usr/share/applications" "$PKG/usr/share/mime/packages" \
         "$PKG/usr/share/icons/hicolor/256x256/apps" "$PKG/usr/share/icons/hicolor/512x512/apps"
cp -a "$DIST"/Andamios/. "$PKG/opt/andamios/"
ln -s /opt/andamios/Andamios "$PKG/usr/bin/andamios"
cp packaging/linux/andamios.desktop "$PKG/usr/share/applications/"
cp packaging/linux/andamios-mime.xml "$PKG/usr/share/mime/packages/andamios.xml"
cp andamios_app/resources/andamios.png "$PKG/usr/share/icons/hicolor/256x256/apps/andamios.png"
cp andamios_app/resources/andamios_512.png "$PKG/usr/share/icons/hicolor/512x512/apps/andamios.png"
SIZE_KB="$(du -sk "$PKG" | cut -f1)"
cat > "$PKG/DEBIAN/control" <<CTRL
Package: andamios
Version: $VERSION
Section: science
Priority: optional
Architecture: amd64
Installed-Size: $SIZE_KB
Depends: libgl1, libegl1, libfontconfig1, libxkbcommon0, libxkbcommon-x11-0, libxcb-cursor0, libdbus-1-3
Maintainer: MechanicalPro <noreply@projectmechanicalpro.com>
Homepage: https://projectmechanicalpro.com
Description: Diseño y cálculo de andamios multidireccionales
 Importa la geometría (STEP, IGES, OBJ, STL, glTF), genera el andamio sobre
 una trayectoria, lo calcula según EN 12811-1 y EN 1993-1-1 y exporta BOM,
 planos y modelo 3D.
CTRL
cat > "$PKG/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
command -v update-mime-database >/dev/null && update-mime-database /usr/share/mime || true
command -v update-desktop-database >/dev/null && update-desktop-database -q || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q /usr/share/icons/hicolor || true
POST
cp "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/postrm"
chmod 755 "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/postrm"
dpkg-deb --root-owner-group --build "$PKG" "$DIST/andamios_${VERSION}_amd64.deb"

# --- AppImage (opcional)
if command -v appimagetool >/dev/null; then
    APPDIR="build/Andamios.AppDir"
    rm -rf "$APPDIR"; mkdir -p "$APPDIR"
    cp -a "$DIST"/Andamios/. "$APPDIR/"
    cp packaging/linux/andamios.desktop "$APPDIR/andamios.desktop"
    cp andamios_app/resources/andamios.png "$APPDIR/andamios.png"
    printf '#!/bin/sh\nHERE="$(dirname "$(readlink -f "$0")")"\nexec "$HERE/Andamios" "$@"\n' > "$APPDIR/AppRun"
    chmod +x "$APPDIR/AppRun"
    ARCH=x86_64 appimagetool "$APPDIR" "$DIST/Andamios-$VERSION-x86_64.AppImage"
else
    echo "(appimagetool no está instalado: se omite el AppImage)"
fi
ls -lh "$DIST"/*.tar.gz "$DIST"/*.deb "$DIST"/*.AppImage 2>/dev/null || true

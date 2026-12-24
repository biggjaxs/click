#!/bin/bash
# Turns dist/roxxe into dist/Roxxe-Linux.deb (Ubuntu 22.04+, Debian 12+, Linux Mint 21+).   bash packaging/linux/make-deb.sh 1.37.0
set -euo pipefail
cd "$(dirname "$0")/../.."
V="$1"; R=$(mktemp -d)
mkdir -p "$R/DEBIAN" "$R/opt" "$R/usr/bin" "$R/usr/share/applications" "$R/usr/share/icons/hicolor/256x256/apps"
cp -a dist/roxxe "$R/opt/roxxe"
ln -s /opt/roxxe/roxxe "$R/usr/bin/roxxe"
cp packaging/Roxxe.iconset/icon_256x256.png "$R/usr/share/icons/hicolor/256x256/apps/roxxe.png"
cat > "$R/usr/share/applications/roxxe.desktop" <<D
[Desktop Entry]
Type=Application
Name=Roxxe
Comment=Your private AI work assistant
Exec=/opt/roxxe/roxxe %u
MimeType=x-scheme-handler/roxxe;
Icon=roxxe
Categories=Office;Utility;
StartupNotify=false
D
cat > "$R/DEBIAN/control" <<D
Package: roxxe
Version: $V
Architecture: amd64
Maintainer: Roxxe <https://roxxe.online>
Installed-Size: $(du -sk "$R/opt" | cut -f1)
Depends: libc6 (>= 2.35), libportaudio2, libnss3, libxcb-cursor0, libxkbcommon-x11-0, libasound2 | libasound2t64, xdg-utils, libglib2.0-bin
Recommends: espeak-ng | speech-dispatcher, gnome-keyring | kwalletmanager
Section: utils
Priority: optional
Homepage: https://roxxe.online
Description: Your private AI work assistant
 Roxxe answers, remembers and helps with everyday work. Its AI runs on this computer.
D
chmod -R u+rwX,go+rX,go-w "$R"
dpkg-deb --build --root-owner-group -Zxz "$R" dist/Roxxe-Linux.deb

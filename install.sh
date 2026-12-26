#!/bin/bash
# Installs the "Old TV" launcher (app menu + desktop) and starts the hub at login so the phone remote is always up.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
ICON="$(ls /usr/share/icons/*/64x64/devices/video-television.svg 2>/dev/null | head -1)"
APPS="$HOME/.local/share/applications"
mkdir -p "$APPS" "$HOME/.config/autostart"

cat > "$APPS/old-tv.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Old TV
Comment=Retro TV set, 1950s to 2010s
Exec="$DIR/start.sh" tv
Icon=${ICON:-video-display}
Categories=AudioVideo;TV;
EOF

cat > "$HOME/.config/autostart/tv-hub.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=TV Hub
Comment=Makes the Old TV phone remote available after login
Exec="$DIR/start.sh" hub
Icon=${ICON:-video-display}
Terminal=false
X-GNOME-Autostart-enabled=true
EOF

DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"  # not called Desktop in every language
if [ -d "$DESK" ] && [ "$DESK" != "$HOME" ]; then
  cp "$APPS/old-tv.desktop" "$DESK/old-tv.desktop"
  chmod +x "$DESK/old-tv.desktop"
  gio set "$DESK/old-tv.desktop" metadata::trusted true 2>/dev/null || true
fi

"$DIR/start.sh" hub
echo "Installed. Open 'Old TV' from the app menu or desktop."
echo "Phone remote (same Wi-Fi): $(cd "$DIR" && python3 -c 'import server; print(" or ".join("http://" + a for a in server.remote_addresses()))')"

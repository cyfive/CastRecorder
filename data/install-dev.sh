#!/bin/bash
# Install the Cast Recorder icon and .desktop entry into the user session
# (XDG data dirs) so the launcher, the window icon and the About logo work
# before the app is properly packaged (Flatpak later).
#
#   data/install-dev.sh            install icons + .desktop
#   data/install-dev.sh uninstall  remove them again
#
# Icons go to ~/.local/share/icons/hicolor/<size>/apps/ (the standard
# sizes are already listed by the hicolor index.theme — nothing to
# register). The .desktop entry is generated from the .in template with
# the absolute path of the dev launcher.
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
ICON='ru.braininside.castrecorder.png'
DESKTOP_ID='ru.braininside.castrecorder'

uninstall() {
    rm -f "$DATA_HOME/applications/$DESKTOP_ID.desktop"
    for dir in "$ROOT"/data/icons/hicolor/*/; do
        size="$(basename "$dir")"
        rm -f "$DATA_HOME/icons/hicolor/$size/apps/$ICON"
    done
    command -v update-desktop-database >/dev/null 2>&1 && \
        update-desktop-database "$DATA_HOME/applications" || true
    echo "Cast Recorder dev files removed from $DATA_HOME"
    exit 0
}

[ "${1:-}" = 'uninstall' ] && uninstall

# --- icons ---
# (trailing '/' keeps the glob to directories only — index.theme would
#  otherwise match and break the paths)
for dir in "$ROOT"/data/icons/hicolor/*/; do
    size="$(basename "$dir")"
    install -D -m 0644 "$dir/apps/$ICON" \
        "$DATA_HOME/icons/hicolor/$size/apps/$ICON"
done

# --- .desktop ---
desktop="$DATA_HOME/applications/$DESKTOP_ID.desktop"
sed "s|@PROJECT_ROOT@|$ROOT|g" \
    "$ROOT/data/$DESKTOP_ID.desktop.in" > "$desktop"
chmod 0644 "$desktop"

command -v desktop-file-validate >/dev/null 2>&1 && \
    desktop-file-validate "$desktop" || \
    echo 'note: desktop-file-validate not found, skipped validation'
command -v update-desktop-database >/dev/null 2>&1 && \
    update-desktop-database "$DATA_HOME/applications" || true

echo "Installed: $desktop"
echo "Installed: $DATA_HOME/icons/hicolor/<size>/apps/$ICON"

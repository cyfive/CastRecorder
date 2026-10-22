# Copyright (C) 2024 Stanislav V. Emets <stas@emets.su>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Application identity shared by the window, the About dialog and the
icon/desktop integration.

The icon name equals the application id: on Wayland the compositor maps
the window to ``ru.braininside.castrecorder`` and finds the matching
.desktop file, whose ``Icon=`` points into the hicolor theme. For runs
from the source tree (nothing installed yet) the bundled
``data/icons/hicolor`` directory is registered as an extra icon theme
search path, so the window icon and the About logo resolve without any
installation; a proper install/Flatpak later will place the same files
into the system hicolor theme.
"""

from __future__ import annotations

from pathlib import Path

APP_ID = 'ru.braininside.castrecorder'
APP_ICON_NAME = 'ru.braininside.castrecorder'

#: hicolor tree bundled with the sources (data/icons/hicolor/…).
#: The registered search path is the *base* directory (data/icons): GTK
#: scans its elements for theme subdirectories with an index.theme and
#: combines the hicolor found there with the system fallback theme, so
#: icon-name lookups resolve while running from the source tree.
BUNDLED_ICONS_DIR = Path(__file__).resolve().parent.parent / 'data' / 'icons'

#: Full-resolution logo for the About dialog.
LOGO_PATH = Path(__file__).resolve().parent.parent / 'data' / 'logo.png'

_search_path_added = False


def add_bundled_icons_search_path() -> bool:
    """Register the bundled hicolor tree with the default display's icon
    theme so icon-name lookups work when running from the source tree.

    The registered directory is an icon theme *base* dir (data/icons);
    GTK combines the hicolor theme found inside it with the system
    fallback, so the app icon resolves without any installation.

    Safe to call repeatedly (e.g. from do_startup and again from the
    window, whichever moment the display first exists); returns True once
    the path has actually been added. When the icons are installed into a
    real theme (or the directory is absent) the system theme is used and
    nothing needs to be registered.
    """
    global _search_path_added
    if _search_path_added:
        return True
    if not BUNDLED_ICONS_DIR.is_dir():
        return False

    import gi
    gi.require_version('Gtk', '4.0')
    from gi.repository import Gdk, Gtk

    display = Gdk.Display.get_default()
    if display is None:
        return False
    theme = Gtk.IconTheme.get_for_display(display)
    theme.add_search_path(str(BUNDLED_ICONS_DIR))
    _search_path_added = True
    return True

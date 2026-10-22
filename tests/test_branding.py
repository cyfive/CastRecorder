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

"""Branding: bundled app icon, About logo, window icon, .desktop entry.

The icon name equals the application id (ru.braininside.castrecorder):
on Wayland the compositor maps the window to the matching .desktop file
whose Icon= points into the hicolor theme. Runs from the source tree
register data/icons as an extra icon theme base dir (see app_info.py), so
the lookups resolve with nothing installed.
"""

from pathlib import Path

import gi
gi.require_version('Gtk', '4.0')

import pytest
from gi.repository import Gtk

from src.app_info import (
    APP_ICON_NAME,
    APP_ID,
    BUNDLED_ICONS_DIR,
    LOGO_PATH,
    add_bundled_icons_search_path,
)

ROOT = Path(__file__).resolve().parent.parent
ICON_SIZES = (48, 64, 128, 256, 512)

# Widget tests need a display; skip gracefully in headless environments.
needs_display = pytest.mark.skipif(
    not Gtk.init_check(),
    reason='no display available for widget tests',
)


def test_bundled_hicolor_tree_present():
    assert (BUNDLED_ICONS_DIR / 'hicolor' / 'index.theme').is_file()
    for size in ICON_SIZES:
        path = (BUNDLED_ICONS_DIR / 'hicolor' / f'{size}x{size}' / 'apps'
                / f'{APP_ICON_NAME}.png')
        assert path.is_file(), f'missing bundled icon {path}'


def test_logo_available_for_about_dialog():
    assert LOGO_PATH.is_file()


def test_desktop_entry_references_icon_and_launcher():
    desktop_in = ROOT / 'data' / f'{APP_ID}.desktop.in'
    assert desktop_in.is_file()
    text = desktop_in.read_text()
    assert f'Icon={APP_ICON_NAME}' in text
    assert 'Exec=@PROJECT_ROOT@/cast-recorder' in text
    assert f'StartupWMClass={APP_ID}' in text


def test_dev_launcher_is_executable():
    launcher = ROOT / 'cast-recorder'
    assert launcher.is_file()
    assert launcher.stat().st_mode & 0o111, 'launcher must have +x'


@needs_display
def test_bundled_icons_resolve_without_installation():
    """The search-path fallback makes icon-name lookups work from the
    source tree (nothing installed into a system theme)."""
    assert add_bundled_icons_search_path()
    from gi.repository import Gdk

    theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
    assert theme.has_icon(APP_ICON_NAME)


@needs_display
def test_window_uses_app_icon_name():
    from src.window import MainWindow

    win = MainWindow()
    try:
        assert win.get_icon_name() == APP_ICON_NAME
    finally:
        win.destroy()


@needs_display
def test_about_dialog_uses_app_icon_as_logo():
    from src.dialogs.about_dialog import AboutDialog

    about = AboutDialog.build()
    assert about.get_logo_icon_name() == APP_ICON_NAME
    about.destroy()

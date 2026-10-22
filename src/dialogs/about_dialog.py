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

import gi
gi.require_version('Gtk', '4.0')

from gi.repository import Gtk

from ..app_info import APP_ICON_NAME


class AboutDialog:
    @staticmethod
    def build(parent=None) -> Gtk.AboutDialog:
        """Create the About dialog (GTK 4 AboutDialog is a Gtk.Window;
        there is no response signal — connect to 'closed' if needed)."""
        about = Gtk.AboutDialog(
            program_name='Cast Recorder',
            version='0.1.0',
            copyright='Stanislav V. Emets',
            website='http://braininside.ru',
            website_label='braininside.ru',
            license_type=Gtk.License.GPL_3_0,
        )
        if parent is not None:
            about.set_transient_for(parent)
            about.set_modal(True)
        about.set_logo_icon_name(APP_ICON_NAME)
        return about

    @staticmethod
    def show(parent):
        AboutDialog.build(parent).present()

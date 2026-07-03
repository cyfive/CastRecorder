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


class AboutDialog:
    @staticmethod
    def show(parent):
        about = Gtk.AboutDialog(
            transient_for=parent,
            modal=True,
            program_name='Podcast Recorder',
            version='0.1.0',
            copyright='Stanislav V. Emets',
            website='http://braininside.ru',
            website_label='braininside.ru',
            license_type=Gtk.License.GPL_3_0,
        )
        about.present()

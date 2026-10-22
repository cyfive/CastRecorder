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


class LevelIndicator(Gtk.ProgressBar):
    def __init__(self, level: float = 0.0, **kwargs):
        super().__init__(**kwargs)
        self.set_size_request(100, 18)
        self._level = max(0.0, min(1.0, level))
        self.set_fraction(self._level)
        self.set_show_text(False)

    def set_level(self, value: float):
        self._level = max(0.0, min(1.0, value))
        self.set_fraction(self._level)

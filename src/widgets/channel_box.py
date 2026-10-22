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

from ..models import ChannelStrip
from .source_row import SourceRow


class ChannelBox(Gtk.Frame):
    def __init__(self, source: ChannelStrip, on_delete=None,
                 on_volume_changed=None, on_mute_toggled=None, **kwargs):
        super().__init__(**kwargs)
        self.add_css_class('card')

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        vbox.set_margin_start(12)
        vbox.set_margin_end(12)
        vbox.set_margin_top(8)
        vbox.set_margin_bottom(8)
        self.set_child(vbox)

        self._source_row = SourceRow(
            source,
            on_delete=on_delete,
            on_volume_changed=on_volume_changed,
            on_mute_toggled=on_mute_toggled,
        )
        vbox.append(self._source_row)

        self._source = source

    def set_levels(self, left: float, right: float | None = None):
        self._source_row.set_levels(left, right)

    def set_device_available(self, available: bool):
        self._source_row.set_device_available(available)

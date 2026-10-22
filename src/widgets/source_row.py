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
from .level_indicator import LevelIndicator


MUTE_ICON = 'audio-volume-muted-symbolic'
UNMUTE_ICON = 'audio-volume-high-symbolic'


class SourceRow(Gtk.Box):
    def __init__(self, source: ChannelStrip, on_delete=None,
                 on_volume_changed=None, on_mute_toggled=None, **kwargs):
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=4,
            **kwargs,
        )
        self._source = source
        # NOTE: callback attributes must not share names with the signal
        # handler methods below — an instance attribute would shadow the
        # method and Gtk would connect the callback directly, bypassing
        # the handler (this is exactly how the mute/volume bug happened).
        self._volume_changed_cb = on_volume_changed
        self._mute_toggled_cb = on_mute_toggled

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        name_label = Gtk.Label(label=source.name)
        name_label.set_halign(Gtk.Align.START)
        name_label.set_hexpand(True)
        header.append(name_label)

        if on_delete:
            delete_btn = Gtk.Button.new_from_icon_name('edit-delete-symbolic')
            delete_btn.set_tooltip_text('Remove source')
            delete_btn.set_valign(Gtk.Align.CENTER)
            delete_btn.add_css_class('flat')
            delete_btn.connect('clicked', lambda b: on_delete())
            header.append(delete_btn)

        self.append(header)

        grid = Gtk.Grid(column_spacing=8, row_spacing=2)

        if source.is_stereo:
            l_label = Gtk.Label(label='L')
            l_label.set_width_chars(2)
            l_label.set_halign(Gtk.Align.START)
            l_label.set_valign(Gtk.Align.CENTER)
            grid.attach(l_label, 0, 0, 1, 1)

            self._l_indicator = LevelIndicator()
            self._l_indicator.set_valign(Gtk.Align.CENTER)
            grid.attach(self._l_indicator, 1, 0, 1, 1)

            self._vol_btn = Gtk.VolumeButton()
            self._vol_btn.set_value(source.volume)
            self._vol_btn.set_valign(Gtk.Align.CENTER)
            self._vol_btn.connect('value-changed', self._on_volume_changed)
            grid.attach(self._vol_btn, 2, 0, 1, 2)

            r_label = Gtk.Label(label='R')
            r_label.set_width_chars(2)
            r_label.set_halign(Gtk.Align.START)
            r_label.set_valign(Gtk.Align.CENTER)
            grid.attach(r_label, 0, 1, 1, 1)

            self._r_indicator = LevelIndicator()
            self._r_indicator.set_valign(Gtk.Align.CENTER)
            grid.attach(self._r_indicator, 1, 1, 1, 1)
        else:
            m_label = Gtk.Label(label='M')
            m_label.set_width_chars(2)
            m_label.set_halign(Gtk.Align.START)
            m_label.set_valign(Gtk.Align.CENTER)
            grid.attach(m_label, 0, 0, 1, 1)

            self._l_indicator = LevelIndicator()
            self._l_indicator.set_valign(Gtk.Align.CENTER)
            grid.attach(self._l_indicator, 1, 0, 1, 1)

            self._vol_btn = Gtk.VolumeButton()
            self._vol_btn.set_value(source.volume)
            self._vol_btn.set_valign(Gtk.Align.CENTER)
            self._vol_btn.connect('value-changed', self._on_volume_changed)
            grid.attach(self._vol_btn, 2, 0, 1, 1)

            self._r_indicator = None

        self._mute_btn = Gtk.ToggleButton()
        self._mute_btn.set_icon_name(
            MUTE_ICON if source.muted else UNMUTE_ICON
        )
        self._mute_btn.set_active(source.muted)
        self._mute_btn.set_valign(Gtk.Align.CENTER)
        self._mute_btn.add_css_class('flat')
        self._mute_btn.set_tooltip_text('Mute')
        self._mute_btn.connect('toggled', self._on_mute_toggled)
        grid.attach(self._mute_btn, 3, 0, 1, 2)

        self.append(grid)

    def set_device_available(self, available: bool):
        self.set_opacity(1.0 if available else 0.4)

    def set_levels(self, left: float, right: float | None = None):
        self._l_indicator.set_level(left)
        if self._r_indicator is not None and right is not None:
            self._r_indicator.set_level(right)

    def _on_volume_changed(self, btn, value):
        self._source.volume = value
        if self._volume_changed_cb:
            self._volume_changed_cb(value)

    def _on_mute_toggled(self, btn):
        muted = btn.get_active()
        btn.set_icon_name(MUTE_ICON if muted else UNMUTE_ICON)
        self._source.muted = muted
        if self._mute_toggled_cb:
            self._mute_toggled_cb(muted)

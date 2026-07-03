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

from gi.repository import Gdk, Gtk, Graphene


class LevelIndicator(Gtk.DrawingArea):
    def __init__(self, level: float = 0.0, **kwargs):
        super().__init__(**kwargs)
        self._level = max(0.0, min(1.0, level))
        self.set_size_request(100, 18)

    def set_level(self, value: float):
        self._level = max(0.0, min(1.0, value))
        self.queue_draw()

    def do_snapshot(self, snapshot):
        Gtk.DrawingArea.do_snapshot(self, snapshot)

        w = self.get_width()
        h = self.get_height()
        if w < 1 or h < 1:
            return

        bg = Gdk.RGBA(0.12, 0.12, 0.12, 0.3)
        snapshot.append_color(bg, Graphene.Rect().init(0, 0, w, h))

        if self._level > 0.001:
            fill_w = w * self._level
            snapshot.append_color(
                self._get_color(),
                Graphene.Rect().init(0, 0, fill_w, h),
            )

    def _get_color(self) -> Gdk.RGBA:
        lvl = self._level
        if lvl < 0.01:
            return Gdk.RGBA(0.0, 0.2, 0.0, 1.0)
        if lvl < 0.6:
            t = lvl / 0.6
            return Gdk.RGBA(0.0, 0.15 + t * 0.6, 0.0, 1.0)
        if lvl < 0.8:
            t = (lvl - 0.6) / 0.2
            return Gdk.RGBA(t * 0.8, 0.75 - t * 0.35, 0.0, 1.0)
        t = min((lvl - 0.8) / 0.2, 1.0)
        return Gdk.RGBA(1.0, 0.4 - t * 0.4, 0.0, 1.0)

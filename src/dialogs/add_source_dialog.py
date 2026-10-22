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
gi.require_version('Gst', '1.0')

from gi.repository import GLib, Gst, Gtk

from ..device_monitor import DeviceInfo, create_source_element, get_audio_sources
from ..models import ChannelStrip
from ..pipeline import db_to_level
from ..widgets.level_indicator import LevelIndicator


class AddSourceDialog(Gtk.Window):
    def __init__(self, parent, on_added=None, existing_device_ids=None):
        super().__init__(
            transient_for=parent,
            modal=True,
            title='Add source',
            default_width=450,
            default_height=300,
            resizable=False,
        )
        self._on_added = on_added
        self._existing_ids = set(existing_device_ids or ())
        self._devices: list[DeviceInfo] = []
        self._pipeline: Gst.Pipeline | None = None
        self._current_idx: int | None = None
        self._last_autofill = ''

        self._build_ui()

        # Enumerate devices after the dialog is mapped: construction never
        # blocks the main loop before the window becomes visible.
        GLib.idle_add(self._load_devices)

        self.connect('close-request', self._on_close)

    def _build_ui(self):
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        vbox.set_margin_start(24)
        vbox.set_margin_end(24)
        vbox.set_margin_top(24)
        vbox.set_margin_bottom(24)
        self.set_child(vbox)

        label = Gtk.Label(label='Input source')
        label.set_halign(Gtk.Align.START)
        vbox.append(label)

        self._dropdown = Gtk.DropDown()
        self._dropdown.connect('notify::selected', self._on_device_selected)
        vbox.append(self._dropdown)

        self._status_label = Gtk.Label(label='')
        self._status_label.set_halign(Gtk.Align.START)
        self._status_label.set_opacity(0.7)
        self._status_label.set_visible(False)
        vbox.append(self._status_label)

        name_label = Gtk.Label(label='Source name')
        name_label.set_halign(Gtk.Align.START)
        name_label.set_margin_top(6)
        vbox.append(name_label)

        self._name_entry = Gtk.Entry()
        self._name_entry.set_placeholder_text('Defaults to the device name')
        vbox.append(self._name_entry)

        self._preview_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._preview_box.set_margin_top(12)
        self._preview_box.set_visible(False)
        vbox.append(self._preview_box)

        self._preview_grid = Gtk.Grid(column_spacing=8, row_spacing=2)

        self._l_label = Gtk.Label(label='')
        self._l_label.set_width_chars(2)
        self._l_label.set_halign(Gtk.Align.START)
        self._l_label.set_valign(Gtk.Align.CENTER)

        self._l_indicator = LevelIndicator()

        self._vol_btn = Gtk.VolumeButton()
        self._vol_btn.set_value(0.8)
        self._vol_btn.set_valign(Gtk.Align.CENTER)

        self._r_label = Gtk.Label(label='')
        self._r_label.set_width_chars(2)
        self._r_label.set_halign(Gtk.Align.START)
        self._r_label.set_valign(Gtk.Align.CENTER)

        self._r_indicator = LevelIndicator()

        self._preview_box.append(self._preview_grid)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_box.set_halign(Gtk.Align.END)
        btn_box.set_margin_top(12)

        cancel_btn = Gtk.Button(label='Cancel')
        cancel_btn.connect('clicked', lambda b: self.close())
        btn_box.append(cancel_btn)

        self._add_btn = Gtk.Button(label='Add')
        self._add_btn.add_css_class('suggested-action')
        self._add_btn.set_sensitive(False)
        self._add_btn.connect('clicked', self._on_add)
        btn_box.append(self._add_btn)

        vbox.append(btn_box)

    def _set_status(self, text: str | None):
        if text:
            self._status_label.set_text(text)
            self._status_label.set_visible(True)
        else:
            self._status_label.set_visible(False)

    def _load_devices(self):
        self._devices = get_audio_sources()
        model = Gtk.StringList()
        for d in self._devices:
            tags = []
            if d.is_monitor:
                tags.append('Monitor')
            tags.append('Stereo' if d.is_stereo else 'Mono')
            model.append(f'{d.name} ({", ".join(tags)})')
        self._dropdown.set_model(model)

        if self._devices:
            self._dropdown.set_selected(0)
            if self._current_idx is None:
                # The notify::selected signal does not fire when the
                # default selection (0) is set with a fresh model.
                self._select_device(0)
        else:
            self._set_status('No audio devices found')

    def _on_device_selected(self, dropdown, param):
        idx = dropdown.get_selected()
        if idx == Gtk.INVALID_LIST_POSITION:
            self._add_btn.set_sensitive(False)
            self._preview_box.set_visible(False)
            self._stop_preview()
            return
        self._select_device(idx)

    def _select_device(self, idx: int):
        if idx == self._current_idx and self._pipeline is not None:
            return  # already showing this device

        self._current_idx = idx
        device = self._devices[idx]
        self._setup_preview_ui(device)
        self._autofill_name(device)
        self._start_preview(device)

        if device.device_id in self._existing_ids:
            self._add_btn.set_sensitive(False)
            self._set_status('This source is already in the project')
        else:
            self._add_btn.set_sensitive(True)
            self._set_status(None)

    def _autofill_name(self, device: DeviceInfo):
        """Prefill the name entry, but keep the user's own edits."""
        current = self._name_entry.get_text().strip()
        if not current or current == self._last_autofill:
            self._last_autofill = device.name
            self._name_entry.set_text(device.name)

    def _setup_preview_ui(self, device: DeviceInfo):
        while child := self._preview_grid.get_first_child():
            self._preview_grid.remove(child)

        self._l_label.set_text('L' if device.is_stereo else 'M')
        self._preview_grid.attach(self._l_label, 0, 0, 1, 1)
        self._l_indicator.set_valign(Gtk.Align.CENTER)
        self._preview_grid.attach(self._l_indicator, 1, 0, 1, 1)
        self._preview_grid.attach(self._vol_btn, 2, 0, 1, 2)

        if device.is_stereo:
            self._r_label.set_text('R')
            self._preview_grid.attach(self._r_label, 0, 1, 1, 1)
            self._r_indicator.set_valign(Gtk.Align.CENTER)
            self._preview_grid.attach(self._r_indicator, 1, 1, 1, 1)

        self._preview_box.set_visible(True)

    def _start_preview(self, device: DeviceInfo):
        self._stop_preview()

        src = create_source_element(device.device_id)
        if src is None:
            self._set_status('Cannot open this device for preview')
            return

        try:
            self._build_preview_pipeline(src)
        except RuntimeError as e:
            self._set_status(f'Preview error: {e}')

    def _build_preview_pipeline(self, src: Gst.Element):
        queue = Gst.ElementFactory.make('queue')
        convert = Gst.ElementFactory.make('audioconvert')
        level = Gst.ElementFactory.make('level')
        level.set_property('interval', 200000000)
        sink = Gst.ElementFactory.make('fakesink')
        if not all((queue, convert, level, sink)):
            raise RuntimeError('missing GStreamer element')

        pipeline = Gst.Pipeline.new('preview')
        for el in (src, queue, convert, level, sink):
            pipeline.add(el)

        if not (src.link(queue) and queue.link(convert)
                and convert.link(level) and level.link(sink)):
            raise RuntimeError('failed to link preview elements')

        bus = pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect('message::element', self._on_level_msg)
        bus.connect('message::error', self._on_preview_error)

        self._pipeline = pipeline
        pipeline.set_state(Gst.State.PLAYING)

    def _stop_preview(self):
        if self._pipeline:
            self._pipeline.set_state(Gst.State.NULL)
            self._pipeline = None

    def _on_preview_error(self, bus, msg):
        err, _debug = msg.parse_error()
        self._set_status(f'Preview error: {err}')
        self._stop_preview()

    def _on_level_msg(self, bus, msg):
        s = msg.get_structure()
        if s is None or s.get_name() != 'level':
            return
        try:
            rms = s.get_value('rms')
        except Exception:
            return

        if not rms or not isinstance(rms, list):
            return

        levels = [db_to_level(v) for v in rms]

        if len(levels) >= 2:
            self._l_indicator.set_level(levels[0])
            self._r_indicator.set_level(levels[1])
        elif len(levels) == 1:
            self._l_indicator.set_level(levels[0])

    def _on_close(self, window):
        self._stop_preview()

    def _on_add(self, button):
        idx = self._dropdown.get_selected()
        if idx == Gtk.INVALID_LIST_POSITION:
            return
        device = self._devices[idx]
        if device.device_id in self._existing_ids:
            return

        name = self._name_entry.get_text().strip() or device.name
        vol = self._vol_btn.get_value()

        source = ChannelStrip(
            name=name,
            device_id=device.device_id,
            is_stereo=device.is_stereo,
            volume=vol,
        )

        if self._on_added:
            self._on_added(source)

        self._stop_preview()
        self.close()

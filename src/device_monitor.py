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

from __future__ import annotations

from dataclasses import dataclass

import gi
gi.require_version('Gst', '1.0')

from gi.repository import Gst


@dataclass
class DeviceInfo:
    name: str
    device_id: str
    is_stereo: bool


def _ensure_gst():
    if not Gst.is_initialized():
        Gst.init(None)


def _iter_devices():
    """Yield (Gst.Device, props, caps) for each Audio/Source device."""
    _ensure_gst()
    monitor = Gst.DeviceMonitor()
    monitor.add_filter('Audio/Source')
    monitor.start()
    try:
        for dev in monitor.get_devices():
            yield dev, dev.get_properties(), dev.get_caps()
    finally:
        monitor.stop()


def get_audio_sources() -> list[DeviceInfo]:
    devices: list[DeviceInfo] = []
    for dev, props, caps in _iter_devices():
        if caps is None:
            continue

        caps_struct = caps.get_structure(0)
        if caps_struct is None:
            continue

        channels = caps_struct.get_value('channels')
        if not isinstance(channels, int) or channels < 1:
            continue

        device_id = ''
        for key in ('node.name', 'alsa.device', 'object.path'):
            try:
                v = props.get_value(key)
                if isinstance(v, str):
                    device_id = v
                    break
            except Exception:
                continue

        if not device_id:
            continue

        name = dev.get_display_name()

        devices.append(DeviceInfo(
            name=name,
            device_id=device_id,
            is_stereo=channels >= 2,
        ))

    return devices


def create_source_element(device_id: str) -> Gst.Element | None:
    """Create a GStreamer source element for the device matching device_id.

    Uses Gst.Device.create_element() to get a properly configured source.
    Falls back to autoaudiosrc if no matching device is found.
    """
    for dev, props, _ in _iter_devices():
        try:
            v = props.get_value('node.name')
            if isinstance(v, str) and v == device_id:
                return dev.create_element()
        except Exception:
            continue

    el = Gst.ElementFactory.make('autoaudiosrc')
    if el is None:
        return None
    try:
        el.set_property('device', device_id)
    except TypeError:
        pass
    return el

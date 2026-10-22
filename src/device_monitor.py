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
    is_monitor: bool = False


def _ensure_gst():
    if not Gst.is_initialized():
        Gst.init(None)


def _iter_devices(filter_name: str = 'Audio/Source'):
    """Yield (Gst.Device, props, caps) for each device matching filter."""
    _ensure_gst()
    monitor = Gst.DeviceMonitor()
    monitor.add_filter(filter_name)
    monitor.start()
    try:
        for dev in monitor.get_devices():
            yield dev, dev.get_properties(), dev.get_caps()
    finally:
        monitor.stop()


def _device_id(props) -> str:
    for key in ('node.name', 'alsa.device', 'object.path'):
        try:
            v = props.get_value(key)
            if isinstance(v, str):
                return v
        except Exception:
            continue
    return ''


def _get_channel_count(caps) -> int:
    if caps is None:
        return 2
    s = caps.get_structure(0)
    if s is None:
        return 2
    ch = s.get_value('channels')
    return ch if isinstance(ch, int) and ch >= 1 else 2


def get_audio_sources() -> list[DeviceInfo]:
    devices: list[DeviceInfo] = []

    for dev, props, caps in _iter_devices('Audio/Source'):
        did = _device_id(props)
        if not did:
            continue

        ch = _get_channel_count(caps)
        devices.append(DeviceInfo(
            name=dev.get_display_name(),
            device_id=did,
            is_stereo=ch >= 2,
        ))

    for dev, props, caps in _iter_devices('Audio/Sink'):
        did = _device_id(props)
        if not did:
            continue

        monitor_id = f'{did}.monitor'
        ch = _get_channel_count(caps)
        devices.append(DeviceInfo(
            name=f'Monitor of {dev.get_display_name()}',
            device_id=monitor_id,
            is_stereo=ch >= 2,
            is_monitor=True,
        ))

    return devices


def _match_device_id(props, device_id: str) -> bool:
    for key in ('node.name', 'alsa.device', 'object.path'):
        try:
            v = props.get_value(key)
            if isinstance(v, str) and v == device_id:
                return True
        except Exception:
            continue
    return False


def device_exists(device_id: str) -> bool:
    """Check if a device with the given device_id is currently available."""
    for dev, props, _ in _iter_devices('Audio/Source'):
        if _match_device_id(props, device_id):
            return True

    if device_id.endswith('.monitor'):
        base_id = device_id[:-len('.monitor')]
        for dev, props, _ in _iter_devices('Audio/Sink'):
            if _match_device_id(props, base_id):
                return True

    return False


def create_source_element(device_id: str) -> Gst.Element | None:
    """Create a GStreamer source element for the device matching device_id.

    Uses Gst.Device.create_element() for regular sources.
    Falls back to pulsesrc/pipewiresrc for monitor sources.
    """
    for dev, props, _ in _iter_devices('Audio/Source'):
        if _match_device_id(props, device_id):
            return dev.create_element()

    if device_id.endswith('.monitor'):
        for factory_name in ('pulsesrc', 'pipewiresrc'):
            el = Gst.ElementFactory.make(factory_name)
            if el is None:
                continue
            try:
                el.set_property('device', device_id)
                return el
            except TypeError:
                continue

    return None

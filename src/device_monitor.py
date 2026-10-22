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

import re
import time
from dataclasses import dataclass

import gi
gi.require_version('Gst', '1.0')

from gi.repository import Gst


_ID_KEYS = ('node.name', 'alsa.device', 'object.path')
_CACHE_TTL_SECONDS = 1.0

_MONITOR_SUFFIX = '.monitor'


@dataclass
class DeviceInfo:
    name: str
    device_id: str
    is_stereo: bool
    is_monitor: bool = False


def _ensure_gst():
    if not Gst.is_initialized():
        Gst.init(None)


# One DeviceMonitor pass covers both Audio/Source and Audio/Sink devices.
# The result is cached for a short TTL so the 3-second availability poll
# does not spin up a monitor per source per cycle (this used to block the
# UI thread noticeably).
_snapshot: dict = {'timestamp': 0.0, 'sources': [], 'sinks': []}


def _get_snapshot() -> tuple[list, list]:
    """Return (sources, sinks); each entry is (device, props, caps)."""
    now = time.monotonic()
    if now - _snapshot['timestamp'] > _CACHE_TTL_SECONDS:
        _ensure_gst()
        monitor = Gst.DeviceMonitor()
        monitor.add_filter('Audio/Source')
        monitor.add_filter('Audio/Sink')
        monitor.start()
        try:
            sources: list = []
            sinks: list = []
            for dev in monitor.get_devices():
                entry = (dev, dev.get_properties(), dev.get_caps())
                if dev.get_device_class() == 'Audio/Source':
                    sources.append(entry)
                else:
                    sinks.append(entry)
        finally:
            monitor.stop()
        _snapshot['timestamp'] = now
        _snapshot['sources'] = sources
        _snapshot['sinks'] = sinks
    return _snapshot['sources'], _snapshot['sinks']


def _device_keys(props) -> list[str]:
    """All usable id keys (node.name, alsa.device, object.path) of a device."""
    keys = []
    for key in _ID_KEYS:
        try:
            v = props.get_value(key)
            if isinstance(v, str):
                keys.append(v)
        except Exception:
            continue
    return keys


def _device_id(props) -> str:
    keys = _device_keys(props)
    return keys[0] if keys else ''


def _match_device_id(props, device_id: str) -> bool:
    return device_id in _device_keys(props)


def _get_channel_count(caps) -> int:
    """Best-effort channel count from template caps; 2 (stereo) as fallback."""
    if caps is None:
        return 2
    s = caps.get_structure(0)
    if s is None:
        return 2
    ch = s.get_value('channels')
    if isinstance(ch, bool):
        return 2
    if isinstance(ch, int) and ch >= 1:
        return ch
    # Template caps often carry a range, e.g. "channels=(int)[ 1, 2 ]";
    # gst-python then returns a Gst.IntRange object instead of an int.
    # Fall back to the serialized structure and take the minimum.
    m = re.search(r'channels\s*=\s*\(int\)\s*\[\s*(\d+)', s.to_string())
    if m:
        n = int(m.group(1))
        if n >= 1:
            return n
    return 2


def get_audio_sources() -> list[DeviceInfo]:
    sources, sinks = _get_snapshot()

    devices: list[DeviceInfo] = []
    for dev, props, caps in sources:
        did = _device_id(props)
        if not did:
            continue
        devices.append(DeviceInfo(
            name=dev.get_display_name(),
            device_id=did,
            is_stereo=_get_channel_count(caps) >= 2,
        ))

    for dev, props, caps in sinks:
        did = _device_id(props)
        if not did:
            continue
        devices.append(DeviceInfo(
            name=f'Monitor of {dev.get_display_name()}',
            device_id=f'{did}{_MONITOR_SUFFIX}',
            is_stereo=_get_channel_count(caps) >= 2,
            is_monitor=True,
        ))

    return devices


def device_exists(device_id: str) -> bool:
    """Check if a device with the given device_id is currently available."""
    sources, sinks = _get_snapshot()
    for dev, props, _ in sources:
        if _match_device_id(props, device_id):
            return True

    if device_id.endswith(_MONITOR_SUFFIX):
        base_id = device_id[:-len(_MONITOR_SUFFIX)]
        for dev, props, _ in sinks:
            if _match_device_id(props, base_id):
                return True

    return False


def get_device_availability(device_ids: list[str]) -> dict[str, bool]:
    """Check several device ids with a single (cached) monitor pass.

    Monitor ids ("x.monitor") resolve against sink devices with the base id.
    """
    sources, sinks = _get_snapshot()
    wanted = set(device_ids)
    result = {device_id: False for device_id in wanted}
    wanted_bases = {
        i[:-len(_MONITOR_SUFFIX)]
        for i in wanted if i.endswith(_MONITOR_SUFFIX)
    }

    for dev, props, _ in sources:
        for key in _device_keys(props):
            if key in wanted:
                result[key] = True

    for dev, props, _ in sinks:
        if not wanted_bases:
            break
        for key in _device_keys(props):
            if key in wanted_bases:
                result[f'{key}{_MONITOR_SUFFIX}'] = True

    return result


def create_source_element(device_id: str) -> Gst.Element | None:
    """Create a GStreamer source element for the device matching device_id.

    Uses Gst.Device.create_element() for regular sources.
    Falls back to pulsesrc/pipewiresrc for monitor sources.
    """
    sources, _sinks = _get_snapshot()
    for dev, props, _ in sources:
        if _match_device_id(props, device_id):
            return dev.create_element()

    if device_id.endswith(_MONITOR_SUFFIX):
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

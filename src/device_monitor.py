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


def get_audio_sources() -> list[DeviceInfo]:
    _ensure_gst()
    monitor = Gst.DeviceMonitor()
    monitor.add_filter('Audio/Source')
    monitor.start()

    devices: list[DeviceInfo] = []
    try:
        for dev in monitor.get_devices():
            props = dev.get_properties()
            caps = dev.get_caps()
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
    finally:
        monitor.stop()

    return devices

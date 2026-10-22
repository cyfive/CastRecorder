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

import pytest

import src.device_monitor as dm


class FakeProps:
    def __init__(self, values):
        self._values = values

    def get_value(self, key):
        if key not in self._values:
            raise KeyError(key)  # like Gst.Structure for missing fields
        return self._values[key]


class FakeDev:
    def __init__(self, name, values):
        self._name = name
        self.props = FakeProps(values)

    def get_display_name(self):
        return self._name


def _install_snapshot(monkeypatch, sources=(), sinks=()):
    entries = [
        (dev, dev.props, None) for dev in sources
    ]
    sink_entries = [
        (dev, dev.props, None) for dev in sinks
    ]
    monkeypatch.setattr(dm, '_get_snapshot', lambda: (entries, sink_entries))


# --- id keys ---

def test_device_keys_all_id_variants():
    props = FakeProps({'node.name': 'n1', 'alsa.device': 'hw:0',
                       'object.path': '/o/p'})
    assert dm._device_keys(props) == ['n1', 'hw:0', '/o/p']


def test_device_keys_missing_fields_skipped():
    props = FakeProps({'alsa.device': 'hw:2'})
    assert dm._device_keys(props) == ['hw:2']


def test_device_keys_non_string_ignored():
    props = FakeProps({'node.name': 123})
    assert dm._device_keys(props) == []


def test_device_id_first_available_key():
    assert dm._device_id(FakeProps({'object.path': '/x'})) == '/x'
    assert dm._device_id(FakeProps({})) == ''


def test_match_device_id():
    props = FakeProps({'node.name': 'n1', 'object.path': '/o/p'})
    assert dm._match_device_id(props, 'n1')
    assert dm._match_device_id(props, '/o/p')
    assert not dm._match_device_id(props, 'other')
    assert not dm._match_device_id(props, 'hw:0')


# --- listing ---

def test_get_audio_sources_includes_monitors(monkeypatch):
    _install_snapshot(
        monkeypatch,
        sources=[FakeDev('Mic', {'node.name': 'mic1'})],
        sinks=[FakeDev('Speakers', {'node.name': 'out1'})],
    )
    devices = dm.get_audio_sources()
    assert [(d.name, d.device_id, d.is_monitor) for d in devices] == [
        ('Mic', 'mic1', False),
        ('Monitor of Speakers', 'out1.monitor', True),
    ]


def test_get_audio_sources_skips_devices_without_id(monkeypatch):
    _install_snapshot(
        monkeypatch,
        sources=[FakeDev('Weird', {'something.else': 'x'})],
    )
    assert dm.get_audio_sources() == []


# --- availability ---

def test_device_exists(monkeypatch):
    _install_snapshot(
        monkeypatch,
        sources=[FakeDev('Mic', {'node.name': 'mic1'})],
        sinks=[FakeDev('Speakers', {'node.name': 'out1'})],
    )
    assert dm.device_exists('mic1')
    assert dm.device_exists('out1.monitor')  # monitor resolves via sink
    assert not dm.device_exists('out1')      # sink without .monitor
    assert not dm.device_exists('missing')


def test_get_device_availability_batch(monkeypatch):
    _install_snapshot(
        monkeypatch,
        sources=[
            FakeDev('Mic', {'node.name': 'mic1', 'alsa.device': 'hw:0'}),
            FakeDev('Other', {'node.name': 'mic2'}),
        ],
        sinks=[FakeDev('Speakers', {'node.name': 'out1'})],
    )
    result = dm.get_device_availability(
        ['mic1', 'hw:0', 'out1.monitor', 'missing', 'mic1']
    )
    assert result == {
        'mic1': True,
        'hw:0': True,          # alsa.device alias of mic1
        'out1.monitor': True,
        'missing': False,
    }


# --- channel count parsing ---

class FakeStruct:
    def __init__(self, text, value):
        self._text = text
        self._value = value

    def get_value(self, key):
        return self._value if key == 'channels' else None

    def to_string(self):
        return self._text


class FakeCaps:
    def __init__(self, structure):
        self._structure = structure

    def get_structure(self, index):
        return self._structure


def test_channel_count_fixed_int():
    caps = FakeCaps(FakeStruct('audio/x-raw, channels=(int)1', 1))
    assert dm._get_channel_count(caps) == 1
    caps2 = FakeCaps(FakeStruct('audio/x-raw, channels=(int)2', 2))
    assert dm._get_channel_count(caps2) == 2


def test_channel_count_int_range_takes_minimum():
    # gst-python returns a Gst.IntRange object (not an int) for template
    # caps like "channels=(int)[ 1, 2 ]" — the serialized fallback parses it.
    caps = FakeCaps(FakeStruct('audio/x-raw, channels=(int)[ 1, 2 ]', object()))
    assert dm._get_channel_count(caps) == 1
    caps2 = FakeCaps(FakeStruct('audio/x-raw, channels=(int)[ 2, 8 ]', object()))
    assert dm._get_channel_count(caps2) == 2


def test_channel_count_fallbacks():
    assert dm._get_channel_count(None) == 2
    caps = FakeCaps(FakeStruct('audio/x-raw', None))
    assert dm._get_channel_count(caps) == 2
    caps2 = FakeCaps(None)
    assert dm._get_channel_count(caps2) == 2

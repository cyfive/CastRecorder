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

import time

import pytest

import src.pipeline as pipeline_mod
from src.models import ChannelStrip
from src.pipeline import (
    RecordingSession,
    db_to_level,
    sanitize_name,
)


# --- pure helpers ---

def test_db_to_level_boundaries():
    assert db_to_level(-100.0) == 0.0
    assert db_to_level(-60.0) == 0.0
    assert db_to_level(0.0) == 1.0
    assert db_to_level(5.0) == 1.0
    assert db_to_level(-30.0) == pytest.approx(0.5)


def test_sanitize_name():
    assert sanitize_name('Mic/USB 2') == 'Mic_USB_2'
    assert sanitize_name('   ') == 'source'
    assert sanitize_name('a/b\\c:d*e?') == 'a_b_c_d_e'
    assert sanitize_name('plain') == 'plain'
    # Unicode letters survive (valid on Linux filesystems).
    assert sanitize_name('Микрофон — MAJOR V') == 'Микрофон_MAJOR_V'


# --- output paths ---

def _session(sources, output_dir):
    return RecordingSession(
        sources=sources,
        output_dir=output_dir,
        on_level=lambda *a: None,
        on_stopped=lambda: None,
    )


def test_output_path_unique_per_source(tmp_path):
    out = str(tmp_path)
    sources = [
        ChannelStrip(name='Same Name', device_id='d1'),
        ChannelStrip(name='Same Name', device_id='d2'),
    ]
    session = _session(sources, out)
    p1 = session._output_path(sources[0], 0)
    p2 = session._output_path(sources[1], 1)
    assert p1 != p2
    assert 'Same_Name_00_' in p1
    assert 'Same_Name_01_' in p2


def test_output_path_avoids_existing_file(tmp_path):
    out = str(tmp_path)
    source = ChannelStrip(name='Mic', device_id='d1')
    session = _session([source], out)

    first = session._output_path(source, 0)
    with open(first, 'w') as f:
        f.write('x')

    second = session._output_path(source, 0)
    assert second != first
    assert second.endswith('_1.wav')


# --- session state machine (no GStreamer required) ---

class _StubPipeline:
    def __init__(self, index=0, finished=False):
        self.index = index
        self.halted = False
        self.is_finished = finished

    def stop(self):
        raise AssertionError('finished pipelines must not be stopped')

    def halt(self):
        self.halted = True


def test_stop_with_no_live_pipelines_reports_stopped_immediately():
    stopped = []
    session = RecordingSession(
        sources=[ChannelStrip(name='a', device_id='d')],
        output_dir='/tmp',
        on_level=lambda *a: None,
        on_stopped=lambda: stopped.append(1),
    )
    # Simulate a recording whose only pipeline already died (error path).
    session._state = 'recording'
    session._pipelines = [_StubPipeline(finished=True)]

    session.stop()

    assert stopped == [1]
    assert not session.is_recording
    assert not session.is_stopping


def test_stop_is_idempotent():
    stopped = []
    session = RecordingSession(
        sources=[ChannelStrip(name='a', device_id='d')],
        output_dir='/tmp',
        on_level=lambda *a: None,
        on_stopped=lambda: stopped.append(1),
    )
    session._state = 'recording'
    session._pipelines = [_StubPipeline(finished=True)]

    session.stop()
    session.stop()  # second click while stopping — must be a no-op

    assert stopped == [1]


def test_start_recording_rolls_back_when_all_sources_fail(monkeypatch, tmp_path):
    errors = []
    session = RecordingSession(
        sources=[ChannelStrip(name='gone', device_id='missing')],
        output_dir=str(tmp_path),
        on_level=lambda *a: None,
        on_stopped=lambda: None,
        on_error=errors.append,
    )
    monkeypatch.setattr(pipeline_mod, 'create_source_element', lambda _: None)

    assert session.start_recording() is False
    assert not session.is_recording
    assert not session.is_stopping
    assert len(errors) == 1
    assert 'gone' in errors[0]


def test_halt_tears_down_without_stopped_callback():
    stopped = []
    session = RecordingSession(
        sources=[ChannelStrip(name='a', device_id='d')],
        output_dir='/tmp',
        on_level=lambda *a: None,
        on_stopped=lambda: stopped.append(1),
    )
    stub = _StubPipeline()
    session._pipelines = [stub]
    session._state = 'recording'

    session.halt()

    assert stub.halted
    assert not session.is_recording
    assert stopped == []  # halt never reports a graceful stop


def test_live_volume_and_mute_roundtrip(gst_init, monkeypatch, tmp_path):
    """Regression: after muting, unmuting must restore the audio level.

    (A truthy non-bool once reached set_muted() and left the source
    silent forever.)"""
    from src.pipeline import make_element

    monkeypatch.setattr(
        pipeline_mod, 'create_source_element',
        lambda _: make_element('audiotestsrc'),
    )
    session = RecordingSession(
        sources=[ChannelStrip(name='Test', device_id='fake', volume=0.7)],
        output_dir=str(tmp_path),
        on_level=lambda *a: None,
        on_stopped=lambda: None,
    )
    session.start_previews()
    pp = session._pipelines[0]

    session.set_volume(0, 0.3)
    assert pp._volume_el.get_property('volume') == pytest.approx(0.3)

    session.set_muted(0, True)
    assert pp._volume_el.get_property('volume') == 0.0

    session.set_muted(0, False)
    assert pp._volume_el.get_property('volume') == pytest.approx(0.3)

    session.halt()


# --- full pipeline integration (real GStreamer, audiotestsrc) ---

def test_record_stop_produces_wav(gst_init, monkeypatch, tmp_path):
    from src.pipeline import make_element

    def fake_source(device_id):
        return make_element('audiotestsrc')

    monkeypatch.setattr(pipeline_mod, 'create_source_element', fake_source)

    stopped = []
    session = RecordingSession(
        sources=[ChannelStrip(name='Test', device_id='fake', volume=0.8)],
        output_dir=str(tmp_path),
        on_level=lambda *a: None,
        on_stopped=lambda: stopped.append(1),
        on_error=lambda msg: pytest.fail(f'unexpected pipeline error: {msg}'),
    )

    assert session.start_recording() is True
    assert session.is_recording

    time.sleep(0.3)  # let some audio flow
    session.stop()

    from conftest import pump_main_context
    deadline = time.monotonic() + 10
    while not stopped and time.monotonic() < deadline:
        pump_main_context(0.2)
    assert stopped == [1]
    assert not session.is_recording

    files = session.recorded_files
    assert len(files) == 1
    with open(files[0], 'rb') as f:
        header = f.read(4)
        f.seek(0, 2)
        size = f.tell()
    assert header == b'RIFF'
    assert size > 44  # header + actual audio data

    import struct
    with open(files[0], 'rb') as f:
        f.seek(4)
        riff_size = struct.unpack('<I', f.read(4))[0]
    # The data-size field must be finalized (not the streaming placeholder).
    assert riff_size + 8 == size


def test_pause_resume_then_stop_finalizes_wav(gst_init, monkeypatch, tmp_path):
    from src.pipeline import make_element

    def fake_source(device_id):
        return make_element('audiotestsrc')

    monkeypatch.setattr(pipeline_mod, 'create_source_element', fake_source)

    stopped = []
    session = RecordingSession(
        sources=[ChannelStrip(name='Test', device_id='fake')],
        output_dir=str(tmp_path),
        on_level=lambda *a: None,
        on_stopped=lambda: stopped.append(1),
        on_error=lambda msg: pytest.fail(f'unexpected pipeline error: {msg}'),
    )
    assert session.start_recording() is True

    time.sleep(0.2)
    session.pause()
    assert session.is_paused
    time.sleep(0.2)
    session.resume()
    assert not session.is_paused
    time.sleep(0.2)
    session.stop()

    from conftest import pump_main_context
    deadline = time.monotonic() + 10
    while not stopped and time.monotonic() < deadline:
        pump_main_context(0.2)
    assert stopped == [1]

    import struct
    files = session.recorded_files
    assert len(files) == 1
    with open(files[0], 'rb') as f:
        f.seek(4)
        riff_size = struct.unpack('<I', f.read(4))[0]
        f.seek(0, 2)
        size = f.tell()
    assert riff_size + 8 == size
    assert size > 44

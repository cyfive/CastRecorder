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
from pathlib import Path
from typing import Callable

import gi
gi.require_version('Gst', '1.0')

from gi.repository import GLib, Gst

from .device_monitor import create_source_element
from .models import ChannelStrip

LevelCallback = Callable[[int, float, float | None], None]
"""source_index, left_level, right_level_or_None_for_mono"""

StoppedCallback = Callable[[], None]

ProgressCallback = Callable[[float], None]
"""progress 0.0–1.0"""

ErrorCallback = Callable[[str], None]


def db_to_level(db: float) -> float:
    """Map a GStreamer level dB value onto a 0.0–1.0 meter fraction."""
    if db < -60:
        return 0.0
    if db > 0:
        return 1.0
    return (db + 60) / 60


def sanitize_name(name: str) -> str:
    """Make a filesystem-safe name from a source name."""
    safe = re.sub(r'[^\w.-]+', '_', name).strip('_.-')
    return safe or 'source'


def make_element(factory_name: str) -> Gst.Element:
    """Create a GStreamer element; raises a descriptive RuntimeError when
    the factory is missing (e.g. a plugin is not installed)."""
    el = Gst.ElementFactory.make(factory_name)
    if el is None:
        raise RuntimeError(f'cannot create GStreamer element "{factory_name}"')
    return el


class _PerSourcePipeline:
    def __init__(self, index: int, device_id: str, device_is_stereo: bool,
                 level_cb: LevelCallback,
                 stopped_cb: Callable[[], None] | None = None,
                 error_cb: ErrorCallback | None = None,
                 volume: float = 1.0, muted: bool = False):
        self.index = index
        self._device_id = device_id
        self._is_stereo = device_is_stereo
        self._level_cb = level_cb
        self._stopped_cb = stopped_cb
        self._error_cb = error_cb
        self._volume_value = max(0.0, min(1.0, volume))
        self._muted = muted
        self.pipeline: Gst.Pipeline | None = None
        self._volume_el: Gst.Element | None = None
        self._filesink: Gst.Element | None = None
        self._recording = False
        self._record_queue_pad: Gst.Pad | None = None
        self._block_probe_id: int | None = None
        self._stop_done = False

    @property
    def is_finished(self) -> bool:
        """True once the pipeline has completed (EOS or error) or was halted."""
        return self._stop_done

    def start_preview(self):
        self._build_pipeline(record=False)
        self._set_recording(False)
        self.pipeline.set_state(Gst.State.PLAYING)

    def start_recording(self, output_path: str):
        self._build_pipeline(record=True)
        self._set_recording(True, output_path)
        self.pipeline.set_state(Gst.State.PLAYING)

    def stop(self):
        """Stop gracefully: recording pipelines finish via EOS so wavenc
        finalizes the WAV header; preview pipelines are torn down at once."""
        if self._stop_done:
            return
        if self._recording and self.pipeline is not None:
            # Remove the pause probe first so EOS reaches filesink even
            # while the recording is paused.
            self._remove_block_probe()
            self.pipeline.send_event(Gst.Event.new_eos())
        else:
            self._finish()

    def halt(self):
        """Tear down immediately, without EOS (preview cleanup, app quit)."""
        self._finish()

    def _finish(self):
        """Complete this pipeline exactly once and notify the session."""
        if self._stop_done:
            return
        self._stop_done = True
        self._set_null()
        if self._stopped_cb:
            self._stopped_cb()

    def _set_null(self):
        self._remove_block_probe()
        if self.pipeline:
            self.pipeline.set_state(Gst.State.NULL)
            self.pipeline = None

    def pause(self):
        if not self.pipeline or not self._recording or self._stop_done:
            return
        if self._record_queue_pad and self._block_probe_id is None:
            self._block_probe_id = self._record_queue_pad.add_probe(
                Gst.PadProbeType.BLOCK_DOWNSTREAM,
                self._on_block_data,
            )

    def resume(self):
        self._remove_block_probe()

    def _remove_block_probe(self):
        if self._block_probe_id is not None and self._record_queue_pad:
            self._record_queue_pad.remove_probe(self._block_probe_id)
        self._block_probe_id = None

    @staticmethod
    def _on_block_data(pad, info):
        return Gst.PadProbeReturn.DROP

    def set_volume(self, value: float):
        """Live volume update (0.0–1.0), applied to the pipeline element."""
        self._volume_value = max(0.0, min(1.0, value))
        self._apply_volume()

    def set_muted(self, muted: bool):
        self._muted = muted
        self._apply_volume()

    def _apply_volume(self):
        if self._volume_el is not None:
            effective = 0.0 if self._muted else self._volume_value
            self._volume_el.set_property('volume', effective)

    def _build_pipeline(self, record: bool):
        self._set_null()
        self._volume_el = None

        # Fail fast (before any pipeline object is created) when the
        # device is gone.
        src = create_source_element(self._device_id)
        if src is None:
            raise RuntimeError(
                f'cannot create source element for device {self._device_id}'
            )

        pipeline = Gst.Pipeline.new(f'source-{self.index}')

        volume = make_element('volume')
        level = make_element('level')
        level.set_property('interval', 200000000)

        if record:
            tee = make_element('tee')

            q_preview = make_element('queue')
            sink_preview = make_element('fakesink')

            q_record = make_element('queue')
            self._record_queue_pad = q_record.get_static_pad('sink')
            convert = make_element('audioconvert')
            resample = make_element('audioresample')
            wavenc = make_element('wavenc')
            sink_record = make_element('filesink')

            elements = [src, volume, level, tee, q_preview, sink_preview,
                        q_record, convert, resample, wavenc, sink_record]
            for el in elements:
                pipeline.add(el)
            if not (src.link(volume) and volume.link(level)
                    and level.link(tee)
                    and tee.link(q_preview) and q_preview.link(sink_preview)
                    and tee.link(q_record) and q_record.link(convert)
                    and convert.link(resample) and resample.link(wavenc)
                    and wavenc.link(sink_record)):
                raise RuntimeError('failed to link record pipeline elements')

            self._filesink = sink_record
        else:
            queue = make_element('queue')
            sink = make_element('fakesink')

            for el in (src, volume, level, queue, sink):
                pipeline.add(el)
            if not (src.link(volume) and volume.link(level)
                    and level.link(queue) and queue.link(sink)):
                raise RuntimeError('failed to link preview pipeline elements')

            self._filesink = None
            self._record_queue_pad = None

        self._volume_el = volume
        self._apply_volume()

        bus = pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect('message::element', self._on_level_message)
        bus.connect('message::error', self._on_error_msg)

        if record:
            bus.connect('message::eos', self._on_eos)

        self.pipeline = pipeline

    def _set_recording(self, recording: bool, output_path: str | None = None):
        self._recording = recording
        if recording and self._filesink and output_path:
            self._filesink.set_property('location', output_path)

    def _on_level_message(self, bus, msg):
        s = msg.get_structure()
        if s is None or s.get_name() != 'level':
            return
        try:
            rms = s.get_value('rms')
        except Exception:
            return
        if not rms or not isinstance(rms, list) or len(rms) == 0:
            return

        left = db_to_level(rms[0])
        right = db_to_level(rms[1]) if self._is_stereo and len(rms) > 1 else None

        if self._level_cb:
            self._level_cb(self.index, left, right)

    def _on_eos(self, bus, msg):
        self._finish()

    def _on_error_msg(self, bus, msg):
        err, _debug = msg.parse_error()
        if self._error_cb:
            self._error_cb(f'{err}')
        self._finish()


class RecordingSession:
    """Per-source pipelines for one window state (preview or recording).

    States:
      'idle'      — previews running (or nothing)
      'recording' — record pipelines running
      'stopping'  — EOS sent, waiting for every live pipeline to finish
    """

    def __init__(self, sources: list[ChannelStrip], output_dir: str,
                 on_level: LevelCallback, on_stopped: StoppedCallback,
                 on_error: ErrorCallback | None = None):
        self._sources = sources
        self._output_dir = output_dir
        self._on_level = on_level
        self._on_stopped = on_stopped
        self._on_error = on_error
        self._pipelines: list[_PerSourcePipeline] = []
        self._pending_stops = 0
        self._state = 'idle'
        self._paused = False
        self._recorded_paths: list[str] = []

    @property
    def state(self) -> str:
        return self._state

    @property
    def recorded_files(self) -> list[str]:
        return list(self._recorded_paths)

    @property
    def is_recording(self) -> bool:
        return self._state == 'recording'

    @property
    def is_stopping(self) -> bool:
        return self._state == 'stopping'

    @property
    def is_paused(self) -> bool:
        return self._paused

    def start_previews(self):
        self._state = 'idle'
        self._paused = False
        self._pipelines = []
        for i, src in enumerate(self._sources):
            pp = _PerSourcePipeline(
                index=i,
                device_id=src.device_id,
                device_is_stereo=src.is_stereo,
                level_cb=self._on_level,
                stopped_cb=self._on_pipeline_stopped,
                error_cb=self._on_error,
                volume=src.volume,
                muted=src.muted,
            )
            try:
                pp.start_preview()
                self._pipelines.append(pp)
            except RuntimeError:
                # Unavailable sources are skipped silently: the window dims
                # their rows via the device availability poll.
                pass

    def start_recording(self) -> bool:
        """Start record pipelines. Returns False (and rolls back to idle)
        when no source could be started at all."""
        self._stop_pipelines()
        self._paused = False
        self._recorded_paths.clear()
        self._state = 'recording'
        for i, src in enumerate(self._sources):
            pp = _PerSourcePipeline(
                index=i,
                device_id=src.device_id,
                device_is_stereo=src.is_stereo,
                level_cb=self._on_level,
                stopped_cb=self._on_pipeline_stopped,
                error_cb=self._on_error,
                volume=src.volume,
                muted=src.muted,
            )
            out = self._output_path(src, i)
            try:
                pp.start_recording(out)
                self._pipelines.append(pp)
                self._recorded_paths.append(out)
            except RuntimeError as e:
                if self._on_error:
                    self._on_error(f'Source "{src.name}": {e}')
        if not self._pipelines:
            self._state = 'idle'
            return False
        return True

    def pause(self):
        if self._state != 'recording':
            return
        for p in self._pipelines:
            p.pause()
        self._paused = True

    def resume(self):
        if not self._paused:
            return
        for p in self._pipelines:
            p.resume()
        self._paused = False

    def stop(self):
        """Stop recording gracefully: send EOS to every live pipeline so the
        WAV headers are finalized, then report on_stopped exactly once."""
        if self._state != 'recording':
            return
        self._state = 'stopping'
        self._paused = False
        alive = [p for p in self._pipelines if not p.is_finished]
        self._pending_stops = len(alive)
        if self._pending_stops == 0:
            self._finish_stop()
            return
        for p in alive:
            p.stop()

    def halt(self):
        """Tear down all pipelines immediately (no EOS, no stop callbacks)."""
        self._stop_pipelines()
        self._state = 'idle'
        self._paused = False

    def set_volume(self, index: int, value: float):
        """Live volume update for the source with the given index."""
        for p in self._pipelines:
            if p.index == index:
                p.set_volume(value)

    def set_muted(self, index: int, muted: bool):
        """Live mute toggle for the source with the given index."""
        for p in self._pipelines:
            if p.index == index:
                p.set_muted(muted)

    def _on_pipeline_stopped(self):
        if self._state != 'stopping':
            return
        self._pending_stops -= 1
        if self._pending_stops <= 0:
            self._finish_stop()

    def _finish_stop(self):
        self._state = 'idle'
        self._pipelines.clear()
        if self._on_stopped:
            self._on_stopped()

    def _stop_pipelines(self):
        for p in self._pipelines:
            p.halt()
        self._pipelines.clear()

    def _output_path(self, source: ChannelStrip, index: int) -> str:
        """Unique WAV path: {name}_{index:02d}_{timestamp}.wav in output_dir.

        The index keeps duplicate source names (e.g. the same device added
        twice) from colliding — they share one session timestamp; an extra
        counter handles re-records within the same second."""
        ts = time.strftime('%Y%m%d_%H%M%S')
        base = f'{sanitize_name(source.name)}_{index:02d}_{ts}'
        out = Path(self._output_dir)
        path = out / f'{base}.wav'
        counter = 1
        while path.exists():
            path = out / f'{base}_{counter}.wav'
            counter += 1
        return str(path)


class MergeSession:
    def __init__(self, source_paths: list[str], output_path: str,
                 on_progress: ProgressCallback | None = None,
                 on_finished: Callable[[], None] | None = None,
                 on_error: ErrorCallback | None = None):
        self._source_paths = source_paths
        self._output_path = output_path
        self._on_progress = on_progress
        self._on_finished = on_finished
        self._on_error = on_error
        self._pipeline: Gst.Pipeline | None = None
        self._progress_id: int | None = None
        self._cancelled = False
        self._started = False
        self._finished = False

    def start(self):
        if self._started or self._finished:
            return
        self._started = True
        try:
            self._build_pipeline()
        except RuntimeError as e:
            if self._on_error:
                self._on_error(str(e))
            self._notify_finished()
            return
        self._pipeline.set_state(Gst.State.PLAYING)

    def cancel(self):
        self._cancelled = True
        self._cleanup()
        self._notify_finished()

    def _notify_finished(self):
        """Report completion exactly once."""
        if self._finished:
            return
        self._finished = True
        if self._on_finished:
            self._on_finished()

    def _build_pipeline(self):
        pipeline = Gst.Pipeline.new('merge')

        mixer = make_element('audiomixer')
        pipeline.add(mixer)

        for path in self._source_paths:
            src = make_element('filesrc')
            src.set_property('location', path)
            wavparse = make_element('wavparse')
            convert = make_element('audioconvert')
            resample = make_element('audioresample')
            queue = make_element('queue')

            for el in (src, wavparse, convert, resample, queue):
                pipeline.add(el)

            if not (src.link(wavparse) and wavparse.link(convert)
                    and convert.link(resample) and resample.link(queue)
                    and queue.link(mixer)):
                raise RuntimeError(f'failed to link merge branch for {path}')

        out_convert = make_element('audioconvert')
        wavenc = make_element('wavenc')
        sink = make_element('filesink')
        sink.set_property('location', self._output_path)

        for el in (out_convert, wavenc, sink):
            pipeline.add(el)

        if not (mixer.link(out_convert) and out_convert.link(wavenc)
                and wavenc.link(sink)):
            raise RuntimeError('failed to link merge output')

        bus = pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect('message::eos', self._on_eos)
        bus.connect('message::error', self._on_error_msg)

        self._progress_id = GLib.timeout_add(200, self._update_progress)
        self._pipeline = pipeline

    def _update_progress(self) -> bool:
        if self._cancelled or self._pipeline is None:
            return False
        try:
            ok, pos = self._pipeline.query_position(Gst.Format.TIME)
            _, dur = self._pipeline.query_duration(Gst.Format.TIME)
            if ok and dur > 0:
                pct = min(pos / dur, 1.0)
                if self._on_progress:
                    self._on_progress(pct)
        except Exception:
            pass
        return not self._cancelled

    def _on_eos(self, bus, msg):
        self._cleanup()
        if self._on_progress:
            self._on_progress(1.0)
        self._notify_finished()

    def _on_error_msg(self, bus, msg):
        err, _debug = msg.parse_error()
        self._cleanup()
        if self._on_error:
            self._on_error(str(err))
        self._notify_finished()

    def _cleanup(self):
        if self._progress_id is not None:
            GLib.source_remove(self._progress_id)
            self._progress_id = None
        if self._pipeline:
            self._pipeline.set_state(Gst.State.NULL)
            self._pipeline = None

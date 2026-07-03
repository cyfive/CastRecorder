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

import time
from pathlib import Path
from typing import Callable

import gi
gi.require_version('Gst', '1.0')

from gi.repository import Gst

from .device_monitor import create_source_element
from .models import ChannelStrip

LevelCallback = Callable[[int, float, float | None], None]
"""source_index, left_level, right_level_or_None_for_mono"""

StoppedCallback = Callable[[], None]


def _db_to_level(db: float) -> float:
    if db < -60:
        return 0.0
    if db > 0:
        return 1.0
    return (db + 60) / 60


class _PerSourcePipeline:
    def __init__(self, index: int, device_id: str, device_is_stereo: bool,
                 level_cb: LevelCallback, stopped_cb: Callable[[], None] | None = None):
        self.index = index
        self._device_id = device_id
        self._is_stereo = device_is_stereo
        self._level_cb = level_cb
        self._stopped_cb = stopped_cb
        self.pipeline: Gst.Pipeline | None = None
        self._recording = False

    def start_preview(self):
        self._build_pipeline(record=False)
        self._set_recording(False)
        self.pipeline.set_state(Gst.State.PLAYING)

    def start_recording(self, output_path: str):
        self._build_pipeline(record=True)
        self._set_recording(True, output_path)
        self.pipeline.set_state(Gst.State.PLAYING)

    def stop(self):
        if self.pipeline is None:
            return
        if self._recording:
            self.pipeline.send_event(Gst.Event.new_eos())
        else:
            self._set_null()

    def _set_null(self):
        if self.pipeline:
            self.pipeline.set_state(Gst.State.NULL)
            self.pipeline = None

    def pause(self):
        if self.pipeline:
            self.pipeline.set_state(Gst.State.PAUSED)

    def resume(self):
        if self.pipeline:
            self.pipeline.set_state(Gst.State.PLAYING)

    def _build_pipeline(self, record: bool):
        self._set_null()

        pipeline = Gst.Pipeline.new(f'source-{self.index}')

        src = create_source_element(self._device_id)
        if src is None:
            raise RuntimeError(f'Cannot create source element for device {self._device_id}')

        level = Gst.ElementFactory.make('level')
        level.set_property('interval', 200000000)

        if record:
            tee = Gst.ElementFactory.make('tee')

            q_preview = Gst.ElementFactory.make('queue')
            sink_preview = Gst.ElementFactory.make('fakesink')

            q_record = Gst.ElementFactory.make('queue')
            convert = Gst.ElementFactory.make('audioconvert')
            resample = Gst.ElementFactory.make('audioresample')
            wavenc = Gst.ElementFactory.make('wavenc')
            sink_record = Gst.ElementFactory.make('filesink')

            elements = [src, level, tee, q_preview, sink_preview,
                        q_record, convert, resample, wavenc, sink_record]
            for el in elements:
                pipeline.add(el)
            src.link(level)
            level.link(tee)
            tee.link(q_preview)
            q_preview.link(sink_preview)
            tee.link(q_record)
            q_record.link(convert)
            convert.link(resample)
            resample.link(wavenc)
            wavenc.link(sink_record)

            self._filesink = sink_record
        else:
            queue = Gst.ElementFactory.make('queue')
            sink = Gst.ElementFactory.make('fakesink')

            for el in (src, level, queue, sink):
                pipeline.add(el)
            src.link(level)
            level.link(queue)
            queue.link(sink)

            self._filesink = None

        bus = pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect('message::element', self._on_level_message)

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

        left = _db_to_level(rms[0])
        right = _db_to_level(rms[1]) if self._is_stereo and len(rms) > 1 else None

        if self._level_cb:
            self._level_cb(self.index, left, right)

    def _on_eos(self, bus, msg):
        self._set_null()
        if self._stopped_cb:
            self._stopped_cb()


class RecordingSession:
    def __init__(self, sources: list[ChannelStrip], output_dir: str,
                 on_level: LevelCallback, on_stopped: StoppedCallback):
        self._sources = sources
        self._output_dir = output_dir
        self._on_level = on_level
        self._on_stopped = on_stopped
        self._pipelines: list[_PerSourcePipeline] = []
        self._pending_stops = 0
        self._recording = False
        self._paused = False

    @property
    def is_recording(self) -> bool:
        return self._recording

    @property
    def is_paused(self) -> bool:
        return self._paused

    def start_previews(self):
        self._recording = False
        self._paused = False
        self._pipelines = []
        for i, src in enumerate(self._sources):
            pp = _PerSourcePipeline(
                index=i,
                device_id=src.device_id,
                device_is_stereo=src.is_stereo,
                level_cb=self._on_level,
                stopped_cb=self._on_pipeline_stopped,
            )
            pp.start_preview()
            self._pipelines.append(pp)

    def start_recording(self):
        self._stop_pipelines()
        self._recording = True
        self._paused = False
        self._pipelines = []
        for i, src in enumerate(self._sources):
            pp = _PerSourcePipeline(
                index=i,
                device_id=src.device_id,
                device_is_stereo=src.is_stereo,
                level_cb=self._on_level,
                stopped_cb=self._on_pipeline_stopped,
            )
            out = self._output_path(src, i)
            pp.start_recording(out)
            self._pipelines.append(pp)

    def pause(self):
        for p in self._pipelines:
            p.pause()
        self._paused = True

    def resume(self):
        for p in self._pipelines:
            p.resume()
        self._paused = False

    def stop(self):
        self._recording = False
        self._paused = False
        self._pending_stops = len(self._pipelines)
        for p in self._pipelines:
            p.stop()

    def _on_pipeline_stopped(self):
        self._pending_stops -= 1
        if self._pending_stops <= 0:
            self._pipelines.clear()
            if self._on_stopped:
                self._on_stopped()

    def _stop_pipelines(self):
        for p in self._pipelines:
            p._set_null()
        self._pipelines.clear()

    def cleanup(self):
        self._stop_pipelines()
        self._recording = False
        self._paused = False

    def _output_path(self, source: ChannelStrip, index: int) -> str:
        ts = time.strftime('%Y%m%d_%H%M%S')
        safe_name = source.name.replace(' ', '_').replace('/', '_')
        return str(Path(self._output_dir) / f'{safe_name}_{ts}.wav')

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

"""Window-level regression test: the preview indicator survives a mute
roundtrip through the real UI wiring.

Regression history: SourceRow used to store the window callbacks under
the same names as its own signal handler methods, so the instance
attribute shadowed the method and `connect()` wired the window lambda
directly to the button. The Mute button then delivered the *button
object* into `RecordingSession.set_muted()` instead of a bool — the
pipeline volume stuck at 0.0 forever, the model was never updated and the
preview level indicator froze at zero until a new recording session was
started (the manually reported defect).

`tests/test_source_row.py` covers the row in isolation and
`tests/test_pipeline.py::test_live_volume_and_mute_roundtrip` covers the
session in isolation; neither sees the full chain. This test drives the
real MainWindow end to end — ToggleButton 'toggled' → SourceRow handler →
window callback → RecordingSession → pipeline volume → bus level
messages → idle_add → LevelIndicator — so any future wiring regression
on that chain fails here.
"""

import time

import gi
gi.require_version('Gtk', '4.0')

import pytest
from gi.repository import Gtk

import src.pipeline as pipeline_mod
import src.window as window_mod
from src.models import Project, ChannelStrip
from src.pipeline import make_element
from src.window import MainWindow

# Widget tests need a display; skip gracefully in headless environments.
pytestmark = pytest.mark.skipif(
    not Gtk.init_check(),
    reason='no display available for widget tests',
)


@pytest.fixture
def fake_capture(monkeypatch):
    """A fake capture device: always available, element is a live sine."""
    monkeypatch.setattr(
        window_mod, 'get_device_availability',
        lambda ids: {i: True for i in ids},
    )

    def create_source_element(device_id):
        el = make_element('audiotestsrc')
        el.set_property('is-live', True)  # real devices are live sources
        return el

    monkeypatch.setattr(pipeline_mod, 'create_source_element', create_source_element)


def _pump_until(predicate, timeout: float = 5.0) -> bool:
    """Iterate the default main context until predicate() holds."""
    from conftest import pump_main_context

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        pump_main_context(0.1)
        if predicate():
            return True
    return False


def test_preview_indicator_survives_mute_roundtrip(gst_init, fake_capture):
    win = MainWindow()
    project = Project(name='Mute test', output_dir='/tmp')
    project.sources = [
        ChannelStrip(name='Fake Mic', device_id='fake',
                     is_stereo=False, volume=0.7),
    ]
    win.set_project(project)

    try:
        row = win._channels[0]._source_row
        indicator = row._l_indicator

        # Preview is running and the indicator moves.
        assert _pump_until(lambda: indicator.get_fraction() > 0.0)

        # Mute through the real signal path (same as a user click).
        row._mute_btn.set_active(True)
        # The row handler must update the model, not just the pipeline.
        assert project.sources[0].muted is True
        assert _pump_until(lambda: indicator.get_fraction() == 0.0)

        # Unmute. The reported defect: after this click the indicator
        # stayed dead (volume stuck at 0.0) until a recording was started.
        row._mute_btn.set_active(False)
        assert project.sources[0].muted is False
        assert _pump_until(lambda: indicator.get_fraction() > 0.0), (
            'preview indicator did not recover after unmute'
        )
    finally:
        win._stop_session()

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

"""Widget-level regression tests for SourceRow signal wiring.

Regression history: the callback attributes used to be stored under the
same names as the signal handler methods (`self._on_mute_toggled = ...`),
so the instance attribute shadowed the method and Gtk connected the
window callback directly. The mute button then delivered the *button
object* into the pipeline instead of a bool — muting the source forever
even after unmuting — and volume changes were never applied at all.
"""

import gi
gi.require_version('Gtk', '4.0')

import pytest
from gi.repository import Gtk

from src.models import ChannelStrip
from src.widgets.source_row import SourceRow

# Widget tests need a display; skip gracefully in headless environments.
pytestmark = pytest.mark.skipif(
    not Gtk.init_check(),
    reason='no display available for widget tests',
)


def _row(volume_events, mute_events):
    source = ChannelStrip(name='Test', device_id='d1', volume=0.5)
    row = SourceRow(
        source,
        on_volume_changed=lambda v: volume_events.append(v),
        on_mute_toggled=lambda m: mute_events.append(m),
    )
    return source, row


def test_mute_toggle_roundtrip_restores_audio():
    volume_events, mute_events = [], []
    source, row = _row(volume_events, mute_events)

    row._mute_btn.set_active(True)   # emits 'toggled'
    assert mute_events == [True]
    assert source.muted is True      # model updated by the row handler

    row._mute_btn.set_active(False)  # unmute
    # The actual regression: the callback must receive a bool (not the
    # button object), and unmuting must report False so the pipeline
    # restores the volume instead of staying silent forever.
    assert mute_events == [True, False]
    assert source.muted is False


def test_mute_icon_follows_state():
    volume_events, mute_events = [], []
    source, row = _row(volume_events, mute_events)

    row._mute_btn.set_active(True)
    assert row._mute_btn.get_icon_name() == 'audio-volume-muted-symbolic'
    row._mute_btn.set_active(False)
    assert row._mute_btn.get_icon_name() == 'audio-volume-high-symbolic'


def test_volume_button_applies_and_reports_value():
    volume_events, mute_events = [], []
    source, row = _row(volume_events, mute_events)

    row._vol_btn.set_value(0.25)     # emits 'value-changed'
    assert volume_events == [pytest.approx(0.25)]
    assert source.volume == pytest.approx(0.25)

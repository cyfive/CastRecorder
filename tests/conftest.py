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

import gi
gi.require_version('Gst', '1.0')

import pytest
from gi.repository import Gst


@pytest.fixture(scope='session')
def gst_init():
    """Initialize GStreamer once for tests that build real pipelines."""
    if not Gst.is_initialized():
        Gst.init(None)
    return Gst


def pump_main_context(timeout: float = 10.0) -> None:
    """Iterate the default GLib main context until bus callbacks had a
    chance to run (tests have no running main loop of their own)."""
    from gi.repository import GLib
    import time

    ctx = GLib.main_context_default()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not ctx.iteration(may_block=False):
            time.sleep(0.01)

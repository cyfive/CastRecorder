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

import os

import pytest

from src.models import ChannelStrip, Project
from src.project import ProjectManager


def _project() -> Project:
    return Project(
        name='Мой подкаст',
        output_dir='/tmp/recordings',
        sources=[
            ChannelStrip(name='Mic A', device_id='alsa_input.mic-a',
                         is_stereo=True, volume=0.8, muted=False),
            ChannelStrip(name='USB Mic', device_id='alsa_input.usb',
                         is_stereo=False, volume=0.5, muted=True),
        ],
    )


def test_roundtrip(tmp_path):
    path = str(tmp_path / 'project.yaml')
    ProjectManager.save(_project(), path)
    loaded = ProjectManager.load(path)

    assert loaded.name == 'Мой подкаст'
    assert loaded.output_dir == '/tmp/recordings'
    assert len(loaded.sources) == 2
    assert loaded.sources[0] == ChannelStrip(
        name='Mic A', device_id='alsa_input.mic-a',
        is_stereo=True, volume=0.8, muted=False,
    )
    assert loaded.sources[1] == ChannelStrip(
        name='USB Mic', device_id='alsa_input.usb',
        is_stereo=False, volume=0.5, muted=True,
    )


def test_load_empty_file(tmp_path):
    path = str(tmp_path / 'empty.yaml')
    open(path, 'w').close()
    loaded = ProjectManager.load(path)
    assert loaded == Project()


def test_load_non_mapping(tmp_path):
    path = str(tmp_path / 'list.yaml')
    with open(path, 'w') as f:
        f.write('- one\n- two\n')
    with pytest.raises(ValueError):
        ProjectManager.load(path)


def test_load_malformed_yaml(tmp_path):
    path = str(tmp_path / 'broken.yaml')
    with open(path, 'w') as f:
        f.write('name: [unclosed\n')
    with pytest.raises(ValueError):
        ProjectManager.load(path)


def test_load_sources_not_a_list(tmp_path):
    path = str(tmp_path / 'bad_sources.yaml')
    with open(path, 'w') as f:
        f.write('name: x\nsources: {a: 1}\n')
    with pytest.raises(ValueError):
        ProjectManager.load(path)


def test_load_source_not_a_mapping(tmp_path):
    path = str(tmp_path / 'bad_source.yaml')
    with open(path, 'w') as f:
        f.write('sources:\n  - just a string\n')
    with pytest.raises(ValueError):
        ProjectManager.load(path)


def test_load_bad_field_types_fall_back_to_defaults(tmp_path):
    path = str(tmp_path / 'types.yaml')
    with open(path, 'w') as f:
        f.write(
            'name: 123\n'
            'output_dir: true\n'
            'sources:\n'
            '  - name: ok\n'
            '    device_id: dev1\n'
            '    volume: "loud"\n'
            '    is_stereo: 42\n'
            '    muted: "yes"\n'
        )
    loaded = ProjectManager.load(path)
    assert loaded.name == ''
    assert loaded.output_dir == ''
    src = loaded.sources[0]
    assert src.volume == 0.8
    assert src.is_stereo is True
    assert src.muted is False


def test_load_missing_file_raises_os_error(tmp_path):
    with pytest.raises(OSError):
        ProjectManager.load(str(tmp_path / 'nope.yaml'))


def test_save_failure_raises_os_error(tmp_path):
    # A path inside a *file* cannot be created — the directory is missing.
    blocker = tmp_path / 'blocker'
    blocker.write_text('not a dir')
    with pytest.raises(OSError):
        ProjectManager.save(_project(), str(blocker / 'sub' / 'p.yaml'))
    assert blocker.exists()
    os.unlink(blocker)

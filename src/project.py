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

from pathlib import Path

import yaml

from .models import ChannelStrip, Project


def _str_field(data: dict, key: str, default: str) -> str:
    v = data.get(key, default)
    return v if isinstance(v, str) else default


def _bool_field(data: dict, key: str, default: bool) -> bool:
    v = data.get(key, default)
    return v if isinstance(v, bool) else default


def _number_field(data: dict, key: str, default: float) -> float:
    v = data.get(key, default)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return default
    return float(v)


class ProjectManager:
    @staticmethod
    def save(project: Project, path: str) -> None:
        data = {
            'name': project.name,
            'output_dir': project.output_dir,
            'sources': [
                {
                    'name': s.name,
                    'device_id': s.device_id,
                    'is_stereo': s.is_stereo,
                    'volume': s.volume,
                    'muted': s.muted,
                }
                for s in project.sources
            ],
        }
        with open(path, 'w') as f:
            yaml.dump(data, f, default_flow_style=False, allow_unicode=True)

    @staticmethod
    def load(path: str) -> Project:
        """Load a project from YAML.

        Raises OSError on I/O errors and ValueError when the file is not a
        valid project structure.
        """
        with open(path) as f:
            try:
                data = yaml.safe_load(f)
            except yaml.YAMLError as e:
                raise ValueError(f'invalid YAML: {e}') from e
        if data is None:
            return Project()
        if not isinstance(data, dict):
            raise ValueError('expected a mapping at the top level')

        project = Project(
            name=_str_field(data, 'name', ''),
            output_dir=_str_field(data, 'output_dir', ''),
        )
        sources = data.get('sources', [])
        if not isinstance(sources, list):
            raise ValueError("'sources' must be a list")
        for s in sources:
            if not isinstance(s, dict):
                raise ValueError('each source must be a mapping')
            project.sources.append(ChannelStrip(
                name=_str_field(s, 'name', ''),
                device_id=_str_field(s, 'device_id', ''),
                is_stereo=_bool_field(s, 'is_stereo', True),
                volume=_number_field(s, 'volume', 0.8),
                muted=_bool_field(s, 'muted', False),
            ))
        return project

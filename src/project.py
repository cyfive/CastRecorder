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
        with open(path) as f:
            data = yaml.safe_load(f)
        if data is None:
            return Project()
        project = Project(
            name=data.get('name', ''),
            output_dir=data.get('output_dir', ''),
        )
        for s in data.get('sources', []):
            project.sources.append(ChannelStrip(
                name=s.get('name', ''),
                device_id=s.get('device_id', ''),
                is_stereo=s.get('is_stereo', True),
                volume=s.get('volume', 0.8),
                muted=s.get('muted', False),
            ))
        return project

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

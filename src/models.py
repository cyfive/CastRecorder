from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class ChannelStrip:
    name: str
    device_id: str
    is_stereo: bool = True
    volume: float = 0.8
    muted: bool = False
    left_level: float = 0.0
    right_level: float = 0.0


@dataclass
class Project:
    name: str = ''
    output_dir: str = ''
    sources: list[ChannelStrip] = field(default_factory=list)

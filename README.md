# Podcast Recorder

A multichannel podcast recording application for Linux. Each input source
(microphone, line input, or the monitor of an output) is recorded into its
own WAV file with a live level meter, and takes can be merged into a single
file afterwards.

Built with Python, GTK 4 and GStreamer.

![Interface overview](docs/all-interfaces.svg)

## Features

- **Per-source recording** — every input is captured into a separate WAV
  file, so each speaker can be edited independently.
- **Live level meters** — L/R bars for stereo sources, a single M bar for
  mono sources.
- **Volume and mute that actually work** — the volume element sits in front
  of the meters and the recorder, so adjustments apply to both monitoring
  and the recorded file.
- **Pause / resume** — implemented with a pad probe: the source keeps
  running, the paused section is simply not written, and recording continues
  in the same file.
- **Graceful stop** — recording is finalized with EOS, so WAV headers are
  always correct, including when stopping right after a pause or when
  closing the window.
- **Export / merge** — combines all recorded tracks with `audiomixer` into
  one WAV file.
- **Device hot-plug awareness** — unavailable sources are dimmed and their
  pipelines are not created; they recover automatically once the device
  reappears.
- **YAML projects** — project name, output directory and the source list are
  stored in a human-readable file.
- **Careful window handling** — unsaved changes are asked about on close,
  and the title shows a `*` marker while the project is dirty.

## Requirements

- Linux with PipeWire or PulseAudio
- Python 3.11+
- GTK 4 and PyGObject
- GStreamer 1.x with the `gst-python` bindings and the *base* + *good*
  plugin sets (`audioconvert`, `audioresample`, `level`, `wavenc`,
  `audiomixer`, `pulsesrc`/`pipewiresrc`)

On a Debian/Ubuntu system the packages look roughly like this:

```bash
sudo apt install python3-gi gir1.2-gtk-4.0 \
                 gir1.2-gstreamer-1.0 python3-gst-1.0 \
                 gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
                 pipewire
```

## Installation

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Development extras (pytest, meson, ninja)
pip install -r requirements-dev.txt
```

Note that GTK and GStreamer bindings are system packages — they cannot be
installed from PyPI. `requirements.txt` lists only the pip-installable part
(PyGObject, PyYAML) plus a note about the required system packages.

## Running

```bash
# from the project root (inside the venv)
python -m src

# or through meson
meson setup build && ninja -C build run
```

Create a project (name + output directory), add input sources, then use the
action bar:

- **Record / Stop** — start and stop a take
- **Pause / Resume** — hold the recording without splitting the file
- **Export** — merge the last take into a single WAV

Each take is written to the project's output directory as
`{source_name}_{index:02d}_{timestamp}.wav`; duplicate source names never
overwrite each other.

## Keyboard shortcuts

| Shortcut | Action |
|----------|--------|
| `Ctrl+N` | New project |
| `Ctrl+O` | Open project |
| `Ctrl+S` | Save project |
| `Ctrl+W` | Close project |
| `Ctrl+,` | Project settings |
| `Ctrl+R` | Start / stop recording |
| `Ctrl+Shift+E` | Export / merge |
| `Esc` | Close window (asks about recording and unsaved changes) |
| `Ctrl+Q` | Quit (goes through the same close flow) |

## Project file format

Projects are plain YAML:

```yaml
name: My Podcast
output_dir: /home/user/recordings
sources:
  - name: Host microphone
    device_id: alsa_input.usb-USB_Microphone-00.analog-stereo
    is_stereo: true
    volume: 0.8
    muted: false
  - name: Guest microphone
    device_id: alsa_input.pci-0000_00_1f.3.analog-mono
    is_stereo: false
    volume: 0.6
    muted: false
```

## Development

```bash
# tests (unit tests + GStreamer integration tests on audiotestsrc)
pytest tests/
ninja -C build check

# lint
ninja -C build lint
```

The test suite covers project save/load and validation, the recording
session state machine, output file naming, device matching/availability
logic, and end-to-end recording runs (record → stop, pause → resume → stop)
verifying the WAV headers are finalized.

```
src/
├── main.py               # Gtk.Application, actions, project save flow
├── window.py             # MainWindow, close flow, device polling
├── project.py            # ProjectManager — YAML load/save with validation
├── models.py             # ChannelStrip dataclass
├── pipeline.py           # GStreamer pipelines, RecordingSession, MergeSession
├── device_monitor.py     # GstDeviceMonitor snapshot cache, batch lookups
├── widgets/              # LevelIndicator, SourceRow, ChannelBox
├── dialogs/              # Add source, New project, Export, Settings, About
└── tests/                # pytest suite
```

## Flatpak

A Flatpak manifest (`flatpak-manifest.json`, app id
`ru.braininside.podcastrecorder`) is included; packaging is planned once the
prototype is approved.

## License

Copyright (C) 2024 Stanislav V. Emets <stas@emets.su>

This program is free software: you can redistribute it and/or modify it
under the terms of the GNU General Public License as published by the Free
Software Foundation, either version 3 of the License, or (at your option) any
later version. See [LICENSE](LICENSE) for details.

Website: <http://braininside.ru>

# AGENTS.md

## Проект: Podcast Recorder

Приложение для многоканальной записи подкастов. Python 3.11+ / GTK 4 / GStreamer.

## Команды

```bash
# Установка зависимостей
pip install -r requirements.txt

# Сборка
meson setup build && ninja -C build

# Запуск
python -m src

# Запуск через meson
ninja -C build run

# Тесты
pytest tests/
```

## Архитектура

- **UI:** GTK 4 (PyGObject)
- **Аудио:** GStreamer (`gst-python`) — per-source pipeline с `level` + `wavenc`
- **Проект:** YAML-файл (имя, output_dir, список источников)
- **Сборка:** `meson` в venv, Flatpak — после утверждения прототипа

## Структура

```
src/
├── main.py               # Gtk.Application
├── project.py            # Project — YAML load/save
├── window.py             # MainWindow
├── models.py             # ChannelStrip, RecordingSession
├── pipeline.py           # GStreamer pipelines
├── device_monitor.py     # GstDeviceMonitor
├── widgets/
│   ├── level_indicator.py   # DrawingArea (L/R/M)
│   ├── source_row.py        # строка канала
│   └── channel_box.py       # Box композиция
└── dialogs/
    ├── about_dialog.py
    ├── add_source_dialog.py
    ├── new_project_dialog.py
    └── export_dialog.py
```

## Ключевые решения

- **Моно-источники:** показывать один индикатор «M» вместо L/R
- **Запись:** WAV, отдельный файл на источник
- **Merge:** audiomixer через GStreamer после остановки
- **Проект:** YAML в каталоге пользователя, меню New/Open/Close/Save
- **Индикаторы:** кастомный `Gtk.DrawingArea` с snapshot
- **VolumeButton:** встроенный `Gtk.VolumeButton` GTK 4
- **Hamburger:** `Gtk.MenuButton` + `Gtk.PopoverMenu`

## Git

- Коммит после окончания каждой фазы
- Перед коммитом проверить `.gitignore` (не должно быть `__pycache__/`, `build/`, `*.pyc`)
- Формат сообщения: `Phase N: название` + тело с списком ключевых изменений

## Пайплайны GStreamer

**Level preview:** `autoaudiosrc ! level ! queue ! fakesink`
**Record:** `autoaudiosrc ! tee ! queue ! level ! fakesink` + `wavenc ! filesink`
**Merge:** `audiorate ! audiomixer ! wavenc ! filesink`

## Порядок работ (фазы)

1. Scaffold + MainWindow (HeaderBar, ActionBar, меню)
2. Project (YAML, диалоги New/Open/Close/Save)
3. LevelIndicator + SourceRow (DrawingArea, L/R/M)
4. Add Source (DeviceMonitor, диалог, DropDown)
5. GStreamer pipeline (level preview, record, pause, stop)
6. Export/Merge (audiomixer, диалог)
7. Полировка (CSS, хоткеи, ошибки, Flatpak)

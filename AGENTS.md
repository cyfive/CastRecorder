# AGENTS.md

## Проект: Podcast Recorder

Приложение для многоканальной записи подкастов. Python 3.11+ / GTK 4 / GStreamer.

Лицензия: GNU GPL v3 or later. Автор: Stanislav V. Emets <stas@emets.su>.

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
- **VolumeButton:** встроенный `Gtk.VolumeButton` GTK 4 (в стерео — span 2 строки в Grid)
- **Hamburger:** `Gtk.MenuButton` + `Gtk.PopoverMenu`
- **Источники:** `Gst.Device.create_element()` вместо `autoaudiosrc device=<string>`
- **Мониторы:** мониторы выходов (loopback) — `.monitor` суффикс, `pulsesrc`/`pipewiresrc`
- **UI из bus:** `GLib.idle_add` для обновления LevelIndicator из GStreamer bus thread
- **AboutDialog:** в GTK 4 наследуется от `Gtk.Window`, нет сигнала `response`

## Git

- Коммит после окончания каждой фазы
- Перед коммитом проверить `.gitignore` (не должно быть `__pycache__/`, `build/`, `*.pyc`)
- Формат сообщения: `Phase N: название` + тело с списком ключевых изменений

## Пайплайны GStreamer

**Единый pipeline (Phase 7b):** `<source-element> ! level ! tee ! queue ! fakesink` + `queue ! audioconvert ! audioresample ! wavenc ! filesink`
**Merge:** `filesrc ! wavparse ! audioconvert ! audioresample ! queue ! audiomixer` (per source) → `audioconvert ! wavenc ! filesink`

Источник создаётся через `device_monitor.create_source_element(device_id)`,
который вызывает `Gst.Device.create_element()` — возвращает pulsesrc/alsasrc.
Для мониторов (`.monitor` суффикс) — `pulsesrc`/`pipewiresrc` напрямую.

## Record/Pause merge (Phase 7b)

- **Пайплайн:** всегда `src ! level ! tee ! queue ! fakesink` + `queue ! audioconvert ! audioresample ! wavenc ! filesink`
- **Файлы:** фиксированные `{safe_name}.wav` (без timestamp), создаются при открытии проекта
- **Record/Pause:** единая кнопка, `PLAYING` → запись, `PAUSED` → пауза. Нет отдельной Stop.
- **Close/EOS:** `finalize()` отправляет EOS всем pipelines → `wavenc` обновляет заголовки
- **Cleanup (reopen/add source):** `cleanup()` → `set_state(NULL)` без EOS (мгновенный сброс)
- **Export:** доступен когда pipelines НЕ в `PLAYING`
- **`output_dir`:** проверяется в `_start_session()` при открытии проекта

## Порядок работ (фазы)

1. Scaffold + MainWindow (HeaderBar, ActionBar, меню)
2. Project (YAML, диалоги New/Open/Close/Save)
3. LevelIndicator + SourceRow (DrawingArea, L/R/M)
4. Add Source (DeviceMonitor, диалог, DropDown)
5. GStreamer pipeline (level preview, record, pause, stop)
6. Export/Merge (audiomixer, диалог)
7. Полировка (CSS, хоткеи, ошибки, Flatpak)

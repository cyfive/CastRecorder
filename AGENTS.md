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
│   ├── level_indicator.py   # ProgressBar (L/R/M)
│   ├── source_row.py        # строка канала
│   └── channel_box.py       # Box композиция
└── dialogs/
    ├── about_dialog.py
    ├── add_source_dialog.py
    ├── new_project_dialog.py
    ├── export_dialog.py
    └── settings_dialog.py
```

## Ключевые решения

- **Моно-источники:** показывать один индикатор «M» вместо L/R
- **Запись:** WAV, отдельный файл на источник
- **Merge:** audiomixer через GStreamer после остановки
- **Проект:** YAML в каталоге пользователя, меню New/Open/Close/Save
- **Индикаторы:** `Gtk.ProgressBar` (Фаза 10; ранее — кастомный `Gtk.DrawingArea` с snapshot)
- **VolumeButton:** встроенный `Gtk.VolumeButton` GTK 4 (в стерео — span 2 строки в Grid)
- **Hamburger:** `Gtk.MenuButton` + `Gtk.PopoverMenu`
- **Источники:** `Gst.Device.create_element()` вместо `autoaudiosrc device=<string>`; если устройство не найдено — `None` (без fallback на `autoaudiosrc`)
- **ID устройств:** `_device_id(props)` ищет `node.name` → `alsa.device` → `object.path`; `_match_device_id()` и `device_exists()` проверяют все три ключа консистентно
- **Недоступные устройства:** `GLib.timeout_add_seconds(3)` опрашивает `device_exists()`; недоступные источники затемняются (opacity 0.4) и не создают pipeline; при появлении устройства затемнение снимается автоматически; ошибка показывается через AlertDialog
- **Кнопка ×:** `set_device_available()` меняет только opacity (не `set_sensitive`) — кнопка удаления активна всегда
- **Мониторы:** мониторы выходов (loopback) — `.monitor` суффикс, `pulsesrc`/`pipewiresrc`
- **UI из bus:** `GLib.idle_add` для обновления LevelIndicator из GStreamer bus thread
- **AboutDialog:** в GTK 4 наследуется от `Gtk.Window`, нет сигнала `response`
- **Удаление источника (Phase 8):** кнопка × в SourceRow, подтверждение через `Gtk.AlertDialog`, запрет во время записи
- **Settings (Phase 9):** `SettingsDialog` редактирует name/output_dir проекта, `app.settings` action, акселератор `<Control>,`

## Git

- Коммит после окончания каждой фазы
- Перед коммитом проверить `.gitignore` (не должно быть `__pycache__/`, `build/`, `*.pyc`)
- Формат сообщения: `Phase N: название` + тело с списком ключевых изменений

## Пайплайны GStreamer

**Level preview:** `<source-element> ! level ! queue ! fakesink`
**Record:** `<source-element> ! level ! tee ! queue ! fakesink` + `queue ! audioconvert ! audioresample ! wavenc ! filesink`
**Merge:** `filesrc ! wavparse ! audioconvert ! audioresample ! queue ! audiomixer` (per source) → `audioconvert ! wavenc ! filesink`

Источник создаётся через `device_monitor.create_source_element(device_id)`,
который вызывает `Gst.Device.create_element()` — возвращает pulsesrc/alsasrc.
Для мониторов (`.monitor` суффикс) — `pulsesrc`/`pipewiresrc` напрямую.
Если устройство не найдено — возвращается `None` (без fallback на `autoaudiosrc`).
`create_source_element()` ищет device_id по трём ключам (`node.name`, `alsa.device`, `object.path`)
через `_match_device_id()` — единообразно с `device_exists()` и `_device_id()`.

**Pause (GstPadProbe):** при паузе pipeline остаётся в `PLAYING`. На `q_record.sink`
вешается `GstPadProbe BLOCK_DOWNSTREAM` с `DROP` — данные в файл не пишутся, но
источник и preview-ветка (`level ! fakesink`) продолжают работать.
Resume снимает пробу, запись продолжается в тот же WAV.

## Порядок работ (фазы)

1. Scaffold + MainWindow (HeaderBar, ActionBar, меню)
2. Project (YAML, диалоги New/Open/Close/Save)
3. LevelIndicator + SourceRow (DrawingArea, L/R/M)
4. Add Source (DeviceMonitor, диалог, DropDown)
5. GStreamer pipeline (level preview, record, pause, stop)
6. Export/Merge (audiomixer, диалог)
7. Полировка (хоткеи, ошибки, Flatpak, Pause — GstPadProbe)
8. Удаление источника (кнопка ×, подтверждение, запрет при записи)
9. Settings проекта (SettingsDialog: name + output_dir)

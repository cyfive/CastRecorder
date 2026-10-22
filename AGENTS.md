# AGENTS.md

## Проект: Cast Recorder

Приложение для многоканальной записи подкастов. Python 3.11+ / GTK 4 / GStreamer.

Лицензия: GNU GPL v3 or later. Автор: Stanislav V. Emets <stas@emets.su>.

## Команды

```bash
# Установка зависимостей
pip install -r requirements.txt
pip install -r requirements-dev.txt   # pytest, meson, ninja

# Сборка
meson setup build && ninja -C build

# Запуск
python -m src

# Запуск через meson
ninja -C build run

# Тесты
pytest tests/            # или: ninja -C build check

# Dev-установка иконки и .desktop в сессию пользователя (~/.local/share)
./data/install-dev.sh            # или: ninja -C build install-dev
./data/install-dev.sh uninstall  # убрать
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
├── app_info.py           # APP_ID/APP_ICON_NAME, поиск бандл-иконок
├── project.py            # Project — YAML load/save (валидация, ValueError)
├── window.py             # MainWindow
├── models.py             # ChannelStrip (RecordingSession — в pipeline.py)
├── pipeline.py           # GStreamer pipelines (RecordingSession, MergeSession)
├── device_monitor.py     # GstDeviceMonitor (кэш-снимок, batch-проверки)
├── widgets/
│   ├── level_indicator.py   # ProgressBar (L/R/M)
│   ├── source_row.py        # строка канала (+ mute, volume)
│   └── channel_box.py       # Box композиция
├── dialogs/
│   ├── about_dialog.py
│   ├── add_source_dialog.py
│   ├── new_project_dialog.py
│   ├── export_dialog.py
│   └── settings_dialog.py
tests/
├── conftest.py             # Gst.init fixture, pump main context
├── test_project.py         # ProjectManager save/load/валидация
├── test_pipeline.py        # сессия, пути, интеграция на audiotestsrc
├── test_device_monitor.py  # ID-ключи, доступность, каналы (моки)
├── test_source_row.py      # виджет-тесты SourceRow (mute/volume сигналы)
├── test_window_preview.py  # window-level: индикатор переживает mute roundtrip
└── test_branding.py        # иконка/логотип/desktop: файлы, резолв, wiring
data/
├── logo.png               # оригинал логотипа (About)
├── icons/hicolor/…        # бандл hicolor-дерева (48–512) + index.theme
├── ru.braininside.castrecorder.desktop.in  # шаблон (@PROJECT_ROOT@)
└── install-dev.sh         # установка/удаление иконок+.desktop в ~/.local/share
cast-recorder              # dev-лаунчер (venv → system python, `-m src`)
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
- **Lifecycle записи (Phase 11):** состояния сессии `idle/recording/stopping`; `stop()` идемпотентен, EOS → финализация WAV; `halt()` — принудительный teardown; клики Record во время `stopping` игнорируются; close-request: подтверждение при записи, Save/Discard/Cancel при dirty; title с `*`
- **Громкость и mute (Phase 12):** элемент `volume` до `level`/`tee` — влияет на запись и индикаторы; кнопка Mute (`volume=0`); live-обновление через `session.set_volume/set_muted`
- **Имена файлов (Phase 13):** `{sanitize(name)}_{index:02d}_{ts}.wav` — уникальность при дублях устройств; `_check_output_dir()` возвращает bool
- **DeviceMonitor (Phase 14):** один проход Source+Sink с кэшем ~1 с; `get_device_availability(ids)` — батч-проверка; app-id `ru.braininside.castrecorder`
- **Ошибки (Phase 15):** один AlertDialog за раз (подавленные — в stderr); у AddSourceDialog статус-строка вместо молчаливых сбоев preview
- **Брендинг:** `app_info.py` — единый `APP_ID` = `APP_ICON_NAME` = `ru.braininside.castrecorder`; About — `set_logo_icon_name`, окно — `set_icon_name`; для запуска из исходников `add_bundled_icons_search_path()` регистрирует `data/icons` как base-dir тем (GTK объединяет бандл с системным hicolor — `add_search_path` ждёт base dir, не сам каталог темы); `data/install-dev.sh` ставит иконки + .desktop в `~/.local/share` (см. также диалоги про Flatpak позже)

## Git

- Коммит после окончания каждой фазы
- Перед коммитом проверить `.gitignore` (не должно быть `__pycache__/`, `build/`, `*.pyc`)
- Формат сообщения: `Phase N: название` + тело с списком ключевых изменений

## Пайплайны GStreamer

**Level preview:** `<source-element> ! volume ! level ! queue ! fakesink`
**Record:** `<source-element> ! volume ! level ! tee ! queue ! fakesink` + `queue ! audioconvert ! audioresample ! wavenc ! filesink`
**Merge:** `filesrc ! wavparse ! audioconvert ! audioresample ! queue ! audiomixer` (per source) → `audioconvert ! wavenc ! filesink`

Элементы создаются через `make_element()` (проверка на `None` → `RuntimeError`),
результаты `link()` проверяются.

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
10. Упрощение индикаторов (ProgressBar), доступность устройств
11. Lifecycle записи (состояния, graceful stop, close-handling)
12. Громкость и mute (элемент volume, кнопка Mute)
13. Уникальные файлы и валидация output_dir
14. Надёжность (merge, load YAML, кэш DeviceMonitor, app-id)
15. UX-полировка (AddSourceDialog, подавление ошибок, хоткеи)
16. Тесты, синхронизация доков, гигиена кода

# Cast Recorder — План разработки

## Технологии

| Компонент | Технология |
|-----------|-----------|
| Язык | Python 3.11+ |
| UI | GTK 4 (PyGObject / `gi`) |
| Аудио | GStreamer (`gst-python`) |
| Хранилище проекта | YAML (PyYAML) |
| Сборка | `meson` + `venv` |
| Упаковка | Flatpak (после рабочего прототипа) |

## Лицензия

GNU General Public License v3 or later (GPL-3.0-or-later).
Автор: Stanislav V. Emets <stas@emets.su>.

---

## Структура проекта

```
cast-recorder/
├── data/                     # .ui / .css / .gresource.xml
├── src/
│   ├── __init__.py
│   ├── main.py               # Gtk.Application
│   ├── project.py            # Project — загрузка/сохранение YAML
│   ├── window.py             # MainWindow
│   ├── models.py             # ChannelStrip, RecordingSession
│   ├── pipeline.py           # GStreamer: per-source level + record
│   ├── device_monitor.py     # GstDeviceMonitor
│   ├── widgets/
│   │   ├── level_indicator.py   # DrawingArea (L / R / M)
│   │   ├── source_row.py        # одна строка канала
│   │   └── channel_box.py       # Box для source_row
│   └── dialogs/
│       ├── about_dialog.py
│       ├── add_source_dialog.py
│       ├── new_project_dialog.py
│       └── export_dialog.py
├── tests/
└── meson.build
```

---

## Интерфейс и виджеты GTK 4

| Окно / Компонент | GTK 4 виджеты |
|------------------|--------------|
| **MainWindow** | `Gtk.ApplicationWindow`, `Gtk.HeaderBar` + `Gtk.MenuButton` (PopoverMenu), `Gtk.ScrolledWindow` + `Gtk.ListView`, `Gtk.ActionBar` |
| **About** | `Gtk.AboutDialog` |
| **Add Source** | `Gtk.Window` modal, `Gtk.DropDown`, LevelIndicator (L/R/M) |
| **New Project** | `Gtk.Dialog` — имя проекта + `Gtk.FileChooser` каталога |
| **Export / Merge** | `Gtk.Dialog` — имя выходного WAV |
| **LevelIndicator** | `Gtk.DrawingArea`, кастомный snapshot — заполненный прямоугольник |

### Окно «About»

- Заголовок: «About»
- Логотип
- Название: «Cast Recorder»
- Автор: «Stanislav V. Emets <stas@emets.su>»
- Версия: 0.1.0
- Ссылка: `http://braininside.ru`
- Лицензия: GPL-3.0-or-later

### Главное окно «Cast Recorder»

- **HeaderBar** + **Hamburger Menu** (Gtk.MenuButton с PopoverMenu)
- **Кнопки ActionBar:**
  - «Record» → «Stop» (toggle во время записи)
  - «Pause» → «Resume» (toggle)
  - «Export» — объединение WAV (активна после остановки записи)
- **Вспомогательные кнопки:**
  - «+» — добавить источник (открывает AddSourceDialog)
  - Hamburger — меню проекта
- **Список каналов** (Gtk.ListView, вертикальный стек), каждый:
  - Название источника
  - Два индикатора (L / R) для стерео, один (M) для моно
  - VolumeButton

### Окно «Add Source»

- DropDown со списком доступных аудиоустройств (входы + мониторы выходов)
- Мониторы отображаются как `Monitor of <имя> (Monitor, Stereo/Mono)`
- `Gtk.Grid` с LevelIndicator (L / R) или (M) — предпросмотр уровня
- VolumeButton растянут на обе строки (L/R) для одинаковой высоты
- Кнопки: Cancel / Add

---

## Модели данных

### Project (YAML)

```yaml
name: "My Podcast"
output_dir: "/home/user/recordings/"
sources:
  - name: "Handsfree - MAJOR V"
    device_id: "alsa_input.pci-0000_00_1f.3.analog-stereo"
    is_stereo: true
    volume: 0.8
    muted: false
  - name: "USB Microphone"
    device_id: "alsa_input.usb-USB_Microphone-00.analog-mono"
    is_stereo: false
    volume: 0.6
    muted: false
```

### Runtime-модели

- **ChannelStrip** — `name`, `device_id`, `is_stereo`, `volume`, `muted`, `left_level` (0.0–1.0), `right_level` (0.0–1.0)
- **RecordingSession** — `sources: list[ChannelStrip]`, `state: Idle | Recording | Paused`, `output_dir`, WAV filenames per source
- **ProjectManager** — загрузка, сохранение, создание, закрытие YAML-проекта

---

## Аудио-пайплайн GStreamer

### Создание элемента источника

Вместо `autoaudiosrc device=<string>` используется `Gst.Device.create_element()`
через `device_monitor.create_source_element(device_id)` — возвращает готовый
элемент (pulsesrc / alsasrc), настроенный на нужное устройство.
Для мониторов (`.monitor` суффикс) используется `pulsesrc`/`pipewiresrc` напрямую.
Если устройство не найдено — возвращается `None` (без fallback на `autoaudiosrc`).

`create_source_element()` ищет device_id по трём ключам (`node.name`, `alsa.device`, `object.path`)
через `_match_device_id()` — единообразно с `device_exists()` и `_device_id()`.

Перед созданием pipeline доступность устройства проверяется через
`device_monitor.device_exists(device_id)`. Недоступные источники затемняются
(opacity 0.4, pipeline не создаётся), ошибка показывается через `Gtk.AlertDialog`.

`GLib.timeout_add_seconds(3)` опрашивает `device_exists()` — при появлении
устройства затемнение снимается автоматически.

### Level preview (на каждый источник)

```
<source-element> ! level ! queue ! fakesink
```

Уровень читается из bus messages (RMS/peak, dB → 0.0–1.0).
Обновляет LevelIndicator по `GLib.idle_add` из потока bus.

### Record

```
<source-element> ! level ! tee name=t
t. ! queue ! fakesink
t. ! queue ! audioconvert ! audioresample ! wavenc ! filesink location=<path>
```

- Каждый источник пишется в отдельный WAV:
  `{source_name}_{timestamp}.wav` (в `output_dir` из проекта)
- **Pause:** `GstPadProbe BLOCK_DOWNSTREAM` на `q_record.sink`; источник и preview-ветка продолжают работать
- **Stop:** `pipeline.send_event(Gst.Event.new_eos())` → EOS на bus → `set_state(NULL)`
- WAV: IEEE float, 32-bit, 48 kHz, моно/стерео по источнику

### Merge (после Stop)

```
filesrc ! wavparse ! audioconvert ! audioresample ! queue ! audiomixer
filesrc ! wavparse ! audioconvert ! audioresample ! queue ! audiomixer
...
audiomixer ! audioconvert ! wavenc ! filesink location=merged.wav
```

Прогресс через `GLib.timeout_add` (query_position / query_duration).

---

## Menu — Hamburger

| Пункт | Действие |
|-------|----------|
| New Project | Диалог: имя + каталог, открывается пустой проект |
| Open Project | FileChooser на `.yaml`, загружает источники |
| Close Project | Спрашивает сохранить, возвращает в пустое состояние |
| Save Project | Сохраняет текущие источники в YAML |
| ——— | separator |
| About | AboutDialog |
| Quit | Выход |

Пункты Project меню неактивны, пока открыт проект.

---

## Фазы реализации

### Фаза 1 — Scaffold + MainWindow ✅
- `meson.build` + точка входа `main.py`
- Пустое MainWindow (HeaderBar, ActionBar, ScrolledWindow)
- Hamburger с меню проекта + About + Quit
- Gtk.Application, жизненный цикл
- **Создано:** `requirements.txt`, `meson.build`, `src/main.py`, `src/__init__.py`, `src/__main__.py`, `src/window.py`, `src/dialogs/__init__.py`, `src/dialogs/about_dialog.py`
- **Запуск:** `python -m src`

### Фаза 2 — Project ✅
- `project.py` — загрузка/сохранение YAML
- NewProjectDialog (имя + output_dir с folder chooser)
- Open/Close/Save в меню, акселераторы Ctrl+O/W/S
- Close/Save неактивны без проекта
- После создания/открытия проекта — заголовок окна и контентная область обновляются
- **Создано:** `src/models.py`, `src/project.py`, `src/dialogs/new_project_dialog.py`
- **Изменено:** `src/main.py`, `src/window.py`

### Фаза 3 — LevelIndicator + SourceRow ✅
- Кастомный `LevelIndicator` (DrawingArea, do_snapshot, цвет: зелёный→жёлтый→красный)
- `SourceRow`: label + Grid(L-индикатор/R-индикатор + VolumeButton) для стерео
- Для моно: один индикатор «M» + VolumeButton
- `ChannelBox`: Frame + SourceRow
- MainWindow использует ChannelBox для отображения списка источников проекта
- **Создано:** `src/widgets/__init__.py`, `src/widgets/level_indicator.py`, `src/widgets/source_row.py`, `src/widgets/channel_box.py`
- **Изменено:** `src/window.py`

### Фаза 4 — Add Source ✅
- `device_monitor.py` — обёртка GstDeviceMonitor
- AddSourceDialog: DropDown + предпросмотр уровня + Add/Cancel
- Добавление источника в проект + ListView
- Мониторы выходов (loopback): `.monitor` суффикс, `pulsesrc`/`pipewiresrc`
- **Создано:** `src/device_monitor.py`, `src/dialogs/add_source_dialog.py`
- **Изменено:** `src/window.py`

### Фаза 5 — GStreamer pipeline ✅
- `pipeline.py`: `_PerSourcePipeline` (preview-only / recording), `RecordingSession` (all sources)
- Level preview из bus messages → LevelIndicator через callback
- Record / Pause / Resume / Stop (EOS → proper WAV finalization)
- Per-source float-32 WAV запись в output_dir
- Record ↔ Stop toggle, Pause ↔ Resume toggle в ActionBar
- **Создано:** `src/pipeline.py`
- **Изменено:** `src/device_monitor.py` (create_source_element), `src/dialogs/add_source_dialog.py`, `src/window.py`

### Фаза 6 — Export / Merge ✅
- `MergeSession` (pipeline.py): audiomixer pipeline, filesrc ! wavparse per source
- `ExportDialog` (export_dialog.py): modal окно с выбором имени, прогресс-бар, Cancel/Export
- Кнопка Export в ActionBar (активна после остановки записи)
- `RecordingSession.recorded_files` — отслеживание записанных WAV
- **Создано:** `src/dialogs/export_dialog.py`
- **Изменено:** `src/pipeline.py`, `src/window.py`

### Фаза 7 — Полировка ✅
- Клавиатурные хоткеи: `Space` Record/Stop, `Ctrl+R` Record/Stop, `Ctrl+Shift+E` Export, `Escape` Close
- Обработка ошибок: `message::error` в pipeline, `Gtk.AlertDialog` в window, проверка `output_dir` на существование
- Flatpak-манифест: `org.gnome.Platform` 47, модули PyYAML + приложение
- Исправление Pause: `GstPadProbe BLOCK_DOWNSTREAM` на `q_record.sink` вместо `set_state(PAUSED)` — источник остаётся подключён, WAV не прерывается
- **Создано:** `flatpak-manifest.json`
- **Изменено:** `src/pipeline.py`, `src/window.py`, `PLAN.md`, `AGENTS.md`

### Фаза 8 — Удаление источника ✅
- Кнопка удаления (×) в каждом `SourceRow` / `ChannelBox`
- Подтверждение через `Gtk.AlertDialog` (если запись активна — запретить удаление)
- Удаление источника из `project.sources` и `_channels`
- Перестроение списка каналов через `_show_project_content()`
- Запрет удаления во время записи (is_recording)
- Кнопка × активна даже для недоступных устройств (только opacity, не set_sensitive)
- **Изменено:** `src/widgets/source_row.py`, `src/widgets/channel_box.py`, `src/window.py`, `PLAN.md`

### Фаза 9 — Settings проекта ✅
- Пункт «_Settings» в меню (активен когда проект открыт)
- `SettingsDialog` — модальное окно: name + output_dir (с Browse)
- `app.settings` action, акселератор `<Control>comma`
- Сохранение: обновление `project.name`, `project.output_dir`, `set_project_dirty`
- **Создано:** `src/dialogs/settings_dialog.py`
- **Изменено:** `src/window.py`, `src/main.py`, `PLAN.md`, `AGENTS.md`

### Фаза 10 — Упрощение индикаторов уровня ✅
- `LevelIndicator` переписан с `Gtk.DrawingArea` на `Gtk.ProgressBar`
- Убрана цветовая индикация (зелёный→жёлтый→красный)
- `set_level(value)` вызывает `set_fraction(value)` — API не изменился
- **Изменено:** `src/widgets/level_indicator.py`, `PLAN.md`

### Фаза 11 — Lifecycle записи ✅
Устранение порчи WAV и «залипания» сессии:

- `RecordingSession` — машина состояний `idle | recording | stopping`
  - `stop()` идемпотентен, вызывается только из `recording`
  - считаются только «живые» pipeline (`is_finished`); пустой список → `on_stopped` сразу
  - `_PerSourcePipeline._finish()` — завершение ровно один раз (EOS **или** ошибка)
  - `_on_error_msg` тоже завершает pipeline → смерть источника mid-recording не блокирует остановку сессии
  - `start_recording()` → `bool`; полный отказ устройств → откат в `idle`
  - `halt()` (публичный) вместо приватного `_set_null()` снаружи
- Окно:
  - во время `stopping` клики Record игнорируются, кнопка Stop неактивна —
    двойной клик больше не рвёт запись до финализации WAV-заголовков
  - `close-request`: при записи — подтверждение «Stop and Close» с graceful stop;
    при `stopping` — закрытие откладывается до завершения; при dirty — Save/Discard/Cancel
  - `_finish_close()` → `destroy()`; Escape/Ctrl+Q идут через этот же flow
  - title показывает `*` при несохранённых изменениях; `_mark_dirty()` — единая точка
  - `is_recording()` учитывает `stopping` (запрет удаления источника/закрытия проекта)
- Приложение:
  - `app.quit` заменён собственным action → `win.close()` (graceful), а не жёсткий выход
  - `save_project(on_done=...)` — `_clear_project`/закрытие окна выполняются только
    после реального сохранения (раньше Close Project + Save мог молча потерять изменения)
  - `_do_save` обрабатывает `OSError` с диалогом ошибки
  - `do_shutdown` останавливает сессию принудительно (страховка)
- Preview-сессии: недоступные источники пропускаются молча (затемнение через poll),
  диалоги ошибок — только для записи
- **Изменено:** `src/pipeline.py`, `src/window.py`, `src/main.py`, `PLAN.md`

### Фаза 12 — Громкость и mute ✅
Регулятор громкости начал реально влиять на звук (раньше `volume` только
сохранялся в YAML, пайплайны его не применяли):

- Элемент `volume` в обоих пайплайнах: `src ! volume ! level ! ...`
  (до `level` — индикатор показывает пост-громкость; до `tee` — влияет и на
  запись, и на preview)
- `_PerSourcePipeline(volume=..., muted=...)` — начальное значение из `ChannelStrip`;
  `set_volume()` / `set_muted()` — живое обновление; mute → `volume=0.0`
- `RecordingSession.set_volume(index, value)` / `set_muted(index, muted)` —
  прокидка в pipeline по индексу источника
- Кнопка Mute (`Gtk.ToggleButton`, иконки `audio-volume-muted/high-symbolic`)
  в `SourceRow` (Grid, col 3, span 2)
- Изменение громкости/mute помечает проект изменённым (`_mark_dirty()`) —
  раньше вращение ручки терялось при закрытии без вопросов
- Поле `muted` в YAML стало рабочим: восстанавливается при открытии проекта
- **Изменено:** `src/pipeline.py`, `src/widgets/source_row.py`,
  `src/widgets/channel_box.py`, `src/window.py`, `PLAN.md`

### Фаза 13 — Уникальные файлы и валидация output_dir ✅
- `_output_path()`: `{sanitize(name)}_{index:02d}_{timestamp}.wav` — индекс
  источника защищает от коллизии при дубле устройства (один таймстамп на сессию);
  счётчик-суффикс — от перезаписи при повторной записи в ту же секунду
- `sanitize_name()`: `re.sub(r'[^\w.-]+', '_')` вместо замены только `' '`/`'/'`;
  пустое имя → `source`
- `_check_output_dir()` → `bool`: пустой путь → ошибка (раньше файлы молча
  писались в текущий каталог), недоступный/не-writable каталог → ошибка;
  проверка выполняется до остановки preview-сессии
- ExportDialog: вывод в текущий `project.output_dir` (раньше — в каталог первой
  записи), `basename()` от имени (защита от `../`), автодобавление `.wav`,
  подтверждение перезаписи через `Gtk.AlertDialog`
- **Изменено:** `src/pipeline.py`, `src/window.py`,
  `src/dialogs/export_dialog.py`, `PLAN.md`

### Фаза 14 — Надёжность ✅
- `MergeSession`: `_progress_id` инициализирован в `__init__` (раньше `cancel()`
  до `start()` давал `AttributeError`); `start()`/`cancel()` идемпотентны,
  `on_finished` вызывается ровно один раз (`_notify_finished`)
- `ProjectManager.load()`: валидация структуры (mapping сверху, `sources` —
  список, источники — mapping), неверные типы полей → значения по умолчанию,
  битый YAML → `ValueError`; `main._on_open_file` ловит `OSError|ValueError`
  и показывает диалог вместо трейсбека
- Единый app-id `ru.braininside.castrecorder` (код ↔ flatpak-манифест)
- `device_monitor`: один проход `Gst.DeviceMonitor` (фильтры `Audio/Source` +
  `Audio/Sink` сразу) с кэшем на 1 с — вместо создания нового монитора на
  каждый вызов `device_exists` (каждый источник × каждые 3 с → фризы UI);
  `get_device_availability(ids)` проверяет все источники одним вызовом
- `_get_channel_count()`: обработка `Gst.IntRange` в template caps
  (раньше диапазон каналов всегда определялся как стерео)
- Авто-коррекция моно: если «стерео»-источник выдаёт один канал в level-сообщениях,
  `is_stereo` исправляется и строки перестраиваются один раз (не во время записи)
- **Изменено:** `src/pipeline.py`, `src/project.py`, `src/main.py`,
  `src/device_monitor.py`, `src/window.py`, `PLAN.md`

### Фаза 15 — UX-полировка ✅
AddSourceDialog:
- Загрузка устройств через `GLib.idle_add` после показа окна — конструктор
  больше не фризит UI (плюс кэш снимка устройств из Фазы 14)
- Поле «Source name»: предзаполнение именем устройства (автозаполнение не
  затирает пользовательский ввод), пустое имя → имя устройства
- Защита от дублей: уже добавленное устройство → кнопка Add отключена +
  статус «This source is already in the project» (`existing_device_ids` из окна)
- Preview-pipeline: обработчик `message::error` (раньше сбой молчал),
  статус-строка для ошибок/отсутствия устройств, проверки link/make

Окно:
- Убран Space-хоткей записи (конфликтовал с активацией сфокусированной кнопки);
  остались Ctrl+R, Ctrl+Shift+E, Escape (через close-request flow)
- `_show_error()`: один диалог за раз — серия ошибок (несколько устройств
  сразу) больше не создаёт стопку диалогов; подавленные пишутся в stderr
- `_db_to_level` → публичная `db_to_level` в `pipeline.py`, дубликат из
  диалога удалён (запланировано на Фазу 16 — выполнено здесь заодно)
- **Изменено:** `src/dialogs/add_source_dialog.py`, `src/window.py`,
  `src/pipeline.py`, `PLAN.md`

### Фаза 16 — Тесты, доки, гигиена ✅
Тесты (новый каталог `tests/`, 31 тест, всё зелёное):
- `test_project.py` — roundtrip save/load (юникод, muted, volume), пустой
  файл, не-mapping, битый YAML, `sources` не список, источник не mapping,
  неверные типы → дефолты, OSError
- `test_pipeline.py` — `db_to_level`, `sanitize_name`, уникальность
  `_output_path` (индекс + счётчик коллизий), машина состояний сессии на
  стабах (stop с мёртвыми pipeline, идемпотентность stop, откат при полном
  отказе, halt без on_stopped), интеграция на `audiotestsrc`: запись →
  stop → корректный финализированный WAV (RIFF size = размер файла),
  pause → resume → stop → финализированный WAV
- `test_device_monitor.py` — ID-ключи (`_device_keys`/`_match_device_id`),
  listing с мониторами, `device_exists`, батч `get_device_availability`
  (алиасы `alsa.device`), парсинг каналов (int, IntRange, fallback)
- `conftest.py` — `gst_init` fixture + `pump_main_context()` (итерация
  main loop для bus-колбэков без работающего main loop)
- `pytest.ini` (`pythonpath = .`) — импорт `src` независимо от cwd;
  `ninja -C build check` запускает тесты из build-каталога

Гигиена:
- `make_element()` — проверка `ElementFactory.make` на `None` →
  `RuntimeError`; проверка результатов `link()` в record/preview/merge
  пайплайнах; `MergeSession.start()` ловит ошибки сборки → `on_error`
- `_PerSourcePipeline._build_pipeline`: src-элемент создаётся до
  `Gst.Pipeline` (fail-fast без Gst-объектов — тестируемость)
- Удалены мёртвые поля `ChannelStrip.left_level/right_level`
- `requirements.txt`: комментарии про системные пакеты (gtk4, gst-python,
  плагины base/good, PipeWire/PulseAudio)
- `requirements-dev.txt`: pytest, meson, ninja
- `meson.build`: run/check/lint через venv-интерпретатор (fallback — PATH)
- `.gitignore`: `.pytest_cache/`
- AGENTS.md синхронизирован с кодом: структура с tests/, модели, команды,
  ключевые решения Фаз 11–15, пайплайны с volume, порядок работ 1–16
- **Создано:** `tests/`, `requirements-dev.txt`, `pytest.ini`
- **Изменено:** `src/pipeline.py`, `src/models.py`,
  `src/dialogs/add_source_dialog.py`, `meson.build`, `requirements.txt`,
  `.gitignore`, `AGENTS.md`, `PLAN.md`

### Дефект — mute/volume не работали (исправлено) ✅
При ручном тестировании: после включения и выключения mute звук источника
пропадал навсегда.

- **Причина:** в `SourceRow` колбэки сохранялись в атрибуты с именами
  методов-обработчиков (`self._on_mute_toggled = on_mute_toggled`) — атрибут
  экземпляра затенял метод, и `connect()` подключал лямбду окна напрямую,
  минуя обработчик. `toggled` приносит `(button)` → в пайплайн уходил объект
  `Gtk.ToggleButton` вместо bool → `self._muted` всегда truthy →
  `volume=0.0` навсегда; иконка не менялась, `source.muted` не писался.
  То же затенение ломало громкость: `value-changed(button, value)` →
  лямбда получала `s=value` → `set_volume` никогда не вызывался.
- **Исправление:** атрибуты переименованы в `_volume_changed_cb` /
  `_mute_toggled_cb` (не пересекаются с методами); методы-обработчики снова
  в цепочке сигналов: обновляют модель, иконку и зовут колбэк с корректным
  типом (bool/float).
- **Регрессия:** `tests/test_source_row.py` — виджет-тесты (toggle mute
  roundtrip: bool True/False, иконка, volume → значение) со skip без
  дисплея; `tests/test_pipeline.py::test_live_volume_and_mute_roundtrip` —
  на живом пайплайне: mute → 0.0, unmute → восстановление уровня.
- **Изменено:** `src/widgets/source_row.py`, `tests/test_source_row.py`,
  `tests/test_pipeline.py`, `PLAN.md`

### Дефект — после mute on/off умирал индикатор превью (верифицировано как уже исправленный) ✅
Заявка: после включения и выключения mute перестаёт работать индикатор
звука на превью; восстанавливается только после начала записи.

- **Диагноз:** это тот же баг затенения из коммита `8a736cd` (manual-тест
  выполнялся на коде до фикса). Проверено на реальном устройстве
  (Monitor of MAJOR V + играющий через `pw-play` синус):
  - код `f7ee249` (до фикса): после unmute индикатор навсегда 0.0,
    `volume`-элемент 0.0, `source.muted` не записывается — точное
    соответствие заявке (запись создаёт новые пайплайны с
    `muted=False` → индикатор «оживает»);
  - HEAD (`8a736cd`): mute → 0.0, unmute → уровень восстанавливается —
    дефект не воспроизводится ни на audiotestsrc (live и не-live), ни на
    реальном мониторе, ни на реальном микрофоне.
- **Регрессия (новая):** `tests/test_window_preview.py` — window-level
  тест всей цепочки: `ToggleButton 'toggled'` → обработчик SourceRow →
  колбэк окна → `RecordingSession` → volume-элемент → bus level-сообщения
  → `idle_add` → `LevelIndicator`. Существующие тесты покрывали строку и
  сессию по отдельности и не видели сквозную сборку; новый тест падает на
  пре-фикс коде и проходит на HEAD. Skip без дисплея.
- **Изменено:** `tests/test_window_preview.py`, `AGENTS.md`, `PLAN.md`

### Брендинг — логотип в About, иконка окна, .desktop ✅
Запрос: сгенерированный логотип (PNG 633×639, тёмный фон) использовать в
About, как иконку окна и в desktop-файле.

- **Ассеты:** `data/logo.png` — оригинал; `data/icons/hicolor/
  {48,64,128,256,512}x…/apps/ru.braininside.castrecorder.png` —
  центр-кроп до квадрата (633×639 → 633×633) + Lanczos; `index.theme`
  (Fixed, Applications). Artwork не менялся — только геометрия.
- **`src/app_info.py`:** `APP_ID = APP_ICON_NAME = ru.braininside.castrecorder`,
  пути к ассетам, идемпотентный `add_bundled_icons_search_path()` —
  регистрирует `data/icons` как **base dir** икон-тем: GTK сканирует
  элементы search path на подкаталоги-темы и объединяет найденный
  `hicolor` с системным fallback (выяснено по докам `set_search_path`;
  регистрация самой темы `data/icons/hicolor` не работает —
  `has_icon` оставался False).
- **Wiring:** `do_startup` — регистрация пути (для ранних лукапов) и
  повторно в `MainWindow.__init__` (когда дисплей точно есть);
  окно — `set_icon_name(APP_ICON_NAME)`; About — `set_logo_icon_name`
  (`AboutDialog.build()` выделен из `show()` для тестируемости).
- **Desktop:** `cast-recorder` — dev-лаунчер (venv → системный python,
  `python -m src`); `data/ru.braininside.castrecorder.desktop.in`
  (`Exec=@PROJECT_ROOT@/cast-recorder`, `Icon`, `StartupWMClass=app-id`);
  `data/install-dev.sh [uninstall]` — ставит иконки в
  `~/.local/share/icons/hicolor/<size>/apps/` (index.theme пользователя
  не трогаем) и генерит .desktop в `~/.local/share/applications`;
  `desktop-file-validate` проходит. `ninja -C build install-dev`.
- **Тесты:** `tests/test_branding.py` — 7: ассеты на месте,
  desktop-шаблон ссылается на иконку/лаунчер, лаунчер +x, иконка
  резолвится из бандла, `MainWindow.get_icon_name`,
  `AboutDialog.build().get_logo_icon_name`. Итого в suite — 43.
- **Создано:** `data/` (logo, icons, desktop.in, install-dev.sh),
  `cast-recorder`, `src/app_info.py`, `tests/test_branding.py`
- **Изменено:** `src/main.py`, `src/window.py`,
  `src/dialogs/about_dialog.py`, `meson.build`, `AGENTS.md`, `PLAN.md`

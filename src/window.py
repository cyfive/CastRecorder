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

import gi
gi.require_version('Gtk', '4.0')

import os
import sys
from pathlib import Path

from gi.repository import Gdk, Gio, GLib, Gtk

from .device_monitor import get_device_availability
from .app_info import APP_ICON_NAME, add_bundled_icons_search_path
from .dialogs.add_source_dialog import AddSourceDialog
from .dialogs.export_dialog import ExportDialog
from .dialogs.settings_dialog import SettingsDialog
from .models import Project, ChannelStrip
from .pipeline import RecordingSession
from .widgets.channel_box import ChannelBox


class MainWindow(Gtk.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.project: Project | None = None
        self.project_path: str | None = None
        self.project_dirty: bool = False

        self._session: RecordingSession | None = None
        self._channels: list[ChannelBox] = []
        self._recorded_files: list[str] = []
        self._device_check_id: int | None = None
        self._close_after_stop = False
        self._error_dialog_open = False

        self.set_title('Cast Recorder')
        self.set_default_size(800, 600)
        # The window icon resolves from the theme; when running from the
        # source tree nothing is installed, so register the bundled
        # hicolor tree first (no-op when already registered or installed).
        add_bundled_icons_search_path()
        self.set_icon_name(APP_ICON_NAME)

        self._build_menu()
        self._build_header()
        self._build_layout()
        self._build_shortcuts()
        self._show_empty_state()

        self.connect('close-request', self._on_close_request)

    def _build_menu(self):
        menu = Gio.Menu()

        project_section = Gio.Menu()
        project_section.append('_New Project', 'app.new-project')
        project_section.append('_Open Project', 'app.open-project')
        project_section.append('_Close Project', 'app.close-project')
        project_section.append('_Save Project', 'app.save-project')
        menu.append_section(None, project_section)

        settings_section = Gio.Menu()
        settings_section.append('_Settings', 'app.settings')
        menu.append_section(None, settings_section)

        app_section = Gio.Menu()
        app_section.append('_About', 'app.about')
        app_section.append('_Quit', 'app.quit')
        menu.append_section(None, app_section)

        self._menu = menu

    def _build_header(self):
        header = Gtk.HeaderBar()
        self.set_titlebar(header)

        hamburger = Gtk.MenuButton()
        hamburger.set_icon_name('open-menu-symbolic')
        hamburger.set_menu_model(self._menu)
        header.pack_start(hamburger)

        self._add_btn = Gtk.Button.new_from_icon_name('list-add-symbolic')
        self._add_btn.set_tooltip_text('Add source')
        self._add_btn.connect('clicked', self._on_add_source)
        header.pack_end(self._add_btn)

    def _build_layout(self):
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.set_child(vbox)

        self._scrolled = Gtk.ScrolledWindow()
        self._scrolled.set_vexpand(True)
        vbox.append(self._scrolled)

        self._actionbar = Gtk.ActionBar()
        vbox.append(self._actionbar)

        self._record_btn = Gtk.Button(label='Record')
        self._record_btn.set_icon_name('media-record-symbolic')
        self._record_btn.add_css_class('suggested-action')
        self._record_btn.connect('clicked', self._on_record)

        self._pause_btn = Gtk.Button(label='Pause')
        self._pause_btn.set_icon_name('media-playback-pause-symbolic')
        self._pause_btn.set_sensitive(False)
        self._pause_btn.connect('clicked', self._on_pause)

        self._export_btn = Gtk.Button(label='Export')
        self._export_btn.set_icon_name('document-save-symbolic')
        self._export_btn.set_sensitive(False)
        self._export_btn.connect('clicked', self._on_export)

        self._actionbar.pack_start(self._record_btn)
        self._actionbar.pack_start(self._pause_btn)
        self._actionbar.pack_end(self._export_btn)

    def _build_shortcuts(self):
        ctrl = Gtk.EventControllerKey()
        ctrl.connect('key-pressed', self._on_key_pressed)
        self.add_controller(ctrl)

    def _on_key_pressed(self, controller, keyval, keycode, state):
        if keyval == Gdk.KEY_Escape:
            self.close()
            return True
        if state & Gdk.ModifierType.CONTROL_MASK:
            if keyval == Gdk.KEY_r:
                self._on_record(self._record_btn)
                return True
            if keyval == Gdk.KEY_E and state & Gdk.ModifierType.SHIFT_MASK:
                self._on_export(self._export_btn)
                return True
            return False
        # No plain-space shortcut on purpose: it would clash with the
        # activation of whatever button currently has focus.
        return False

    def _show_empty_state(self):
        self._stop_session()
        self._channels.clear()
        placeholder = Gtk.Label(
            label='No project open.\nCreate or open a project to start recording.',
        )
        placeholder.set_halign(Gtk.Align.CENTER)
        placeholder.set_valign(Gtk.Align.CENTER)
        placeholder.set_opacity(0.5)
        self._scrolled.set_child(placeholder)

    def _show_project_content(self):
        self._stop_session()
        self._channels.clear()

        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=6,
        )
        box.set_margin_start(12)
        box.set_margin_end(12)
        box.set_margin_top(12)
        box.set_margin_bottom(24)

        for source in list(self.project.sources):
            channel = ChannelBox(
                source=source,
                on_delete=lambda s=source: self._on_delete_source(s),
                on_volume_changed=lambda v, s=source: self._on_volume_changed(s, v),
                on_mute_toggled=lambda m, s=source: self._on_mute_toggled(s, m),
            )
            box.append(channel)
            self._channels.append(channel)

        self._scrolled.set_child(box)
        # _start_device_poll() refreshes availability for every channel at
        # once (single device monitor pass) before the first poll tick.
        self._start_device_poll()
        self._start_previews()

    def _start_previews(self):
        if not self.project or not self.project.sources:
            return
        self._session = RecordingSession(
            sources=self.project.sources,
            output_dir=self.project.output_dir,
            on_level=self._on_level,
            on_stopped=self._on_session_stopped,
            on_error=self._on_pipeline_error,
        )
        self._session.start_previews()
        self._update_action_buttons()

    def _stop_session(self):
        self._stop_device_poll()
        if self._session:
            self._session.halt()
            self._session = None
        self._update_action_buttons()

    def _start_device_poll(self):
        self._stop_device_poll()
        self._refresh_device_availability()
        self._device_check_id = GLib.timeout_add_seconds(3, self._poll_device_availability)

    def _stop_device_poll(self):
        if self._device_check_id is not None:
            GLib.source_remove(self._device_check_id)
            self._device_check_id = None

    def _refresh_device_availability(self):
        if self.project is None or not self._channels:
            return
        availability = get_device_availability(
            [s.device_id for s in self.project.sources]
        )
        for source, channel in zip(self.project.sources, self._channels):
            channel.set_device_available(availability.get(source.device_id, False))

    def _poll_device_availability(self) -> bool:
        self._refresh_device_availability()
        return True

    def _on_level(self, index: int, left: float, right: float | None):
        if index >= len(self._channels):
            return
        # A source flagged stereo that only ever delivers one channel is
        # really mono (its template caps were a range) — fix the layout once
        # and rebuild the rows. Skipped while recording: rebuilding would
        # tear down the session.
        if (
            right is None
            and self.project is not None
            and index < len(self.project.sources)
            and self.project.sources[index].is_stereo
            and not self.is_recording()
        ):
            self.project.sources[index].is_stereo = False
            self._mark_dirty()
            self._show_project_content()
            return
        GLib.idle_add(self._channels[index].set_levels, left, right)

    def is_recording(self) -> bool:
        """True while a recording is active or being stopped."""
        session = self._session
        return session is not None and (session.is_recording or session.is_stopping)

    def _on_record(self, button):
        if not self.project or not self.project.sources:
            return
        session = self._session
        if session is not None:
            if session.is_stopping:
                # EOS is in flight — ignore clicks until the session finishes.
                return
            if session.is_recording:
                session.stop()
                self._update_action_buttons()
                return
        if not self._check_output_dir():
            return
        if session is not None:
            session.halt()  # tear down preview pipelines
            self._session = None
        self._recorded_files = []
        session = RecordingSession(
            sources=self.project.sources,
            output_dir=self.project.output_dir,
            on_level=self._on_level,
            on_stopped=self._on_session_stopped,
            on_error=self._on_pipeline_error,
        )
        self._session = session
        if session.start_recording():
            self._update_action_buttons()
        else:
            # Every source failed; the errors have been reported already.
            self._session = None
            self._update_action_buttons()

    def _on_pause(self, button):
        session = self._session
        if session is None or not session.is_recording:
            return
        if session.is_paused:
            session.resume()
            self._pause_btn.set_label('Pause')
            self._pause_btn.set_icon_name('media-playback-pause-symbolic')
        else:
            session.pause()
            self._pause_btn.set_label('Resume')
            self._pause_btn.set_icon_name('media-playback-start-symbolic')

    def _on_session_stopped(self):
        if self._session:
            self._recorded_files = self._session.recorded_files
        self._session = None
        self._update_action_buttons()
        if self._close_after_stop:
            self._close_after_stop = False
            self._proceed_close()
        else:
            self._start_previews()

    def _on_export(self, button):
        if not self.project or not self._recorded_files:
            return
        ExportDialog(
            parent=self,
            source_paths=self._recorded_files,
            project_name=self.project.name,
            output_dir=self.project.output_dir,
        ).present()

    def _check_output_dir(self) -> bool:
        """Ensure the project output directory is set, exists and is
        writable. Returns True when recording may proceed (an error dialog
        is shown otherwise)."""
        if not self.project:
            return False
        raw = (self.project.output_dir or '').strip()
        if not raw:
            self._show_error(
                'Output directory is not set.\n'
                'Set it in Project Settings (Ctrl+,) before recording.'
            )
            return False
        out = Path(raw)
        try:
            out.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self._show_error(f'Cannot create output directory:\n{e}')
            return False
        if not os.access(out, os.W_OK):
            self._show_error(f'Output directory is not writable:\n{out}')
            return False
        return True

    def _on_pipeline_error(self, message: str):
        GLib.idle_add(self._show_error, message)

    def _show_error(self, message: str):
        # One error dialog at a time: bursts (e.g. several devices failing
        # at once) would otherwise stack dialogs on top of each other.
        if self._error_dialog_open:
            print(f'cast-recorder: suppressed error: {message}',
                  file=sys.stderr)
            return
        self._error_dialog_open = True
        dialog = Gtk.AlertDialog(
            message='Error',
            detail=message,
        )
        dialog.set_buttons(['OK'])
        dialog.choose(self, None, self._on_error_dialog_closed, None)

    def _on_error_dialog_closed(self, dialog, result, user_data):
        self._error_dialog_open = False
        try:
            dialog.choose_finish(result)
        except GLib.Error:
            pass

    def _update_action_buttons(self):
        session = self._session
        is_recording = session is not None and session.is_recording
        is_stopping = session is not None and session.is_stopping
        has_sources = self.project is not None and len(self.project.sources) > 0

        if is_recording or is_stopping:
            self._record_btn.set_label('Stop')
            self._record_btn.set_icon_name('media-playback-stop-symbolic')
            self._record_btn.remove_css_class('suggested-action')
            self._record_btn.add_css_class('destructive-action')
            # Insensitive while stopping: a second click would tear down the
            # pipelines before wavenc has finalized the WAV headers.
            self._record_btn.set_sensitive(not is_stopping)
            self._pause_btn.set_sensitive(is_recording)
        else:
            self._record_btn.set_label('Record')
            self._record_btn.set_icon_name('media-record-symbolic')
            self._record_btn.remove_css_class('destructive-action')
            self._record_btn.add_css_class('suggested-action')
            self._record_btn.set_sensitive(has_sources)
            self._pause_btn.set_label('Pause')
            self._pause_btn.set_icon_name('media-playback-pause-symbolic')
            self._pause_btn.set_sensitive(False)

        self._add_btn.set_sensitive(
            self.project is not None and not is_recording and not is_stopping
        )

        has_recorded = len(self._recorded_files) > 0
        self._export_btn.set_sensitive(
            has_recorded and not is_recording and not is_stopping
        )

    # --- window close flow ---

    def _on_close_request(self, window) -> bool:
        session = self._session
        if session is not None and (session.is_recording or session.is_stopping):
            if session.is_recording:
                dialog = Gtk.AlertDialog(
                    message='Stop recording and close?',
                    detail='A recording is in progress. It will be '
                           'finalized and saved.',
                )
                dialog.set_buttons(['Cancel', 'Stop and Close'])
                dialog.set_cancel_button(0)
                dialog.set_default_button(1)
                dialog.choose(self, None, self._on_stop_close_confirm, None)
            else:
                # Already stopping: close as soon as the session finishes.
                self._close_after_stop = True
            return True  # keep the window open until the stop completes

        self._proceed_close()
        return True

    def _on_stop_close_confirm(self, dialog, result, user_data):
        try:
            btn = dialog.choose_finish(result)
        except GLib.Error:
            return
        if btn != 1:
            return  # cancelled: the window stays open
        self._close_after_stop = True
        if self._session and self._session.is_recording:
            self._session.stop()
            self._update_action_buttons()

    def _proceed_close(self):
        app = self.get_application()
        if self.project_dirty and app is not None:
            dialog = Gtk.AlertDialog(
                message='Save changes before closing?',
                detail='The project has unsaved changes.',
            )
            dialog.set_buttons(['Cancel', 'Discard', 'Save'])
            dialog.set_cancel_button(0)
            dialog.set_default_button(2)
            dialog.choose(self, None, self._on_close_dirty_confirm, None)
        else:
            self._finish_close()

    def _on_close_dirty_confirm(self, dialog, result, user_data):
        try:
            btn = dialog.choose_finish(result)
        except GLib.Error:
            return
        app = self.get_application()
        if btn == 2 and app is not None:  # Save
            app.save_project(on_done=self._finish_close)
        elif btn == 1:  # Discard
            self._finish_close()
        # Cancel: the window stays open

    def _finish_close(self):
        self._stop_session()
        self.destroy()

    def _on_settings(self):
        if self.project is None:
            return
        SettingsDialog(self, project=self.project, on_saved=self._on_settings_saved).present()

    def _mark_dirty(self):
        self.project_dirty = True
        app = self.get_application()
        if app:
            app.project_dirty = True
        self._update_title()

    def _on_settings_saved(self):
        self._mark_dirty()

    def _on_add_source(self, button):
        if self.project is None:
            return
        AddSourceDialog(
            self,
            on_added=self._on_source_added,
            existing_device_ids={s.device_id for s in self.project.sources},
        ).present()

    def _on_source_added(self, source: ChannelStrip):
        self.project.sources.append(source)
        self._mark_dirty()
        self._show_project_content()

    def _on_volume_changed(self, source: ChannelStrip, value: float):
        """VolumeButton changed: apply live to the session and mark dirty."""
        self._mark_dirty()
        if self.project and source in self.project.sources:
            index = self.project.sources.index(source)
            if self._session:
                self._session.set_volume(index, value)

    def _on_mute_toggled(self, source: ChannelStrip, muted: bool):
        """Mute button toggled: apply live to the session and mark dirty."""
        self._mark_dirty()
        if self.project and source in self.project.sources:
            index = self.project.sources.index(source)
            if self._session:
                self._session.set_muted(index, muted)

    def _on_delete_source(self, source: ChannelStrip):
        if self.is_recording():
            dialog = Gtk.AlertDialog(
                message='Cannot remove source',
                detail='Stop recording before removing a source.',
            )
            dialog.set_buttons(['OK'])
            dialog.choose(self, None, None, None)
            return

        dialog = Gtk.AlertDialog(
            message=f'Remove "{source.name}"?',
            detail='This will remove the source from the project.',
        )
        dialog.set_buttons(['Cancel', 'Remove'])
        dialog.set_cancel_button(0)
        dialog.set_default_button(1)
        dialog.choose(self, None, self._on_delete_confirm, source)

    def _on_delete_confirm(self, dialog, result, source):
        try:
            btn = dialog.choose_finish(result)
        except GLib.Error:
            return
        if btn != 1:
            return
        if source in self.project.sources:
            self.project.sources.remove(source)
        self._mark_dirty()
        self._show_project_content()

    def set_project(self, project: Project, path: str | None = None):
        self.project = project
        self.project_path = path
        self.project_dirty = False
        self._update_title()
        self._show_project_content()

    def clear_project(self):
        self._stop_session()
        self.project = None
        self.project_path = None
        self.project_dirty = False
        self.set_title('Cast Recorder')
        self._show_empty_state()

    def _update_title(self):
        if self.project and self.project.name:
            title = f'{self.project.name} — Cast Recorder'
        else:
            title = 'Cast Recorder'
        if self.project_dirty:
            title = f'* {title}'
        self.set_title(title)

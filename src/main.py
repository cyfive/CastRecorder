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

import sys
from collections.abc import Callable

import gi
gi.require_version('Gst', '1.0')
gi.require_version('Gtk', '4.0')

from gi.repository import Gio, GLib, Gst, Gtk

from .dialogs.about_dialog import AboutDialog
from .dialogs.new_project_dialog import NewProjectDialog
from .app_info import APP_ID, add_bundled_icons_search_path
from .models import Project, ChannelStrip
from .project import ProjectManager
from .window import MainWindow


class Application(Gtk.Application):
    def __init__(self):
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.FLAGS_NONE,
        )
        self.current_project: Project | None = None
        self.current_path: str | None = None
        self.project_dirty: bool = False

    def do_startup(self):
        Gtk.Application.do_startup(self)

        Gst.init(None)

        # Runs from the source tree have nothing installed: register the
        # bundled hicolor tree so the app icon resolves. Idempotent, and a
        # no-op once the icon is installed into a real theme.
        add_bundled_icons_search_path()

        new_project = Gio.SimpleAction.new('new-project', None)
        new_project.connect('activate', self.on_new_project)
        self.add_action(new_project)

        open_project = Gio.SimpleAction.new('open-project', None)
        open_project.connect('activate', self.on_open_project)
        self.add_action(open_project)

        self._action_close_project = Gio.SimpleAction.new('close-project', None)
        self._action_close_project.connect('activate', self.on_close_project)
        self._action_close_project.set_enabled(False)
        self.add_action(self._action_close_project)

        self._action_save_project = Gio.SimpleAction.new('save-project', None)
        self._action_save_project.connect('activate', self.on_save_project)
        self._action_save_project.set_enabled(False)
        self.add_action(self._action_save_project)

        settings = Gio.SimpleAction.new('settings', None)
        settings.connect('activate', self.on_settings)
        self.add_action(settings)

        about = Gio.SimpleAction.new('about', None)
        about.connect('activate', self.on_about)
        self.add_action(about)

        # Own the quit action so Ctrl+Q goes through the window close flow
        # (recording stop confirmation + unsaved changes prompt) instead of
        # hard-quitting the application.
        if self.lookup_action('quit') is not None:
            self.remove_action('quit')
        quit_action = Gio.SimpleAction.new('quit', None)
        quit_action.connect('activate', self.on_quit)
        self.add_action(quit_action)

        self.set_accels_for_action('app.new-project', ['<Control>n'])
        self.set_accels_for_action('app.open-project', ['<Control>o'])
        self.set_accels_for_action('app.close-project', ['<Control>w'])
        self.set_accels_for_action('app.save-project', ['<Control>s'])
        self.set_accels_for_action('app.settings', ['<Control>comma'])
        self.set_accels_for_action('app.quit', ['<Control>q'])

    def do_shutdown(self):
        win = self.get_active_window()
        if isinstance(win, MainWindow):
            win._stop_session()
        Gtk.Application.do_shutdown(self)

    def do_activate(self):
        win = self.props.active_window
        if not win:
            win = MainWindow(application=self)
        win.present()

    # --- project helpers ---

    def _get_win(self):
        return self.get_active_window()

    def _update_actions(self):
        has_project = self.current_project is not None
        self._action_close_project.set_enabled(has_project)
        self._action_save_project.set_enabled(has_project)

    def _set_project(self, project: Project, path: str | None = None):
        self.current_project = project
        self.current_path = path
        self.project_dirty = False
        win = self._get_win()
        if win:
            win.set_project(project, path)
        self._update_actions()

    def _clear_project(self):
        self.current_project = None
        self.current_path = None
        self.project_dirty = False
        win = self._get_win()
        if win:
            win.clear_project()
        self._update_actions()

    def on_quit(self, action, param):
        win = self._get_win()
        if win is not None:
            win.close()  # runs the close-request flow (stop/dirty prompts)
        else:
            self.quit()

    # --- action handlers ---

    def on_new_project(self, action, param):
        win = self._get_win()
        if not win:
            return
        NewProjectDialog(win, on_created=self._on_project_created).present()

    def _on_project_created(self, project: Project):
        self._set_project(project)

    def on_open_project(self, action, param):
        win = self._get_win()
        if not win:
            return
        dialog = Gtk.FileDialog()
        dialog.set_title('Open Project')
        ff = Gtk.FileFilter()
        ff.set_name('Project files (*.yaml)')
        ff.add_pattern('*.yaml')
        dialog.set_default_filter(ff)
        dialog.open(win, None, self._on_open_file)

    def _on_open_file(self, dialog, result):
        try:
            file = dialog.open_finish(result)
        except GLib.Error:
            return
        if not file:
            return
        path = file.get_path()
        try:
            project = ProjectManager.load(path)
        except (OSError, ValueError) as e:
            win = self._get_win()
            if win:
                win._show_error(f'Cannot open project:\n{path}\n\n{e}')
            return
        self._set_project(project, path)

    def on_close_project(self, action, param):
        win = self._get_win()
        if win is not None and win.is_recording():
            dialog = Gtk.AlertDialog(
                message='Cannot close project',
                detail='Stop recording before closing the project.',
            )
            dialog.set_buttons(['OK'])
            dialog.choose(win, None, None, None)
            return
        if self.project_dirty:
            if win:
                confirm = Gtk.AlertDialog(
                    message='Save changes before closing?',
                    detail='Project has unsaved changes.',
                )
                confirm.set_buttons(['Cancel', 'Discard', 'Save'])
                confirm.set_cancel_button(0)
                confirm.set_default_button(2)
                confirm.choose(win, None, self._on_close_confirm)
            else:
                self._clear_project()
        else:
            self._clear_project()

    def _on_close_confirm(self, dialog, result):
        try:
            btn = dialog.choose_finish(result)
            if btn == 2:  # Save
                # _clear_project runs only after the save has actually
                # completed (the file dialog is asynchronous).
                self.save_project(on_done=self._clear_project)
            elif btn == 1:  # Discard
                self._clear_project()
        except GLib.Error:
            pass

    def on_save_project(self, action, param):
        self.save_project()

    def save_project(self, on_done: Callable[[], None] | None = None):
        """Save the current project; opens a Save As dialog when it has no
        path yet. on_done is called after a successful save — if the user
        cancels the file dialog it is never called."""
        if not self.current_project:
            return
        if self.current_path:
            self._do_save(self.current_path, on_done)
            return
        win = self._get_win()
        if not win:
            return
        dialog = Gtk.FileDialog()
        dialog.set_title('Save Project')
        dialog.set_initial_name(
            f'{self.current_project.name.lower().replace(" ", "_")}.yaml'
            if self.current_project else 'project.yaml',
        )
        ff = Gtk.FileFilter()
        ff.set_name('YAML files (*.yaml)')
        ff.add_pattern('*.yaml')
        dialog.set_default_filter(ff)
        dialog.save(win, None, self._on_save_file, on_done)

    def _on_save_file(self, dialog, result, on_done=None):
        try:
            file = dialog.save_finish(result)
            if not file:
                return
            path = file.get_path()
            self._do_save(path, on_done)
        except GLib.Error:
            pass  # user cancelled the dialog

    def _do_save(self, path: str, on_done: Callable[[], None] | None = None):
        if not self.current_project:
            return
        try:
            ProjectManager.save(self.current_project, path)
        except OSError as e:
            win = self._get_win()
            if win:
                win._show_error(f'Cannot save project:\n{e}')
            return
        self.current_path = path
        self.project_dirty = False
        win = self._get_win()
        if win:
            win.project_path = path
            win.project_dirty = False
            win._update_title()
        if on_done:
            on_done()

    def on_settings(self, action, param):
        win = self._get_win()
        if win:
            win._on_settings()

    def on_about(self, action, param):
        win = self._get_win()
        if win:
            AboutDialog.show(win)


def main():
    app = Application()
    return app.run(sys.argv)


if __name__ == '__main__':
    main()

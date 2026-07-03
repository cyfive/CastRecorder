import sys

import gi
gi.require_version('Gtk', '4.0')

from gi.repository import Gio, GLib, Gtk

from .dialogs.about_dialog import AboutDialog
from .window import MainWindow


class Application(Gtk.Application):
    def __init__(self):
        super().__init__(
            application_id='com.podcastrecorder.app',
            flags=Gio.ApplicationFlags.FLAGS_NONE,
        )

    def do_startup(self):
        Gtk.Application.do_startup(self)

        new_project = Gio.SimpleAction.new('new-project', None)
        new_project.connect('activate', self.on_new_project)
        self.add_action(new_project)

        open_project = Gio.SimpleAction.new('open-project', None)
        open_project.connect('activate', self.on_open_project)
        self.add_action(open_project)

        close_project = Gio.SimpleAction.new('close-project', None)
        close_project.connect('activate', self.on_close_project)
        self.add_action(close_project)

        save_project = Gio.SimpleAction.new('save-project', None)
        save_project.connect('activate', self.on_save_project)
        self.add_action(save_project)

        about = Gio.SimpleAction.new('about', None)
        about.connect('activate', self.on_about)
        self.add_action(about)

        self.set_accels_for_action('app.new-project', ['<Control>n'])
        self.set_accels_for_action('app.open-project', ['<Control>o'])
        self.set_accels_for_action('app.close-project', ['<Control>w'])
        self.set_accels_for_action('app.save-project', ['<Control>s'])
        self.set_accels_for_action('app.quit', ['<Control>q'])

    def do_activate(self):
        win = self.props.active_window
        if not win:
            win = MainWindow(application=self)
        win.present()

    def on_new_project(self, action, param):
        win = self.get_active_window()
        if not win:
            return
        self._not_implemented(win)

    def on_open_project(self, action, param):
        win = self.get_active_window()
        if not win:
            return
        self._not_implemented(win)

    def on_close_project(self, action, param):
        win = self.get_active_window()
        if not win:
            return
        self._not_implemented(win)

    def on_save_project(self, action, param):
        win = self.get_active_window()
        if not win:
            return
        self._not_implemented(win)

    def on_about(self, action, param):
        win = self.get_active_window()
        if not win:
            return
        AboutDialog.show(win)

    def _not_implemented(self, parent):
        dialog = Gtk.AlertDialog(
            message='Not implemented yet',
            detail='This feature will be available in a future phase.',
        )
        dialog.show(parent)


def main():
    app = Application()
    return app.run(sys.argv)


if __name__ == '__main__':
    main()

import gi
gi.require_version('Gtk', '4.0')

from gi.repository import Gio, GLib, Gtk


class MainWindow(Gtk.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.set_title('Podcast Recorder')
        self.set_default_size(800, 600)

        self._build_menu()
        self._build_header()
        self._build_content()
        self._build_actionbar()

    def _build_menu(self):
        menu = Gio.Menu()

        project_section = Gio.Menu()
        project_section.append('_New Project', 'app.new-project')
        project_section.append('_Open Project', 'app.open-project')
        project_section.append('_Close Project', 'app.close-project')
        project_section.append('_Save Project', 'app.save-project')
        menu.append_section(None, project_section)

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

        add_btn = Gtk.Button.new_from_icon_name('list-add-symbolic')
        add_btn.set_tooltip_text('Add source')
        header.pack_end(add_btn)

    def _build_content(self):
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.set_child(vbox)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        vbox.append(scrolled)

        placeholder = Gtk.Label(label='No project open.\nCreate or open a project to start recording.')
        placeholder.set_halign(Gtk.Align.CENTER)
        placeholder.set_valign(Gtk.Align.CENTER)
        placeholder.set_opacity(0.5)
        scrolled.set_child(placeholder)

    def _build_actionbar(self):
        vbox = self.get_child()
        actionbar = Gtk.ActionBar()
        vbox.append(actionbar)

        record_btn = Gtk.Button(label='Record')
        record_btn.set_icon_name('media-record-symbolic')
        record_btn.add_css_class('suggested-action')

        pause_btn = Gtk.Button(label='Pause')
        pause_btn.set_icon_name('media-playback-pause-symbolic')
        pause_btn.set_sensitive(False)

        actionbar.pack_start(record_btn)
        actionbar.pack_start(pause_btn)

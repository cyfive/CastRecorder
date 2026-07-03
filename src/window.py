import gi
gi.require_version('Gtk', '4.0')

from gi.repository import Gio, GLib, Gtk

from .dialogs.add_source_dialog import AddSourceDialog
from .models import Project, ChannelStrip
from .widgets.channel_box import ChannelBox


class MainWindow(Gtk.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.project: Project | None = None
        self.project_path: str | None = None
        self.project_dirty: bool = False

        self.set_title('Podcast Recorder')
        self.set_default_size(800, 600)

        self._build_menu()
        self._build_header()
        self._build_layout()
        self._show_empty_state()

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

        record_btn = Gtk.Button(label='Record')
        record_btn.set_icon_name('media-record-symbolic')
        record_btn.add_css_class('suggested-action')

        pause_btn = Gtk.Button(label='Pause')
        pause_btn.set_icon_name('media-playback-pause-symbolic')
        pause_btn.set_sensitive(False)

        self._actionbar.pack_start(record_btn)
        self._actionbar.pack_start(pause_btn)

    def _show_empty_state(self):
        placeholder = Gtk.Label(
            label='No project open.\nCreate or open a project to start recording.',
        )
        placeholder.set_halign(Gtk.Align.CENTER)
        placeholder.set_valign(Gtk.Align.CENTER)
        placeholder.set_opacity(0.5)
        self._scrolled.set_child(placeholder)

    def _show_project_content(self):
        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=6,
        )
        box.set_margin_start(12)
        box.set_margin_end(12)
        box.set_margin_top(12)
        box.set_margin_bottom(24)

        for source in self.project.sources:
            channel = ChannelBox(source=source)
            box.append(channel)

        self._scrolled.set_child(box)

    def _on_add_source(self, button):
        if self.project is None:
            return
        AddSourceDialog(self, on_added=self._on_source_added).present()

    def _on_source_added(self, source: ChannelStrip):
        self.project.sources.append(source)
        self.project_dirty = True
        app = self.get_application()
        if app:
            app.project_dirty = True
        self._show_project_content()

    def set_project(self, project: Project, path: str | None = None):
        self.project = project
        self.project_path = path
        self.project_dirty = False
        self._update_title()
        self._show_project_content()

    def clear_project(self):
        self.project = None
        self.project_path = None
        self.project_dirty = False
        self.set_title('Podcast Recorder')
        self._show_empty_state()

    def _update_title(self):
        if self.project and self.project.name:
            self.set_title(f'{self.project.name} — Podcast Recorder')
        else:
            self.set_title('Podcast Recorder')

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

from gi.repository import GLib, Gtk

from ..models import Project


class NewProjectDialog(Gtk.Window):
    def __init__(self, parent, on_created=None):
        super().__init__(
            transient_for=parent,
            modal=True,
            title='New Project',
            default_width=450,
            resizable=False,
        )
        self._on_created = on_created
        self._build_ui()

    def _build_ui(self):
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        vbox.set_margin_start(24)
        vbox.set_margin_end(24)
        vbox.set_margin_top(24)
        vbox.set_margin_bottom(24)
        self.set_child(vbox)

        name_label = Gtk.Label(label='Project name')
        name_label.set_halign(Gtk.Align.START)
        vbox.append(name_label)

        self.name_entry = Gtk.Entry()
        self.name_entry.set_placeholder_text('My Podcast')
        vbox.append(self.name_entry)

        dir_label = Gtk.Label(label='Output directory')
        dir_label.set_halign(Gtk.Align.START)
        dir_label.set_margin_top(12)
        vbox.append(dir_label)

        dir_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.dir_entry = Gtk.Entry()
        self.dir_entry.set_placeholder_text('/home/user/recordings/')
        dir_box.append(self.dir_entry)

        browse_btn = Gtk.Button(label='Browse...')
        browse_btn.connect('clicked', self._on_browse)
        dir_box.append(browse_btn)
        vbox.append(dir_box)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_box.set_halign(Gtk.Align.END)
        btn_box.set_margin_top(24)

        cancel_btn = Gtk.Button(label='Cancel')
        cancel_btn.connect('clicked', lambda b: self.close())
        btn_box.append(cancel_btn)

        create_btn = Gtk.Button(label='Create')
        create_btn.add_css_class('suggested-action')
        create_btn.connect('clicked', self._on_create)
        btn_box.append(create_btn)

        vbox.append(btn_box)

    def _on_browse(self, button):
        dialog = Gtk.FileDialog()
        dialog.set_title('Select output directory')
        dialog.select_folder(self, None, self._on_folder_selected)

    def _on_folder_selected(self, dialog, result):
        try:
            folder = dialog.select_folder_finish(result)
            if folder:
                self.dir_entry.set_text(folder.get_path())
        except GLib.Error:
            pass

    def _on_create(self, button):
        name = self.name_entry.get_text().strip()
        output_dir = self.dir_entry.get_text().strip()
        if not name:
            self.name_entry.grab_focus()
            return
        if not output_dir:
            self.dir_entry.grab_focus()
            return
        project = Project(name=name, output_dir=output_dir)
        if self._on_created:
            self._on_created(project)
        self.close()

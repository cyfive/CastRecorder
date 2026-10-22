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

from __future__ import annotations

import os

import gi
gi.require_version('Gtk', '4.0')

from gi.repository import GLib, Gtk

from ..pipeline import MergeSession


class ExportDialog(Gtk.Window):
    def __init__(self, parent, source_paths: list[str], project_name: str,
                 output_dir: str):
        super().__init__(
            transient_for=parent,
            modal=True,
            title='Export / Merge',
            default_width=450,
            resizable=False,
        )
        self._source_paths = source_paths
        self._output_dir = output_dir
        self._merge: MergeSession | None = None
        self._finished = False
        self._cancelled = False

        self._build_ui(project_name, output_dir)
        self.connect('close-request', self._on_close)

    def _build_ui(self, project_name: str, output_dir: str):
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        vbox.set_margin_start(24)
        vbox.set_margin_end(24)
        vbox.set_margin_top(24)
        vbox.set_margin_bottom(24)
        self.set_child(vbox)

        label = Gtk.Label(label='Merge recorded tracks into a single WAV file.')
        label.set_halign(Gtk.Align.START)
        vbox.append(label)

        source_count = Gtk.Label(label=f'Sources: {len(self._source_paths)} tracks')
        source_count.set_halign(Gtk.Align.START)
        source_count.set_opacity(0.7)
        vbox.append(source_count)

        file_label = Gtk.Label(label='Output file')
        file_label.set_halign(Gtk.Align.START)
        file_label.set_margin_top(12)
        vbox.append(file_label)

        self._file_entry = Gtk.Entry()
        safe_name = project_name.lower().replace(' ', '_') if project_name else 'merged'
        self._file_entry.set_text(f'{safe_name}_merged.wav')
        vbox.append(self._file_entry)

        self._progress_bar = Gtk.ProgressBar()
        self._progress_bar.set_margin_top(16)
        self._progress_bar.set_visible(False)
        vbox.append(self._progress_bar)

        self._status_label = Gtk.Label(label='')
        self._status_label.set_halign(Gtk.Align.CENTER)
        self._status_label.set_opacity(0.7)
        self._status_label.set_visible(False)
        vbox.append(self._status_label)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_box.set_halign(Gtk.Align.END)
        btn_box.set_margin_top(12)

        self._cancel_btn = Gtk.Button(label='Cancel')
        self._cancel_btn.connect('clicked', lambda b: self._on_cancel())
        btn_box.append(self._cancel_btn)

        self._export_btn = Gtk.Button(label='Export')
        self._export_btn.add_css_class('suggested-action')
        self._export_btn.connect('clicked', self._on_export)
        btn_box.append(self._export_btn)

        vbox.append(btn_box)

    def _on_export(self, button):
        name = os.path.basename(self._file_entry.get_text().strip())
        if not name:
            return
        if not name.lower().endswith('.wav'):
            name += '.wav'

        out_dir = self._output_dir or (
            os.path.dirname(self._source_paths[0]) if self._source_paths else '/tmp'
        )
        output_path = os.path.join(out_dir, name)

        if os.path.exists(output_path):
            dialog = Gtk.AlertDialog(
                message=f'Overwrite "{name}"?',
                detail='A file with this name already exists '
                       'in the output directory.',
            )
            dialog.set_buttons(['Cancel', 'Overwrite'])
            dialog.set_cancel_button(0)
            dialog.set_default_button(1)
            dialog.choose(self, None, self._on_overwrite_confirm, output_path)
            return

        self._start_merge(output_path)

    def _on_overwrite_confirm(self, dialog, result, output_path):
        try:
            btn = dialog.choose_finish(result)
        except GLib.Error:
            return
        if btn == 1:
            self._start_merge(output_path)

    def _start_merge(self, output_path: str):
        self._export_btn.set_sensitive(False)
        self._cancel_btn.set_label('Cancel')
        self._progress_bar.set_visible(True)
        self._status_label.set_text('Merging...')
        self._status_label.set_visible(True)

        self._merge = MergeSession(
            source_paths=list(self._source_paths),
            output_path=output_path,
            on_progress=self._on_progress,
            on_finished=self._on_merge_finished,
            on_error=self._on_error,
        )
        self._merge.start()

    def _on_progress(self, pct: float):
        self._progress_bar.set_fraction(pct)
        self._status_label.set_text(f'Merging... {int(pct * 100)}%')

    def _on_merge_finished(self):
        self._finished = True
        self._merge = None
        if not self._cancelled:
            self._status_label.set_text('Merge complete!')
            self._cancel_btn.set_label('Close')

    def _on_error(self, msg: str):
        self._finished = True
        self._merge = None
        self._status_label.set_text(f'Error: {msg}')
        self._cancel_btn.set_label('Close')

    def _on_cancel(self):
        if self._finished:
            self.close()
            return
        self._cancelled = True
        if self._merge:
            self._merge.cancel()
            self._merge = None
        self.close()

    def _on_close(self, window):
        if self._merge:
            self._merge.cancel()
            self._merge = None

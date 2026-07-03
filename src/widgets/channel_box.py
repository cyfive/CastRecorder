import gi
gi.require_version('Gtk', '4.0')

from gi.repository import Gtk

from ..models import ChannelStrip
from .source_row import SourceRow


class ChannelBox(Gtk.Frame):
    def __init__(self, source: ChannelStrip, **kwargs):
        super().__init__(**kwargs)
        self.add_css_class('card')

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        vbox.set_margin_start(12)
        vbox.set_margin_end(12)
        vbox.set_margin_top(8)
        vbox.set_margin_bottom(8)
        self.set_child(vbox)

        self._source_row = SourceRow(source)
        vbox.append(self._source_row)

        self._source = source

    def set_levels(self, left: float, right: float | None = None):
        self._source_row.set_levels(left, right)

import gi
gi.require_version('Gtk', '4.0')

from gi.repository import Gtk


class AboutDialog:
    @staticmethod
    def show(parent):
        about = Gtk.AboutDialog(
            transient_for=parent,
            modal=True,
            program_name='Podcast Recorder',
            version='0.1.0',
            copyright='Stanislav V. Emets',
            website='http://braininside.ru',
            website_label='braininside.ru',
            license_type=Gtk.License.GPL_3_0,
        )
        about.connect('response', lambda d, r: d.close())
        about.present()

"""Plain text GTK fallback when neither zenity nor kdialog is installed."""

import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

mode, body = sys.argv[1:]
question = mode == "question"
dialog = Gtk.MessageDialog(
    message_type={
        "question": Gtk.MessageType.QUESTION,
        "info": Gtk.MessageType.INFO,
        "error": Gtk.MessageType.ERROR,
    }[mode],
    buttons=Gtk.ButtonsType.NONE,
    text="LumenOS",
)
dialog.format_secondary_text(body)
if question:
    dialog.add_button("Отмена", Gtk.ResponseType.CANCEL)
dialog.add_button("Продолжить" if question else "Закрыть", Gtk.ResponseType.OK)
result = dialog.run()
dialog.destroy()
sys.exit(int(question and result != Gtk.ResponseType.OK))

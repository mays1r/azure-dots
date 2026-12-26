"""LumenOS desktop widgets. Each occupies only its own small bottom-layer surface."""

import datetime as dt
import signal
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango
from gi.repository import GtkLayerShell as Layer

import engine

DAYS = (
    "Понедельник",
    "Вторник",
    "Среда",
    "Четверг",
    "Пятница",
    "Суббота",
    "Воскресенье",
)
MONTHS = (
    "января",
    "февраля",
    "марта",
    "апреля",
    "мая",
    "июня",
    "июля",
    "августа",
    "сентября",
    "октября",
    "ноября",
    "декабря",
)
NOTE = engine.HOME / "desk-note.txt"


def label(name, text=""):
    result = Gtk.Label(label=text)
    result.set_name(name)
    return result


def surface(name):
    win = Gtk.Window()
    win.set_name(name)
    win.set_resizable(False)
    win.set_visual(win.get_screen().get_rgba_visual())
    Layer.init_for_window(win)
    Layer.set_namespace(win, name)
    Layer.set_layer(win, Layer.Layer.BOTTOM)
    Layer.set_keyboard_mode(win, Layer.KeyboardMode.NONE)
    Layer.set_exclusive_zone(win, 0)
    Layer.set_anchor(win, Layer.Edge.BOTTOM, True)
    return win


class Editor(Gtk.Window):
    """A regular window so editing never gives keyboard focus to a desktop layer."""

    def __init__(self, text):
        super().__init__(title="Заметка · LumenOS")
        self.set_name("editor")
        self.set_default_size(450, 320)
        self.pending = 0
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        column.set_border_width(20)
        self.add(column)
        title = label("editor-title", "Заметка на рабочем столе")
        title.set_xalign(0)
        column.add(title)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.entry = Gtk.TextView()
        self.entry.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.entry.set_accepts_tab(False)
        self.buffer = self.entry.get_buffer()
        self.buffer.set_text(text)
        self.buffer.set_modified(False)
        self.buffer.place_cursor(self.buffer.get_end_iter())
        self.buffer.connect("changed", self.schedule)
        scroll.add(self.entry)
        column.pack_start(scroll, True, True, 0)
        footer = Gtk.Box(spacing=8)
        self.status = label("status", "Автосохранение включено")
        footer.add(self.status)
        done = Gtk.Button(label="Готово")
        done.connect("clicked", lambda _: self.close())
        footer.pack_end(done, False, False, 0)
        column.add(footer)
        self.connect("delete-event", lambda *_: not self.flush())
        self.connect("key-press-event", self.keypress)
        self.entry.grab_focus()

    def keypress(self, _, event):
        ctrl = event.state & Gdk.ModifierType.CONTROL_MASK
        if event.keyval == Gdk.KEY_Escape or (ctrl and event.keyval == Gdk.KEY_Return):
            self.close()
            return True
        return False

    def schedule(self, _):
        if self.pending:
            GLib.source_remove(self.pending)
        self.pending = GLib.timeout_add(420, self.save)
        self.status.set_text("Сохраняю…")

    def save(self):
        self.pending = 0
        text = self.buffer.get_text(*self.buffer.get_bounds(), True)
        try:
            engine.atomic(NOTE, text)
        except OSError:
            self.status.set_text("Ошибка записи. Попробуй ещё раз.")
        else:
            self.buffer.set_modified(False)
            self.status.set_text("Сохранено")
        return False

    def flush(self):
        if self.pending:
            GLib.source_remove(self.pending)
            self.pending = 0
        if self.buffer.get_modified():
            self.save()
        return not self.buffer.get_modified()


class Desktop:
    def __init__(self):
        self.editor = None
        self.clock = surface("lumen-clock")
        self.note = surface("lumen-note")
        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.clock.get_screen(), self.css, 600)
        self.clock_button = Gtk.Button()
        self.clock_button.connect("clicked", self.open_calendar)
        self.clock.add(self.clock_button)
        self.face = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.clock_button.add(self.face)
        self.digits = label("digits")
        self.face.add(self.digits)
        self.date = label("date")
        self.face.add(self.date)

        edit = Gtk.Button()
        edit.set_tooltip_text("Редактировать заметку")
        edit.connect("clicked", self.edit)
        self.note.add(edit)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        bar = Gtk.Box()
        bar.add(label("caption", "ЗАМЕТКА"))
        bar.pack_end(label("pencil", "󰏫"), False, False, 0)
        body.add(bar)
        self.preview = label("preview")
        self.preview.set_xalign(0)
        self.preview.set_yalign(0)
        self.preview.set_line_wrap(True)
        self.preview.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.preview.set_ellipsize(Pango.EllipsizeMode.END)
        self.preview.set_lines(3)
        self.preview.set_width_chars(29)
        self.preview.set_max_width_chars(29)
        body.add(self.preview)
        edit.add(body)
        self.note_text = ""
        self.read_note()
        self.monitor = Gio.File.new_for_path(str(engine.HOME)).monitor_directory(
            Gio.FileMonitorFlags.WATCH_MOVES, None
        )
        self.monitor.connect("changed", self.changed)
        self.clock_button.show_all()
        edit.show_all()
        self.display = self.clock.get_display()
        self.apply()
        self.tick()
        self.clock.get_screen().connect("size-changed", lambda *_: self.apply())
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, self.stop)

    def changed(self, _watch, file, other, _event):
        name = (other or file).get_basename()
        if name == "profile.json":
            self.apply()
        elif name == NOTE.name:
            self.read_note()

    def apply(self):
        self.p = p = engine.read()
        monitor = self.display.get_monitor(0)
        if self.clock.get_window():
            monitor = (
                self.display.get_monitor_at_window(self.clock.get_window()) or monitor
            )
        width, height = (1280, 720)
        if monitor:
            geometry = monitor.get_geometry()
            width, height = geometry.width, geometry.height
        size = int(max(64, min(116, height * 0.123, width * 0.078)))
        css = Path(__file__).with_name("desk_style.css").read_text()
        self.css.load_from_data(
            css.replace("@ACCENT@", p["accent"]).replace("@SIZE@", str(size)).encode()
        )
        self.clock_button.set_tooltip_text(
            "Календарь" if p["nimb"] else "Настройки LumenOS"
        )
        self.render_clock()
        left = p["desk_side"] == "left"
        for text in (self.digits, self.date):
            text.set_xalign(0 if left else 1)
        x, y = max(28, round(width * 0.052)), max(21, round(height * 0.055))
        self.place(self.clock, p["desk_clock"], left, x, y)
        extra_x, extra_y = 0, 0
        if p["desk_clock"]:
            clock = self.clock_button.get_preferred_size()[1]
            note = self.note.get_child().get_preferred_size()[1]
            if clock.width + note.width + x * 2 + 110 > width:
                extra_y = clock.height + 18
            else:
                extra_x = clock.width + 38
                extra_y = max(0, (clock.height - note.height) // 2)
        self.place(self.note, p["desk_note"], left, x + extra_x, y + extra_y)

    @staticmethod
    def place(win, enabled, left, x, y):
        for edge, active in ((Layer.Edge.LEFT, left), (Layer.Edge.RIGHT, not left)):
            Layer.set_anchor(win, edge, active)
            Layer.set_margin(win, edge, x if active else 0)
        Layer.set_margin(win, Layer.Edge.BOTTOM, y)
        win.set_visible(enabled)

    def render_clock(self):
        now = dt.datetime.now()
        hour = now.strftime("%H" if self.p["clock24"] else "%I")
        suffix = ""
        if not self.p["clock24"]:
            meridiem = "AM" if now.hour < 12 else "PM"
            suffix = (
                f' <span size="16pt" weight="500" letter_spacing="0">{meridiem}</span>'
            )
        self.digits.set_markup(
            f'{hour}<span foreground="{self.p["accent"]}">:</span>{now:%M}{suffix}'
        )
        self.date.set_text(f"{DAYS[now.weekday()]}, {now.day} {MONTHS[now.month - 1]}")

    def tick(self):
        now = dt.datetime.now()
        self.render_clock()
        GLib.timeout_add(60000 - now.second * 1000 - now.microsecond // 1000, self.tick)
        return False

    def open_calendar(self, _):
        if self.p["nimb"]:
            engine.atomic(engine.HOME / "nimb-toggle", "calendar")
        else:
            GLib.spawn_async([str(engine.ROOT / "azure"), "settings"])

    def read_note(self):
        try:
            self.note_text = NOTE.read_text()
        except FileNotFoundError:
            self.note_text = ""
        except (OSError, UnicodeError):
            self.preview.set_text("Ошибка чтения заметки")
            self.note.set_sensitive(False)
            return
        self.note.set_sensitive(True)
        lines = self.note_text.strip().splitlines()
        preview = "\n".join(lines[:3])
        if len(lines) > 3:
            preview += "…"
        self.preview.set_text(preview or "Нажми, чтобы записать мысль")

    def edit(self, _):
        if not self.editor:
            self.editor = Editor(self.note_text)
            self.editor.connect("destroy", self.close_editor)
            self.editor.show_all()
        self.editor.present()

    def close_editor(self, _):
        self.editor = None
        self.read_note()

    def stop(self):
        if self.editor:
            self.editor.flush()
        self.monitor.cancel()
        Gtk.main_quit()
        return False


if __name__ == "__main__":
    GLib.set_prgname("lumen-note-editor")
    GLib.set_application_name("LumenOS")
    desktop = Desktop()
    Gtk.main()

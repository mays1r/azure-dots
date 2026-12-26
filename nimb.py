"""Нимб — a non-focus-stealing layer-shell island for LumenOS."""

import datetime as dt
import fcntl
import json
import re
import shutil
import sys
import time
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gio, GLib, Gtk, Pango
from gi.repository import GtkLayerShell as Layer

import nimb_model as model
from nimb_media import Players, load_cover, prop, track_info

ROOT = Path(__file__).resolve().parent
PAGES = {
    "music": ("Музыка", "󰎆"),
    "focus": ("Фокус", "󰔛"),
    "calendar": ("Календарь", "󰃭"),
    "system": ("Система", "󰓅"),
}


def box(vertical=False, gap=8, name=""):
    widget = Gtk.Box(spacing=gap)
    if vertical:
        widget.set_orientation(Gtk.Orientation.VERTICAL)
    if name:
        widget.set_name(name)
    return widget


def label(text="", name="", limit=0):
    widget = Gtk.Label(label=text)
    if name:
        widget.set_name(name)
    if limit:
        widget.set_max_width_chars(limit)
        widget.set_ellipsize(Pango.EllipsizeMode.END)
    return widget


def button(text, action, tip="", name=""):
    widget = Gtk.Button(label=text)
    widget.connect("clicked", lambda _: action())
    if tip:
        widget.set_tooltip_text(tip)
        widget.get_accessible().set_name(tip)
    if name:
        widget.set_name(name)
    return widget


class Nimb:
    def __init__(self, home, profile):
        self.home = home
        self.profile = {}
        self.seen = {}
        self.today = self.month = dt.date.today()
        self.focus = model.Focus()
        self.cpu = None
        self.art = self.requested = self.song = ""
        self.osd = self.focus_source = self.stats_source = 0

        self.win = Gtk.Window()
        self.win.set_resizable(False)
        self.win.set_visual(self.win.get_screen().get_rgba_visual())
        self.win.set_name("nimb")
        Layer.init_for_window(self.win)
        Layer.set_namespace(self.win, "azure-nimb")
        Layer.set_layer(self.win, Layer.Layer.TOP)
        Layer.set_keyboard_mode(self.win, Layer.KeyboardMode.NONE)
        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.win.get_screen(), self.css, 600)
        self.win.connect("destroy", lambda *_: Gtk.main_quit())

        self.pill = box(True, 0, "pill")
        self.win.add(self.pill)
        self.head = Gtk.Button()
        self.head.set_name("head")
        self.head.set_tooltip_text(
            "Щелчок — виджеты  ·  Правая кнопка — быстрые настройки"
        )
        self.head.connect("clicked", lambda _: self.toggle())
        self.head.connect("button-press-event", self.head_press)
        self.line = box(gap=10)
        self.line.set_halign(Gtk.Align.CENTER)
        self.head.add(self.line)
        self.pill.add(self.head)
        self.mark = label("", "mark")
        self.title = label("", "title", 28)
        self.meter = Gtk.ProgressBar()
        self.meter.set_name("meter")
        self.meter.set_no_show_all(True)
        self.meter.set_valign(Gtk.Align.CENTER)
        self.clock = label("", "clock")
        self.clock.set_valign(Gtk.Align.CENTER)
        for widget in (self.mark, self.title, self.meter, self.clock):
            self.line.add(widget)

        self.drawer = Gtk.Revealer()
        self.drawer.set_no_show_all(True)
        self.drawer.connect("notify::child-revealed", self.finish)
        self.pill.add(self.drawer)
        body = box(True, 10, "body")
        body.set_size_request(330, -1)
        self.drawer.add(body)

        tabs = box(gap=2, name="tabs")
        tabs.set_homogeneous(True)
        body.add(tabs)
        self.stack = Gtk.Stack()
        self.stack.set_vhomogeneous(False)
        self.stack.set_interpolate_size(True)
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        body.add(self.stack)
        self.tabs = {}
        for key, (title, _) in PAGES.items():
            tab = button(title, lambda k=key: self.select(k))
            self.tabs[key] = tab
            tabs.add(tab)
            self.stack.add_named(getattr(self, "make_" + key)(), key)

        actions = box(gap=4)
        mute = button("󰝟", self.mute, "Включить или выключить звук", "icon")
        mute.set_sensitive(bool(shutil.which("wpctl")))
        actions.add(mute)
        quick = button("Быстрые настройки", lambda: self.launch("quick"))
        actions.pack_start(quick, True, True, 0)
        actions.add(
            button("󰒓", lambda: self.launch("settings"), "Настройки LumenOS", "icon")
        )
        body.add(actions)
        body.show_all()
        self.pill.show_all()
        self.apply(profile)
        self.win.show()
        self.players = Players(self.show_player)
        self.tick()
        self.monitor = Gio.File.new_for_path(str(home)).monitor_directory(
            Gio.FileMonitorFlags.WATCH_MOVES, None
        )
        self.monitor.connect("changed", self.change)

    def apply(self, p):
        old = self.profile
        self.profile = p
        accent = p.get("accent", "")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(accent)):
            accent = "#a8dcff"
        css = (ROOT / "nimb_style.css").read_text().replace("@ACCENT@", accent)
        self.css.load_from_data(css.encode())
        compact = p.get("nimb_compact", False)
        # Reserve only the collapsed strip. Switching widgets must never re-tile windows.
        Layer.set_exclusive_zone(self.win, 33 if compact else 40)
        self.head.set_name("compact" if compact else "head")
        self.line.set_spacing(7 if compact else 11)
        self.clock.set_visible(p.get("nimb_clock", True))
        speed = 100 / p.get("animation_speed", 100) if p.get("animations", True) else 0
        self.drawer.set_transition_duration(round(190 * speed))
        self.stack.set_transition_duration(round(150 * speed))
        bottom = p.get("nimb_edge") == "bottom"
        if not old or old.get("nimb_edge") != p.get("nimb_edge"):
            self.pill.reorder_child(self.head, 1 if bottom else 0)
            for edge, active in [
                (Layer.Edge.TOP, not bottom),
                (Layer.Edge.BOTTOM, bottom),
            ]:
                Layer.set_anchor(self.win, edge, active)
                Layer.set_margin(self.win, edge, 8 if active else 0)
            self.drawer.set_transition_type(
                Gtk.RevealerTransitionType.SLIDE_UP
                if bottom
                else Gtk.RevealerTransitionType.SLIDE_DOWN
            )
        choice = p.get("nimb_widget", "music")
        if not old or choice != old.get("nimb_widget"):
            self.select(choice if choice in PAGES else "music")
        self.header()

    def change(self, _monitor, file, other, _event):
        # Depending on the backend an atomic replacement can emit multiple events.
        path = self.home / (other or file).get_basename()
        if path.name not in ("profile.json", "feedback", "nimb-toggle"):
            return
        try:
            stat = path.stat()
            stamp = (stat.st_ino, stat.st_mtime_ns)
            if self.seen.get(path.name) == stamp:
                return
            if path.name == "profile.json":
                p = json.loads(path.read_text())
                if not p.get("nimb"):
                    Gtk.main_quit()
                    return
                self.apply(p)
            elif path.name == "feedback":
                self.feedback(path.read_text())
            else:
                target = path.read_text().strip()
                if target in PAGES and target != self.stack.get_visible_child_name():
                    self.select(target)
                    if not self.drawer.get_reveal_child():
                        self.toggle()
                else:
                    self.toggle()
            self.seen[path.name] = stamp
        except (OSError, ValueError):
            # A simultaneous profile save can replace an event's destination.
            pass

    def header(self):
        now = dt.datetime.now()
        meridiem = "AM" if now.hour < 12 else "PM"
        self.clock.set_text(
            now.strftime("%H:%M")
            if self.profile.get("clock24", True)
            else f"{now:%I:%M} {meridiem}"
        )
        if self.osd:
            return
        key = self.stack.get_visible_child_name()
        if self.focus.deadline is not None:
            key = "focus"
        self.mark.set_text(PAGES[key][1])
        if key == "focus":
            text = "Фокус   " + self.focus.text
        elif key == "music" and self.song:
            text = self.song
        elif key == "system":
            ram = model.memory_load()
            text = "Память   " + (f"{ram:.0%}" if ram is not None else "—")
        else:
            text = model.short_date(now.date())
        self.title.set_max_width_chars(14 if self.profile.get("nimb_compact") else 30)
        self.title.set_text(text)

    def tick(self):
        now = dt.datetime.now()
        if now.date() != self.today:
            self.today = self.month = now.date()
            self.calendar()
        self.header()
        GLib.timeout_add(60000 - now.second * 1000 - now.microsecond // 1000, self.tick)
        return False

    def feedback(self, text):
        text = text.strip()
        if not text:
            return
        if self.osd:
            GLib.source_remove(self.osd)
        self.title.set_max_width_chars(30)
        icons = {"Звук": "󰕾", "Микрофон": "󰍬", "Яркость": "󰃟"}
        kind, *rest = text.split()
        level = re.fullmatch(r"(\d{1,3})%", "".join(rest)) if kind in icons else None
        self.meter.set_visible(bool(level))
        if level:
            self.meter.set_fraction(min(1, int(level[1]) / 100))
        self.mark.set_text(icons.get(kind, "󰔛"))
        self.title.set_text(text)
        self.osd = GLib.timeout_add(1800, self.clear_feedback)

    def clear_feedback(self):
        self.osd = 0
        self.meter.hide()
        self.header()
        return False

    def head_press(self, _, event):
        if event.button == 3:
            self.launch("quick")
            return True
        return False

    def toggle(self):
        opening = not self.drawer.get_reveal_child()
        self.drawer.show()
        self.drawer.set_reveal_child(opening)
        if not opening and not self.drawer.get_child_revealed():
            self.drawer.hide()
        self.update_visible()

    def finish(self, revealer, _prop):
        if not revealer.get_reveal_child():
            revealer.hide()

    def select(self, key):
        self.stack.set_visible_child_name(key)
        for name, tab in self.tabs.items():
            tab.set_name("active" if key == name else "tab")
        self.header()
        self.update_visible()

    def update_visible(self):
        key = (
            self.stack.get_visible_child_name()
            if self.drawer.get_reveal_child()
            else None
        )
        if key == "music" and self.art != self.requested:
            self.requested = self.art
            load_cover(self.art, self.show_cover)
        if key == "system" and not self.stats_source:
            self.refresh_stats()
            self.stats_source = GLib.timeout_add_seconds(2, self.refresh_stats)
        elif key != "system" and self.stats_source:
            GLib.source_remove(self.stats_source)
            self.stats_source = 0
            self.cpu = None

    def spawn(self, *args):
        try:
            GLib.spawn_async(list(args), flags=GLib.SpawnFlags.SEARCH_PATH)
        except GLib.Error:
            self.feedback("Не удалось запустить " + Path(args[0]).name)

    def launch(self, action):
        if self.drawer.get_reveal_child():
            self.toggle()
        self.spawn(str(ROOT / "azure"), action)

    def mute(self):
        self.spawn(
            str(ROOT / "azure"),
            "feedback",
            "wpctl",
            "set-mute",
            "@DEFAULT_AUDIO_SINK@",
            "toggle",
        )

    def make_music(self):
        widget = box(True, 10, "card")
        info = box(gap=14)
        self.cover = Gtk.Image()
        self.cover.set_size_request(56, 56)
        self.cover.set_from_icon_name("audio-x-generic-symbolic", Gtk.IconSize.DIALOG)
        info.add(self.cover)
        captions = box(True, 4)
        captions.set_valign(Gtk.Align.CENTER)
        info.pack_start(captions, True, True, 0)
        self.track = label("Нет активного плеера", "track", 24)
        self.artist = label("Включи трек в плеере", "hint", 28)
        for caption in (self.track, self.artist):
            caption.set_xalign(0)
            captions.add(caption)
        widget.add(info)
        controls = box(gap=14)
        controls.set_halign(Gtk.Align.CENTER)
        widget.add(controls)
        self.controls = {}
        for icon, action, tip in (
            ("󰒮", "Previous", "Предыдущий трек"),
            ("󰐊", "PlayPause", "Воспроизвести или поставить на паузу"),
            ("󰒭", "Next", "Следующий трек"),
        ):
            control = button(
                icon, lambda a=action: self.players.control(a), tip, "icon"
            )
            control.set_sensitive(False)
            self.controls[action] = control
            controls.add(control)
        return widget

    def show_player(self, proxy):
        playing = prop(proxy, "PlaybackStatus") == "Playing"
        title, artist, art = track_info(proxy)
        self.song = "  ·  ".join(filter(None, (title, artist))) if proxy else ""
        self.track.set_text(title if proxy else "Нет активного плеера")
        self.artist.set_text(
            (artist or ("Играет" if playing else "Пауза"))
            if proxy
            else "Включи трек в плеере"
        )
        if art != self.art:
            self.cover.set_from_icon_name(
                "audio-x-generic-symbolic", Gtk.IconSize.DIALOG
            )
            self.art, self.requested = art, ""
        self.controls["PlayPause"].set_label("󰏤" if playing else "󰐊")
        for action, capability in (
            ("PlayPause", "CanPause" if playing else "CanPlay"),
            ("Previous", "CanGoPrevious"),
            ("Next", "CanGoNext"),
        ):
            self.controls[action].set_sensitive(
                proxy is not None
                and prop(proxy, "CanControl", True)
                and prop(proxy, capability, True)
            )
        self.header()
        self.update_visible()

    def show_cover(self, uri, image):
        if uri == self.art:
            self.cover.set_from_pixbuf(image)

    def make_focus(self):
        widget = box(True, 10, "card")
        self.remaining = label(self.focus.text, "remaining")
        self.progress = Gtk.ProgressBar()
        widget.add(self.remaining)
        widget.add(self.progress)
        presets = box(gap=3)
        presets.set_homogeneous(True)
        self.presets = {}
        for minutes in (5, 15, 25, 45):
            preset = button(f"{minutes} мин", lambda m=minutes: self.reset_focus(m))
            self.presets[minutes] = preset
            presets.add(preset)
        self.mark_preset()
        widget.add(presets)
        commands = box(gap=8)
        commands.set_homogeneous(True)
        self.timer = button("Начать", self.toggle_focus, name="primary")
        commands.add(self.timer)
        commands.add(button("Сбросить", self.reset_focus))
        widget.add(commands)
        return widget

    def toggle_focus(self):
        self.focus.toggle(time.monotonic())
        self.sync_focus()

    def reset_focus(self, minutes=None):
        self.focus.reset(minutes)
        self.mark_preset()
        self.sync_focus()

    def mark_preset(self):
        for minutes, preset in self.presets.items():
            preset.set_name(
                "active" if minutes * 60 == self.focus.duration else "preset"
            )

    def sync_focus(self):
        if self.focus_source:
            GLib.source_remove(self.focus_source)
            self.focus_source = 0
        if self.update_focus():
            self.focus_source = GLib.timeout_add(1000, self.update_focus)

    def update_focus(self):
        timer = self.focus
        if timer.update(time.monotonic()):
            self.focus_source = 0
            self.feedback("Время вышло")
            if shutil.which("notify-send"):
                self.spawn("notify-send", "Нимб · Фокус", "Время вышло")
        self.remaining.set_text(timer.text)
        self.progress.set_fraction(1 - timer.remaining / timer.duration)
        running = timer.deadline is not None
        paused = 0 < timer.remaining < timer.duration
        self.timer.set_label(
            "Пауза" if running else "Продолжить" if paused else "Начать"
        )
        self.header()
        return running

    def make_calendar(self):
        widget = box(True, 6, "card")
        actions = box(gap=4)
        actions.add(button("‹", lambda: self.calendar(-1), "Предыдущий месяц"))
        self.month_name = button("", lambda: self.calendar(0), "Сегодня")
        actions.pack_start(self.month_name, True, True, 0)
        actions.add(button("›", lambda: self.calendar(1), "Следующий месяц"))
        widget.add(actions)
        grid = Gtk.Grid(column_homogeneous=True, row_spacing=2, column_spacing=4)
        for index, name in enumerate(model.WEEKDAYS):
            grid.attach(label(name, "weekday"), index, 0, 1, 1)
        self.days = []
        for i in range(42):
            day = label()
            day.set_no_show_all(True)
            grid.attach(day, i % 7, 1 + i // 7, 1, 1)
            self.days.append(day)
        widget.add(grid)
        self.calendar()
        return widget

    def calendar(self, delta=0):
        self.month = model.shift_month(self.month, delta) if delta else self.today
        self.month_name.set_label(
            f"{model.MONTHS[self.month.month - 1]}   {self.month.year}"
        )
        same = self.month.replace(day=1) == self.today.replace(day=1)
        for day, number in zip(self.days, model.month_days(self.month)):
            day.set_visible(bool(number))
            day.set_name("today" if same and number == self.today.day else "date")
            day.set_text(str(number or ""))

    def make_system(self):
        widget = box(True, 9, "card")
        self.stats = []
        for heading in ("Процессор", "Оперативная память", "Заряд батареи"):
            row = box()
            row.add(label(heading))
            value = label("—", "value")
            row.pack_end(value, False, False, 0)
            widget.add(row)
            bar = Gtk.ProgressBar()
            widget.add(bar)
            self.stats.append((value, bar))
        return widget

    def refresh_stats(self):
        now = model.cpu_times()
        loads = model.cpu_load(self.cpu, now), model.memory_load(), model.battery()
        self.cpu = now
        for (value, bar), load in zip(self.stats, loads):
            value.set_text("—" if load is None else f"{load:.0%}")
            bar.set_fraction(load or 0)
        self.header()
        return True


def main(home):
    with (home / "nimb.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        profile = json.loads((home / "profile.json").read_text())
        if profile.get("nimb"):
            capsule = Nimb(home, profile)
            Gtk.main()
            capsule.monitor.cancel()


if __name__ == "__main__":
    main(Path(sys.argv[1]))

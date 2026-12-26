"""Native start menu for niri. Resolve application metadata and actions with GIO."""

import fcntl
import json
import os
import subprocess as sp
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango

import engine as e
import menu_model as model


def button(text, callback, hint="", name=""):
    item = Gtk.Button(label=text)
    item.set_name(name)
    if hint:
        item.set_tooltip_text(hint)
    item.connect("clicked", callback)
    return item


def label(text, name):
    widget = Gtk.Label(label=text, xalign=0)
    widget.set_name(name)
    return widget


def column(gap):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=gap)


def available_apps():
    apps = {app.key: app for app in model.builtins()}
    desktop = {}
    for info in Gio.AppInfo.get_all():
        key = info.get_id()
        if (
            not key
            or not info.should_show()
            or key in ("azure-settings.desktop", "lumen-terminal.desktop")
        ):
            continue
        keywords = info.get_keywords() if isinstance(info, Gio.DesktopAppInfo) else []
        terms = " ".join(
            [
                info.get_executable() or "",
                info.get_description() or "",
                *(keywords or []),
            ]
        )
        icon = info.get_icon()
        apps[key] = model.App(
            key, info.get_display_name(), icon.to_string() if icon else "", terms
        )
        desktop[key] = info
    return apps, desktop


def opened_windows():
    wins = {}
    for win in json.loads(e.msg("-j", "windows")):
        app_id = win["app_id"] or ""
        if app_id == "lumen-start":
            continue
        key = f"!{win['id']}"
        app = (
            Gio.DesktopAppInfo.new(app_id + ".desktop")
            if app_id and "/" not in app_id
            else None
        )
        icon = app.get_icon() if app else None
        wins[key] = model.App(
            key,
            win["title"] or app_id or "Окно",
            icon.to_string() if icon else app_id,
            app_id,
            ("niri", "msg", "action", "focus-window", "--id", str(win["id"])),
        )
    return wins


class Start(Gtk.Window):
    def __init__(self):
        super().__init__(title="Пуск · LumenOS")
        self.set_name("start")
        self.set_visual(self.get_screen().get_rgba_visual())
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.NORMAL)
        self.set_position(Gtk.WindowPosition.CENTER)
        monitor = (
            self.get_display().get_primary_monitor()
            or self.get_display().get_monitor(0)
        )
        area = monitor.get_geometry()
        self.width = min(526, max(area.width - 50, 318))
        self.columns = 4 if self.width >= 460 else 3
        self.set_default_size(self.width, min(584, max(300, area.height - 160)))
        self.pins_path = e.HOME / "favorites.json"
        self.pins = model.load_pins(self.pins_path)
        self.apps, self.desktop = available_apps()
        self.mode = "pinned" if any(key in self.apps for key in self.pins) else "all"
        self.current = []
        self.theme = Gtk.IconTheme.get_default()
        if any(
            (Path(root) / "icons/Papirus-Dark/index.theme").is_file()
            for root in GLib.get_system_data_dirs()
        ):
            Gtk.Settings.get_default().set_property(
                "gtk-icon-theme-name", "Papirus-Dark"
            )
        self.icons = {}
        css = Gtk.CssProvider()
        css.load_from_data(
            (e.ROOT / "launcher.css")
            .read_text()
            .replace("@ACCENT@", e.read()["accent"])
            .encode()
        )
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), css, 600)
        content = column(14)
        content.set_border_width(19)
        self.add(content)
        top = Gtk.Box(spacing=10)
        top.pack_start(label("Пуск", "title"), True, True, 0)
        top.add(
            button(
                "󰒓", lambda _: self.shortcut("settings"), "Открыть настройки", "symbol"
            )
        )
        top.add(button("󰅖", lambda _: self.close(), "Закрыть", "symbol"))
        content.add(top)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Поиск приложений и настроек")
        self.search.connect("changed", self.refresh)
        self.search.connect("activate", lambda _: self.activate(0))
        content.add(self.search)
        tabs = Gtk.Box(spacing=6)
        self.tabs = {}
        for mode, name in (
            ("pinned", "Избранное"),
            ("all", "Все"),
            ("windows", "Окна"),
        ):
            item = button(name, lambda _, m=mode: self.page(m), name="tab")
            self.tabs[mode] = item
            tabs.add(item)
        content.add(tabs)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_min_content_height(max(96, min(292, area.height - 448)))
        self.scroll.set_propagate_natural_height(False)
        self.grid = Gtk.Grid(row_spacing=6, column_spacing=5)
        self.grid.set_column_homogeneous(True)
        self.grid.set_valign(Gtk.Align.START)
        self.scroll.add(self.grid)
        content.pack_start(self.scroll, True, True, 0)
        self.hint = label("", "hint")
        self.hint.set_ellipsize(Pango.EllipsizeMode.END)
        self.hint.set_max_width_chars(45)
        content.add(self.hint)
        foot = Gtk.Box(spacing=7)
        foot.set_name("foot")
        user = label(GLib.get_user_name(), "user")
        user.set_ellipsize(Pango.EllipsizeMode.END)
        user.set_max_width_chars(20)
        foot.pack_start(user, True, True, 0)
        foot.add(
            button(
                "󰌾", lambda _: self.shortcut("lock"), "Заблокировать экран", "symbol"
            )
        )
        foot.add(
            button(
                "󰐥",
                lambda _: self.shortcut("quick"),
                "Питание и быстрые настройки",
                "symbol",
            )
        )
        content.add(foot)
        self.page(self.mode)
        self.search.grab_focus()
        self.connect("key-press-event", self.key)
        self.connect("focus-out-event", self.lost_focus)
        self.connect("destroy", lambda *_: Gtk.main_quit())
        self.watch = Gio.File.new_for_path(str(e.HOME)).monitor_directory(
            Gio.FileMonitorFlags.WATCH_MOVES, None
        )
        self.watch.connect("changed", self.watch_toggle)

    def watch_toggle(self, _file, file, other, _event):
        if (other or file).get_basename() == "menu-toggle":
            self.close()

    def lost_focus(self, *_):
        if self.get_visible():
            self.close()
        return False

    def page(self, mode):
        self.mode = mode
        self.windows = {}
        if mode == "windows":
            try:
                self.windows = opened_windows()
            except (RuntimeError, OSError, sp.SubprocessError, ValueError):
                self.hint.set_text("Нет связи с niri")
        self.search.set_placeholder_text(
            "Найти окно" if mode == "windows" else "Поиск приложений и настроек"
        )
        self.search.set_text("")
        self.refresh()
        self.search.grab_focus()

    def icon(self, app):
        if app.icon in self.icons:
            return self.icons[app.icon]
        try:
            icon = Gio.Icon.new_for_string(app.icon) if app.icon else None
            if icon and self.theme.lookup_by_gicon_for_scale(
                icon, 36, self.get_scale_factor(), Gtk.IconLookupFlags.FORCE_SIZE
            ):
                self.icons[app.icon] = icon
                return icon
        except (GLib.Error, TypeError):
            pass
        return Gio.ThemedIcon.new("application-x-executable")

    def refresh(self, *_):
        text = self.search.get_text().strip()
        for key, tab in self.tabs.items():
            tab.set_name(
                "active"
                if key == ("all" if text and self.mode != "windows" else self.mode)
                else "tab"
            )
        for child in self.grid.get_children():
            child.destroy()
        active = self.mode == "windows"
        self.current = model.results(
            self.windows if active else self.apps,
            self.pins,
            text,
            self.mode == "pinned",
        )
        if not self.current:
            self.hint.set_text(
                "Нет совпадений"
                if text
                else (
                    "Нет открытых окон"
                    if active
                    else "Добавляй приложения правой кнопкой во вкладке «Все»"
                )
            )
        else:
            self.hint.set_text(
                "Выбери окно, чтобы перейти к нему"
                if active
                else "Правая кнопка мыши   ·   добавить или убрать из избранного"
            )
        self.tiles = []
        for index, app in enumerate(self.current):
            item = Gtk.Button()
            item.set_name("tile")
            item.connect("clicked", lambda _, i=index: self.activate(i))
            item.connect("button-press-event", self.pin, app)
            item.set_tooltip_text(app.name)
            item.get_accessible().set_name(app.name)
            tile = column(6)
            tile.set_halign(Gtk.Align.CENTER)
            tile.set_valign(Gtk.Align.CENTER)
            picture = Gtk.Image.new_from_gicon(self.icon(app), Gtk.IconSize.DND)
            picture.set_pixel_size(36)
            tile.add(picture)
            caption = label(app.name, "name")
            caption.set_max_width_chars(11)
            caption.set_xalign(0.5)
            caption.set_ellipsize(Pango.EllipsizeMode.END)
            tile.add(caption)
            item.add(tile)
            item.set_size_request(max(70, (self.width - 68) // self.columns), 88)
            self.grid.attach(item, index % self.columns, index // self.columns, 1, 1)
            self.tiles.append(item)
        self.grid.show_all()
        self.scroll.get_vadjustment().set_value(0)

    def pin(self, widget, event, app):
        if event.button != 3 or app.key.startswith("!"):
            return False
        try:
            self.pins = model.toggle_pin(self.pins, app.key, self.pins_path)
        except OSError as exc:
            self.hint.set_text(str(exc))
            return True
        status = "Добавлено" if app.key in self.pins else "Убрано"
        self.refresh()
        self.hint.set_text(status + "   ·   " + app.name)
        return True

    def shortcut(self, action):
        self.run((model.LUMEN, action))

    def run(self, command):
        try:
            sp.Popen(command)
            self.close()
        except OSError as exc:
            self.hint.set_text(str(exc))

    def activate(self, index):
        if index >= len(self.current):
            return
        app = self.current[index]
        if app.command:
            self.run(app.command)
        else:
            try:
                self.desktop[app.key].launch(
                    [], self.get_display().get_app_launch_context()
                )
                self.close()
            except GLib.Error as exc:
                self.hint.set_text(exc.message)

    def key(self, _widget, event):
        key = event.keyval
        if key == Gdk.KEY_Escape:
            if self.search.get_text():
                self.search.set_text("")
            else:
                self.close()
            return True
        if key == Gdk.KEY_Down and self.search.has_focus() and self.tiles:
            self.tiles[0].grab_focus()
            return True
        if key == Gdk.KEY_Up and self.get_focus() in self.tiles[: self.columns]:
            self.search.grab_focus()
            return True
        if key == Gdk.KEY_Tab and event.state & Gdk.ModifierType.CONTROL_MASK:
            pages = list(self.tabs)
            self.page(pages[(pages.index(self.mode) + 1) % len(pages)])
            return True
        return False


if __name__ == "__main__":
    GLib.set_prgname("lumen-start")
    GLib.set_application_name("Пуск LumenOS")
    lock = (e.HOME / "menu.lock").open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        e.atomic(e.HOME / "menu-toggle", str(os.getpid()))
        sys.exit(0)
    menu = Start()
    menu.show_all()
    Gtk.main()

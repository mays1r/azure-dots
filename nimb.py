"""A non-focusable layer-shell capsule. No background polling of media or volume."""

import fcntl
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gio, GLib, Gtk, Pango
from gi.repository import GtkLayerShell as Layer

home = Path(sys.argv[1])
lock = (home / "nimb.lock").open("w")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    sys.exit(0)


def allowed():
    p = json.loads((home / "profile.json").read_text())
    return p["edge"] == "bottom" and p.get("nimb", False)


if not allowed():
    sys.exit(0)


class Nimb:
    def __init__(self):
        self.win = Gtk.Window()
        self.win.set_resizable(False)
        self.win.set_visual(self.win.get_screen().get_rgba_visual())
        self.win.set_name("nimb")
        Layer.init_for_window(self.win)
        Layer.set_namespace(self.win, "azure-nimb")
        Layer.set_layer(self.win, Layer.Layer.TOP)
        Layer.set_anchor(self.win, Layer.Edge.TOP, True)
        Layer.set_margin(self.win, Layer.Edge.TOP, 8)
        Layer.set_exclusive_zone(self.win, 0)
        Layer.set_keyboard_mode(self.win, Layer.KeyboardMode.NONE)
        css = Gtk.CssProvider()
        css.load_from_data(b"""
        #nimb {background:transparent;}
        #pill {background:rgba(6,17,35,0.95);border:1px solid rgba(154,212,255,0.42);
          border-radius:21px; padding:2px 8px;}
        #pill label {font:600 13px Inter; color:#e0f1ff;}
        #pill button {box-shadow:none; background:none; border:0; padding:0 10px;
          margin:1px; border-radius:18px; min-height:34px; min-width:18px;}
        #pill button:hover {background:rgba(112,188,255,0.18);}
        #pill #mark {color:#81d8ff; font-size:16px;}
        #pill #time {color:#b2d6ff;}
        """)
        Gtk.StyleContext.add_provider_for_screen(self.win.get_screen(), css, 600)
        pill = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        pill.set_name("pill")
        self.win.add(pill)
        head = Gtk.Button()
        head.set_tooltip_text("Нимб  ·  открыть управление")
        head.connect("clicked", self.toggle)
        line = Gtk.Box(spacing=13)
        line.set_halign(Gtk.Align.CENTER)
        head.add(line)
        pill.add(head)
        mark = Gtk.Label(label="◈")
        mark.set_name("mark")
        self.title = Gtk.Label(label="Azure")
        self.title.set_max_width_chars(35)
        self.title.set_ellipsize(Pango.EllipsizeMode.END)
        self.clock = Gtk.Label()
        self.clock.set_name("time")
        for widget in (mark, self.title, self.clock):
            line.add(widget)
        self.details = Gtk.Revealer()
        self.details.set_transition_duration(190)
        self.details.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        pill.add(self.details)
        controls = Gtk.Box(spacing=2)
        controls.set_halign(Gtk.Align.CENTER)
        self.details.add(controls)
        self.details.set_no_show_all(True)
        controls.show_all()
        self.details.connect("notify::child-revealed", self.finish)
        self.buttons = []
        for text, action in (
            ("⏮", "previous"),
            ("▶ Ⅱ", "play-pause"),
            ("⏭", "next"),
            ("Звук", "mute"),
            ("⚙", "settings"),
        ):
            b = Gtk.Button(label=text)
            b.connect("clicked", self.control, action)
            controls.add(b)
            if action not in ("settings", "mute"):
                self.buttons.append(b)
            elif action == "mute":
                b.set_sensitive(bool(shutil.which("wpctl")))
        self.motion = 0
        self.track = ""
        self.player = None
        self.monitor = Gio.File.new_for_path(str(home)).monitor_directory(
            Gio.FileMonitorFlags.WATCH_MOVES, None
        )
        self.monitor.connect("changed", self.change)
        self.win.connect("destroy", lambda *_: Gtk.main_quit())
        self.set_track("")
        self.tick()
        if shutil.which("playerctl"):
            self.player = subprocess.Popen(
                [
                    "playerctl",
                    "-F",
                    "metadata",
                    "--format",
                    "{{status}}   {{artist}}   {{title}}",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            os.set_blocking(self.player.stdout.fileno(), False)
            GLib.io_add_watch(
                self.player.stdout,
                GLib.PRIORITY_DEFAULT,
                GLib.IO_IN | GLib.IO_HUP,
                self.media,
            )
        self.win.show_all()

    def tick(self):
        now = GLib.DateTime.new_now_local()
        self.clock.set_text(
            now.format(
                "%H:%M"
                if json.loads((home / "profile.json").read_text()).get("clock24", True)
                else "%I:%M %p"
            )
        )
        GLib.timeout_add_seconds(60 - now.get_second(), self.tick)
        return False

    def toggle(self, _button):
        self.details.show()
        self.details.set_reveal_child(not self.details.get_reveal_child())

    def finish(self, revealer, _prop):
        if not revealer.get_reveal_child():
            revealer.hide()

    def control(self, _button, action):
        launcher = str(Path(__file__).resolve().parent / "azure")
        if action == "settings":
            args = [launcher]
            self.details.set_reveal_child(False)
        elif action == "mute":
            args = [
                launcher,
                "feedback",
                "wpctl",
                "set-mute",
                "@DEFAULT_AUDIO_SINK@",
                "toggle",
            ]
        else:
            args = ["playerctl", action]
        subprocess.Popen(args)

    def media(self, stream, condition):
        data = self.player.stdout.read()
        if data:
            self.set_track(data.decode(errors="replace").splitlines()[-1].strip())
        if condition & GLib.IO_HUP:
            self.set_track("")
            return False
        return True

    def set_track(self, text):
        self.track = (
            text.replace("Playing", "▶", 1)
            .replace("Paused", "Ⅱ", 1)
            .replace("Stopped", "", 1)
            .strip()
        )
        for b in self.buttons:
            b.set_sensitive(bool(self.track))
        if not self.motion:
            self.reset()

    def reset(self):
        self.motion = 0
        self.title.set_text(self.track or "Azure")
        return False

    def change(self, _monitor, file, other, _event):
        name = (other or file).get_basename()
        if name == "profile.json" and not allowed():
            Gtk.main_quit()
        elif name == "feedback":
            self.title.set_text((home / "feedback").read_text())
            if self.motion:
                GLib.source_remove(self.motion)
            self.motion = GLib.timeout_add(1700, self.reset)


capsule = Nimb()
try:
    Gtk.main()
finally:
    if capsule.player:
        capsule.player.terminate()

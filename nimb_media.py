"""Watch local MPRIS players on the session bus. No polling or auto-start."""

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio, GLib

from nimb_model import local_art

BUS = "org.freedesktop.DBus"
BUS_PATH = "/org/freedesktop/DBus"
PREFIX = "org.mpris.MediaPlayer2"
PATH = "/org/mpris/MediaPlayer2"
IFACE = PREFIX + ".Player"


def prop(proxy, name, default=None):
    value = proxy.get_cached_property(name) if proxy else None
    return value.unpack() if value is not None else default


def track_info(proxy):
    metadata = prop(proxy, "Metadata", {})
    title = metadata.get("xesam:title") or "Без названия"
    artist = metadata.get("xesam:artist") or []
    if isinstance(artist, list):
        artist = ", ".join(map(str, artist))
    art = metadata.get("mpris:artUrl")
    return (
        " ".join(str(title).split()),
        " ".join(str(artist).split()),
        art if isinstance(art, str) else "",
    )


class Players:
    def __init__(self, on_change):
        self.on_change = on_change
        self.proxies = {}
        self.current = None
        Gio.bus_get(Gio.BusType.SESSION, None, self.connected)

    def connected(self, _, result):
        try:
            self.bus = Gio.bus_get_finish(result)
        except GLib.Error:
            return
        self.bus.signal_subscribe(
            BUS,
            BUS,
            "NameOwnerChanged",
            BUS_PATH,
            PREFIX,
            Gio.DBusSignalFlags.MATCH_ARG0_NAMESPACE,
            self.owner_changed,
        )
        self.bus.call(
            BUS,
            BUS_PATH,
            BUS,
            "ListNames",
            None,
            None,
            Gio.DBusCallFlags.NONE,
            3000,
            None,
            self.initial,
        )

    def initial(self, bus, result):
        try:
            for name in bus.call_finish(result).unpack()[0]:
                if name.startswith(PREFIX + "."):
                    self.watch(name)
        except GLib.Error:
            pass

    def owner_changed(self, _bus, _sender, _path, _iface, _signal, params):
        name, _, owner = params.unpack()
        if owner:
            self.watch(name)
        else:
            self.proxies.pop(name, None)
            self.select()

    def watch(self, name):
        if name in self.proxies:
            return
        self.proxies[name] = None
        Gio.DBusProxy.new(
            self.bus,
            Gio.DBusProxyFlags.DO_NOT_AUTO_START,
            None,
            name,
            PATH,
            IFACE,
            None,
            self.ready,
            name,
        )

    def ready(self, _, result, name):
        try:
            proxy = Gio.DBusProxy.new_finish(result)
        except GLib.Error:
            self.proxies.pop(name, None)
            return
        if not proxy.get_name_owner() or name not in self.proxies:
            self.proxies.pop(name, None)
            return
        self.proxies[name] = proxy
        proxy.connect("g-properties-changed", self.changed)
        self.select()

    def changed(self, proxy, changed, invalidated):
        if self.proxies.get(proxy.get_name()) is not proxy:
            return
        # Position is high-frequency and isn't drawn by the island.
        if not invalidated and set(changed.unpack()) <= {"Position"}:
            return
        self.select()

    def select(self):
        players = [p for p in self.proxies.values() if p and p.get_name_owner()]
        self.current = max(
            players,
            key=lambda p: (prop(p, "PlaybackStatus") == "Playing", p == self.current),
            default=None,
        )
        self.on_change(self.current)

    def control(self, action):
        if self.current is not None:
            self.current.call(
                action, None, Gio.DBusCallFlags.NO_AUTO_START, 2000, None, None
            )


def load_cover(uri, display):
    """Decode a thumbnail asynchronously. The caller drops stale completions."""
    path = local_art(uri)
    if path is None:
        return

    def loaded(_, result):
        try:
            image = GdkPixbuf.Pixbuf.new_from_stream_finish(result)
        except GLib.Error:
            return
        display(uri, image)

    def opened(file, result):
        try:
            stream = file.read_finish(result)
        except GLib.Error:
            return
        GdkPixbuf.Pixbuf.new_from_stream_at_scale_async(
            stream, 56, 56, True, None, loaded
        )

    Gio.File.new_for_path(str(path)).read_async(GLib.PRIORITY_DEFAULT, None, opened)

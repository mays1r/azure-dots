"""Per-login services. Watch profile changes and niri's IPC socket, never poll pids."""

import os
import shlex
import shutil
import signal
import socket
import subprocess as sp

import engine as e


def idle_args(p):
    lock = shlex.join([str(e.ROOT / "azure"), "lock"])
    args = ["swayidle", "-w", "before-sleep", lock, "lock", lock]
    if p["lock_minutes"]:
        t = p["lock_minutes"] * 60
        args.extend(
            [
                "timeout",
                str(t),
                lock,
                "timeout",
                str(t + 60),
                "niri msg action power-off-monitors",
                "resume",
                "niri msg action power-on-monitors",
            ]
        )
    return args


def managed(p):
    jobs = {"idle": idle_args(p), "alerts": ["mako", "-c", str(e.HOME / "mako.conf")]}
    if os.getenv("LUMEN_LIVE") == "1":
        jobs.pop("idle")
    if p["night_mode"] != "off":

        def minutes(value):
            hh, mm = map(int, value.split(":"))
            return hh * 60 + mm

        delta = abs(minutes(p["sunrise"]) - minutes(p["sunset"]))
        duration = max(1, min(900, 30 * min(delta, 1440 - delta)))
        always = p["night_mode"] == "on"
        temp = p["temperature"]
        # wlsunset requires the day temperature to exceed the night temperature.
        jobs["night"] = [
            "wlsunset",
            "-t",
            str(temp),
            "-T",
            str(temp + 1 if always else 6500),
            "-s",
            "21:00" if always else p["sunset"],
            "-S",
            "07:00" if always else p["sunrise"],
            "-d",
            str(duration),
        ]
    if p["clip_history"]:
        jobs["clipboard"] = [
            "wl-paste",
            "--type",
            "text",
            "--watch",
            "cliphist",
            "store",
        ]
    if p["desk_clock"] or p["desk_note"]:
        jobs["widget"] = ["/usr/bin/python3", str(e.ROOT / "desk.py")]
    return jobs


def launch():
    from gi.repository import Gio, GLib

    loop = GLib.MainLoop()
    children = {}
    quitting = False
    control = socket.socket(socket.AF_UNIX)
    control.connect(os.environ["NIRI_SOCKET"])

    def start(key, args):
        if not shutil.which(args[0]):
            return
        try:
            child = sp.Popen(args)
        except OSError as exc:
            print(exc, flush=True)
            return
        children[key] = child

        def exited(pid, code):
            child.returncode = os.waitstatus_to_exitcode(code)
            if children.get(key) is child:
                children.pop(key)
                if child.returncode and not quitting:
                    print(
                        f"LumenOS · {key} завершился с кодом {child.returncode}",
                        flush=True,
                    )

        GLib.child_watch_add(GLib.PRIORITY_DEFAULT, child.pid, exited)

    def refresh(*_):
        p = e.read()
        desired = managed(p)
        for key in ("idle", "alerts", "widget", "clipboard", "night"):
            old, args = children.get(key), desired.get(key)
            if old and old.args == args:
                continue
            if old:
                old.terminate()
            if args:
                start(key, args)
        return False

    def change(_watch, file, other, _event):
        if (other or file).get_basename() == "profile.json":
            refresh()

    def stop(*_):
        loop.quit()
        return False

    GLib.io_add_watch(
        control.fileno(),
        GLib.PRIORITY_DEFAULT,
        GLib.IO_HUP | GLib.IO_ERR | GLib.IO_IN,
        stop,
    )
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, stop)
    watch = Gio.File.new_for_path(str(e.HOME)).monitor_directory(
        Gio.FileMonitorFlags.WATCH_MOVES, None
    )
    watch.connect("changed", change)
    for key, args in (
        ("auth", ["/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1"]),
        ("network", ["nm-applet", "--indicator"]),
        ("bluetooth", ["blueman-applet"]),
        ("folders", ["xdg-user-dirs-update"]),
    ):
        start(key, args)
    refresh()

    def recovery_notice():
        file = e.HOME / "recovered"
        if file.is_file() and shutil.which("notify-send"):
            start(
                "recovery",
                [
                    "notify-send",
                    "LumenOS · Настройки восстановлены",
                    "Проблемный профиль сохранён рядом с настройками под именем "
                    + file.read_text(),
                ],
            )
            file.unlink()
        return False

    if (e.HOME / "recovered").is_file():
        GLib.timeout_add_seconds(2, recovery_notice)
    try:
        loop.run()
    finally:
        quitting = True
        for child in tuple(children.values()):
            if child.poll() is None:
                child.terminate()
        control.close()


if __name__ == "__main__":
    launch()

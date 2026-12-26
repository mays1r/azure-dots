"""Render LumenOS files in a staging directory and validate before activation."""

import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess as sp
import tempfile
import time
from pathlib import Path

import design
import displays

ROOT = Path(__file__).resolve().parent
CONF = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
BASE = CONF / "lumenos"


# The first release stored its active profile directly under BASE.
def instance_dir(root, base):
    old = base / "desktop.kdl"
    if (
        old.is_file()
        and (
            "spawn-at-startup "
            + json.dumps(str(root / "azure"), ensure_ascii=False)
            + ' "session"'
        )
        in old.read_text()
    ):
        return base
    return base / "instances" / hashlib.sha256(os.fsencode(root)).hexdigest()[:12]


HOME = instance_dir(ROOT, BASE)
NIRI = CONF / "niri/config.kdl"
DATA = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "lumenos"
ENTRY = f"// Managed by LumenOS\ninclude {json.dumps(str(HOME / 'desktop.kdl'), ensure_ascii=False)}\n"
EDGES = ("top", "bottom", "left", "right")
INTEL = json.loads((ROOT / "profiles/intel.json").read_text())
DEFAULT = json.loads((ROOT / "profiles/default.json").read_text())


class InvalidProfile(ValueError):
    """The given JSON does not describe a desktop profile."""


def resolve(settings):
    import apps

    if not isinstance(settings, dict):
        raise InvalidProfile("Нужен профиль LumenOS в формате JSON")
    p = DEFAULT | settings
    for key, default in DEFAULT.items():
        if isinstance(default, float):
            if type(p[key]) not in (int, float):
                raise ValueError(f"Проверь число в настройке {key}")
        elif type(p[key]) is not type(default):
            raise ValueError(f"Неверный тип настройки {key}")
        elif isinstance(default, str) and p[key] and not p[key].isprintable():
            raise ValueError(f"Проверь текст в настройке {key}")
    for key, low, high in (
        ("size", 1, 256),
        ("gaps", 0, 128),
        ("radius", 0, 128),
        ("repeat_delay", 1, 5000),
        ("repeat_rate", 1, 500),
        ("speed", -1, 1),
        ("pad_speed", -1, 1),
        ("scroll", 0.01, 10),
        ("pad_scroll", 0.01, 10),
        ("thickness", 30, 64),
        ("alpha", 30, 100),
    ):
        if not low <= p[key] <= high:
            raise ValueError(f"Настройка {key} вне диапазона {low}…{high}")
    if p["edge"] not in EDGES:
        raise ValueError("Проверь положение панели")
    if not re.fullmatch(r"[a-z]{2,3}(,[a-z]{2,3}){0,3}", p["layout"]):
        raise ValueError("Проверь имена раскладок")
    if p["browser"] and not apps.desktop_id(p["browser"]):
        raise ValueError("Проверь браузер по умолчанию")
    if not p["cursor"] or "/" in p["cursor"]:
        raise ValueError("Проверь тему курсора")
    if p["wallpaper"] and not Path(p["wallpaper"]).is_absolute():
        raise ValueError("Укажи полный путь к обоям")
    apps.validate(p["shortcuts"], p["autostart"])
    displays.kdl(p["outputs"])
    cpu, cards = hardware()
    mode = p["profile_mode"]
    if mode not in ("auto", "intel", "standard"):
        raise ValueError("Неизвестный профиль оборудования")
    p["intel"] = bool(cards) and (
        mode == "intel" or (mode == "auto" and "intel" in cpu.lower())
    )
    design.validate(p)
    p["nimb_edge"] = p["nimb_side"]
    if p["nimb_edge"] == "auto":
        p["nimb_edge"] = "bottom" if p["edge"] == "top" else "top"
    return p


def parse_profile(raw):
    settings = json.loads(raw)
    if not isinstance(settings, dict):
        raise InvalidProfile("Профиль должен быть объектом JSON")
    if "profile_mode" not in settings and "intel" in settings:
        settings["profile_mode"] = "auto" if settings["intel"] else "standard"
        settings["pad_speed"] = settings.get("speed", 0.0)
    return resolve(settings)


def read():
    file = HOME / "profile.json"
    return parse_profile(file.read_bytes()) if file.exists() else resolve({})


def prepare_login():
    """Recover an invalid JSON profile, without discarding unrecognized user data."""
    profile = HOME / "profile.json"
    try:
        p = read()
    except (ValueError, OverflowError, RecursionError):
        if not installed():
            raise
        original = profile.read_bytes()
        backup = HOME / ("profile.invalid." + str(time.time_ns()) + ".json")
        with backup.open("xb") as file:
            os.fchmod(file.fileno(), 0o600)
            file.write(original)
        try:
            p = parse_profile((HOME / "last-good.json").read_bytes())
        except (OSError, ValueError, OverflowError, RecursionError):
            p = resolve({})
        atomic(HOME / "recovered", backup.name)
    # Dependency failures are never treated as corrupt user data.
    apply(p)


def run(*args, timeout=10):
    result = sp.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout or str(args[0])).strip())
    return result.stdout.strip()


def msg(*args):
    return run("niri", "msg", *args, timeout=4)


def hardware():
    cpu = next(
        (
            line.split(":")[-1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        "—",
    )
    cards = [
        p.parent.parent.name
        for p in Path("/sys/class/drm").glob("card[0-9]*/device/vendor")
        if re.fullmatch(r"card[0-9]+", p.parent.parent.name)
        and p.read_text().strip() == "0x8086"
    ]
    return cpu, cards


def kdl(p):
    passes = p["blur_passes"]
    shadow = "on" if p["shadow"] else "off"
    blur = "true" if p["blur"] else "false"
    root = json.dumps(str(ROOT), ensure_ascii=False)[1:-1]
    content = (ROOT / "desktop.kdl").read_text().replace("@ROOT@", root)
    content = content.replace("@GAPS@", str(p["gaps"])).replace("@SHADOW@", shadow)
    content = content.replace("@RADIUS@", str(p["radius"]))
    content = content.replace("@ACCENT@", p["accent"])
    bindings = "\n".join(
        f'    Mod+Ctrl+{i} repeat=false {{ spawn "{root}/azure" "shortcut" "{i}"; }}'
        for i in range(1, 10)
    )
    content = content.replace("@APP_KEYS@", bindings)
    content += f'''
spawn-at-startup "{root}/azure" "session"
input {{
    keyboard {{
        repeat-rate {p["repeat_rate"]}
        repeat-delay {p["repeat_delay"]}
        {"numlock" if p["numlock"] else ""}
        xkb {{
            layout {json.dumps(p["layout"])}
            {'options "grp:alt_shift_toggle"' if p["alt_shift"] else ""}
        }}
    }}
    touchpad {{
        {"tap" if p["tap"] else ""}
        {"dwt" if p["dwt"] else ""}
        {"natural-scroll" if p["natural"] else ""}
        accel-speed {p["pad_speed"]}
        scroll-factor {p["pad_scroll"]}
        {"drag-lock" if p["drag_lock"] else ""}
        {"disabled-on-external-mouse" if p["pad_external"] else ""}
    }}
    mouse {{
        accel-speed {p["speed"]}
        accel-profile {json.dumps("flat" if p["flat"] else "adaptive")}
        scroll-factor {p["scroll"]}
        {"left-handed" if p["left_handed"] else ""}
        {"natural-scroll" if p["mouse_natural"] else ""}
    }}
    {"focus-follows-mouse" if p["focus_mouse"] else ""}
}}
cursor {{
    xcursor-theme {json.dumps(p["cursor"], ensure_ascii=False)}
    xcursor-size {p["size"]}
    {"hide-when-typing" if p["hide"] else ""}
}}
{design.animations(p)}
blur {{
    passes {passes}
    offset 3.0
    noise 0.015
}}
window-rule {{
    match app-id="^(azure-settings|lumen-welcome|kitty)$"
    background-effect {{ blur {blur}; }}
}}
{design.rules(p)}
'''
    if os.getenv("LUMEN_LIVE") == "1":
        content += """
window-rule {
    match app-id=r#"(?i)^((io|org)[.]calamares[.])?calamares$"#
    open-maximized true
}
"""
    return content + displays.kdl(p["outputs"])


def pin_modules(p):
    import apps

    if p["edge"] in ("left", "right") or not p["show_pins"]:
        return {}, ""
    return apps.pin_modules(p["shortcuts"], shlex.quote(str(ROOT / "azure")))


def waybar(p, pins=None):
    side = p["edge"] in ("left", "right")
    azure = shlex.quote(str(ROOT / "azure"))
    margin = 9 if p["bar_float"] else 0
    if pins is None:
        pins = pin_modules(p)[0]
    left = ["custom/search", *pins, "niri/workspaces"]
    if side and p["show_tasks"]:
        left.append("niri/window")
    right = ["niri/language", "network", "wireplumber", "battery", "custom/quick"]
    if p["show_load"] and not side:
        right[:0] = ["cpu", "memory"]
    if p["show_tray"]:
        right.insert(0, "tray")
    if p["show_clock"]:
        right.append("clock")
    return {
        "margin": str(margin),
        "spacing": 1,
        "layer": "top",
        "position": p["edge"],
        "exclusive": True,
        "width" if side else "height": p["thickness"],
        "modules-left": left,
        "modules-center": [] if side or not p["show_title"] else ["niri/window"],
        "modules-right": right,
        **pins,
        "cpu": {
            "format": "  {usage}%",
            "interval": 8 if p["intel"] else 4,
            "on-click": azure + " settings chip",
        },
        "memory": {
            "format": "  {percentage}%",
            "interval": 20 if p["intel"] else 10,
            "on-click": azure + " settings chip",
        },
        "custom/search": {
            "format": "󰣇",
            "on-click": azure + " menu",
            "on-click-right": azure + " search",
            "tooltip-format": "Приложения  ·  Win + Пробел",
        },
        "niri/workspaces": {
            "format": "{index}",
            "workspace-taskbar": {
                "enable": p["show_tasks"] and not side,
                "icon-size": 19,
            },
        },
        "niri/window": {
            "format": "" if side else "{title}",
            "icon": side,
            "icon-size": 20,
            "max-length": 20,
            "on-click": azure + " windows"
            if side
            else "niri msg action toggle-overview",
            "on-scroll-up": "niri msg action focus-column-left",
            "on-scroll-down": "niri msg action focus-column-right",
        },
        "niri/language": {
            "format": "{shortDescription}",
            "on-click": "niri msg action switch-layout next",
        },
        "tray": {"icon-size": 15, "spacing": 7},
        "clock": {
            "format": ("{:%H\n%M}" if side else "{:%H:%M}")
            if p["clock24"]
            else ("{:%I\n%M\n%p}" if side else "{:%I:%M %p}"),
            "tooltip-format": "<tt>{calendar}</tt>",
            "on-click": azure + (" nimb" if p["nimb"] else " windows"),
            "on-click-right": azure + " windows",
        },
        "network": {
            "format-wifi": "",
            "format-ethernet": "󰈀",
            "format-disconnected": "󰤭",
            "tooltip-format": "{ifname}  {ipaddr}",
            "on-click": azure + " wifi",
            "on-click-right": "nm-connection-editor",
            "interval": INTEL["network_interval"] if p["intel"] else 5,
        },
        "wireplumber": {
            "format": "{icon}" if side else "{icon}  {volume}%",
            "format-icons": ["", "", ""],
            "format-muted": "󰝟",
            "scroll-step": 3,
            "on-click": "wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle",
            "on-click-right": "pavucontrol",
        },
        "battery": {
            "on-click": azure + " quick",
            "format": "{icon}" if side else "{icon}  {capacity}%",
            "format-icons": ["", "", "", "", ""],
            "states": {"critical": 15},
            "interval": INTEL["battery_interval"] if p["intel"] else 30,
        },
        "custom/quick": {
            "format": "󰒓",
            "on-click": azure + " quick",
            "on-click-right": azure,
            "tooltip-format": "Быстрые настройки  ·  Win + A\nПравая кнопка  ·  Все настройки",
        },
    }


def render(p, directory):
    pins, extra_style = pin_modules(p)
    style = (ROOT / "waybar.css").read_text() + extra_style
    side = p["edge"] in ("left", "right")
    if side:
        width = p["thickness"]
        style += f"""
#custom-search {{min-width:{width - 12}px; margin:6px 5px;}}
#custom-quick {{min-width:{width - 4}px;}}
#workspaces button {{padding-left:{max(4, (width - 20) // 2)}px;}}
#window {{margin:7px 0 7px {(width - 22) // 2}px;}}
"""
    line = {"top": "0 -1px", "bottom": "0 1px", "left": "-1px 0", "right": "1px 0"}[
        p["edge"]
    ]
    for token, value in [
        ("ALPHA", str(p["alpha"] / 100)),
        ("LINE", line),
        ("ACCENT", p["accent"]),
        ("ROUND", "16px" if p["bar_float"] else "0px"),
        ("PAD", "6px 0" if side else "0 8px"),
        ("SMALL", "4px 0" if side else "0 6px"),
    ]:
        style = style.replace("@" + token + "@", value)
    for name, content in [
        *design.templates(p),
        ("profile.json", json.dumps(p, ensure_ascii=False, indent=2)),
        ("waybar.json", json.dumps(waybar(p, pins), ensure_ascii=False, indent=2)),
        ("waybar.css", style),
        ("desktop.kdl", kdl(p)),
    ]:
        (directory / name).write_text(content)
    run("niri", "validate", "-c", str(directory / "desktop.kdl"))
    if shutil.which("fuzzel"):
        run("fuzzel", "--check-config", "--config", str(directory / "fuzzel.ini"))


def atomic(file, content):
    file.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=file.parent, delete=False, mode="w") as tmp:
        tmp.write(content)
    os.replace(tmp.name, file)


def active():
    return NIRI.is_file() and not NIRI.is_symlink() and NIRI.read_text() == ENTRY


def installed():
    marker = HOME / "owner"
    return active() or (marker.is_file() and marker.read_text() == str(ROOT))


def apply(p, install=False, isolated=False):
    p = resolve(p)
    HOME.mkdir(parents=True, exist_ok=True)
    with (
        (HOME / ".lock").open("w") as lock,
        tempfile.TemporaryDirectory(dir=HOME) as tmp,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not (install or isolated or installed()):
            raise RuntimeError(
                "LumenOS не подключён. Запусти ./install из каталога проекта."
            )
        stage = Path(tmp)
        render(p, stage)
        if (
            install
            and not active()
            and NIRI.is_file()
            and NIRI.read_text().startswith("// Managed by LumenOS")
        ):
            raise RuntimeError(
                "В niri уже подключён другой LumenOS. Используй ./install или сначала выполни restore в прежней копии."
            )
        if install:
            desktop_entry()
        if isolated:
            desktop_entry(HOME / "share/applications/azure-settings.desktop")
            desktop_entry(
                HOME / "share/applications/lumen-terminal.desktop", terminal=True
            )
            private_entries()
        if install and not active():
            if NIRI.parent.is_symlink():
                backup = NIRI.parent.with_name(
                    "niri.before-lumen." + str(time.time_ns())
                )
                backup.symlink_to(os.readlink(NIRI.parent))
                atomic(HOME / "previous", str(backup))
                print("Ссылка сохранена:", backup)
                NIRI.parent.unlink()
            elif NIRI.is_symlink() or NIRI.exists():
                if not NIRI.is_file():
                    raise RuntimeError("Проверь путь " + str(NIRI))
                backup = NIRI.with_name(
                    "config.kdl.before-lumen." + str(time.time_ns())
                )
                if NIRI.is_symlink():
                    backup.symlink_to(os.readlink(NIRI))
                else:
                    shutil.copy2(NIRI, backup)
                print("Копия сохранена:", backup)
                atomic(HOME / "previous", str(backup))
            else:
                atomic(HOME / "previous", "")
        changed = set()
        # The profile is the commit signal for the widgets and session services.
        for name in (
            *[name for name, _ in design.templates(p)],
            "waybar.css",
            "waybar.json",
            "desktop.kdl",
            "profile.json",
        ):
            old, new = HOME / name, stage / name
            if (
                old.is_file()
                and not old.is_symlink()
                and old.read_bytes() == new.read_bytes()
            ):
                continue
            os.replace(new, old)
            changed.add(name)
        if install and not active():
            atomic(NIRI, ENTRY)
        if isolated:
            atomic(HOME / "owner", str(ROOT))
        good = HOME / "last-good.json"
        if "profile.json" in changed or not good.is_file():
            atomic(good, (HOME / "profile.json").read_text())

    if os.environ.get("NIRI_SOCKET") and current_session():
        bar(reload=bool({"waybar.css", "waybar.json"} & changed))
        nimb(p)
        wallpaper(p)
        if "mako.conf" in changed and shutil.which("makoctl"):
            sp.Popen(["makoctl", "reload"])


def restore():
    if not active():
        raise RuntimeError(
            "Файл niri изменён вручную. Автоматический откат остановлен."
        )
    previous = (HOME / "previous").read_text()
    if previous:
        backup = Path(previous)
        if (
            backup.parent == CONF
            and backup.name.startswith("niri.before-lumen.")
            and backup.is_symlink()
        ):
            # Preserve any files added since installation.
            saved = CONF / ("niri.azure." + str(time.time_ns()))
            NIRI.parent.rename(saved)
            try:
                NIRI.parent.symlink_to(os.readlink(backup))
            except Exception:
                saved.rename(NIRI.parent)
                raise
            print("Каталог LumenOS сохранён:", saved)
        elif backup.parent != NIRI.parent or not backup.name.startswith(
            "config.kdl.before-lumen."
        ):
            raise RuntimeError("Проверь резервную копию")
        elif backup.is_symlink():
            tmp = NIRI.with_name("restore-" + str(time.time_ns()))
            tmp.symlink_to(os.readlink(backup))
            os.replace(tmp, NIRI)
        else:
            atomic(NIRI, backup.read_text())
    else:
        NIRI.unlink()
    bar(stop=True)
    desktop = DATA.parent / "applications/azure-settings.desktop"
    if desktop.exists() and "StartupWMClass=azure-settings" in desktop.read_text():
        desktop.unlink()


def current_session():
    path = HOME / "socket"
    return path.is_file() and path.read_text() == os.getenv("NIRI_SOCKET")


def nimb(p):
    if p["nimb"]:
        with (HOME / "nimb.lock").open("a") as guard:
            try:
                fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return
        sp.Popen(["/usr/bin/python3", str(ROOT / "nimb.py"), str(HOME)])


def wallpaper(p):
    pic = design.wallpaper(p)
    state = HOME / "wallpaper.json"
    if state.is_file():
        pid, old = json.loads(state.read_text())
        try:
            cmd = Path(f"/proc/{int(pid)}/cmdline").read_bytes().split(b"\0")
            if (
                pid > 1
                and os.fsencode(old) in cmd
                and any(c.endswith(b"swaybg") for c in cmd)
            ):
                if str(pic) == old:
                    return
                os.kill(pid, signal.SIGTERM)
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            pass
    child = sp.Popen(["swaybg", "-i", str(pic), "-m", "fill"])
    atomic(state, json.dumps([child.pid, str(pic)]))


def bar(reload=False, stop=False):
    # Never signal another user's or another desktop's Waybar.
    cfg = str(HOME / "waybar.json")
    pidfile = HOME / "waybar.pid"
    if pidfile.exists():
        pid = int(pidfile.read_text())
        try:
            if pid > 1 and cfg.encode() in Path(
                f"/proc/{pid}/cmdline"
            ).read_bytes().split(b"\0"):
                if reload or stop:
                    os.kill(pid, signal.SIGTERM if stop else signal.SIGUSR2)
                return
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            pass
    if not stop:
        proc = sp.Popen(["waybar", "-c", cfg, "-s", str(HOME / "waybar.css")])
        atomic(pidfile, str(proc.pid))


def desktop_entry(target=None, terminal=False):
    target = target or DATA.parent / "applications/azure-settings.desktop"
    command = str(ROOT / "azure").replace("%", "%%")
    if any(c in command for c in ('"', "\\", "$", "`", "\n")):
        raise ValueError("Выбери путь без спецсимволов")
    if target.exists() and (
        "StartupWMClass=azure-settings" not in target.read_text()
        and "X-Lumen-Terminal=true" not in target.read_text()
    ):
        raise RuntimeError("Имя ярлыка уже занято: " + str(target))
    if terminal:
        atomic(
            target,
            f"""[Desktop Entry]
Type=Application
Name=Lumen Terminal
Name[ru]=Терминал Lumen
Exec="{command}" terminal
Icon=utilities-terminal
Categories=System;TerminalEmulator;
X-Lumen-Terminal=true
""",
        )
        return
    atomic(
        target,
        f'''[Desktop Entry]
Type=Application
Name=LumenOS Settings
Name[ru]=Настройки LumenOS
Exec="{command}"
Icon=preferences-system
StartupWMClass=azure-settings
Categories=Settings;
''',
    )


def private_entries():
    # niri emits app IDs, which Waybar resolves to XDG desktop entries.
    target = HOME / "share/applications"
    command = str(ROOT / "azure").replace("%", "%%")
    for app_id, name, icon, action in (
        ("lumen-start", "Пуск", "start-here", "menu"),
        ("azure-quick", "Быстрые настройки", "preferences-system", "quick"),
        ("lumen-note-editor", "Заметка", "accessories-text-editor", "settings halo"),
    ):
        atomic(
            target / (app_id + ".desktop"),
            f"""[Desktop Entry]
Type=Application
Name={name}
NoDisplay=true
Exec="{command}" {action}
Icon={icon}
StartupWMClass={app_id}
Categories=System;
""",
        )

    atomic(
        target / "lumen-video.desktop",
        f"""[Desktop Entry]
Type=Application
Name=Lumen Video
Name[ru]=Видео Lumen
TryExec=mpv
Exec="{command}" video %U
Icon=mpv
Categories=AudioVideo;Player;Video;
MimeType=video/mp4;video/x-matroska;video/webm;video/quicktime;video/x-msvideo;
""",
    )


def video_args(p, sources):
    # VA-API uses the libva selection made by 'start'. Auto-safe also allows
    # CPU fallback on unsupported codecs and external GPUs.
    decoder = "auto-safe" if p["hw_video"] else "no"
    return [
        "mpv",
        "--player-operation-mode=pseudo-gui",
        "--hwdec=" + decoder,
        "--",
        *sources,
    ]


def session_link():
    # SDDM can start before the user's custom XDG variables have been loaded.
    return Path.home() / ".local/share/lumenos/sddm-start"


def select_session(explicit=False):
    """Select this clone on install. Updates preserve another clone's selection."""
    link = session_link()
    target = ROOT / "start"
    if link.is_symlink():
        if link.resolve() == target or (not explicit and link.is_file()):
            return
    elif link.exists():
        raise RuntimeError(f"Путь уже занят: {link}")
    link.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=link.parent) as temp:
        candidate = Path(temp) / "start"
        candidate.symlink_to(target)
        os.replace(candidate, link)


def media_driver(p):
    """Let libva choose on hybrid systems, old Intel platforms or unknown models."""
    cpu, cards = hardware()
    all_cards = [
        path
        for path in Path("/sys/class/drm").glob("card[0-9]*")
        if re.fullmatch(r"card[0-9]+", path.name) and (path / "device/vendor").exists()
    ]
    if p["intel"] and "i3-1215U" in cpu and len(cards) == len(all_cards) == 1:
        return INTEL["video_driver"]
    return ""

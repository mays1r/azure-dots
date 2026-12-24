"""Render Azure files in a staging directory and validate before activation."""

import fcntl
import json
import os
import shlex
import shutil
import signal
import subprocess as sp
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONF = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
HOME = CONF / "azure-dots"
NIRI = CONF / "niri/config.kdl"
DATA = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "azure-dots"
ENTRY = f"// Managed by Azure\ninclude {json.dumps(str(HOME / 'desktop.kdl'), ensure_ascii=False)}\n"
EDGES = ("top", "bottom", "left", "right")
INTEL = json.loads((ROOT / "profiles/intel.json").read_text())
DEFAULT = json.loads((ROOT / "profiles/default.json").read_text())


def read():
    file = HOME / "profile.json"
    if file.exists():
        return DEFAULT | json.loads(file.read_text())
    cpu, cards = hardware()
    return DEFAULT | {"intel": "i3-1215U" in cpu and bool(cards)}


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
        if p.read_text().strip() == "0x8086"
    ]
    return cpu, cards


def kdl(p):
    intel = p["intel"]
    passes = INTEL["blur_passes"] if intel else 3
    shadow = "on" if not intel or INTEL["shadow"] else "off"
    blur = "true" if p["blur"] else "false"
    root = json.dumps(str(ROOT), ensure_ascii=False)[1:-1]
    content = (ROOT / "desktop.kdl").read_text().replace("@ROOT@", root)
    content = content.replace("@GAPS@", str(p["gaps"])).replace("@SHADOW@", shadow)
    content += f'''
spawn-at-startup "{root}/azure" "session"
input {{
    keyboard {{
        xkb {{ layout "us,ru"; }}
    }}
    touchpad {{
        tap
        dwt
        {"natural-scroll" if p["natural"] else ""}
        accel-speed {p["speed"]}
    }}
    mouse {{ accel-speed {p["speed"]}; }}
}}
cursor {{
    xcursor-theme {json.dumps(p["cursor"], ensure_ascii=False)}
    xcursor-size {p["size"]}
    {"hide-when-typing" if p["hide"] else ""}
}}
animations {{ slowdown {INTEL["animation_slowdown"] if intel else 1.0}; }}
blur {{
    passes {passes}
    offset 3.0
    noise 0.015
}}
window-rule {{
    match app-id="^(azure-settings|kitty)$"
    background-effect {{ blur {blur}; }}
}}
layer-rule {{
    match namespace="^(waybar|launcher|notifications|fuzzel)$"
    background-effect {{ blur {blur}; }}
}}
'''
    for name, settings in p["outputs"].items():
        mode, scale = settings
        content += f"output {json.dumps(name)} {{ mode {json.dumps(mode)}; scale {float(scale)}; }}\n"
    return content


def waybar(p):
    side = p["edge"] in ("left", "right")
    azure = shlex.quote(str(ROOT / "azure"))
    return {
        "layer": "top",
        "position": p["edge"],
        "exclusive": True,
        "width" if side else "height": p["thickness"],
        "modules-left": ["custom/search", "niri/workspaces"],
        "modules-center": [] if side else ["niri/window"],
        "modules-right": [
            "tray",
            "niri/language",
            "network",
            "wireplumber",
            "battery",
            "custom/settings",
            "clock",
        ],
        "custom/search": {
            "format": "󰣇",
            "on-click": azure + " search",
            "tooltip-format": "Приложения  ·  Win + Пробел",
        },
        "niri/workspaces": {
            "format": "{index}",
            "workspace-taskbar": {
                "enable": True,
                "icon-size": 16,
                "orientation": "vertical" if side else "horizontal",
            },
        },
        "niri/window": {
            "format": "{title}",
            "max-length": 35,
            "on-click": "niri msg action toggle-overview",
        },
        "niri/language": {
            "format": "{shortDescription}",
            "on-click": "niri msg action switch-layout next",
        },
        "tray": {"icon-size": 15, "spacing": 7},
        "clock": {
            "format": "{:%H\n%M}" if side else "{:%d %b   %H:%M}",
            "tooltip-format": "<tt>{calendar}</tt>",
            "on-click": azure + " windows",
        },
        "network": {
            "format-wifi": "",
            "format-ethernet": "󰈀",
            "format-disconnected": "󰤭",
            "tooltip-format": "{ifname}  {ipaddr}",
            "on-click": "kitty -e nmtui",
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
            "format": "{icon}" if side else "{icon}  {capacity}%",
            "format-icons": ["", "", "", "", ""],
            "states": {"critical": 15},
            "interval": INTEL["battery_interval"] if p["intel"] else 30,
        },
        "custom/settings": {
            "format": "",
            "on-click": azure,
            "tooltip-format": "Настройки  ·  Win + I",
        },
    }


def render(p, directory):
    if (
        p["edge"] not in EDGES
        or not 30 <= p["thickness"] <= 64
        or not 30 <= p["alpha"] <= 100
    ):
        raise ValueError("Недопустимые параметры панели")
    style = (ROOT / "waybar.css").read_text()
    side = p["edge"] in ("left", "right")
    line = {"top": "0 -1px", "bottom": "0 1px", "left": "-1px 0", "right": "1px 0"}[
        p["edge"]
    ]
    for token, value in [
        ("ALPHA", str(p["alpha"] / 100)),
        ("LINE", line),
        ("PAD", "6px 0" if side else "0 8px"),
        ("SMALL", "4px 0" if side else "0 6px"),
    ]:
        style = style.replace("@" + token + "@", value)
    for name, content in [
        ("profile.json", json.dumps(p, ensure_ascii=False, indent=2)),
        ("waybar.json", json.dumps(waybar(p), ensure_ascii=False, indent=2)),
        ("waybar.css", style),
        ("desktop.kdl", kdl(p)),
    ]:
        (directory / name).write_text(content)
    run("niri", "validate", "-c", str(directory / "desktop.kdl"))


def atomic(file, content):
    file.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=file.parent, delete=False, mode="w") as tmp:
        tmp.write(content)
    os.replace(tmp.name, file)


def active():
    return NIRI.is_file() and not NIRI.is_symlink() and NIRI.read_text() == ENTRY


def apply(p, install=False):
    HOME.mkdir(parents=True, exist_ok=True)
    with (
        (HOME / ".lock").open("w") as lock,
        tempfile.TemporaryDirectory(dir=HOME) as tmp,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not install and not active():
            raise RuntimeError(
                "Azure не подключён. Запусти ./install из каталога проекта."
            )
        stage = Path(tmp)
        render(p, stage)
        if install:
            desktop_entry()
        if install and not active():
            if NIRI.parent.is_symlink():
                backup = NIRI.parent.with_name(
                    "niri.before-azure." + str(time.time_ns())
                )
                backup.symlink_to(os.readlink(NIRI.parent))
                atomic(HOME / "previous", str(backup))
                print("Ссылка сохранена:", backup)
                NIRI.parent.unlink()
            elif NIRI.is_symlink() or NIRI.exists():
                if not NIRI.is_file():
                    raise RuntimeError("Проверь путь " + str(NIRI))
                backup = NIRI.with_name(
                    "config.kdl.before-azure." + str(time.time_ns())
                )
                if NIRI.is_symlink():
                    backup.symlink_to(os.readlink(NIRI))
                else:
                    shutil.copy2(NIRI, backup)
                print("Копия сохранена:", backup)
                atomic(HOME / "previous", str(backup))
            else:
                atomic(HOME / "previous", "")
        for name in ("waybar.css", "waybar.json", "desktop.kdl", "profile.json"):
            os.replace(stage / name, HOME / name)
        if install and not active():
            atomic(NIRI, ENTRY)

    bar(reload=True)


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
            and backup.name.startswith("niri.before-azure.")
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
            print("Каталог Azure сохранён:", saved)
        elif backup.parent != NIRI.parent or not backup.name.startswith(
            "config.kdl.before-azure."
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
    if not (reload or stop):
        proc = sp.Popen(["waybar", "-c", cfg, "-s", str(HOME / "waybar.css")])
        atomic(pidfile, str(proc.pid))


def desktop_entry():
    target = DATA.parent / "applications/azure-settings.desktop"
    command = str(ROOT / "azure").replace("%", "%%")
    if any(c in command for c in ('"', "\\", "$", "`", "\n")):
        raise ValueError("Выбери путь без спецсимволов")
    if target.exists() and "StartupWMClass=azure-settings" not in target.read_text():
        raise RuntimeError("Имя ярлыка уже занято: " + str(target))
    atomic(
        target,
        f'''[Desktop Entry]
Type=Application
Name=Azure Settings
Name[ru]=Настройки Azure
Exec="{command}"
Icon={ROOT}/assets/azure.svg
StartupWMClass=azure-settings
Categories=Settings;
''',
    )


def intel_status():
    import glob

    packages = ("mesa", "intel-ucode", "intel-media-driver", "vulkan-intel")
    lines = []
    if shutil.which("pacman"):
        for pkg in packages:
            result = sp.run(
                ["pacman", "-Q", pkg], check=False, capture_output=True, text=True
            )
            lines.append(
                result.stdout.strip()
                if not result.returncode
                else pkg + "   ·   нет пакета"
            )
    for file in glob.glob("/sys/class/drm/card[0-9]*/device/driver"):
        if Path(file).parent.joinpath("vendor").read_text().strip() == "0x8086":
            lines.append("GPU   ·   " + Path(file).resolve().name)
    path = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_driver")
    if path.exists():
        lines.append("CPU   ·   " + path.read_text().strip())
    if shutil.which("powerprofilesctl"):
        lines.append("Питание   ·   " + run("powerprofilesctl", "get"))
    return "\n".join(lines) or "Не удалось получить данные о драйверах."

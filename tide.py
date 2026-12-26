"""Install the SDDM theme on explicit request, without touching other themes."""

import configparser
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "sddm"
FILES = ("night.png", "Glyph.qml", "Main.qml", "metadata.desktop")
THEMES = Path("/usr/share/sddm/themes")
TARGET = THEMES / "lumen-tide"
DROP = Path("/etc/sddm.conf.d/zz-lumen-tide.conf")
MAIN = Path("/etc/sddm.conf")
VENDOR = Path("/usr/lib/sddm/sddm.conf.d")
CONFIG = SOURCE / "lumen-tide.conf"


def same(a, b):
    return b.is_file() and not b.is_symlink() and a.read_bytes() == b.read_bytes()


def enabled():
    return same(CONFIG, DROP)


def check_conflicts():
    if DROP.is_symlink() or (DROP.exists() and not enabled()):
        raise RuntimeError(f"Файл {DROP} уже занят. LumenOS не будет его заменять.")
    if TARGET.is_symlink() or (TARGET.exists() and not TARGET.is_dir()):
        raise RuntimeError(f"Проверь путь {TARGET}")
    if TARGET.exists() and any(TARGET.iterdir()):
        marker = TARGET / "metadata.desktop"
        if (
            not marker.is_file()
            or "Theme-Id=lumen-tide" not in marker.read_text().splitlines()
        ):
            raise RuntimeError(f"Каталог {TARGET} уже занят.")
    for name in FILES:
        if (TARGET / name).is_symlink():
            raise RuntimeError(f"Нельзя заменить ссылку {TARGET / name}")
    # SDDM loads the legacy configuration last, even after local drop-ins.
    directory = THEMES
    for path in [
        *sorted(VENDOR.glob("*.conf")),
        *sorted(DROP.parent.glob("*.conf")),
        MAIN,
    ]:
        if not path.is_file() or path == DROP:
            continue
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        with path.open() as stream:
            parser.read_file(stream)
        if not parser.has_section("Theme"):
            continue
        values = parser["Theme"]
        if values.get("ThemeDir"):
            directory = Path(values["ThemeDir"])
        if (
            path == MAIN or (path.parent == DROP.parent and path.name > DROP.name)
        ) and "Current" in values:
            raise RuntimeError(
                f"Параметр [Theme] Current в {path} имеет приоритет. Настройки не изменены."
            )
    if directory != THEMES:
        raise RuntimeError(f"SDDM использует другой каталог тем: {directory}")


def preview():
    exe = shutil.which("sddm-greeter-qt6")
    if not exe:
        raise RuntimeError("Нужен sddm-greeter-qt6 из пакета sddm.")
    return [exe, "--test-mode", "--theme", str(SOURCE)]


def polkit():
    return (
        not sys.stdin.isatty()
        and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))
        and shutil.which("pkexec")
    )


def privileged(*args):
    if polkit():
        subprocess.run(
            ["pkexec", "--disable-internal-agent", *map(str, args)], check=True
        )
        return
    auth = next((x for x in ("sudo", "doas", "run0") if shutil.which(x)), None)
    if not auth:
        raise RuntimeError("Для изменения темы нужен sudo, doas или run0.")
    subprocess.run([auth, *map(str, args)], check=True)


def change(action):
    if action == "preview":
        subprocess.run(preview(), check=True)
        return
    if action == "sync" and not enabled():
        return
    if action == "disable":
        if not enabled():
            if DROP.exists() or DROP.is_symlink():
                raise RuntimeError(
                    f"Содержимое {DROP} изменено вручную. Файл сохранён."
                )
            return
    else:
        check_conflicts()
        if enabled() and all(same(SOURCE / f, TARGET / f) for f in FILES):
            return
        preview()  # Require the Qt 6 greeter before changing the active theme.
    if not sys.stdin.isatty() and not polkit():
        if "--in-terminal" in sys.argv:
            raise RuntimeError("Нет интерактивного терминала.")
        subprocess.run(
            [
                "kitty",
                "--config",
                "NONE",
                "--title",
                "Lumen Tide",
                str(ROOT / "theme"),
                action,
                "--in-terminal",
            ],
            check=True,
        )
        if enabled() == (action == "disable") or (
            action != "disable" and not all(same(SOURCE / f, TARGET / f) for f in FILES)
        ):
            raise RuntimeError("Изменение темы не завершено.")
        return
    if action == "disable":
        privileged("/usr/bin/unlink", DROP)
        print("Настройки Lumen Tide отключены. SDDM использует прежнее оформление.")
        return
    # Activate only after every file has been copied out of the user's home.
    privileged("/usr/bin/install", "-Dm644", "-t", TARGET, *(SOURCE / f for f in FILES))
    if not all(same(SOURCE / f, TARGET / f) for f in FILES):
        raise RuntimeError("Не удалось проверить файлы темы.")
    if not enabled():
        privileged("/usr/bin/install", "-DTm644", CONFIG, DROP)
    print(
        "Lumen Tide готова. Тема видна всем пользователям при следующем запуске SDDM."
    )


if __name__ == "__main__":
    if os.geteuid() == 0:
        sys.exit("Запускай ./theme без sudo.")
    if len(sys.argv) < 2 or sys.argv[1] not in ("enable", "disable", "preview", "sync"):
        sys.exit("./theme preview | enable | disable | sync")
    try:
        change(sys.argv[1])
    except (
        OSError,
        RuntimeError,
        subprocess.SubprocessError,
        configparser.Error,
    ) as exc:
        print(exc, file=sys.stderr)
        if "--in-terminal" in sys.argv and sys.stdin.isatty():
            input("Enter — закрыть")
        sys.exit(1)

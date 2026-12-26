#!/usr/bin/python3 -I
"""Set up an opt-in Calamares profile using the signed CachyOS package's data.

Refuse incompatible module layouts *before* Calamares opens. Keep the original
online profile and the original package list intact for the rescue session.
"""

import os
import re
import tempfile
from pathlib import Path

import yaml


def compose(settings, chooser, net, groups, packages, intel_cpu, intel_gpu):
    def one(items, **test):
        matches = [it for it in items if all(it.get(k) == v for k, v in test.items())]
        if len(matches) != 1:
            raise ValueError(f"Несовместимый профиль CachyOS: {test}")
        return matches[0]

    instances = settings["instances"]
    sequence = settings["sequence"]
    show = next(
        step["show"]
        for step in sequence
        if "packagechooser@desktop" in step.get("show", [])
    )
    steps = next(step["exec"] for step in sequence if "umount" in step.get("exec", []))
    if not (
        show.index("packagechooser@desktop")
        < show.index("netinstall")
        < show.index("summary")
        and steps.index("mount")
        < steps.index("packages@online")
        < steps.index("users")
        < steps.index("displaymanager")
        < steps.index("shellprocess@cleanup_calamares")
        < steps.index("umount")
        and chooser["method"] == "netinstall-select"
        and not any("lumen" in str(tag) for tag in instances)
    ):
        raise ValueError("Неизвестная последовательность шагов Calamares")
    desktop = one(instances, id="desktop", module="packagechooser")
    desktop["config"] = "lumen-desktop.conf"
    one(chooser["items"], id="Niri")
    chooser.update(
        default="Niri",
        mode="required",
        items=[
            {
                "id": "Niri",
                "name": "LumenOS  /  Niri",
                "description": "LumenOS desktop with Niri, Waybar, a floating media island and graphical settings.",
                "description[ru]": "Рабочий стол на Niri с панелью задач, Нимбом, виджетами и графическими настройками.",
                "screenshot": "/etc/calamares/images/niri.webp",
            }
        ],
    )
    if not all(
        re.fullmatch(r"[a-z0-9][a-z0-9+._-]*(?:>=[0-9.]+)?", x) for x in packages
    ):
        raise ValueError("Некорректный файл session/packages.txt")
    required = [item.split(">=")[0] for item in packages]
    if not {"niri", "waybar", "git", "python-pyqt6"}.issubset(required):
        raise ValueError("Список зависимостей неполный")
    required.extend(["sddm", "gnome-keyring", "octopi", "power-profiles-daemon"])
    if intel_cpu:
        required.extend(["intel-ucode", "linux-firmware-intel", "sof-firmware"])
    if intel_gpu:
        required.extend(
            ["intel-media-driver", "vulkan-intel", "libva-utils", "vulkan-tools"]
        )
    if not groups or len(groups) < 3:
        raise ValueError("Список пакетов CachyOS неполный")
    niri = one(groups, name="Niri")
    niri.update(packages=list(dict.fromkeys(required)), selected=True, critical=True)
    niri["description"] = "LumenOS with Niri and SDDM"
    niri["description[ru]"] = "LumenOS с Niri и SDDM"
    # Use the package's local, signed version of netinstall.yaml. Do not race
    # the remote live manifest or replace the distribution's other groups.
    net["groupsUrl"] = ["file:///etc/calamares/modules/lumen-packages.yaml"]
    net["required"] = True
    instances.extend(
        [
            {"id": "lumen", "module": "netinstall", "config": "lumen-net.conf"},
            {"id": "lumen", "module": "shellprocess", "config": "lumen-deploy.conf"},
        ]
    )
    show[show.index("netinstall")] = "netinstall@lumen"
    # Run only after interactive partitioning and normal package installation.
    # Install the files before the regular Btrfs snapshot where supported.
    insert = (
        "gucc@btrfs_snapshot"
        if "gucc@btrfs_snapshot" in steps
        else "shellprocess@cleanup_calamares"
    )
    steps.insert(steps.index(insert), "shellprocess@lumen")
    settings["prompt-install"] = True
    return {
        "modules/lumen-desktop.conf": chooser,
        "modules/lumen-packages.yaml": groups,
        "modules/lumen-net.conf": net,
        "modules/lumen-deploy.conf": {
            "dontChroot": True,
            "timeout": 180,
            "script": ['/usr/local/lib/lumen-live/deploy "${ROOT}"'],
        },
        "settings.conf": settings,
    }


def configure(source, dest, project, cpu, gpu):
    files = [
        source / "settings_online.conf",
        *(
            dest / "modules" / f
            for f in (
                "packagechooser_desktop.conf",
                "netinstall.conf",
                "netinstall.yaml",
            )
        ),
    ]
    result = compose(
        *(yaml.safe_load(f.read_text()) for f in files),
        (project / "session/packages.txt").read_text().splitlines(),
        cpu,
        gpu,
    )
    # settings.conf references the new modules only after all were written.
    for name, data in result.items():
        target = dest / name
        payload = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120)
        with tempfile.NamedTemporaryFile(
            mode="w", dir=target.parent, delete=False
        ) as tmp:
            tmp.write(payload)
            tmp.flush()
            os.fchmod(tmp.fileno(), 0o644)
        os.replace(tmp.name, target)


def main():
    if os.geteuid() or not Path("/etc/lumen-live").is_file():
        raise SystemExit("Только для LumenOS Live")
    if not Path("/opt/lumenos.bundle").is_file():
        raise SystemExit("Нет локального пакета LumenOS")
    cpu = "GenuineIntel" in Path("/proc/cpuinfo").read_text()
    gpu = any(
        p.read_text().strip() == "0x8086"
        for p in Path("/sys/class/drm").glob("card[0-9]*/device/vendor")
    )
    configure(
        Path("/usr/share/calamares"),
        Path("/etc/calamares"),
        Path("/opt/lumenos"),
        cpu,
        gpu,
    )


if __name__ == "__main__":
    main()

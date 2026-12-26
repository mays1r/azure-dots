"""Add Niri and a native recovery session to the original boot menus."""

import sys
from pathlib import Path


def menu(data, grub):
    data = data.replace("copytoram=auto", "copytoram=n")
    if grub:
        anchor = 'menuentry "CachyOS" '
        start = data.index(anchor)
        end = data.index("\n}", start) + 2
        normal = data[start:end]
        fallback = (
            normal.replace("'cachyos'", "'lumen-plasma'")
            .replace(anchor, 'menuentry "CachyOS - Plasma (recovery)" ')
            .replace("copytoram=n", "copytoram=n lumen.plasma=1")
        )
        data = data[:end] + "\n\n" + fallback + data[end:]
        data = data.replace(anchor, 'menuentry "LumenOS - Niri" ')
        data = data.replace(
            'menuentry "CachyOS LTS Kernel"', 'menuentry "LumenOS - Niri (LTS)"'
        )
        header = data.index("# Welcome Text")
        content = (
            data.index("# Menu entries")
            if "# Menu entries" in data
            else data.index('menuentry "LumenOS - Niri"')
        )
        data = (
            data[:header]
            + """
# Use the upstream text menu if a platform doesn't support gfxmenu.
if [ -f /boot/lumen/theme.txt ]; then
    insmod gfxmenu
    insmod png
    if loadfont /boot/lumen/16.pf2 /boot/lumen/18.pf2 /boot/lumen/48.pf2; then
        set theme=/boot/lumen/theme.txt
        export theme
    fi
fi

"""
            + data[content:]
        )
        for old, new in (
            ("LumenOS - Niri (LTS)", "Niri   /   ядро LTS"),
            ("LumenOS - Niri", "Запустить LumenOS"),
            ("CachyOS - Plasma (recovery)", "Plasma   /   запасной сеанс"),
            ("CachyOS Legacy Hardware (GPU nomodeset)", "Plasma   /   nomodeset"),
            ("Run Memtest86+ (RAM test)", "Проверка памяти"),
            ("UEFI Firmware Settings", "Параметры UEFI"),
            ("System shutdown", "Выключить"),
            ("System restart", "Перезагрузить"),
        ):
            data = data.replace(old, new)
    else:
        standard, extra = data.split("# Fallback", 1)
        fallback = (
            standard.replace("LABEL cos64", "LABEL cos64plasma")
            .replace("CachyOS default", "CachyOS - Plasma")
            .replace("copytoram=n", "copytoram=n lumen.plasma=1")
        )
        data = (
            standard.replace("CachyOS default", "LumenOS - Niri")
            + fallback
            + "# Fallback"
            + extra
        )
    return data.replace(
        " nomodeset nvme_load=yes", " nomodeset lumen.plasma=1 nvme_load=yes"
    )


def main(source, target):
    for rel in ("grub/grub.cfg", "grub/loopback.cfg", "syslinux/archiso_sys-linux.cfg"):
        out = Path(target) / rel
        out.parent.mkdir(exist_ok=True, parents=True)
        out.write_text(menu((Path(source) / rel).read_text(), rel.startswith("grub/")))


if __name__ == "__main__":
    main(*sys.argv[1:])

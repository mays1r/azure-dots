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
        data = data.replace(
            "Welcome to CachyOS $CACHYOS_VERSION Live ISO", "LumenOS Live  /  CachyOS"
        )
        data = data.replace(
            "CachyOS Legacy Hardware (GPU nomodeset)", "CachyOS - Plasma (nomodeset)"
        )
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

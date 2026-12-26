#!/usr/bin/env bash
# Input is an extracted ISO, generated overlay, package list and pseudo file.
set -euo pipefail
umask 022
root=$(dirname "$(realpath "$0")")
cd "${1:?image work directory}"
out=$(realpath -m "${2:?output ISO}")
[[ -f base.pseudo && -f stage/opt/lumenos/start && ! -e $out ]] || exit 2
base=cachyos-desktop-linux-261123.iso
echo 'bb9d4c4091ef6445e78f1a67052d9d3f22bdff2608f3b2e226bac99bb0b708ec  cachyos-desktop-linux-261123.iso' | sha256sum -c -
python3 "$root/boot.py" boot updated
"$root/theme.sh" updated/theme stage
mksquashfs stage updated/airootfs.sfs -noappend -all-root -pseudo-override \
    -pf base.pseudo -no-progress -processors "${JOBS:-4}" -mem 2G \
    -comp zstd -b 1M -Xcompression-level "${LEVEL:-12}" >squashfs.log 2>&1
(cd updated && sha512sum airootfs.sfs > airootfs.sha512)
xorriso -abort_on FAILURE -indev "$base" -outdev "$out" \
    -volume_date uuid 2026112300223400 \
    -map updated/airootfs.sfs /arch/x86_64/airootfs.sfs \
    -map updated/airootfs.sha512 /arch/x86_64/airootfs.sha512 \
    -map full.packages /arch/pkglist.x86_64.txt \
    -map updated/grub/grub.cfg /boot/grub/grub.cfg \
    -map updated/grub/loopback.cfg /boot/grub/loopback.cfg \
    -map updated/syslinux/archiso_sys-linux.cfg /boot/syslinux/archiso_sys-linux.cfg \
    -map updated/theme /boot/lumen \
    -map stage/opt/lumenos /LumenOS \
    -boot_image any replay -commit -end >xorriso.log 2>&1
(cd "$(dirname "$out")" && sha256sum "$(basename "$out")" > "$out.sha256")

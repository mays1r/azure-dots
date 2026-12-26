#!/usr/bin/env bash
# Rebuild on CachyOS/Arch x86-64 with an unprivileged user namespace.
set -euo pipefail
umask 022
root=$(dirname "$(realpath "$0")")
[[ $EUID != 0 && $(uname -m) == x86_64 ]] || { echo "Run unprivileged on x86-64." >&2; exit 2; }
out=$(realpath -m "${2:?Usage: live/build.sh BUILD_DIR OUTPUT.iso}")
work=$(realpath -m "${1:?build directory}")
source_dir=$(realpath "$root/..")
[[ $work != / && $work != "$source_dir" && $work != "$source_dir/"* && ! -e $out ]] || exit 2
[[ -z $(git -C "$source_dir" status --porcelain) ]] || { echo 'Use a clean checkout.' >&2; exit 2; }
for app in git pacman gpg xorriso mksquashfs unsquashfs unshare grub-mkfont magick python3 curl localedef; do
    command -v "$app" >/dev/null || { echo "Missing $app" >&2; exit 2; }
done
unshare --map-root-user true
mkdir -p "$work" "$(dirname "$out")"
cache=$(realpath -m "${CACHE:-$work/cache}")
mkdir -p "$cache"
cd "$work"
[[ -z $(find . -mindepth 1 -maxdepth 1 ! -name cache -print -quit) ]] || { echo 'Use a fresh build directory.' >&2; exit 2; }
base=cachyos-desktop-linux-261123.iso
url=https://mirror.cachyos.org/ISO/desktop/261123
for file in "$base" "$base.sig"; do
    if [[ ! -e $cache/$file && ${OFFLINE:-0} != 1 ]]; then
        curl --proto '=https' --proto-redir '=https' --retry 2 -fsSL -o "$cache/$file.partial" "$url/$file"
        mv "$cache/$file.partial" "$cache/$file"
    fi
    test -s "$cache/$file"
    ln -s "$cache/$file" "$file"
done
sha=bb9d4c4091ef6445e78f1a67052d9d3f22bdff2608f3b2e226bac99bb0b708ec
echo "$sha  $base" | sha256sum -c -
xorriso -abort_on FAILURE -osirrox on -indev "$base" \
    -extract /arch/x86_64/airootfs.sfs airootfs.sfs \
    -extract /arch/x86_64/airootfs.sha512 airootfs.sha512 \
    -extract /arch/pkglist.x86_64.txt packages -extract /boot boot -end > extract.log 2>&1
sha512sum -c airootfs.sha512
unsquashfs -d base-db -no-progress airootfs.sfs var/lib/pacman/local \
    usr/share/pacman/keyrings etc/plasmalogin.conf etc/plasmalogin.conf.d \
    usr/local/bin/calamares-online.sh >database.log
chmod u+w base-db
cp base-db/usr/local/bin/calamares-online.sh base-db/online.sh
mkdir -m700 keys
gpg --batch --homedir "$PWD/keys" --import base-db/usr/share/pacman/keyrings/{archlinux,cachyos}.gpg >keyring.log 2>&1
gpg --batch --homedir "$PWD/keys" --status-fd 1 --verify "$base.sig" "$base" > signature.log
grep -q '^\[GNUPG:\] VALIDSIG 882DCFE48E2051D48E2562ABF3B607488DB35A47 ' signature.log
"$root/stage.sh" "$cache"
"$root/overlay.sh" stage base-db
unsquashfs -no-progress -pf base.pseudo airootfs.sfs >rootfs.log
"$root/pack.sh" "$PWD" "$out"
(cd "$(dirname "$out")" && sha256sum -c "$out.sha256")
echo "Built $out"

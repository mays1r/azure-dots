#!/usr/bin/env bash
set -euo pipefail
umask 022
root=$(dirname "$(realpath "$0")")
out=${1:?theme directory}
stage=${2:?stage}
mkdir -p "$out"
for size in 16 18 48; do
    grub-mkfont -n Lumen -s "$size" -r 0x20-0x7e,0x400-0x4ff,0x2010-0x202f \
        -o "$out/$size.pf2" "$stage/usr/share/fonts/inter/InterVariable.ttf" 2>"$out/font.log" || { cat "$out/font.log" >&2; exit 1; }
done
rm -- "$out/font.log"
cp "$root/theme.txt" "$out/"
cp "$stage/usr/share/licenses/inter-font/LICENSE.txt" "$out/Inter-LICENSE.txt"
cp "$root/../assets/lumen.png" "$out/"
# Flat-colour tiles for GRUB's pixmap widget. No modification of the wallpaper.
magick -size 8x8 'xc:#0a152bee' -depth 8 "PNG32:$out/glass.png"
magick -size 8x8 'xc:#a8dcff' -depth 8 "PNG32:$out/active_c.png"
chmod -R a+rX,go-w "$out"

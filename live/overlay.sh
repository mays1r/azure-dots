#!/usr/bin/env bash
# Usage: overlay.sh staging-root base-config-tree
# Compose only the additional files, preserving the main image as pseudo files.
set -euo pipefail
umask 022
stage=$(realpath -e "${1:?staging root}")
base=$(realpath -e "${2:?extracted base settings}")
[[ $stage != / && $stage != "$base" && -f $stage/usr/bin/niri ]] || exit 2
cd "$(dirname "$(realpath "$0")")/.."
install -d "$stage"/{opt/lumenos,usr/local/bin,usr/local/lib/lumen-live,etc/plasmalogin.conf.d,etc/systemd/system/multi-user.target.wants,usr/share/wayland-sessions,usr/share/applications}
touch "$stage/etc/lumen-live"
install -d "$stage/usr/lib/locale"
localedef --no-archive -i ru_RU -f "${CHARMAP:-UTF-8}" "$stage/usr/lib/locale/ru_RU.utf8"
# Export only committed content. The bundle bootstraps an offline user checkout.
[[ $(git branch --show-current) == lumen && -z $(git status --porcelain) ]] || {
    echo 'Use a clean checkout of the lumen branch.' >&2
    exit 1
}
[[ -z $(find "$stage/opt/lumenos" -mindepth 1 -print -quit) ]] || {
    echo 'Use an empty stage/opt/lumenos directory.' >&2
    exit 1
}
git archive HEAD | tar -xf - -C "$stage/opt/lumenos"
git bundle create "$stage/opt/lumenos.bundle" refs/heads/lumen
chmod 644 "$stage/opt/lumenos.bundle"
git bundle verify "$stage/opt/lumenos.bundle"
chmod -R a+rX,go-w "$stage/opt/lumenos"
install -m755 live/lumen-live "$stage/usr/local/bin/"
install -m755 live/prepare "$stage/usr/local/lib/lumen-live/"
install -m644 live/lumen-welcome.desktop "$stage/usr/share/applications/"
install -m644 live/lumen-prepare.service "$stage/etc/systemd/system/"
ln -sfn ../lumen-prepare.service "$stage/etc/systemd/system/multi-user.target.wants/"
for file in etc/plasmalogin.conf etc/plasmalogin.conf.d/autologin.conf; do
    grep -qx Session=plasma.desktop "$base/$file"
    sed 's/^Session=plasma.desktop$/Session=lumenos.desktop/' "$base/$file" > "$stage/$file"
done
sed 's@/usr/local/bin/lumenos-session@/usr/local/bin/lumen-live@g' \
    session/lumenos.desktop > "$stage/usr/share/wayland-sessions/lumenos.desktop"
install -m755 live/configure.py "$stage/usr/local/lib/lumen-live/configure"
install -m755 live/deploy "$stage/usr/local/lib/lumen-live/"
python3 live/online.py "$base/online.sh" "$stage/usr/local/bin/lumen-install-online"
# This passwordless, ephemeral desktop has no need for an SSH server.
ln -sfn /dev/null "$stage/etc/systemd/system/sshd.service"

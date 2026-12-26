#!/usr/bin/env bash
# Run in a private, empty build directory after extracting the stock pacman db.
set -euo pipefail
umask 022
root=$(dirname "$(realpath "$0")")
cache=$(realpath "${1:?package cache}")
[[ -d base-db/var/lib/pacman/local && -f packages && ! -e stage && ! -e newdb ]] || exit 2
mkdir -p stage newdb hooks
cp -a base-db/var/lib/pacman/local newdb/
# Neither reloading host services nor installing hooks on this host is appropriate.
ln -s /dev/null hooks/gvfsd.hook
ln -s /dev/null hooks/gtk4-querymodules.hook
python3 "$root/fetch.py" "$cache" "$PWD/keys" >transaction
mapfile -t files < transaction
[[ ${#files[@]} -eq $(wc -l < "$root/packages.lock") ]] || exit 1
cat >stage.conf <<CONF
[options]
Architecture = x86_64
RootDir = $PWD/stage
DBPath = $PWD/newdb
CacheDir = $cache
HookDir = $PWD/hooks
LogFile = $PWD/pacman.log
GPGDir = $PWD/keys
LocalFileSigLevel = Required TrustAll
CONF
# The lock and supplied distribution keyrings were checked above. Have libalpm
# check package signatures and resolve the whole installation a second time.
unshare --map-root-user pacman --config "$PWD/stage.conf" -U --noscriptlet \
    --noprogressbar --noconfirm --needed "${files[@]}" > transaction.log 2>&1 ||
    { tail -40 transaction.log >&2; exit 3; }
mkdir -p stage/var/lib/pacman/local
for file in newdb/local/*; do
    if [[ ! -e base-db/var/lib/pacman/local/${file##*/} ]]; then
        cp -a "$file" stage/var/lib/pacman/local/
    fi
done
if [[ $(find stage/var/lib/pacman/local -mindepth 1 -maxdepth 1 -type d | wc -l) -ne ${#files[@]} ]]; then
    echo 'Unexpected number of installed packages' >&2
    exit 1
fi
(cat packages; cut -d' ' -f1,2 "$root/packages.lock") | LC_ALL=C sort -u >full.packages

#!/bin/bash
# Only offer to enable missing services. Never disable, unmask or restart one.
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
source session/ui.sh
(( EUID != 0 )) || exit 1

units=()
audio=()
in_use() {
    systemctl is-active --quiet "$@" || systemctl is-enabled --quiet "$@"
}
for unit in NetworkManager.service bluetooth.service; do
    state=$(systemctl is-enabled "$unit" 2>/dev/null || true)
    case $state in
        enabled) systemctl is-active --quiet "$unit" && continue ;;
        disabled|enabled-runtime) ;;
        *) echo "Пропускаю $unit ($state)."; continue ;;
    esac
    if [[ $unit == NetworkManager.service ]] &&
       ! systemctl is-active --quiet "$unit" &&
       in_use systemd-networkd.service connman.service dhcpcd.service iwd.service; then
        echo 'Похоже, сетью управляет другая служба. Для Wi-Fi в LumenOS нужен NetworkManager. Текущая сеть сохранена.'
        continue
    fi
    units+=("$unit")
done
for unit in pipewire.socket pipewire-pulse.socket wireplumber.service; do
    state=$(systemctl --user is-enabled "$unit" 2>/dev/null || true)
    case $state in
        enabled) systemctl --user is-active --quiet "$unit" && continue ;;
        disabled|enabled-runtime) ;;
        *) echo "Пропускаю $unit ($state)."; continue ;;
    esac
    audio+=("$unit")
done
if (( ${#units[@]} + ${#audio[@]} == 0 )); then
    exit 0
fi
summary='Включить сейчас и при следующей загрузке?'
if (( ${#units[@]} )); then
    summary+=$'\n\nДля всех пользователей\n'"${units[*]}"
fi
if (( ${#audio[@]} )); then
    summary+=$'\n\nЗвук в твоём аккаунте\n'"${audio[*]}"
fi
if ! message question "$summary"; then
    echo 'Службы оставлены без изменений. Их можно настроить через ./install --services.'
    exit 0
fi
status=0
if (( ${#units[@]} )); then
    privileged /usr/bin/systemctl enable --now "${units[@]}" || status=1
fi
if (( ${#audio[@]} )); then
    systemctl --user enable --now "${audio[@]}" || status=1
fi
exit "$status"

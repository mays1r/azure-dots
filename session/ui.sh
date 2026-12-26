# shellcheck shell=bash
# Sourced by the unprivileged installer, setup and service checks.
title='LumenOS'
dialog=''
if [[ ! -t 0 && ( -n ${WAYLAND_DISPLAY:-} || -n ${DISPLAY:-} ) ]]; then
    if command -v zenity >/dev/null; then
        dialog=zenity
    elif command -v kdialog >/dev/null; then
        dialog=kdialog
    elif /usr/bin/python3 -I -c 'import gi; gi.require_version("Gtk","3.0")' 2>/dev/null; then
        dialog=gtk
    fi
fi

# Send untrusted diagnostics as plain text, including package names and paths.
message() {
    local mode=$1 body=$2
    case $dialog in
        zenity) zenity "--$mode" --title="$title" --no-markup --width=520 --text="$body" ;;
        kdialog)
            case $mode in
                question) mode=yesno ;;
                info) mode=msgbox ;;
            esac
            local escaped
            escaped=$(printf '%s' "$body" | sed 's/\&/\&amp;/g; s/</\&lt;/g; s/>/\&gt;/g')
            kdialog --title "$title" "--$mode" "<qt><p style='white-space: pre-wrap'>$escaped</p></qt>" ;;
        gtk) /usr/bin/python3 -I session/dialog.py "$mode" "$body" ;;
        *)
            printf '%s\n' "$body"
            if [[ $mode == question ]]; then
                local choice=''
                [[ -t 0 ]] && read -r -p 'Продолжить? [д/N] ' choice
                [[ $choice =~ ^([ДдYy]|[Дд]а|[Yy]es)$ ]]
            fi ;;
    esac
}

launch_terminal() {
    local -a term
    if command -v kitty >/dev/null; then
        term=(kitty --config NONE --title "$title")
    elif command -v foot >/dev/null; then
        term=(foot)
    elif command -v konsole >/dev/null; then
        term=(konsole --separate -e)
    elif command -v xterm >/dev/null; then
        term=(xterm -e)
    else
        message error 'Нужен терминал для sudo или графический агент polkit и zenity, kdialog либо GTK 3 с PyGObject.'
        return 1
    fi
    "${term[@]}" "$@"
}

# In GUI mode ask Polkit for every concrete binary. No elevated shell, no
# installer-owned authentication dialog, no credentials in logs.
privileged() {
    if [[ -n $dialog ]] && command -v pkexec >/dev/null; then
        pkexec --disable-internal-agent "$@"
    elif [[ ! -t 0 ]]; then
        return 1
    elif command -v sudo >/dev/null; then
        sudo "$@"
    elif command -v doas >/dev/null; then
        doas "$@"
    elif command -v run0 >/dev/null; then
        run0 "$@"
    else
        echo 'Нужен sudo, doas или run0.' >&2
        return 1
    fi
}

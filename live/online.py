"""Prepare an independent launcher from the verified CachyOS Live script."""

import sys
from pathlib import Path


def launcher(code):
    copy = 'sudo cp "/usr/share/calamares/settings_${mode}.conf" /etc/calamares/settings.conf'
    run = "exec pkexec-wrapper calamares"
    if (
        code.count(copy) != 1
        or code.count(run) != 1
        or code.index(copy) >= code.index(run)
    ):
        raise ValueError("Unsupported CachyOS installer script")
    # The original launcher still opens unmodified settings in the rescue session.
    # Keep the existing, signed keyring on network errors. Only refresh the
    # ephemeral Live environment and propagate pacman failures to the GUI.
    code = (
        "\n".join(
            line + " || exit 69"
            if line.lstrip().startswith(("sudo pacman ", "sudo pacman-key "))
            else line
            for line in code.splitlines()
            if not line.lstrip().startswith("sudo rm ")
            and "Remove current keyring" not in line
        )
        + "\n"
    )
    code = code.replace(copy, "sudo /usr/local/lib/lumen-live/configure || exit 65")
    code = code.replace(
        "main() {",
        """main() {
    [[ -f /etc/lumen-live && -f /opt/lumenos.bundle ]] || exit 66
    exec 9>"${XDG_RUNTIME_DIR:?}/lumen-calamares.lock"
    flock -n 9 || exit 67""",
    )
    # The stock pkexec-wrapper passes a relative Wayland name but drops
    # XDG_RUNTIME_DIR. Pass the verified absolute socket to the Qt client.
    return code.replace(
        run,
        """local socket="${WAYLAND_DISPLAY:?}"
    if [[ $socket != /* ]]; then socket="$XDG_RUNTIME_DIR/$socket"; fi
    [[ -S $socket && -O $socket && $socket == "$XDG_RUNTIME_DIR/"* ]] || exit 68
    exec sudo /usr/bin/env WAYLAND_DISPLAY="$socket" QT_QPA_PLATFORM=wayland LANG=ru_RU.UTF-8 /usr/bin/calamares""",
    )


if __name__ == "__main__":
    source, dest = map(Path, sys.argv[1:])
    dest.write_text(launcher(source.read_text()))
    dest.chmod(0o755)

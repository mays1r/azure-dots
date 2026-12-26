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
    code = code.replace(copy, "sudo /usr/local/lib/lumen-live/configure || exit 65")
    code = code.replace(
        "main() {",
        """main() {
    [[ -f /etc/lumen-live && -f /opt/lumenos.bundle ]] || exit 66
    exec 9>"${XDG_RUNTIME_DIR:?}/lumen-calamares.lock"
    flock -n 9 || exit 67""",
    )
    return code


if __name__ == "__main__":
    source, dest = map(Path, sys.argv[1:])
    dest.write_text(launcher(source.read_text()))
    dest.chmod(0o755)

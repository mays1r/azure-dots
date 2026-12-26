"""Avoid sitting on a blank virtual console if the Live GPU has no renderer."""

import json
import os
import time
from pathlib import Path


def check(msg, wait=time.sleep):
    for delay in (0, 1, 2, 4):
        if delay:
            wait(delay)
        try:
            if any(o.get("logical") for o in json.loads(msg("-j", "outputs")).values()):
                return True
        except (OSError, ValueError, RuntimeError):
            # A transport error alone is not evidence that the display failed.
            return True
    return False


def available(msg):
    if (
        os.environ.get("LUMEN_LIVE") != "1"
        or not Path("/etc/lumen-live").is_file()
        or check(msg)
    ):
        return True
    marker = Path(os.environ["XDG_RUNTIME_DIR"]) / "lumen-no-output"
    marker.touch()
    msg("action", "quit", "--skip-confirmation")
    return False

#!/bin/bash
set -eu
cd "$(dirname "$(realpath "$0")")"
if command -v pkexec >/dev/null &&
   /usr/bin/python3 -I -c 'import gi; gi.require_version("Gtk","3.0"); from gi.repository import Gtk; raise SystemExit(int(not Gtk.init_check()[0]))' 2>/dev/null; then
    exec /usr/bin/python3 -I session/wizard.py
fi
exec ./install </dev/null

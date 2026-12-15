#!/bin/sh
# Optional final component of an interactive installation. A missing GUI
# session or a launch failure must never roll back a successful installation.
set -u
[ -z "${COMMAND_LINE_INSTALL:-}" ] && [ "${3:-}" = / ] || exit 0
app=/Applications/v_ase.app
[ -d "$app" ] && [ ! -L "$app" ] || exit 0
uid=$(/usr/bin/stat -f '%u' /dev/console) || exit 0
case "$uid" in ''|*[!0-9]*) exit 0 ;; esac
[ "$uid" -ge 501 ] || exit 0
/bin/launchctl print "gui/$uid" >/dev/null 2>&1 || exit 0
# asuser selects the GUI bootstrap namespace, sudo drops installer privileges.
# Open the exact installed bundle, even if another copy is mounted.
if ! /bin/launchctl asuser "$uid" /usr/bin/sudo -n -H -u "#$uid" -- /usr/bin/open "$app"; then
    echo 'v_ase was installed. Open it from Applications.' >&2
fi
exit 0

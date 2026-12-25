#!/bin/bash
# Toggle GNOME's screen keyboard according to the Lenovo 17EF:610B keyboard
# cover presence.  udev creates this stable by-path link only while the
# keyboard cover's HID keyboard interface is attached.
set -u

KEYBOARD=/dev/input/by-path/platform-990000.i2c-event-kbd
SCHEMA=org.gnome.desktop.a11y.applications
KEY=screen-keyboard-enabled
LOG="$HOME/.local/state/j716f-osk-auto.log"
LOCK="${XDG_RUNTIME_DIR:-/tmp}/j716f-osk-auto.lock"
# Manual override (same idea as the auto-brightness switch): while this file
# exists, keep the screen keyboard enabled even if the keyboard cover is
# detected. Useful if the cover is attached but the user still wants touch
# typing, or if the auto detection is wrong.
FORCE="$HOME/.local/state/j716f-osk.force-on"
# System-wide override: used for the GDM greeter (whose $HOME is a fresh tmpfs
# directory on every greeter start, so a per-home file cannot persist).
FORCE_SYS=/etc/j716f-osk.force-on

mkdir -p "$(dirname "$LOG")"
exec 9>"$LOCK"
flock -n 9 || exit 0
exec >>"$LOG" 2>&1

echo "[$(date +%T)] osk-auto start pid=$$"
last=""
while :; do
    if [ -e "$FORCE" ] || [ -e "$FORCE_SYS" ]; then
        want=true
    elif [ -e "$KEYBOARD" ]; then
        want=false
    else
        want=true
    fi

    if [ "$want" != "$last" ]; then
        cur=$(/usr/bin/gsettings get "$SCHEMA" "$KEY" 2>/dev/null)
        cur=${cur//\'/}
        if [ "$cur" != "$want" ]; then
            if /usr/bin/gsettings set "$SCHEMA" "$KEY" "$want"; then
                echo "[$(date +%T)] keyboard=$([ -e "$KEYBOARD" ] && echo present || echo absent) force=$([ -e "$FORCE" ] || [ -e "$FORCE_SYS" ] && echo on || echo off) sysfs_state=$want was=$cur"
                last=$want
            else
                echo "[$(date +%T)] gsettings set $want failed, will retry"
            fi
        else
            last=$want
        fi
    fi
    sleep 1
done

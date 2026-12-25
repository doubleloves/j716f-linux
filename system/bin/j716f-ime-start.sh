#!/bin/bash
# Activate the configured Chinese input engine after GNOME login.
# IBus starts with engines, but on this GNOME 50 session the stored input
# source (index 1 = ('ibus','libpinyin')) was not applied to IBus at login;
# the default xkb:us::eng stayed active until a Super+Space switch.
LOG="$HOME/.local/state/j716f-ime-start.log"
mkdir -p "$(dirname "$LOG")"
exec >>"$LOG" 2>&1
echo "[$(date +%T)] j716f-ime-start"
sleep 3
for _ in $(seq 1 30); do
    cur=$(ibus engine 2>/dev/null)
    if [ -n "$cur" ]; then
        if [ "$cur" != "libpinyin" ]; then
            ibus engine libpinyin >/dev/null 2>&1
            sleep 0.5
            echo "was=$cur now=$(ibus engine 2>/dev/null)"
        else
            echo "already libpinyin"
        fi
        exit 0
    fi
    sleep 1
done
echo "ibus engine unavailable"
exit 1

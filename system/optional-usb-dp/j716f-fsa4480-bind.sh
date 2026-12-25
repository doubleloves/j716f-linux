#!/bin/bash
# For the #108 USB-DP experiment image only.
# The mainline fsa4480 driver probes before the chip answers (ID read -ENODEV)
# and is not retried automatically. Bind it from userspace after boot so the
# Type-C port / SBU switch can come up.
set -u
DRV=/sys/bus/i2c/drivers/fsa4480
DEV=/sys/bus/i2c/devices/15-0043
for _ in $(seq 1 60); do
    if [ -d "$DEV" ] && [ -e "$DRV/bind" ]; then
        if [ -L "$DEV/driver" ]; then
            echo "fsa4480 already bound"
            exit 0
        fi
        if echo 15-0043 > "$DRV/bind" 2>/dev/null; then
            echo "fsa4480 bound"
            exit 0
        fi
    fi
    sleep 1
done
echo "fsa4480 bind failed" >&2
exit 1

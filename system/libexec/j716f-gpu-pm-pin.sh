#!/bin/bash
# J716F: 只钉 GPU 的 runtime PM，避免播放视频时的电源转换；
# 显示子系统（ae00000）保持 auto —— 强制 on 会导致 DPU kickoff 超时/撕裂。
for d in /sys/class/drm/card*/device; do
    [ -e "$d/power/control" ] || continue
    echo on > "$d/power/control" 2>/dev/null
done
# 显示子系统恢复自动
for d in /sys/devices/platform/soc@0/ae00000.display-subsystem; do
    [ -e "$d/power/control" ] && echo auto > "$d/power/control" 2>/dev/null
done

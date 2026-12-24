#!/bin/bash
# 开机健康快照：每次启动记录关键状态，便于回溯
LOG=/var/log/j716f-boot-health.log

{
    echo "=== $(date '+%F %T') ==="
    echo "  uptime   : $(cut -d. -f1 /proc/uptime)s"
    echo "  kernel   : $(uname -r)"
    echo "  failed   : $(systemctl --failed --no-legend | wc -l)"
    echo "  graphical: $(systemctl is-active graphical.target 2>&1)  gdm=$(systemctl is-active gdm.service 2>&1)"
    echo "  gui-shell: $(pgrep -x -c gnome-shell)"
    echo "  wifi     : $(ip -4 addr show wlp1s0 2>/dev/null | grep -oP 'inet \K[0-9.]+' | head -1)"
    echo "  cpuidle  : $(ls -d /sys/devices/system/cpu/cpu0/cpuidle/state* 2>/dev/null | wc -l) states"
    echo "  venus    : $(lsmod | grep -c venus) loaded, /dev/video14=$( [ -e /dev/video14 ] && echo yes || echo no )"
    echo "  mic      : $(systemctl is-active j716f-microphone.service 2>&1)"
    echo "  lockup   : hard=$(dmesg | grep -ac 'hard LOCKUP') soft=$(dmesg | grep -ac 'soft lockup')"
    echo "  pstore   : $(ls /var/lib/systemd/pstore/*.enc.z 2>/dev/null | wc -l) 个加密转储"
} >> "$LOG" 2>&1

# 只保留最近 200 行
tail -200 "$LOG" > "$LOG.tmp" 2>/dev/null && mv "$LOG.tmp" "$LOG"

# 标记本次启动成功（供未来的 safe-mode 计数使用）
mkdir -p /var/lib/j716f
echo "0" > /var/lib/j716f/bootfail
date '+%F %T' > /var/lib/j716f/last-boot-ok
sync

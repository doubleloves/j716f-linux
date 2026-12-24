#!/bin/bash
# J716F 崩溃归档：把 pstore 证据按时间保存，并提炼签名
set +e
DEST=/var/log/j716f-crashes
mkdir -p "$DEST"

SRC=/var/lib/systemd/pstore
[ -d "$SRC" ] || exit 0

# 有新 ramoops 才归档
NEW=$(ls "$SRC"/dmesg-ramoops-* 2>/dev/null | head -1)
[ -n "$NEW" ] || exit 0

TS=$(date +%Y%m%d-%H%M%S)
OUT="$DEST/$TS"
mkdir -p "$OUT"
cp "$SRC"/dmesg-ramoops-* "$OUT"/ 2>/dev/null
cp "$SRC"/console-ramoops-* "$OUT"/ 2>/dev/null

SUM="$OUT/summary.txt"
{
    echo "=== 崩溃归档 $TS ==="
    echo "kernel: $(uname -r)"
    echo "boot: $(cut -d. -f1 /proc/uptime)s since boot"
    echo
    echo "--- 看门狗/panic ---"
    grep -a 'Watchdog detected\|Kernel panic\|hard LOCKUP' "$NEW" 2>/dev/null | head -5
    echo
    echo "--- 死核面包屑（前 12 条）---"
    grep -a -A12 'breadcrumbs (last' "$NEW" 2>/dev/null | head -14
    echo
    echo "--- 所有 CPU 的最后一条 ---"
    grep -a 'breadcrumbs (last' "$NEW" 2>/dev/null | sed 's/.*j716f-bc: //'
} > "$SUM" 2>&1

sync
echo "archived: $OUT" >> "$DEST/index.log"

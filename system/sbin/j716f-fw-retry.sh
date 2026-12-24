#!/bin/sh
# 26.04 ships these firmware-dependent drivers built-in, so they probe during
# initramfs, before the rootfs is mounted -> request_firmware() returns -ENOENT.
# Re-trigger them once the real root is up.  Idempotent: safe to run by hand.
sleep 3

# ath11k / QCA6390: retry the PCI bind so mhi loads ath11k/QCA6390/hw2.0/*
for d in /sys/bus/pci/devices/*; do
  [ "$(cat "$d/vendor" 2>/dev/null)" = "0x17cb" ] || continue
  echo "${d##*/}" > /sys/bus/pci/drivers/ath11k_pci/bind 2>/dev/null
done

# adsp / cdsp / slpi: remoteproc probes failed on qcom/sm8250/LENOVO/J716F/*.mbn
for r in /sys/class/remoteproc/remoteproc*; do
  [ -e "$r/state" ] || continue
  [ "$(cat "$r/state" 2>/dev/null)" = "offline" ] && echo start > "$r/state" 2>/dev/null
done

# bluetooth QCA over serdev: patch download also happens at probe time
for d in /sys/bus/serial/drivers/hci_uart_qca/*; do
  n=${d##*/}
  case "$n" in
    bind|unbind|uevent|module|new_id|remove_id|"*") continue ;;
  esac
  echo "$n" > /sys/bus/serial/drivers/hci_uart_qca/unbind 2>/dev/null
  sleep 1
  echo "$n" > /sys/bus/serial/drivers/hci_uart_qca/bind 2>/dev/null
done
exit 0

#!/bin/bash
set -u
# 1) 在线扩容根分区到 userdata 全尺寸
if ! grep -q 'j716f-resized' /etc/j716f-resized 2>/dev/null; then
  resize2fs /dev/sda18 2>/dev/null || true
  touch /etc/j716f-resized
fi
# 2) 写启动成功标记（initramfs 看门狗用）
touch /.boot-ok 2>/dev/null || true
exit 0

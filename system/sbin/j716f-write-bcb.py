#!/usr/bin/env python3
import struct, sys, os
# 写 Android BCB command 到 misc 分区（0..32 字节）
cmd = sys.argv[1] if len(sys.argv) > 1 else "boot-recovery"
with open("/dev/sda3", "r+b") as f:
    f.seek(0)
    f.write(b"boot-recovery\x00" + b"\x00" * (32 - len("boot-recovery")))
print("BCB set:", cmd)

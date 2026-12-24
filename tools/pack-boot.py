#!/usr/bin/env python3
"""把任意 Image + DTB + 基准 ramdisk 打包成 boot.img（Android boot v2 头）

用法: pack-boot.py <Image> <dtb> <base_boot.img> <out.img>
基准 boot.img 只用来取 ramdisk 和 cmdline（kernel/dtb 会被替换）。
"""
import struct
import sys
import hashlib

if len(sys.argv) < 5:
    print(__doc__)
    sys.exit(2)

kernel_path, dtb_path, base_path, out_path = sys.argv[1:5]
kernel = open(kernel_path, 'rb').read()
dtb = open(dtb_path, 'rb').read()
base = bytearray(open(base_path, 'rb').read())
assert base[:8] == b'ANDROID!'

k_old, = struct.unpack_from('<I', base, 0x08)
r_old, = struct.unpack_from('<I', base, 0x10)
page, = struct.unpack_from('<I', base, 0x24)
dtb_size_old, = struct.unpack_from('<I', base, 0x670)
dtb_off_old, = struct.unpack_from('<Q', base, 0x674)

# 基准里的 ramdisk（紧跟 kernel 之后）
ram_off = page + ((k_old + page - 1)//page)*page
ramdisk = bytes(base[ram_off:ram_off + r_old])

def al(n):
    return (n + page - 1)//page*page

hdr = bytearray(base[:page])
# 可选：追加内核命令行（第 5 个参数）
# boot v2 头布局：cmdline[512] @0x40，extra_cmdline[1024] @0x260（中间是 id[8]）
CMD_OFF, CMD_LEN = 0x40, 512
EXTRA_OFF, EXTRA_LEN = 0x260, 1024
extra_cmdline = sys.argv[5] if len(sys.argv) > 5 else ''
if extra_cmdline:
    old = (bytes(hdr[CMD_OFF:CMD_OFF + CMD_LEN]) +
           bytes(hdr[EXTRA_OFF:EXTRA_OFF + EXTRA_LEN])).split(b'\0')[0].decode()
    new = (old + ' ' + extra_cmdline).strip()
    if len(new) > CMD_LEN + EXTRA_LEN:
        sys.exit('cmdline 过长: {} 字节'.format(len(new)))
    part1 = new[:CMD_LEN].encode()
    part2 = new[CMD_LEN:].encode()
    hdr[CMD_OFF:CMD_OFF + CMD_LEN] = part1 + b'\0' * (CMD_LEN - len(part1))
    hdr[EXTRA_OFF:EXTRA_OFF + EXTRA_LEN] = part2 + b'\0' * (EXTRA_LEN - len(part2))
    print('  cmdline 追加: {} (总长 {})'.format(extra_cmdline, len(new)))
struct.pack_into('<I', hdr, 0x08, len(kernel))
struct.pack_into('<I', hdr, 0x10, len(ramdisk))
struct.pack_into('<I', hdr, 0x670, len(dtb))
new_dtb_off = page + al(len(kernel)) + al(len(ramdisk))
struct.pack_into('<Q', hdr, 0x674, new_dtb_off)

buf = bytearray()
buf += hdr
buf += kernel;  buf += b'\0'*(al(len(buf)) - len(buf))
buf += ramdisk; buf += b'\0'*(al(len(buf)) - len(buf))
buf += dtb;     buf += b'\0'*(al(len(buf)) - len(buf))

total = len(base)          # 保持分区大小
if len(buf) > total:
    sys.exit('镜像超长: {} > {} (kernel {} + ramdisk {} + dtb {})'.format(
        len(buf), total, len(kernel), len(ramdisk), len(dtb)))
buf += b'\0'*(total - len(buf))
open(out_path, 'wb').write(buf)

# 回读校验（按新布局的位置）
chk = open(out_path, 'rb').read()
k2, = struct.unpack_from('<I', chk, 0x08)
r2, = struct.unpack_from('<I', chk, 0x10)
d2, = struct.unpack_from('<Q', chk, 0x674)
s2, = struct.unpack_from('<I', chk, 0x670)
new_ram_off = page + al(k2)
ok_k = hashlib.sha256(chk[page:page+k2]).hexdigest() == hashlib.sha256(kernel).hexdigest()
ok_r = hashlib.sha256(chk[new_ram_off:new_ram_off+r2]).hexdigest() == hashlib.sha256(ramdisk).hexdigest()
ok_d = hashlib.sha256(chk[d2:d2+s2]).hexdigest() == hashlib.sha256(dtb).hexdigest()
print('  kernel {} @0x1000 一致={}'.format(k2, ok_k))
print('  ramdisk {} @0x{:x} 一致={}'.format(r2, new_ram_off, ok_r))
print('  dtb {} @0x{:x} 一致={}'.format(s2, d2, ok_d))
print('  输出: {} ({} 字节)'.format(out_path, len(chk)))
if not (ok_k and ok_r and ok_d):
    sys.exit(3)

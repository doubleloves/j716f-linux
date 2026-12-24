# 构建、安装与恢复

> 先读整个文件。刷写 boot 分区前先做备份。本仓库不包含 boot 镜像、
> 固件或原厂分区镜像。

## 0. 前置条件

- 一台能用的 TB-J716F（SM8250），并且已经能进入 EDL/串口恢复；
- Linux 构建机（或 WSL2），装有 `aarch64-linux-gnu-gcc`（GCC 13 可用于
  #106）；
- 6.15.11 内核源码树（`kernel/` 只提供补丁，不含整棵源码）；
- 设备 root shell（SSH 或串口）。

## 1. 内核源码与补丁

本仓库的 `kernel/patches/` 有两套：

1. **`0000-all-j716f-changes.patch`** — 从 #106 的本地基线到最终内核源码
   的完整改动；如果要从头重建，优先用它。
2. **`0001..0006` + `series`** — 2026-12-23 的六个 git 提交（从
   `j716f-95-base` 到 `j716f-106`）；基线是“已有 J716F 修改”的树，
   不是 pristine upstream，不能直接套在空白 6.15.11 上。

`kernel/patches/README.md` 是原作者写的系列说明（含 git 对象 hash、
重放验证、构建命令）。请先读它。

```bash
cd linux-6.15.11
# 从基线树出发（先备份）
patch -p1 < /path/to/kernel/patches/0000-all-j716f-changes.patch
cp /path/to/kernel/config/config-106 .config
make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- olddefconfig
make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=-j716f \
     KBUILD_BUILD_VERSION=106 -j8 Image qcom/sm8250-lenovo-j716f.dtb
make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=-j716f \
     KBUILD_BUILD_VERSION=106 -j8 modules
```

说明：

- 参考构建用的是 `aarch64-linux-gnu-gcc (Ubuntu 13.3.0-6ubuntu2~24.04.2)`。
- `socinfo.ko` 不在 Image 里，必须单独安装到设备模块目录；
  其余相关驱动已内建。
- 源码目录如果带 `.git`，`LOCALVERSION_AUTO` 可能追加 `-g<sha>`，
  版本字符串会变；#106 的参考版本字符串是
  `6.15.11-j716f ... #106 SMP Wed Dec 23 16:01:02 CST 2026`。

## 2. 打包 boot 镜像

`tools/pack-boot.py` 接受一个“基准 boot.img”（同一设备的可启动
Android boot v2 镜像，用于取 ramdisk/cmdline）：

```bash
python3 tools/pack-boot.py \
  arch/arm64/boot/Image \
  arch/arm64/boot/dts/qcom/sm8250-lenovo-j716f.dtb \
  your-base-boot.img \
  boot-new.img
```

它会替换 kernel/DTB，保留原 ramdisk 与 cmdline。**先从设备读回
当前 `boot_a` 或使用官方固件包里的 boot 作为基准**，不要用别机型的镜像。

## 3. 写入 boot（A/B）

设备上有 `/dev/disk/by-partlabel/boot_a`、`boot_b`。不要依赖固定路径
是否活动；如果要写当前活动槽，读 `/dev/disk/by-partlabel/boot_a`。

```bash
# 在平板 root shell 上（务必确认设备/分区！）
dd if=boot-new.img of=/dev/disk/by-partlabel/boot_a bs=4M conv=fsync
sync
md5sum boot-new.img
head -c $(stat -c%s boot-new.img) /dev/disk/by-partlabel/boot_a | md5sum
```

本地写回后立即读回 md5 对比。写入/回滚脚本常把“验证 md5”放在
同一个 shell 中，失败就不重启。

参考的 boot 大小是 54,046,720 字节；各版本必须与打包基准一致。

## 4. 安装系统侧文件

`system/` 是从最终设备抓取的。在 `system/README.md` 有逐项安装说明。
最小集（只启用最终方案）：

| 源 | 目标 |
|---|---|
| `system/bin/*` | `/usr/local/bin/` |
| `system/libexec/*` | `/usr/local/libexec/` |
| `system/sbin/j716f-*` | `/usr/local/sbin/` |
| `system/systemd/j716f-*.service`（除 dpms-watch） | `/etc/systemd/system/` |
| `system/autostart/j716f-idle-inhibit.desktop` | `/etc/xdg/autostart/` |
| `system/autostart/j716f-osk-auto.desktop` | `/etc/xdg/autostart/` |
| `system/autostart/j716f-osk-auto.desktop` | `/home/j716f/.config/autostart/j716f-osk-auto.desktop`（可选，flock 防重） |
| `system/dconf/*` | `/etc/dconf/db/local.d/` → `dconf update` |
| `system/ibus/*` | 见 system/README.md |

注意：

- `/etc/dconf/db/local.d/` 属于系统 dconf，需要 `dconf update`；
- GDM 的 profile 在 `/etc/gdm3/custom.conf` 等位置，本仓库只带了
  custom.conf（未启用自动登录）；
- 中文输入法需要 `apt install ibus ibus-libpinyin`，并把 j716f 的
  dconf 输入源设置为 `[('xkb','us'),('ibus','libpinyin')]`。
  如果发现 `/usr/share/ibus/component/libpinyin.xml` 是 0 字节，
  `apt-get install --reinstall ibus-libpinyin` 可修复。

## 5. 恢复 / 回滚

### 5.1 记录基线

在动手前至少保存：

```bash
cat /proc/sys/kernel/random/boot_id > root-bootid.txt
dd if=/dev/disk/by-partlabel/boot_a of=/root/boot-backup.img bs=4M
cat /proc/config.gz > /root/config.gz
```

并抄下 `uname -v`、`md5sum boot-backup.img`。

### 5.2 恢复 boot

把备份的 boot 写回 `boot_a`（或你写过的槽），读回 md5 后重启。
本项目的参考稳定镜像是 #106：
`md5 db50df72e787c707034ee3c230cf3ebc`（`boot-106-goodix-wakeonly.img`），
本仓库不附带镜像。

### 5.3 串口 / EDL 救援

这块板子有 USB 串口（`ttyGS0`）和 EDL 模式。串口会给出 logind、
init、内核消息；设备无网络时仍可用。EDL 需要 `qdl` 和官方
firehose 文件（不随本仓库提供）。

**注意**：本项目在设备上多次重启遇到启动阶段 DPU timeout 风暴
（`enc32 ctl 1 reset failure` 循环）。此时再重启一次通常回到干净
状态；不要把这种 boot race 和你的新改动混为一谈，判定时先看
`uname -v` 是否已经是目标版本、`journalctl -k -b | grep -c dpu.error`。

### 5.4 不要做的操作

- 不要在没有备份时改 `boot_b` 或直接清分区；
- 不要同时改 DTS/DPU/DPMS/suspend 多个变量，否则无法归因；
- 不要把本仓库的 `system/` 整个覆盖到别的设备或别的发行版。

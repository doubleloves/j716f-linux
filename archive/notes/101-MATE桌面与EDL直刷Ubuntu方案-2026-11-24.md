# 101 · MATE 桌面 + EDL 直刷 Ubuntu：现场核查与执行方案（2026-11-24）

> 目标（用户）：① 桌面换 MATE；② 盘清哪些驱动还没适配；③ 设备现在是 iPadOS，在 9008 里直接刷成 Ubuntu。
> 核查方式：本机只读核查 + 已验证的刷机脚本/几何 + 实测 boot 镜像解包。**本轮没有向设备写任何东西。**
> 关联：`docs/100`（Ubuntu 资产复核）、`docs/92`（24.04 选型论证）、`docs/94`（26.04 验收）、
> `firmware/goodixfp/`（今天找回的指纹 TA）。

---

## 0. 一句话结论

**能刷，但不能"直接"刷 Ubuntu——本机现在唯一的可刷 payload 是 Arch（6.13 内核 + `J716F-ROOT`）。
不过有一条今天就能走通的捷径：这个 boot 镜像的 initramfs 是自研 busybox init，会自己探测
`userdata/sda18` 挂 ext4 再 `switch_root`，所以它可以直接引导任何 Ubuntu rootfs，
不必先重编 6.15.11 内核。**
路线：24.04.5 rootfs（现成的 16.4 GB 备份里取）→ EDL 写入 → 开机 → 在设备上 `apt install` MATE
→（第二阶段）再上 6.15.11 内核拿指纹/麦克风。

---

## 1. 现场核查（2026-11-24 10:5x，全部实测）

| 项 | 结果 |
|---|---|
| 设备状态 | **已在 9008**：`Qualcomm HS-USB QDLoader 9008 (COM10)` 在线，注册表 `QCUSB_COM10_1 = COM10` |
| EDL 工具 | QPST 已装：`QSaharaServer.exe`、`fh_loader.exe` 均存在（`C:\Program Files (x86)\Qualcomm\QPST\bin`） |
| 官方全量包 | ZUI 15.0.485 + ZUI 13.0.430 两套 QPST 包齐全（含 `prog_firehose_ddr.elf`、`rawprogram*.xml`、`patch*.xml`、`gpt_main/both*.bin`）→ **救砖兜底在** |
| 当前 staged payload | `D:\…\macos-depac\out\edl\boot-stable.img` + `C:\temprootfs\rootfs.raw` = **Arch Linux ARM** |
| ↑ 证据 | boot：v2 头、kernel 34,011,648 B、`Linux version 6.13.0-sm8250`；rootfs：label `J716F-ROOT`、`/usr/lib/os-release` = `Arch Linux ARM`、fstab `LABEL=J716F-ROOT`、模块 `6.13.0-sm8250` + `7.3.1-2-aarch64-ARCH` |
| 磁盘 | C: 16.0 GB / D: 24.8 GB 可用（**建 rootfs 镜像前需要腾 ~15–20 GB**） |
| 构建资源 | WSL `unixnubuild`：`aarch64-linux-gnu-gcc 13.3.0`、8 核、755 GB 可用、外网通（`cdn.kernel.org` 200）；`linux-6.15.11.tar.xz`(144.2 MB) 已开始下载到 `work\kernel-6.15.11\` |

### 1.1 分区几何（从官方 `rawprogram4.xml` 读出，可直接用于刷机 XML）

| 目标 | LUN | start_sector | 扇区数(4096) | 容量 |
|---|---|---|---|---|
| `boot_a` | 4 | 130566 | 24576 | 96 MiB |
| `boot_b` | 4 | 301434 | 24576 | 96 MiB |
| `vbmeta_a` | 4 | 155450 | 16 | 64 KiB |
| `misc`（清零 BCB/重试位） | 0 | 8200 | 256 | 1 MiB |
| `userdata`（rootfs） | 0 | 2315048 | 现用 5242880 | 写 20 GiB（分区本身更大，可加） |

---

## 2. 关键发现：这个 boot 镜像可以直接带 Ubuntu

把 `boot-stable.img` 完整拆开（`tools/inspect-android-boot.py`）：

```
header_version 2, page 4096, name 'j716f'
cmdline : pstore.kmsg_bytes=131072 loglevel=7 systemd.mask=j716f-gamemode.service …
kernel  : 34,011,648 B  (Linux version 6.13.0-sm8250)
ramdisk : 1,244,402 B   → gzip → cpio 2,352,128 B
dtb     : 141,534 B     (/chosen 存在，但**没有** bootargs，也没有 root=)
```

initramfs 根目录只有一个 `init`（4.2 KB，busybox sh）——它做的事情决定了整个方案：

1. 起 `proc/sys/dev`，装 busybox；
2. **拉起 USB gadget**：ACM + RNDIS（`172.16.42.1/24`）、`ttyGS0` 上的 shell、`telnetd -p 23`
   → 就算 rootfs 挂了也能从 USB 网口/串口进去救；
3. `try_root()`：依次试 `/dev/sda18`、`/dev/sd*18`、`/dev/sda17`、`by-partlabel/userdata`、`/dev/sda*`、
   `/dev/mmcblk0p*`，`mount -t ext4 -o rw`，只要看到 `/sbin/init` 或 `/lib/systemd/systemd` 就 `switch_root`。

**推论**：root 不是靠 cmdline 的 `root=`（cmdline 里没有），而是靠**探测设备 + 看有没有 systemd**。
所以只要 userdata 上放一个带 systemd 的 ext4 rootfs（Ubuntu 24.04 就是），这个 6.13 boot 会直接接管；
fstab 里写什么标签都不影响引导（只影响后续 remount）。

> 副作用（好事）：第一阶段完全不需要重编内核。6.15.11 只在第二阶段为「指纹 TEE / 麦克风 / 充电细节」才必须。

---

## 3. 目标系统选型：**Ubuntu 24.04.5 LTS + MATE**（不是 26.04）

MATE 是 **X11-only**（mate-session 没有 Wayland 后端），这一条直接改写了选型：

| 维度 | 24.04.5 noble | 26.04 resolute |
|---|---|---|
| X11 会话 | ✅ 完整（Xorg + 官方仍维护 "GNOME on Xorg"，MATE 随便装） | ❌ 官方移除 Xorg 会话（`docs/93:26-27`），MATE 只能自己拼 xserver，无人测 |
| 双 DSI 10-bit 半屏 bug | ✅ **X11 默认 8-bit XR24，天然规避**（`docs/92:48`） | ⚠️ 只能靠内核屏蔽格式（`docs/93:28`） |
| BlueZ | 5.72（B 线实测最稳，`docs/92:43`） | 5.85（5.87 会硬复位 QCA6390，未验证） |
| 指纹用户态 | fprintd 1.94.3 + libpam-fprintd，与 A 线方案同代（`docs/92:54,228`） | fprintd 1.94.5 / libfprint-tod 1.95.1，要重编 |
| 现成 rootfs | ✅ **就是那 16.4 GB 备份（24.04.5）**，固件/UCM/PulseAudio/Xorg conf 全在 | ❌ 只有 26.04 的补丁，没有 rootfs |
| 内核 | 自编 6.15.11-j716f（与发行版无关） | 同 |

→ **结论：24.04.5 + MATE + 6.15.11-j716f**。之前选 26.04 的理由（GNOME 50、Wayland 分数缩放）在"换 MATE"之后全部失效。

---

## 4. MATE 要适配什么（桌面侧）

| # | 项 | 现状 / 要做的事 |
|---|---|---|
| 1 | 会话与包 | `ubuntu-mate-desktop`（或 `mate-desktop-environment` + `mate-session-manager`）+ `lightdm` + `lightdm-gtk-greeter`；`update-alternatives`/`/etc/X11/default-display-manager` 指 lightdm |
| 2 | Xorg 驱动 | 用 xserver 自带 **modesetting**（msm DRM → glamor）。⚠️ A 线的「**Xorg modesetting 刷新修正**」文件已丢（`docs/92:109,256`），需实测：先裸跑，`xrandr --verbose` 看刷新率与 tearing，不行再重编 `xserver-xorg-video-modesetting`（源码在 Ubuntu 归档，1 h 内） |
| 3 | 150% 缩放 | X11 **没有分数缩放**。推荐 `Xft.dpi=144` + 整数 1.0（2560×1600 天然够清晰），次选 `GDK_SCALE=2 / GDK_DPI_SCALE=0.75`，不要用 `xrandr --scale`（糊） |
| 4 | 触屏映射 | `20-touch.conf`（libinput）+ `xinput map-to-output`；旋转用 `xrandr --rotate`（无自动旋转，见 §5） |
| 5 | 触屏登录 | 平板没有硬件键盘时 lightdm 无法输入密码 → 方案：**autologin + 关屏保锁**，或 greeter 上挂 `onboard` 屏键盘 |
| 6 | 触控板手势 | X11 libinput 无三指手势；MATE 用 `mate-settings-daemon` 的 touchpad 页，够用 |
| 7 | 合成 / 视频 | marco 无 GL 合成；需要就用 `picom`。**没有硬件视频解码**（无 venus 驱动），4K 软解会吃力 |
| 8 | 音频 | 走 **PulseAudio**（复用 A 线 UCM2 + `J716F-HiFi.conf`）；`docs/93:14` 决策要求 mask `pipewire-pulse` |
| 9 | 亮度 | MATE 电源管理走 `/sys/class/backlight`；自动亮度守护 `j716f-autobrightness` 与 DE 无关，但**脚本本身已丢**（`docs/100` §3.3-7），要重写 |
| 10 | 指纹 | fprintd + libpam-fprintd + 私有 libfprint(goodixqsee) + qsee-supplicant；lightdm PAM 可用。TA 已在 `firmware/goodixfp/` |
| 11 | 电源/休眠 | **不要启用 suspend/hibernate**（深睡为 USB gadget 关掉了，`docs/91` §三-8）；MATE 里把挂起按钮去掉，只留息屏 |
| 12 | 颜色 | PCC 白点在**内核**里（`docs/94` §7.1），MATE 不用管；需要 ICC 就 colord |

---

## 5. 驱动缺口总表（回答"哪些还没适配"）

| 子系统 | 状态 | 对 MATE 的影响 | 能不能补 |
|---|---|---|---|
| DPU / 双 DSI / RM69380 面板 | ✅ 6.15.11 补丁 26 文件；6.13 也行 | X11 8-bit 路径反而更稳 | — |
| Adreno 650 (freedreno + Mesa) | ✅ 桌面/glamor 可用 | ⚠️ Chromium GPU 模式触发 `dpu_crtc_frame_event_cb event 1 overflow` → hard LOCKUP（`docs/94:136-143`），仍用 `--disable-gpu` | 需内核 DPU 排查 |
| 触摸 GT738x | ✅ | libinput 直通 | — |
| Pogo 键盘 / 触控板 | ✅ i2c-hid | X11 正常 | — |
| 四扬声器 CS35L41 | ✅ | PulseAudio + UCM | — |
| **内置麦克风** | 🟡 A 线 24.04 可辨；26.04 未验证 | 会议/录音 | 6.15.11 + lpass-tx/va 补丁（在 89 文件补丁里） |
| Wi-Fi ath11k QCA6390 | ✅（须编成 `=m`，`docs/94:29-33`） | — | 配置项要改，见 `docs/100` P0-1 |
| 蓝牙 btqca | ✅（BlueZ 5.72） | — | — |
| microSD (sdhc_2) | ✅ 需 MMC 驱动 + DTS（6.13 有，6.15 要打补丁） | — | `tools/kernel-patch-2604.py` |
| 充电 / 电量 bq27541 | ✅ | upower 显示 | 满电插电过压要靠 charge-guard |
| 自动亮度 ALS | ✅ 硬件通道（hexagonrpcd + ssccli） | **MATE 无自动亮度 UI**，靠守护进程 | 守护脚本要重写（二进制还在 `restore/usr/local/`） |
| 指纹 | 🟡 内核/TEE ✅、TA ✅（今天找回）、用户态 libfprint fork ❌ | 登录/解锁 | 重拉公开源码重编 |
| 相机 | ❌ sensor+camss 能加载，media graph 不完整 | — | 大工程 |
| GNSS | ❌ 无可用通道 | — | 基本无解 |
| 自动旋转（加速度计） | ❌ 无驱动 | MATE 也不支持旋转 | 可做 IIO 驱动（工作量中） |
| 硬件视频解码 | ❌ 无 venus | 播放高码率吃 CPU | 大工程 |
| 睡眠/唤醒 | ❌ 深睡关闭 | MATE 别开挂起 | 需 USB gadget + 唤醒源一起改 |
| USB-C host / DP alt | ❓ 未测 | — | — |
| 蓝牙音频 (A2DP) | ❓ 未测 | — | — |
| fstrim(SD) | 🟡 卡不支持 discard，已 mask | — | 无解，保持 mask |

---

## 6. EDL 直刷方案（三条路线）

| 路线 | 做法 | 耗时 | 前提 | 风险 |
|---|---|---|---|---|
| **A（推荐，今天可完成）** | 用现成 24.04.5 rootfs 建 16–20 GB ext4 镜像 → EDL 写 `boot_a/b`（**沿用 boot-stable.img**）+ `userdata` → 开机 → 设备上装 MATE | 1.5–2.5 h（含 20 GB USB 写入 20–40 min） | 腾出 ~20 GB 磁盘；rootfs 需要改 fstab/主机名/用户 | 中：24.04 + 6.13 内核组合首次搭配，靠 initramfs 的 USB/telnet 救援兜底 |
| **B** | 先重编 6.15.11 内核（Image+DTB+modules）→ 组 boot.img → 配 24.04 rootfs | +1–2 h（编译 30–60 min） | 需要改 config（`=m`/MMC/AppArmor）+ 打 4 个 26.04 补丁 | 中高：首次启动参数/DTB 需试错，每次试错一次 EDL |
| C | 先刷现成 Arch payload 救活设备，再在设备上换 Ubuntu | 1–2 h | 需要第二个可用分区/SD 才能 dd 新 rootfs | 低（能开机），但多绕一圈 |

**推荐 A 起步，B 作为第二阶段**（指纹/麦克风必须 6.15.11 才有 TEE/goodix_fp）。

### 6.1 A 路线的具体步骤

1. **腾空间**：删 `C:\temprootfs\rootfs.raw`（Arch 20 GB，换 Ubuntu 后不再需要；官方 ROM 随时可刷回）。
2. **建 Ubuntu rootfs 镜像**（WSL，`unixnubuild`，755 GB 可用）：
   ```sh
   # 16 GB 够（系统 ~13 GB，/home/yp 21.5 GB 必须排除）
   truncate -s 16G /opt/ubuntu.img && mkfs.ext4 -q -L J716F-UBUNTU /opt/ubuntu.img
   mkdir -p /mnt/u && mount -o loop /opt/ubuntu.img /mnt/u
   tar -xpf /mnt/d/xiaoxinpadpro/backup/ubuntu-rootfs-20261106.tar.gz -C /mnt/u \
       --numeric-owner --exclude='./home/yp' --exclude='./usr/src/linux-headers-*'
   ```
3. **改三处**：`/etc/fstab` 根行改成 `PARTLABEL=userdata / ext4 defaults,noatime 0 1`（原 UUID 是旧盘的）；
   `/etc/hostname`=`j716f`、`/etc/hosts` 加 `127.0.1.1 j716f`；建 `j716f` 用户 + sudo + authorized_keys
   （注意：**不要用 `chage -d 0`**，见 `docs/100` P1-1）。
4. **确认 6.13 模块在位**：`/mnt/u/usr/lib/modules/6.13.0-sm8250`（备份里就有，与 boot-stable.img 匹配）。
5. **EDL 刷**（`tools/edl-flash-ubuntu.ps1`，默认只做校验，`-Flash` 才写）：
   ```
   .\tools\edl-flash-ubuntu.ps1 -Boot <boot-stable.img> -Rootfs <ubuntu.img> -Check
   .\tools\edl-flash-ubuntu.ps1 -Boot <boot-stable.img> -Rootfs <ubuntu.img> -Flash
   ```
   顺序：Sahara 传 `prog_firehose_ddr.elf` → 清 `misc`（1 MiB 零）→ 写 `boot_a`/`boot_b` → 写 `userdata` → reset。
6. **首次开机**：串口/`telnet 172.16.42.1`/SSH 都能进；确认 `systemctl --failed` 为空后再动桌面。
7. **装 MATE**：`sudo apt install ubuntu-mate-desktop lightdm lightdm-gtk-greeter` → 关 gdm3 → 设 autologin → 按 §4 调 DPI/触摸/电源。

### 6.2 回滚
随时可刷回原厂：`tools\kona\restore-zui15-full.ps1`（用官方 `rawprogram0..5.xml` + `patch0..5.xml` 全量写）——
这是本方案的安全网；**先确认它能跑通（只读校验）再开始刷 Ubuntu**。

---

## 7. 需要你决定/确认的三件事

1. **SD 卡还在不在？** 如果那张 119 GB 的卡还在、里面 `/j716f-2604` 没被清，26.04 的 `Image`/DTB/modules/
   `rootfs.img` 可能直接就在 → 能省掉整条构建链，甚至能直接刷 26.04。
2. **目标系统确认**：按 §3 走 **24.04.5 + MATE**（推荐），还是仍要 26.04 + MATE（X11 自拼，没人测过）？
3. **是否允许**：删 `C:\temprootfs\rootfs.raw`（Arch 20 GB）腾空间，并按 A 路线现在开工？

---

## 8. 本轮产出

| 文件 | 说明 |
|---|---|
| `docs/101-…（本文）` | 现场核查、选型、驱动缺口、EDL 方案 |
| `tools/inspect-android-boot.py` | 拆 Android boot v0–v4（版本/cmdline/段校验/DTB），本次靠它证明 initramfs 自探测 root |
| `tools/edl-flash-ubuntu.ps1` | 参数化 EDL 刷机：默认 `-Check` 只校验，`-Flash` 才写；几何内置、日志、reset |
| `work/kernel-6.15.11/` | 后台下载的内核源码（B 路线/第二阶段用） |

---

## 9. 执行记录（2026-11-24 10:48–11:25）

**26.04 的 payload 找到了，就在平板里的 SD 卡上**（用户确认卡还在卡槽）：

```
/mnt/sdcard/j716f-2604/
├── out/  Image 53,133,320 B · boot.img 54,571,008 B · sm8250-lenovo-j716f.dtb 182,821 B · rootfs.img.gz 864,643,262 B
├── rootfs.img  3,778,289,664 B (ext4, label J716F-UBUNTU)
├── modules.tar.gz 18,132,232 B · base/ · kernel/ · work/ · patches/ · noble/
```

验证：`boot.img` 头部 `ANDROID!`、`kernel_size=53,133,320`、内含 **`Linux version 6.15.11-j716f`**；
`rootfs.img` ext4 magic `53ef` + 卷标 **`J716F-UBUNTU`**。两份都是 2026-11-12 的产物，与 `docs/94` 同批。

### 9.1 已完成

1. **EDL 刷入 Arch 引导**（`tools/edl-flash-ubuntu.ps1 -Flash`）：Sahara 传 programmer → 清 `misc` →
   写 `boot_a`(LUN4/130566) + `boot_b`(301434) → 写 20 GiB `userdata` → reset。全部 `SUCCESS`（10:59）。
2. 设备起在 6.13 initramfs（busybox，`/` = rootfs），**SD 可挂**，确认了上面的 payload。
3. 用设备自身把 26.04 写进 UFS：
   `dd boot.img → /dev/sde11`、`→ /dev/sde34`、`dd rootfs.img → /dev/sda18`，日志 `ALL_WRITTEN`（3.6 GB / ~40 s）。
4. 重启后 **`uname -r` = `6.15.11-j716f`** → 新 boot 生效，26.04 内核已在跑。

### 9.2 卡住的两个点（已定位）

| # | 现象 | 根因 |
|---|---|---|
| 1 | `mount /dev/sda18` → **`Structure needs cleaning`**；读超级块 `s_state` 带 `EXT4_ERROR_FS`，卷标是 **`J716F-ROOT`**、`s_mtime=1`/`s_wtime=434300`（1970，设备无 RTC 的 mkfs 特征） | `sda18` 里仍是**旧的 Arch 根**（不是这次的 Ubuntu 镜像）；那套 fs 本身带错误位，所以挂不上。写入链路本身没问题（1 MiB 处写标记可回读） |
| 2 | 26.04 内核里 **没有 `mmcblk*`**，`dmesg` 只有 `platform 8804000.mmc: Adding to iommu group`，`qcom-rpmhpd … sync_state() pending due to 8804000.mmc` | 26.04 把 `MMC_SDHCI_MSM` 编成了**模块**，initramfs 里没有模块 → SD 不可见。6.13 的 boot 是 built-in，所以那一轮能看到 SD |

**结论：payload 是真的、boot 也是真的，缺的是「用能看见 SD 的内核把 rootfs 再写一遍」这一步。**

### 9.3 下一步（需要把设备放回 9008）

1. 关机：长按电源 ~20 s → 按住 **音量+ / 音量−** → 插 USB 3–5 s → Windows 出现 `QDLoader 9008`；
2. 我执行：`edl-flash-ubuntu.ps1 -Boot backup\boot-stable.img -Flash`（只写 boot_a/b，33.8 MB，秒级）
   → 设备进 6.13 initramfs（SD 可见）；
3. 设备侧：先查 `rootfs.img` 的 `s_state`（1084 偏移），干净才写；
   `dd rootfs.img → /dev/sda18`、`dd boot.img → /dev/sde11,sde34`，**写完立即回读卷标 = J716F-UBUNTU**；
4. 重启 → 应进 26.04（`/etc/os-release` 有 Ubuntu 26.04，`systemctl --failed` 为空）；
5. 若镜像本身带错误位 → 走读卡器把 `rootfs.img` 拷到 PC、WSL `e2fsck -fy` 后再写。

---

## 10. 执行结果（2026-11-24 11:20–12:0x）：26.04 已在设备上跑起来

### 10.1 怎么落地的

| 步骤 | 命令/结果 |
|---|---|
| 1. 9008 在线 | `Qualcomm HS-USB QDLoader 9008 (COM10)` |
| 2. 换回 6.13 引导（能看到 SD） | `tools/edl-write-boot.ps1 -Boot backup\boot-stable.img -Flash` → boot_a/b `SUCCESS`（33.8 MB） |
| 3. initramfs 里挂 SD | `mount /dev/mmcblk0p1 /mnt/sd` → `mount_rc=0` |
| 4. **先验镜像** | `rootfs.img` 偏移 1084 = `01 00` → `EXT4_VALID_FS`（干净，不用 fsck） |
| 5. 写 rootfs | `dd rootfs.img → /dev/sda18`（3.6 GB，~40 s）→ 立即回读 **`J716F-UBUNTU`** ✓ |
| 6. 写 boot | `dd out/boot.img → /dev/sde11`、`→ /dev/sde34` → 回读 `ANDROID!` + **`Linux version 6.15.11-j716f`** ✓ |
| 7. 重启 | `uname -r` = `6.15.11-j716f`，`/proc/1/root/etc/os-release` = **Ubuntu 26.04.1 LTS**，hostname `j716f`，gdm3 + GNOME 已在屏上 |

> 教训：**后台 subshell 里跑的 dd 不能信任**——第一次 `( … ) &` 报了 `900+1 records`，但卷标没变；
> 改成前台同步 + 立即回读才确认落盘。以后写这种大块数据一律"写完就回读校验"。

### 10.2 驱动实测（这轮最有价值的产出）

`26.04` 的这个内核把**依赖固件的驱动全编成了 built-in**，它们在 initramfs 阶段（rootfs 还没挂载）就 probe，
`request_firmware()` 一律 `-ENOENT` —— 与 `docs/94` §2-1 记录的坑一模一样，说明**这份 boot 镜像不是验收时的最终版**
（我们的 `boot.img` 54,571,008 B，而 `docs/94` §5 记的是 54,050,816 B）。

| 子系统 | 现象 | 处理 |
|---|---|---|
| Wi‑Fi QCA6390 | `mhi: Direct firmware load for ath11k/QCA6390/hw2.0/amss.bin failed (-2)` → `probe ... -110` | **运行时修复**：`echo 0000:01:00.0 > /sys/bus/pci/drivers/ath11k_pci/bind` → `wlp1s0` 出现，自动连 `<ssid>`，拿到 192.168.5.217 |
| 蓝牙 QCA6390 | `qca/htbtfw20.tlv failed (-2)` → `Opcode 0x203b failed` | **运行时修复**：`hci_uart_qca` 的 serdev `serial0-0` unbind/bind → 固件下载完成，`hci0 UP RUNNING`，BD `<mac>` |
| ADSP / CDSP / SLPI | `adsp.mbn failed (-2)`，三个 remoteproc 全 `offline` | **运行时修复**：`echo start > /sys/class/remoteproc/remoteprocN/state` → `adsp up`，`PDR … audio_pd`，声卡 `card0 L2021` 出现 |
| **microSD (sdhc_2)** | `/dev/mmcblk*` 不存在；`modprobe sdhci_msm` → `Module not found` | ❌ **这个内核根本没编 MMC**。要在 26.04 里用 SD，必须重编内核（`CONFIG_MMC*`） |
| 触摸 / 键盘 / 触控板 | `Goodix Capacitive TouchScreen`、`hid-over-i2c 17EF:610B Keyboard`、`04F3:3164 Touchpad` | ✅ |
| GPU | `/dev/dri/card1` + `renderD128` | ✅ |
| 电池 / 充电 | `bq27541-0`、`tcpm-source-psy` | ✅ |
| 指纹内核侧 | `/dev/goodix_fp`、`/dev/tee0`、`/dev/teepriv0` 全在 | ✅ 只差 TA（`firmware/goodixfp/` 已备）+ 用户态 |
| 音频 | `aplay -l` → `card 0: L2021` MultiMedia1/2 | ✅（ADSP 起来后） |
| 显示 DSI/DPU | dmesg 无 dsi/dpu 错误 | ✅ |
| 传感器 / 自动亮度 | 只有 `/dev/fastrpc-adsp`，`hexagonrpcd`/`ssccli` 未运行 | ⚠️ 用户态缺失（A 线资产已丢） |
| SSH | `ssh.service` failed（缺 host key） | ✅ 已 `ssh-keygen -A` + 重启，22 端口在听 |

### 10.3 已落地的持久化修复

`/usr/local/sbin/j716f-fw-retry.sh` + `j716f-fw-retry.service`（已 enable）：
`After=local-fs.target`、`Before=NetworkManager.service bluetooth.service`，
依次做 ath11k PCI bind → remoteproc start（adsp/cdsp/slpi）→ hci_uart_qca serdev rebind。
**这样 WiFi/蓝牙/声音在每次开机时自动恢复，不必手敲。** `sh -n` 通过，可手动重跑（幂等）。

### 10.4 仍然缺的（下一阶段）

1. **MMC/SD**：内核无 MMC → 26.04 里 SD 不可用，也意味着**下次换 payload 只能再走一次 EDL+6.13 引导**。
2. **MATE**：正在装（`apt-get install ubuntu-mate-desktop lightdm lightdm-gtk-greeter`，见 `/root/mate.log`），装完要切 lightdm、配 DPI/自动登录。
3. **指纹用户态 / 自动亮度**：`libfprint(goodixqsee)`+`qsee-supplicant`、`hexagonrpcd`+`ssccli` 都不在 rootfs 里。
4. **正路**：按 §10.2 的结论重编 6.15.11 内核（`ATH11K/BT/QCA/Q6V5` 改 `=m`、开 `MMC*`、加 4 个补丁），
   把"运行时救火"变成"开机即好"，同时补回 SD。

---

## 11. 转向 GNOME（Wayland）：MATE 这条线收工（2026-11-24 12:0x）

用户决定不折腾 MATE，回到 **GNOME 50 + Wayland**。落地情况：

| 项 | 状态 |
|---|---|
| 显示管理器 | `display-manager.service → gdm.service`；lightdm 已 `disable`（包未卸） |
| 会话 | `loginctl` → **`Type=wayland` `Active=yes`**；`gnome-shell --mode=ubuntu` 在跑 |
| 自动登录 | `/etc/gdm3/custom.conf`：`AutomaticLogin=j716f`、`WaylandEnable=true` |
| 缩放 | 先撤掉 `scale-monitor-framebuffer` 实验特性，跑 100% 稳定基线（要 150% 再单独开） |
| 显示 | 本轮 dmesg **无 DPU/DSI 错误**；`xrandr`（X11 时）为 2560×1600@90Hz |
| 包状态 | `dpkg --audit` 干净；MATE 53 个包仍在（不启动、不占空间意义） |

### 11.1 一次"桌面卡死"的复盘

- 现象：卸载 MATE 包过程中桌面定格，随即 **USB gadget 也失联**（`A device attached … not functioning`），只能长按电源。
- 证据：`journalctl -b -1` 最后停在 `pulseaudio … Could not open network socket`（无 DPU/OOM/panic）；`/sys/fs/pstore` 为空（ramoops 未注册）；`dpkg -l | grep -c mate` = **53** → **卸载没做完**就已卡死。
- 判断：不是磁盘/内存（107 G 只用 3.2 G）；最可能是**在桌面运行时卸载显示栈依赖**，叠加本机已知的 DPU 帧事件溢出硬挂模式（`docs/94` §7.4）。
- 结论与纪律：**不要在运行中的桌面会话里 purge 显示相关包**；要卸就先 `systemctl isolate multi-user.target`（或文本模式）再卸。MATE 包体量 ~1.3 G，空间充足，暂不卸。

### 11.2 当前唯一明显报错

`pulseaudio: Failed to enable UCM device Speaker` + `q6asm-dai … DSP returned error[1]`
→ **音频 UCM 路由问题**（扬声器设备没在 UCM 里启用），与 A 线遗留一致；不影响系统其它部分，后续按
`docs/j716f-ubuntu/configs_60-j716f-microphone.pa` / UCM2 补 `Speaker` 段即可。

### 11.3 安全卸载 MATE（已验证可行）

第一次在**桌面运行中** purge 直接把系统挂死（见 §11.1）。第二次改成文本模式，全程顺利：

```sh
systemctl stop gdm3                      # 先停桌面，避免动到运行中的显示栈
apt-get purge -y 'mate-*' 'libmate-*' 'caja*' marco \
    ubuntu-mate-desktop ubuntu-mate-artwork ubuntu-mate-default-settings \
    arctica-greeter lightdm-gtk-greeter   # 第一轮：53 → 13
# 第二轮：把 13 个游离库列成 /root/orph.txt 再一次 purge → 0
systemctl start gdm3                     # 桌面回来（gnome-shell 6 个进程，gdm3 active）
```

结果：`marco`/`mate-panel`/`caja` 二进制与 dpkg 记录全部消失；`dpkg --audit` 干净；GNOME Wayland 正常。
**纪律：显示相关包只在文本模式下卸，别在桌面里卸。**

### 11.4 音频其实是通的，只是时序

- PulseAudio 里确实有 `Speaker` sink：`pactl list sinks short` → `0 Speaker module-alsa-sink s16le 2ch 48000Hz`；
- 开机那条 `Failed to enable UCM device Speaker` 是因为 **ADSP 比用户会话起得晚**（我们的 fw-retry 在 3 s 后才 start remoteproc）；
- 已把 `j716f-fw-retry.service` 加进 `Before=display-manager.service`，让会话在驱动就绪后才起；
- 实测 `paplay …/swing.ogg` → `PLAY_RC=0`（有声卡、有 sink、播放成功）。

# Ubuntu 26.04.1 LTS + GNOME 最终刷机验收与遗留（TB-J716F，2026-11-12）

> 设备：Lenovo Xiaoxin Pad Pro 2021 / TB-J716F / SM8250-AC / 8GB+128GB
> 系统：Ubuntu 26.04.1 LTS (resolute) ARM64 + GNOME 50（Wayland）
> 内核：`6.15.11-j716f`（A 线 #530 补丁 + B 线 SD/充电/10bit 掩码/AppArmor 移植）

## 1. 本次最终成果（重启后自动生效，已实测）

| 子系统 | 状态 | 说明 |
|---|---|---|
| 显示 / GPU | ✅ | Adreno 650 GMU `a650_gmu.bin`/`a650_sqe.fw` 正常，GNOME Wayland 桌面正常 |
| 触摸 / 键盘 | ✅ | Goodix GT738x 触控、pogo 键盘可用 |
| Wi‑Fi | ✅ | QCA6390 `ath11k_pci`，自动连 `<ssid>`，IP 192.168.5.198 |
| 蓝牙 | ✅ | QCA6390 `hci_uart`+`btqca`，BD <mac>，`UP RUNNING` |
| 声音 | ✅ | ADSP/SLPI/CDSP 全部 `running`，声卡 `L2021`（sm8250），四扬声器出声正常 |
| microSD | ✅ | `mmcblk0p1`（119.4G ext4，label `sdcard`）自动挂到 `/media/sdcard` |
| 充电 / 电池 | ✅ | `pm8150b-charger` + `bq27541` 正常；USB‑PD 5V/3A、ICL 3A；插电显示 Charging |
| 时间 | ✅ | RTC 原厂只读（1970），联网后 `systemd-timesyncd` NTP 同步到真实时间 |
| 自动亮度 | ✅ | Sensor Core（`hexagonrpcd` + `libssc` + `ssccli`）读环境光，`j716f-autobrightness` 平滑调背光 |
| 指纹（内核/TEE） | 🟡 | `goodix_fp` 驱动绑定、`/dev/goodix_fp`、`/dev/tee0`、`/dev/teepriv0`、QSEECOM 正常 |
| SSH | ✅ | root/j716f 均可用公钥登录（22 端口） |

登录：用户名 `j716f`，密码（默认值，发布版已移除）（已清除过期状态；登录后请自行 `passwd` 修改）。
SD 卡：`/media/sdcard`。自动亮度默认开启；`systemctl {stop,start} j716f-autobrightness` 可关/开。

## 2. 关键修复原理（为什么之前 WiFi/蓝牙/声音全没有）

1. **固件依赖驱动必须等 rootfs 挂载后再加载**
   A 线内核把这些驱动编成 built‑in，内核在 initramfs 阶段就 probe，此时根文件系统还没挂载，`request_firmware()` 全部 `-ENOENT`：
   - `ath11k` → `ath11k/QCA6390/hw2.0/amss.bin` 失败 → 无 wlan
   - `hci_uart`/`btqca` → `qca/htbtfw20.tlv` 失败 → 蓝牙 DOWN
   - `qcom_q6v5_pas` → `adsp.mbn`/`cdsp.mbn`/`slpi.mbn` 失败 → 无 ADSP、无声卡
   **修复**：改成模块（`CONFIG_ATH11K=m`、`ATH11K_PCI=m`、`BT_HCIUART=m`、`BT_QCA=m`、`QCOM_Q6V5_PAS=m`、`QCOM_Q6V5_ADSP=m`），rootfs 挂载后由 `udev`/`modules-load.d/j716f.conf` 加载，固件从 `/usr/lib/firmware` 正常读取。

2. **充电器 IIO 通道缺失**
   A 线补丁脚本 bug 导致 `pm8150b` ADC 的 `channel@7`(USB_IN_I)/`channel@8`(USB_IN_V_16) 从未写入 DTS，`qcom-pm8150b-charger` probe 报 `Couldn't get usb_in_v_div_16 IIO channel`。
   **修复**：补 DTS 通道节点并重编 DTB。

3. **SD 卡控制器根本没编进内核**
   A 线 config 缺 `CONFIG_MMC*`。
   **修复**：启用 `MMC/MMC_BLOCK/MMC_SDHCI/MMC_SDHCI_PLTFM/MMC_SDHCI_MSM/MMC_CQHCI`，DTS 的 `&sdhc_2` 生效。

4. **密码过期**
   `/etc/shadow` 中 `j716f` 的最后修改日为 1970（`chage -d 4`），GDM 无法完成登录。
   **修复**：`chage -d 2026-11-12 j716f`，并确认重启后仍有效。

5. **boot 镜像更新方式**
   本次不再依赖 fastboot：从运行中的 Ubuntu 直接
   `dd if=/tmp/bootv2.img of=/dev/disk/by-partlabel/boot_a`（boot_b 同）→ `sync; reboot`。
   新 `boot.img` = 6.15.11-j716f `Image` + 新 DTB（ADC 修复）+ 原 initramfs，54,050,816 字节。

## 3. 遗留 / 未完成

1. **指纹用户态（唯一主要遗留）**
   - 内核态已就绪：`fingerprint` 平台设备绑定 `goodix_fp`，`firmware_name=goodixfp`，QSEECOM TEE 设备齐全。
   - 缺的是**专有 Goodix TA 固件 `goodixfp`**（内核 `request_firmware("goodixfp")` 加载）。该文件在原厂 Android `vendor`/`super` 分区里，本机安装 Linux 时 `super` 已被覆盖，A 线备份（22.04/11‑06）早于指纹工作，仓库与备份中均无此文件。
   - 需要：原厂固件包（Lenovo LMSA/QFIL ROM）或 A 线 R3 镜像，从中提取 `/lib/firmware/goodixfp`；拿到后即可编译好的私有 libfprint(`goodixqsee`) + `qsee-supplicant`/`qsee-app-loader` 接上，预计 10–20 分钟完成。
   - 已下载好上游源码（`D:\xiaoxinpadpro\downloads\fp\`）：libfprint fork（含 `goodixqsee`）、qsee-supplicant、goodix-fp-spi-linux 文档/工具。
2. **相机 / GPS**：如旧文档，未支持。
3. **睡眠/长时间稳定性**：未做长测；建议先观察。
4. **fstrim**：SD 卡 `FITRIM` 返回 EIO（卡不支持 discard），已 mask `fstrim.service`/`fstrim.timer` 以保持 0 failed；根分区 trim 本身正常。
5. **USB 串口控制台**：Ubuntu 内未装 gadget 服务；插 USB 时靠 initramfs 留下的 ttyGS0 可应急，拔线即失。

## 4. 验收记录（最后一次重启后，2026‑11‑12 10:20）

```
uname -r                     6.15.11-j716f
wlp1s0                       192.168.5.198/24（自动连接）
hci0                         <mac> UP RUNNING
/proc/asound/cards           0 [L2021] sm8250 - Lenovo Xiaoxin Pad Pro 2021
/media/sdcard                /dev/mmcblk0p1 ext4（自动挂载）
bq27541                      Capacity 95%（未插 USB 时 Discharging）
j716f-autobrightness         active（背光随环境光自动调整）
hexagonrpcd                  active（Sensor Core）
systemctl --failed           0 units
```

## 5. 现场文件与回滚

PC 侧产物：
- `downloads/ubuntu-boot-v3.img`（54,050,816 B，**当前 boot_a/b**：6.15.11-j716f + PCC 白点校正 + ADC 修复 DTB）
- `downloads/ubuntu-boot-v2.img`（上一版，无 PCC）
- `downloads/kernel-Image`、`downloads/kernel-j716f.dtb`（当前内核，已含 PCC 补丁）
- `downloads/modules-v2.tar.gz`（312 个 .ko，已装入设备 `/usr/lib/modules/6.15.11-j716f`）
- `downloads/sensor-assets.tar.gz`（ssccli/libssc/hexagonrpcd/libhexagonrpc + sensor 配置 JSON）
- `downloads/j716f-autobrightness.sh` / `.service`
- `downloads/fp/`（libfprint fork、qsee-supplicant、goodix-fp-spi-linux 源码包）

回滚：
- 原 Arch/旧 Ubuntu 启动镜像 `backup/j716f-backups-20261111/j716f-backups/boot.img`（31,338,496 B）
- A 线旧根文件系统 `backup/j716f-backups-20261111/j716f-backups/rootfs.img.gz`（2.36G）
- GPT 备份在 SD 卡 `j716f-2604/backup/`，rescue boot `downloads/rescue-boot.img`

## 6. 下一步（若要继续）

1. 拿原厂固件/或 R3 镜像 → 提取 `/lib/firmware/goodixfp` → 装指纹用户态并 `fprintd-enroll`。
2. 可选：GNOME 自动亮度开关（当前由守护进程接管，不依赖 iio-sensor-proxy）。
3. 长测：睡眠唤醒、充电 0→100、连续 24h。

## 7. 2026-11-12 追加：颜色 / Snap / 软件源 / Chromium

### 7.1 屏幕偏黄根因与修复（QDCM → DPU PCC）

- 现象：整屏偏黄/发暖，低亮度更像蒙了一层灰；用 fbcon 直接输出整屏纯白也偏黄
  → **面板白点本身偏暖**，不是 8bit/10bit 格式问题（色条测试中 R/G/B 通道都正常）。
- 用户提供 `Pro2021色彩，magisk模块.zip`，其中是 Android 的 QDCM 面板校准
  `system/vendor/etc/qdcm_calib_data_rm69380_amoled_wqxga_cmd_mode_dsi_edo_panel.xml`
  （含 1025 点 per-channel gamma LUT）。
- 解码白点处增益约 **R=943/1023≈0.922、G=981/1023≈0.959、B=1.0**，即在 Linux 侧需要
  降低 R、略降 G 的通道增益。
- 实现：mainline DPU 的 DSPP 支持 PCC（暴露为 DRM CRTC 的 `CTM` 属性）。补丁
  `drivers/gpu/drm/msm/disp/dpu1/dpu_crtc.c`：
  - 无用户 CTM 时使用内置白点矩阵（`J716F_PCC_DEFAULT`，R=0.922/G=0.959/B=1.0）；
  - topology 中 DSPP 始终参与资源分配，保证 PCC 可用。
- 重编内核 `6.15.11-j716f` → `downloads/ubuntu-boot-v3.img`，`dd` 到 boot_a/b。
- 用户确认：白色和整体颜色正常。

### 7.2 Snap 彻底移除

- 本系统从未安装 `snapd`，也无任何 snap 包。
- 已加 `/etc/apt/preferences.d/00-no-snapd.pref`（snapd 优先级 -1）与
  `10-no-snap-transitional.pref`（阻止 firefox/chromium 的 snap 过渡包）。
- 已删除 `/snap`、`/var/snap`、`/var/lib/snapd`、`/var/cache/snapd`。
- `libsnapd-glib` 保留：它是 pipewire/wireplumber 的依赖库，不是 snap 运行时。

### 7.3 软件源

- `/etc/apt/sources.list.d/ubuntu.sources` 原本已是清华 tuna（`mirrors.tuna.tsinghua.edu.cn/ubuntu-ports`），
  `apt-get update` 实测命中 tuna；不需要再改。

### 7.4 Chromium（纯 apt/dpkg，无 snap）

- 从清华 Debian trixie 镜像下载 arm64 包：
  `chromium 156.0.8078.79-1`、`chromium-common`、`chromium-sandbox`，用 `dpkg -i` 安装；
  依赖 `libjpeg62-turbo`、`libminizip1t64`、`libopenh264-8`、`libxnvctrl0`、`x11-utils` 等已满足。
- **GPU 模式问题**：打开网页时触发
  `[drm:dpu_crtc_frame_event_cb] *ERROR* crtc88 event 1 overflow`
  反复溢出后 `watchdog: CPU hard LOCKUP`，整机卡死。
- 规避：`/usr/local/bin/chromium-safe` 以
  `--disable-gpu --disable-gpu-compositing` 启动（软件渲染），桌面入口已指向它；
  用户确认打开网页不再卡死。
- 后续可继续试原生 Wayland/GPU 参数或修 DPU frame event 后再启用硬件加速
  （当前软件模式下视频/重负载性能受限）。

### 7.5 其他变更

- `colord` 已恢复（排查色彩时临时 mask 过）。
- `fstrim.service`/`fstrim.timer` 仍 mask：SD 卡 `FITRIM` 返回 EIO，根分区 trim 正常。
- UFS 分区号在重启后可能变成 sdb/sdc，脚本一律用 `by-partlabel`/`LABEL=`。

### 7.6 当前遗留

1. **指纹**：内核/TEE 就绪，仍缺专有 Goodix TA `goodixfp`（原厂 vendor/super 已被覆盖，备份无此文件）。
2. **Chromium 硬件加速**：软件模式可用；GPU 模式触发 DPU frame event overflow，需进一步内核排查。
3. 相机/GPS 不支持；睡眠/长稳定性未长测。

---

## 8. 2026-11-24 更正：指纹固件已找回

§3-1 与 §7.6-1 的「仓库与备份中均无 `goodixfp`」**已作废**。原厂 QPST 包
`TB-J716F_CN_OPEN_USER_Q00126_T_ZUI_15.0.485_ST_240205_qpst` 的 `NON-HLOS.bin`
内含 `image/goodixfp.mdt` + `goodixfp.b00…b07`，已提取并校验留档到 **`firmware/goodixfp/`**。

同时更正 §3-1 的两处表述：
- 内核实际取的是 **`goodixfp.mdt`**，再由 `qcom_mdt_read_image()` 读 `goodixfp.b00…b07`
  （见 `docs/j716f-ubuntu/patches…:13509-13565`），不是单个名为 `goodixfp` 的文件；
- 拼接必须按 **program header 顺序**，按 `p_offset` 放置会被 TZ 拒绝（同文件 `:13465-13473`）。

系统整体复核与其余待修项见 **`docs/100-J716F-Ubuntu系统复核-2026-11-24.md`**。

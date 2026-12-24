# 复现指南

请先阅读 [`../README.md`](../README.md) 的“结论先行”。下面所有实验都会改变
显示相关状态；不要直接在关键设备的主系统上做。内核测试必须在能恢复
boot 分区的前提下进行。

## 1. 取回原厂 QDCM

准备一个本地保存的 ZUI `vendor_a.img`（ext4）。下面只读、不 mount：

```bash
# 找到文件所在行
debugfs -R "ls -p /etc" vendor_a.img | grep rm69380

# 导出（示例）
debugfs -R "dump /etc/qdcm_calib_data_rm69380_amoled_wqxga_cmd_mode_dsi_edo_panel.xml /tmp/qdcm_rm69380.xml" vendor_a.img
sha256sum /tmp/qdcm_rm69380.xml
# 期望: 2f906a999cf374310328ec197b1668f2c8428783957d03664ba163103662238a
```

我们使用的 `vendor_a.img` 来自本机保存的 ZUI 固件；并非所有 ZUI 版本都
一定包含同一份 QDCM，先确认哈希/文件名。

## 2. 解析数据

```bash
python3 scripts/qdcm-summary.py /tmp/qdcm_rm69380.xml
python3 scripts/qdcm-white-point.py /tmp/qdcm_rm69380.xml
python3 scripts/qdcm-gamma-runs.py /tmp/qdcm_rm69380.xml

python3 scripts/qdcm-to-gc-header.py /tmp/qdcm_rm69380.xml sRGB_standard out.h
python3 scripts/qdcm-dump-csv.py /tmp/qdcm_rm69380.xml sRGB_standard out.csv
```

这些脚本只用 Python 3 标准库（XDG/D-Bus 测试脚本另外需要 PyGObject）。

## 3. 内核候选

假设你的源码树对应 J716F 的稳定 #106 基线，且包含同一组显示补丁。
本仓库的三个 patch 都相对于 #106 的这三个文件；**它们是累积的，选一个应用，
不要依次全部套用**：

| 目的 | 应用 |
|---|---|
| #113 PCC v4 修复 | `patch -p1 < patches/0001-dsp-pcc-v4-fix.patch` |
| #114 + sub-block flush | `patch -p1 < patches/0002-enable-dspp-sub-block-flush.patch` |
| #115 + QDCM GC | `patch -p1 < patches/0003-enable-qdcm-gc.patch` |

构建（示例；需要 aarch64 工具链、已配置的 kernel .config）：

```bash
make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=-j716f \
     KBUILD_BUILD_VERSION=113 -j8 Image qcom/sm8250-lenovo-j716f.dtb
```

然后按你自己的 J716F pack-boot 流程，用同一设备/同一 DTB 打包并写入
`boot_a`。验证 `dmesg | grep J716F_PCC_V4`、`dmesg | grep GCREAD`。

实测的镜像哈希（仅作确认）：

| 镜像 | SHA-256 |
|---|---|
| #113 | `6085468e6ed9fc37123bfc83356884e7ec490b8adf766f8c7b87ca2d1b843198` |
| #114 | `18579655a5ad0107bfd293fd5f0ccc500f587b926ecbd53eaf8dfc3b1df3c2c9` |
| #115 | `dc6b16cdc0106eec9947bebe7b27354bbe72aec4daac893d8750b17d600e4ec3` |

## 4. Mutter `SetCrtcGamma` 测试

需要取得当前 gdm-greeter（或目标用户）会话的 session bus 环境。例如：

```bash
UID_NUM=$(id -u gdm-greeter)
XDG_RUNTIME_DIR=/run/user/$UID_NUM
DBUS_SESSION_BUS_ADDRESS=unix:path=$XDG_RUNTIME_DIR/bus
```

确认接口：

```bash
runuser -u gdm-greeter -- env XDG_RUNTIME_DIR=... \
  DBUS_SESSION_BUS_ADDRESS=... gdbus introspect --session \
  --dest org.gnome.Mutter.DisplayConfig \
  --object-path /org/gnome/Mutter/DisplayConfig
```

应用 QDCM（会读 `serial` 和 CRTC 索引；本例 serial=1、crtc=0）：

```bash
runuser -u gdm-greeter -- env XDG_RUNTIME_DIR=... DBUS_SESSION_BUS_ADDRESS=... \
  python3 scripts/set-crtc-gamma-qdcm.py \
  /tmp/qdcm_rm69380.xml sRGB_standard
```

决定性测试（红色减半；也会持续到下一次 gamma 设置/重启）：

```bash
runuser -u gdm-greeter -- env XDG_RUNTIME_DIR=... DBUS_SESSION_BUS_ADDRESS=... \
  python3 scripts/crtc-gamma-test-redhalf.py
```

如果 `GetCrtcGamma` 回读已改变（红色末端 59641→29820）但屏幕毫无变化，
就复现了本仓库的核心负结果。**不要跳过这一条而只依赖写入返回值。**

## 5. 恢复

- 写回自己备份的稳定 boot 镜像（本机为 #106，md5
  `db50df72e787c707034ee3c230cf3ebc`），读回 `boot_a` 的 md5 后重启。
- 或重启后由 `gsd-color` 重新设置 gamma；但不要假设任意桌面环境都会做
  这个操作。最安全是先通过 `SetCrtcGamma` 恢复中性 gamma/重启。
- 确认：`dpu error=0`、`dpms=On`、GDM active、auto-brightness/auto-blank
  active。

本仓库不包含 boot 二进制、设备镜像或原厂 XML。

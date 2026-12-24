# 92 · J716F 合并方案：Ubuntu 24.04 LTS + GNOME 46，把 A/B 两线成果一次装齐

> 日期：2026-11-11 · 状态：**方案稿（未改设备、未构建、未刷机）**
> 输入：`docs/67~91`、`docs/j716f-ubuntu/`（6.15.11 补丁/配置/上游快照）、`docs/device/`、`docs/82~86`、
> `release-build/`、`backups/`、`backup/ubuntu-rootfs-20261106.tar.gz`（已定点核查）、三路并行研究底稿。
> 证据写法：`文件:行号`；路径不带盘符的均在工作区 `D:\xiaoxinpadpro` 下。

---

## 〇、一页结论（先看这段）

**目标形态**：Ubuntu **24.04.5 LTS（noble）ARM64 + GNOME 46**（Wayland 默认、保留 Xorg 会话回退）
\+ 自编内核 **6.15.11-j716f**（A 线 #530 补丁集 + B 线充电/电量移植）+ A/B 两线全部已解决用户态修复，
rootfs 放 `sda18`，`boot_a/boot_b` 双槽同镜像，`sda17` ARCHRESCUE 保底，qbootctl 修复 ABL 计数。

**为什么是"合并"而不是二选一**：
- **A 线（Ubuntu）**= 发行版底座 + 已解决的硬件用户态（双 DSI/触控/键盘/四扬声器/麦克风/指纹/亮度/环境光/睡眠/缩放），内核侧集中在 **6.15.11 #530** 一套干净补丁里。
- **B 线（Arch）**= 内核之外的工程成果（SMB5 PD 快充/电量、BlueZ 5.72 验证结论、ABL qbootctl、卡刷/线刷链、zram/调频、Steam/FEX）。
- 两者**不冲突、可合并**：A 线缺的充电/电量/**SD 卡**从 B 线移植；B 线缺的麦克风/指纹/DSI 由 A 线补丁提供；硬件驱动之外的工具/流程全发行版无关。

**版本决策**：选 **24.04.5 LTS**（理由见 §一）。**26.04 LTS 虽然最新，但 Wayland-only + 内核 7.0 + BlueZ 5.85 + PipeWire 1.6，
补丁/显示/蓝牙全要重做，列为 v2 升级目标，不作为本次目标。**

**三个事实更正（很重要）**：
1. `backup/ubuntu-rootfs-20261106.tar.gz` 实际是 **Ubuntu 24.04.5 noble + XFCE**（不是 22.04），但它是**脏备份**：
   用户 `yp` uid1001、无 GDM/GNOME、无指纹用户态、无 qbootctl/ABL 修复、`/home/yp` 21.5GB 个人数据 → **只当资产库/应急回滚**。
2. 工作区**没有任何 6.15.11 可启动镜像**：所有 `backup/boot-*.img` 与 `boot_a.raw/boot_b.raw` 实测都是 `6.13.0-sm8250`；
   6.15.11 只有补丁+config+sha256 清单 → **必须自编**。
3. A 线"指纹已解决"是 11-09 之后的成果，**不在 11-06 备份里**（`/opt/j716f-fingerprint` 不存在）→ 指纹用户态要按 noble 重编。

**底座策略**：**全新 `ubuntu-base-24.04.5-base-arm64` + `ubuntu-desktop`**，从 A 线 tar 定向搬资产（清单 §五）。
不用母本直接升 GNOME：清理成本≈重装，且省不了下载（§五-2）。

**工作量**：约 **8–14 个工作日**（内核 3–5 天、rootfs/桌面 2 天、用户态合并 3–5 天、打包刷写验收 2–3 天）。
建议先做 3 天 spike（M0：编内核 + 点亮 GNOME）再定最终工期。

---

## 一、版本决策：为什么是 Ubuntu 24.04 LTS

| 版本 | 发行 | 桌面/图形 | 关键组件 | 判断 |
|---|---|---|---|---|
| **24.04 LTS（noble，24.04.5）** | 2024-04，支持到 2029（ESM 2036） | **GNOME 46，Wayland 默认，且是最后一个保留 "GNOME on Xorg" 会话的 LTS** | Mesa 24.0.3、PipeWire 1.0.5、**BlueZ 5.72**、kernel 6.8（我们用自编 6.15.11） | ✅ **选定** |
| 22.04 LTS | 2022-04 | GNOME 42 + Xorg | Mesa 22、PipeWire 0.3、BlueZ 5.64 | ❌ 太旧；且 A 线实物早已升到 24.04.5 |
| 26.04 LTS（Resolute Raccoon，2026-04） | 2026-04，最新 LTS | **GNOME 50，Xorg 会话被移除（Wayland-only）** | Mesa 26.0、PipeWire 1.6、**BlueZ 5.85**、kernel 7.0 | ⏳ 列为 v2 升级目标（理由见下） |

**选 24.04 LTS 的四条硬理由**：
1. **Xorg 回退**：双 DSI 面板的 10-bit（XR30）半屏/错位 bug 是 X11 路径完全规避、Wayland 需额外处理（B 线 gamescope 实测选 XR30，见 71:80-99）。
   24.04 同时有 Wayland 和 Xorg，**可以先 Wayland 不行就 Xorg**；25.10/26.04 没有 Xorg 会话，风险不可控。
2. **BlueZ 5.72**：B 线实测 QCA6390 在 BlueZ 5.87 下会因 LE 扩展扫描 hard_rst，**5.72 是唯一稳定版本**（73:216-228,262-269）。
   noble 自带 5.72，天然规避；26.04 的 5.85 需要重新验证。
3. **与 A 线实物同代**：A 线 rootfs 备份就是 24.04.5，其用户态修复（UCM、PulseAudio、Xorg 显示/触摸 conf、固件）可直接搬。
4. **生态与工具链**：noble 的 gcc 13.3/binutils 2.42 **已经编出过本机 6.13 内核**（boot_a.raw 内含版本串可证），6.15.11 重编无工具链风险；
   libfprint 1.94.7、fprintd 1.94.2 与 A 线指纹方案同代。

**26.04 暂不选的原因**：Wayland-only（无 Xorg 回退）+ 内核 7.0（我们的补丁是 6.15.11 的，迁移成本大）+ BlueZ 5.85（未知是否重现 5.87 硬复位）
\+ PipeWire 1.6（麦克风/扬声器路由重写）。等 24.04 版稳定后，再按"升级到 26.04"单独做一版。

> 参考：[Ubuntu 26.04 LTS 发布（GNOME 50 / Linux 7.0 / 移除 Xorg）](https://assets.theregister.com/2026/04/24/ubuntu_resolute_raccoon/)、
> [Ubuntu 26.04.1 LTS 发布说明](https://ubuntu.com/blog/upgrade-your-desktop-ubuntu-26-04-lts)、
> [24.04 组件版本（GNOME 46 / Mesa 24.0.3 / BlueZ 5.72 / PipeWire 1.0.4）](https://prohoster.info/en/blog/news/reliz-ubuntu-24-04-lts)

---

## 二、目标系统形态

```
ABL → boot_a/boot_b（Android boot.img: 6.15.11-j716f Image + 定制 busybox initramfs + DTB）
    → initramfs 按 sda18 找 ext4 根（3 次没有 /.boot-ok 则回退 sda17 ARCHRESCUE）
    → Ubuntu 24.04.5 noble rootfs（GNOME 46，GDM 默认 Wayland / 可选 Xorg）
    → 每次启动 qbootctl -m 标记 ABL 槽位成功（防"重启 7 次进 fastboot"）
```

| 分区 | 用途 | 说明 |
|---|---|---|
| `sda17` | ARCHRESCUE（8G） | 保留不动，作为启动失败兜底 |
| `sda18` | Ubuntu 根（ext4，label `J716F-UBUNTU`） | 20G 逻辑镜像，首启 resize2fs 扩到 108G |
| `sde11` / `sde34` | `boot_a` / `boot_b` | 96MiB 各一，**写同一镜像**，避免切槽踩空 |
| `sda3` | `misc` | BCB（卡刷进 recovery 用） |
| `recovery_a/b` | mini-recovery | 本机已装并验证，卡刷入口（无 PC 更新） |

**用户与首启**：uid1000、用户名 `j716f`、家目录 `/home/j716f`；首启强制改密码（`passwd -e`），GDM 正常登录。
（发布版"自定义用户名"机制属后续 v1.1，首次恢复不用，避免 86 号文档里的改名缺口：无扩展名脚本不替换、改名后不恢复显示管理器。）

**数据**：刷机清 userdata；现有个人数据已由 `backups/j716f-backups-20261111/` 和 `backup/ubuntu-rootfs-20261106.tar.gz` 覆盖，刷前再补一次 GPT/boot 备份。

---

## 三、合并内容总表（A 线 × B 线 → 24.04 落地）

| # | 已解决问题 | A 线（Ubuntu）实现 | B 线（Arch）状态/实现 | 24.04 合并落地 | 验收 |
|---|---|---|---|---|---|
| 1 | 双 DSI 显示/半屏 | 6.15.11 补丁：DPU/DSI/panel-rm69380 双链路（26 文件） | 上游 6.13 + gamescope LD_PRELOAD shim | **A 线内核补丁**；Wayland 再上 10-bit 屏蔽补丁/回退 Xorg | 2560×1600@60，无半屏 |
| 2 | 触控屏 | goodix/berlin + 坐标/跟踪槽修正 | 主线 goodix（同） | A 线内核补丁 + A 线 Xorg touch conf | 多点、边缘、点击 |
| 3 | 键盘/触控板 | i2c-hid goodix + 恢复逻辑 | 17EF:610B / 04F3:3164 | A 线内核补丁 | 打字/滑动/重启恢复 |
| 4 | 四扬声器 | CS35L41×4 + UCM2 + PulseAudio | UCM2 + speaker-mixer | 搬 A 线 UCM2/配置；音频服务器二选一（§五-3） | 4 路/左右/音量 |
| 5 | 内置麦克风 | **6.15.11 内核 lpass-tx/va + es7210 + dmic_probe + 用户态路由**（人声可辨） | 未解决（DSP bus clash，用 USB 麦） | **A 线内核补丁 + A 线用户态搬入**（重点是内核） | 录音有声、音量可用 |
| 6 | 指纹 | **6.15.11 内核 TEE/qseecom + goodix_fp_spi + 私有 libfprint + GDM PAM**（用户确认） | 无 | A 线内核补丁 + **noble 重编用户态 3 个 fork**（§五-4） | 录入+解锁 10 次 |
| 7 | Wi-Fi | ath11k + QCA6390 固件 | 同 | linux-firmware + A 线固件 | 2.4/5G、重连 |
| 8 | 蓝牙 | 内核 DTS local-bd-address + pwrseq；**BlueZ 5.72** | BlueZ 5.72（5.87 硬复位，禁） | noble 自带 5.72 + A 线 DTS | 扫描/配对/手柄 |
| 9 | PD 快充 9V/3A | 无驱动（A 线无充电驱动） | **SMB5 驱动 + TCPM + 实测 8.38V/3.005A** | **从 B 线移植 qcom_pm8150b_charger**（§四-2） | PD 9V/3A、满电不炸 |
| 10 | 电量/健康度 | bq27xxx + bq27541（A 补丁/DTS） | bq27541 + simple-battery | A 线 bq27xxx（B 线 qcom_fg 可选） | 百分比/Charging |
| 11 | ABL 槽位计数 | 无（A 线靠 fastboot 看门狗） | **GPT byte54 + qbootctl -m，实测 4 次重启** | 搬 qbootctl(静态) + mark-success 服务 | 连续重启不进 fastboot |
| 12 | 卡刷/线刷/救援 | 无 | **mini-recovery/BCB/卡刷链 + 线刷包**，boot-only 已验证 | 沿用 B 线工具链，payload 换 Ubuntu | 卡刷/线刷各 1 次 |
| 13 | USB-C 热插拔复位 | 无 | 开机解绑 gadget 规避 | 搬 B 线 service | 插 PC 不再复位 |
| 14 | zram/内存 | 8G lzo-rle（B 线） | 8G lzo-rle | 搬脚本 | swap 生效 |
| 15 | CPU/GPU 调频 | 无 | 多档 + 2.84 持续 / GPU 587 稳定（3.2/670 实验不进默认） | 搬脚本，默认稳定档 | 温度/频率 |
| 16 | 亮度/环境光 | #527 DSI 时钟 + 用户态环境光 | 亮度 sysfs 固定最亮 | 搬 A 线亮度；**ALS 没有内核 IIO 驱动**（A 线靠 hexagonrpcd+ssccli，轮询脚本未找到）→ 自动亮度列 v1.1 | 亮度滑条 |
| 17 | 150% 缩放 | Xorg modesetting 修正 + 100/150/200 | 无 | **Wayland**：GNOME 46 开 `scale-monitor-framebuffer` 实验特性后选 150%；Xorg 回退才用 A 线 conf（"刷新修正"文件未找到，需实测重建） | UI 不糊、可读 |
| 18 | 睡眠/唤醒 | 左 Shift 唤醒曾复测 | 禁深睡保 USB | 6.15.11 补丁已含 i2c-hid `NO_SLEEP_ON_SUSPEND` + 键盘 `wakeup-source`；先测 suspend，异常按 B 线禁用 | 睡/醒 5 次 |
| 19 | SD 卡 | **6.15.11 无 `sdhc_2` 节点 → A 线不支持 SD** | ext4 + 自动挂载 + Steam 库 | **从 6.13 移植 sdhc_2/pinmux DTS** + 搬 B 线 mount/udev（uid 1001→1000） | 热插拔/挂载 |
| 20 | 中文 | noto CJK + fcitx5 | noto CJK + fontconfig | 搬 + fcitx5 | 中文显示/输入 |
| 21 | Steam/FEX/Proton | Steam-ARM + FEX + ARM64 Proton（可选） | gamescope/FSR/MangoApp | **v1.5 可选**；noble 缺 SDL3 用临时源方案（ref-18:27-37） | 能登录/启动游戏 |
| 22 | 相机/传感器/GNSS/USB-C host | 未解决 | 未解决 | **不在 v1 范围** | — |
| 23 | CPU 3.2 / GPU 670/905 | 实验，不稳定 | 实验，默认不带 | **不进默认**（只做可选 profile） | — |

---

## 四、内核方案（核心工作）

### 4.1 底座：linux-6.15.11 + A 线 #530 补丁集
- 补丁：`docs/j716f-ubuntu/patches_kernel_linux-6.15.11-j716f-530.patch`（457.6KB，89 文件 = 76 改 + 13 新增，git 格式）。
  上游 tarball sha256 `89ab469f…`、patch sha256 `17b26d20…`、config sha256 `e1b08663…`（`patches_kernel_snapshot.json`）。
- 包含：DRM/DSI/DPU/panel（26 文件，含双 DSI master/slave、slave link 复位重使能、clk 回读、panel 双链路）；
  TEE/qseecom 全套 + goodix_fp（指纹）；goodix/berlin + i2c-hid（触摸/键盘）；lpass-tx/va + es7210 + dmic_probe + q6 音频（麦克风/扬声器）；
  cs35l41；bq27xxx+bq27541（电量）；DTS（含 local-bd-address、pwrseq-qcom-wcn、bq27541 节点）；camss/venus **DTS 节点**（相机驱动未通）。
- **不含**：SMB5 充电驱动、qcom_fg、btfix DTS、USB gadget 补丁（gadget 用标准 config）、10-bit plane 格式屏蔽。

### 4.2 必须从 B 线移植：充电/电量 + SD 卡
- **充电/电量**：来源 `j716f-steamos/kernel/linux-6.13-j716f/src/drivers/power/supply/{qcom_pm8150b_charger.c,qcom_fg.c,power_supply_sysfs.c}`
  + `include/linux/power_supply.h` + `pm8150b.dtsi` + DTS 充电/PD 节点（B 线 config：`CONFIG_CHARGER_QCOM_SMB5=y`、`CONFIG_BATTERY_QCOM_FG=y`）。
  A 线 6.15.11 **完全没有 SMB5 充电驱动**（无 charger 节点/无 charging_enabled 属性），不移植就只能 5V 慢充、无快充状态。
  目标：PD 9V/3A 快充 + 满电安全（B 线实测 8.38V/3.005A≈12.27W；满电+插电 over-voltage 用 charge-guard 规避，71:669-708）。
- **SD 卡**：A 线 6.15.11 DTS **没有 `sdhc_2` 节点**（B 线 6.13 DTS 有）→ 不移植则 Ubuntu 里 **SD 卡槽不可用**（mini-recovery 自己的内核能读 SD，不影响卡刷恢复）。
  需从 6.13 DTS 移植：`mmc0` alias、`&sdhc_2 { cd-gpios=<&tlmm 77>; vmmc/vqmmc; pinctrl sdc2_*; no-sdio/no-mmc; }` + `sdc2_*` pinmux；
  用户态搬 `j716f-sdcard-mount` + `60-j716f-sdcard.rules`（脚本里 uid/gid 1001→1000）。
- 电量可选保持 A 线 bq27xxx（bq27541，A 补丁已含节点与驱动），B 线的 qcom_fg 作为备选。
- 风险：power_supply 是核心子系统，6.13→6.15 API 有差异，需逐文件 rebase + DTS 合并；**这是移植里工作量最大的一块**（估 2–4 天）。

### 4.3 新增小补丁（建议但可后置）
1. **10-bit 屏蔽**：`drivers/gpu/drm/msm/disp/dpu1/dpu_plane.c` 的 `dpu_plane_formats[]` 去掉
   `DRM_FORMAT_XRGB2101010/ARGB2101010`（可再加 ABGR/XBGR2101010），让 compositor 只能选 8-bit XR24/AR24。
   目的：GNOME Wayland/gamescope 不再选中 XR30，规避双 DSI 半屏（71:95-97 建议方案；A 补丁没做）。
   **先测后打**：若 GNOME Wayland 默认就是 8-bit（Mutter 46 默认非 HDR/10-bit），可不加。
2. **config 调整（可选）**：`PREEMPT_DYNAMIC=y` + `HZ=1000`（桌面/音频/游戏响应，A 线是 PREEMPT_NONE+HZ=250）。
   属回归项，建议 M2 再试，首版保持 A 线原 config 以求稳。
3. 可选：把 `sm8250-lenovo-j716f-btfix.dts` 的蓝牙升压（S6A 0.95V / S8C 1.35V / vddpmu 0.95V）合并进来——
   **只在 BT 起不来时做**（A 线用 `POWER_SEQUENCING_QCOM_WCN=y` + pwrseq 模型，概率低；B 线 btfix 是针对 6.13 的）。

### 4.4 不移植（明确排除）
- `dbmdx`/`q6lsm`（B 线麦克风实验，已判死；A 线走 ES7210+DMIC 已通）；
- `pcm_native`/`soc-pcm` 的 B 线低延迟改动（与 A 线 soc-pcm 改动同文件冲突，v2 再看需求）；
- `wcd938x`/`soundwire` B 线改动（有线耳机场景，v2）；
- CPU 3.2 OPP / GPU 670 OPP DTB（实验项，默认不带）。

### 4.5 构建与安装
- 工具链：**noble gcc 13.3 + binutils 2.42**（本机现跑 6.13 内核就是它编的，已验证）；需要 `build-essential flex bison bc libssl-dev libelf-dev cpio zstd kmod device-tree-compiler rsync`。
- 步骤（设备上原生 aarch64 编，或 x86 交叉 `aarch64-linux-gnu-`）：
  1. 下载 `linux-6.15.11.tar.xz` 并校验 sha256；
  2. 解压 → `cp configs_kernel_j716f-6.15.11.config .config` → `make olddefconfig`；
  3. `git apply`/`patch -p1 < A补丁`（含新增文件）→ 叠加 B 线充电移植 + 小补丁；
  4. **固定版本串**：`make LOCALVERSION=-j716f`（不要 LOCALVERSION_AUTO 生成 hash），得到 `6.15.11-j716f`；
  5. `make -j8 Image dtbs modules`（预估原生 40–90 分钟，交叉 8–20 分钟；build 树 6–10GB）。
- 产物：`Image`（约 30–32MB）、`sm8250-lenovo-j716f.dtb`（约 141KB）、`modules_install` → `/lib/modules/6.15.11-j716f/`（约 200–400MB）。
- boot.img：Android boot image v2（page=4096，kernel | ramdisk | second | dtb），
  **复用现有定制 busybox initramfs**（按 sda18 找根、`/.boot-ok` 3 次回退、switch_root /sbin/init —— Ubuntu 的 /sbin/init 就是 systemd，兼容）；
  用 `release/rootfs/trim_boot.py`、`fix_boot_cmdline.py` 或 B 线 `build_mr.py` 重打包；cmdline 清掉 `systemd.mask=j716f-gamemode*`。
- 模块装进 rootfs：`make INSTALL_MOD_PATH=<rootfs> modules_install` + `depmod -b <rootfs> 6.15.11-j716f`；**不需要 Ubuntu initramfs**（boot.img 自带）。
- 必须新装的服务：`j716f-boot-ok.service`（写 `/.boot-ok`）、`j716f-mark-success.service`（qbootctl -m）。
  否则 initramfs 3 次没看到 `/.boot-ok` 会回退 ARCHRESCUE（表现是"Ubuntu 起不来"）。

### 4.6 固件（缺了会黑屏/无网/无声）
- **vendor（必须从 A 线 tar 搬）**：`/usr/lib/firmware/qcom/sm8250/LENOVO/J716F/{adsp.mbn,cdsp.mbn,slpi.mbn,venus.mbn,a650_zap.*}`；
- linux-firmware 补：`qcom/a650_gmu.bin`、`qcom/a650_sqe.fw`、`qcom/qca6390/{amss,board-2,m3}.bin`、`ath11k/QCA6390/hw2.0/*`、`qca/{htbtfw20.tlv,htnv20.bin,BTFM.bin}`；
- `goodixfp`（指纹固件，按 goodix_fp_spi 命名）、`goodix/j716f_cfg.bin`（触摸屏配置，DTS `goodix,config-name` 引用）。
- A 线 tar 里这些文件已核查存在（adsp 15.5MB / cdsp 5.8MB / slpi 7.4MB / venus 2.0MB / zap + qca/ath11k 全套）。

---

## 五、用户态方案（24.04.5 + GNOME 46）

### 5.1 底座构建（设备端 chroot，推荐）
1. 下载 `ubuntu-base-24.04.5-base-arm64.tar.gz`（cdimage/ports，约 30MB；**工作区现有的是 amd64，不能用于本机**）；
2. `truncate -s 20G` + `mkfs.ext4 -L J716F-UBUNTU` + loop mount；
3. `tar -xpf --numeric-owner` 解 base（24.04 是 usr-merge 结构）；
4. bind `/proc /sys /dev` + `resolv.conf`；写 `ports.ubuntu.com/ubuntu-ports` 源（noble main restricted universe multiverse + updates/security）；
5. `apt update && apt install ubuntu-desktop`（GNOME 46；**hold 掉 linux-image-generic，禁止拉 6.8 内核/生成 initrd**）；
6. 用户/首启：uid1000 `j716f`、`/home/j716f`、sudo、`passwd -e`；hostname、locale、时区；
7. 装 6.15.11 模块 + 固件 + UCM + 服务（§4.5/§5.2）；`fstab` 用 `LABEL=J716F-UBUNTU`（不要沿用母本 UUID），删 swapfile 行；
8. 清 machine-id/SSH host key/日志；`e2fsck`；`gzip -1` → `rootfs.img.gz`；`img2simg` → `rootfs.simg`；SHA256SUMS/manifest。
   （设备端 Arch 是 aarch64 原生，**无需 qemu**；PC WSL+qemu 只作设备不可用时的备案。）

### 5.2 从 A 线 tar 定向搬入（资产库用法）
- **音频**：`/usr/share/alsa/ucm2/conf.d/sm8250/Lenovo Xiaoxin Pad Pro 2021.conf`、`/usr/share/alsa/ucm2/Qualcomm/sm8250/J716F-HiFi.conf`、
  `/usr/local/libexec/j716f-microphone-setup`、`j716f-configure-speakers.py`、`/etc/systemd/system/j716f-microphone.service`、
  `/home/yp/audio-fix/audio/60-j716f-microphone.pa`（母本未装进 default.pa.d，要自己放）、`/etc/modprobe.d/q6routing.conf`、`/etc/modules-load.d/audio.conf`；
  **另装 `libgpiod`（`gpioset`/`gpioinfo`）**——麦克风 setup 脚本用它拉 PM8150B GPIO 选通 DMIC（78:59-64）；
  ⚠️ 母本 UCM 里缺 `SPK2-4 SPK Switch` 等 pin 的 cset，四扬声器若无声：先按 `j716f-configure-speakers.py` 的值补齐 UCM，
  或直接退回到 systemd `speaker-mixer.service` 跑该 Python 脚本（ALSA mixer 与 PipeWire 不冲突）；
- **显示/输入（Xorg 回退用）**：`/etc/X11/xorg.conf.d/10-gpu.conf`、`20-touch.conf`、`/usr/local/sbin/display-recover`、`/usr/local/bin/brightness`；
- **固件**：§4.6 全套；
- **可选**：`zram-setup-4g`、`j716f-stability`、`j716f-idle-fix`、`j716f-charge-thermal`、`j716f-pstore-tune` 等（逐个按 24.04/6.15.11 适配后再装）；
- **不搬**：camera daemon/lane-test/netconsole 等调试单元、`/home/yp` 个人数据、`/root` 旧备份、`/opt` 的浏览器多版本。

### 5.3 音频服务器：PipeWire 优先，PulseAudio 保底（需要拍板）
- **A 线现状**：24.04.5 里 PipeWire 1.0.5 和 PulseAudio 16.1 **都装了**，麦克风配置是 PulseAudio 的（`default.pa`/`60-j716f-microphone.pa`），
  说明 A 线实际用的是 PulseAudio。
- **推荐：v1 先走 PipeWire（原生路径）**：noble 自带 PipeWire 1.0.5 + WirePlumber 0.4.17，四扬声器靠 UCM2 自动应用（UCM 补 cset，见 §5.2）；
  麦克风路由把 A 线的 `module-alsa-source device=hw:L2021,3` 翻译成 PipeWire 的 `api.alsa.pcm.source` 适配器（或给 UCM 增加 capture device），
  用 `pw-record`/GNOME 声音设置验证。优点：GNOME 46 原生、蓝牙音频/屏幕共享/摄像头都走 PipeWire。
- **保底：切 PulseAudio**（A 线已验证的路径）：装 `pulseaudio`、mask `pipewire-pulse`，`default.pa`/`60-j716f-microphone.pa` 原样搬；
  GNOME 的 gsd-sound 走 libpulse 兼容层，功能不受影响，但属于"非默认路径"。
- 建议：**给 PipeWire 1–2 天时间调通；调不通立即切 PulseAudio 保底**（保证"一次装齐"，不在音频服务器上冒险）。
- 硬件证据：A 线 UCM2（`J716F-HiFi.conf`）、`j716f-microphone-setup` 的 ALSA 路由（TX DMIC MUX0/1=DMIC2、TX DEC0/1 MUX=MSM_DMIC、MultiMedia3 Mixer TX_CODEC_DMA_TX_3）、
  `docs/78` 麦克风回移方案、`configs_60-j716f-microphone.pa` 四行配置。

### 5.4 指纹（v1 必做，用户态工作量最大）
- 内核已由 6.15.11 A 补丁提供：`CONFIG_TEE=y`、`CONFIG_TEE_QSEECOM=y`、`CONFIG_INPUT_GOODIX_FP_SPI=y`、`CONFIG_GOODIX_FP_SCAN/TEST=m`（A line config 已核对）。
- 用户态：按 `docs_UPSTREAMS.json` 三个 fork 在 noble 重编：
  1. `libfprint-goodix-qsee`（wrobelda/libfprint@430e24e5，含 `goodixj716f` 驱动）→ 对 noble 的 **libfprint 1.94.7+tod1** rebase/重编；
  2. `qsee-supplicant`（wrobelda/qsee-supplicant@36e06680）；
  3. `goodix-fp-spi-linux`（wrobelda/goodix-fp-spi-linux@5a07b086，用户态工具；内核驱动已内置）。
- 部署：**两种路径，优先 B**——
  - A（A 线原做法）：私有库放 `/opt/j716f-fingerprint`（`pam_fprintd.so` 等），GDM 的 PAM 加
    `auth required /opt/j716f-fingerprint/lib/security/pam_fprintd.so`（A 线成品 `configs_fingerprint_gdm-fingerprint` 改路径即可；
    noble 的 gdm3 **已自带 `/etc/pam.d/gdm-fingerprint` 文件**，直接覆盖该文件即可，不要改 `gdm-password` 主文件）；
  - B（更原生，推荐）：把系统 `libfprint-2-2`（1.94.7）**替换成我们重编的 libfprint**（同 1.94 ABI），
    用 noble 自带 `fprintd 1.94.3` + `libpam-fprintd` 自动发现设备，GDM 通过 `pam-auth-update` 提供指纹登录，配置最少。
- `qsee-supplicant` 要装成 **root 系统服务**（TEE listener/TA 请求），确认 `/dev/teepriv*` 可用；`goodix-fp-spi` 内核驱动已内置，仓库工具用于 HAL 打开/复位。
- 固件 `/lib/firmware/goodixfp` 必须补（vendor）。
- 验收：`fprintd-enroll` 录入 + GDM 解锁 10 次；GDM 登录界面出现指纹入口。
- 风险：noble/libfprint 1.94.7 与 fork 基线（1.94.2 时代）ABI/源码差异，需 1–2 天调试；原厂 Gatekeeper HAT 仍未移植（不影响自录自用）。

### 5.5 从 B 线搬入的工程项
- **qbootctl**（静态二进制，`backups/j716f-backups-20261111/j716f-backups/j716f/qbootctl` 815,760B）
  + `j716f-mark-success.service`（每次启动 `qbootctl -m`，**禁用 `-s`**）；B 线实测连续 4 次重启成功。
- **BlueZ 5.72**：noble 自带（`bluez 5.72-0ubuntu5`；`backup/bluez572/*.deb` 解包核对过，就是 noble 原生包）→ **直接用系统 `bluetooth.service`**，
  **不要**装/启用 A 线 `/opt/j716f-bluez572`；补 Xbox hidraw udev 规则（`61-xbox-hidraw.rules`）+ `j716f-bt-reconnect.service`（8s 重连、游戏中跳过）；
  清掉 `j716f-bt-off.service`（B 线曾因它开机 rfkill block）。
  ⚠️ BD_ADDR 变了：A 线 6.15.11 DTS 是 `local-bd-address = <mac>`，B 线设备是 `<mac>` → 旧配对记录/脚本要改。
- **充电守卫**：按 B 线策略（≥99% 停充、≤95% 恢复；或 B 线 `j716f-charge-thermal.py` 的软件 JEITA：<38°C 3A…≥47°C 停充）
  适配 6.15.11/SMB5 sysfs；满电+插电 over-voltage 是已知硬复位条件，必须带。
- **USB gadget 开机解绑**（`j716f-usb-gadget-off.service`）：插 PC USB-C 会周期性复位，开机解绑规避；要 adb/串口时手动开。
- **zram 8G lzo-rle**（noble 可用 `systemd-zram-generator` 配 `/etc/systemd/zram-generator.conf`）、
  **CPU/GPU 稳定档**（2.84GHz 持续 + GPU 587MHz；3.2/670 不进默认）、**thermal guard**（可选）。
- **SD 卡**：**前置是 §4.2 的 `sdhc_2` 移植**（A 线 6.15.11 没有 SD 节点，否则系统里看不到 SD 卡）；移植后 ext4 + udev/systemd 自动挂载；
  `j716f-sdcard-mount` 里 uid/gid 1001→1000；Steam 库改 `steamapps/libraryfolders.vdf`。
- **中文/输入法**：noto-fonts-cjk、`LANG=zh_CN.UTF-8`、fontconfig 防 KR/JP 字形、fcitx5 + 拼音。
- **Steam/FEX/Proton（v1.5 可选）**：Steam-ARM + FEX（binfmt_misc + x86_64 rootfs，`downloads/ubuntu-base-24.04.5-base-amd64.tar.gz` 正好可用）；
  noble 缺 SDL3，用 ref-18:27-37 的 questing 临时源方案；Game Mode/gamescope 不装（已不研究 SteamOS），Steam 作为桌面应用运行即可。
- **发布/刷机工具**：B 线 `write_bcb.py`/`make-cardflash.py`/`build_mr.py`/`trim_boot.py` 可复用（Arch 专用的 `build-rootfs.sh` 要重写 Ubuntu 版）。

### 5.6 GNOME 配置
- GDM 默认 **Wayland**；登录界面可切 "Ubuntu on Xorg" 回退（24.04 支持）。
- 150% 缩放：**Wayland** 用 Mutter 46 分数缩放（`gsettings set org.gnome.mutter experimental-features "['scale-monitor-framebuffer']"`，重登录后设置里选 150%，GNOME 46 仍属实验特性，个别应用会略糊）；
  Xorg 回退才用 A 线 `10-gpu.conf`/`20-touch.conf`（A 线"刷新修正"具体文件未找到，需实测重建）。
- 触屏：libinput + GNOME 屏幕键盘（Wayland 原生自动弹出）；触摸板/键盘即插即用。
- 电源：先测 suspend/resume（6.15.11 补丁已含 i2c-hid `NO_SLEEP_ON_SUSPEND` + 键盘 `wakeup-source`）；若 USB/蓝牙异常，按 B 线禁用深睡。
- 亮度：GNOME 滑条 + `99-backlight.rules`；**ALS/自动亮度没有内核 IIO 驱动**（A 线靠 hexagonrpcd+ssccli，轮询脚本未找到）→ **v1.1**。
- 中文：fcitx5；系统语言 zh_CN。

### 5.7 Snap / AppArmor 与默认应用（容易踩的点）
- A 线 6.15.11 config **没开 AppArmor/SELinux**（`cfgA` 无对应项）→ **snapd 受限**；而 Ubuntu 24.04 的默认 Firefox 是 snap 过渡包，
  `ubuntu-desktop` 会拉 snap 版 Firefox/软件中心 → 可能装不上或跑不起来。
- 方案二选一：① 编内核时打开 **AppArmor**（`CONFIG_SECURITY_APPARMOR=y` + 默认 LSM 列表），保留 snap；
  ② **不用 snap**：装 `ubuntu-desktop-minimal` + `firefox-esr`/chromium deb（A 线已有 `firefox-esr`、`chromium-hw` 包装脚本），
  桌面核心全用 apt。**建议 v1 走 ②**，snap 留到内核开 AppArmor 后再评估。

---

## 六、构建与刷入流程（方案，暂不执行）

### 6.0 前置
- 设备仍在 Arch 可启动状态（SSH 2222 root + 密钥）；SD 卡 ≥ 40GB 空闲；电量 >50%；
- 先补一次备份：`sgdisk --backup`（GPT）、`dd` boot_a/boot_b、`/home` 重要数据（已有 11-11 全量备份）。

### 6.1 设备端构建（一次性出整套镜像）
1. 下载 arm64 base + `linux-6.15.11.tar.xz` + B 线源码（6.13 树已在本机）；
2. 编内核（§4.5）→ Image/DTB/modules；
3. 建 rootfs 镜像（§5.1）→ chroot 装 GNOME → 搬 A 线资产 → 装 B 线服务 → 装内核模块 → 打 gz/simg；
4. 打 boot.img（§4.5）→ 放 SD（`/j716f/{boot.img,rootfs.img.gz,SHA256SUMS,qbootctl}`）；
5. 生成 manifest/SHA256SUMS。

### 6.2 刷入（二选一）
- **线刷（推荐，PC）**：fastboot 刷 `boot_a`/`boot_b` + `userdata`（rootfs.simg）→ `set_active a` → reboot。
  **`fastboot flash userdata` 从未实测**（85:143、84:315）——这是最大不确定项；失败立即停手改走恢复路线。
- **卡刷（无 PC，设备已有 mini-recovery）**：SD 放 payload → `j716f-reboot-recovery` → 自动校验/刷写/`qbootctl -m` → 重启；
  **整盘 rootfs 写入也尚未实机回归**（84:241,296），失败可重进 recovery 重刷（幂等）。
- 兜底顺序：① 重进 mini-recovery 重刷；② PC fastboot 刷回 6.13 boot.img（已备份）；③ 恢复 Arch 发布包（现成）；④ ARCHRESCUE；
  **无 EDL/9008 兜底**，别在低电量/写分区表时断电。

### 6.3 首启
1. GDM 登录（首启强制改密）→ 确认 `qbootctl` successful=1；
2. `resize2fs` 把 20G 扩到 108G（或做成 firstboot 服务）；
3. 验证清单（§七）→ 连续重启 8–10 次不进 fastboot。

### 6.4 回滚
- 6.13 boot.img（`backup/boot-main.img` 等）+ Arch 发布 payload（`backups/j716f-backups-20261111/`）可随时刷回；
- A 线 tar 只能作应急（XFCE/无指纹/无 ABL 修复，见 §〇-1 更正）。

---

## 七、验证矩阵（验收标准）

| # | 项目 | 通过标准 | 方法 |
|---|---|---|---|
| 1 | 启动 | 冷启动进 GDM ≤60s；连续 10 次重启不进 fastboot | 重启计数 + `qbootctl` 状态 |
| 2 | 显示 | 2560×1600@60 无半屏/错位；KMS format 8-bit | 截图 + `/sys/kernel/debug/dri/0/state` |
| 3 | 触控 | 多点、边缘、点击/滑动正常 | 手动 |
| 4 | 键盘/触控板 | 打字/滑动/重启后恢复 | 手动 |
| 5 | 四扬声器 | 4 路出声、左右声道正确、音量可调 | 测试音 + 用户确认 |
| 6 | 麦克风 | 录音有声、人声可辨、音量正常 | `arecord`/录音应用 |
| 7 | 指纹 | 录入 1 枚 + GDM 解锁 10 次 | 手动 |
| 8 | Wi-Fi | 2.4/5G 连接、重连、吞吐 | `iw`/浏览器 |
| 9 | 蓝牙 | 扫描/配对/断开 10 次不硬复位；Xbox 手柄可用 | `btmgmt` + 手柄 |
| 10 | 快充 | PD 9V/3A 合约；80% 后 taper；满电不复位 | `/sys/class/power_supply` 日志 |
| 11 | 电量 | 百分比/Charging/健康度正确，重启保持 | sysfs |
| 12 | 亮度 | 滑条生效；自动亮度属 v1.1（无内核 ALS 驱动） | 手动 |
| 13 | 缩放 | 150% 下 UI 不糊、可读 | GDM 设置 + `experimental-features` |
| 14 | 睡眠 | suspend/resume 5 次，触摸/网/蓝牙恢复 | 手动 |
| 15 | USB-C | 插 PC 不复位；adb 手动开可用 | 手动 |
| 16 | SD | 热插拔挂载；Steam 库可加 | 手动 |
| 17 | 中文 | 显示/输入法正常 | 手动 |
| 18 | 长稳 | 2h 游戏/4K 视频/充电+负载 无硬复位 | 脚本 + 温度 |
| 19 | 卡刷/线刷 | 各 1 次全流程通过（会清数据） | 实机 |
| 20 | 回滚 | 能从 SD/PC 刷回 6.13/Arch | 实机 |

---

## 八、风险与对策

| # | 风险 | 等级 | 对策 |
|---|---|---|---|
| 1 | `fastboot flash userdata` 未实测 | 高 | 先卡刷（mini-recovery 已验证 boot 部分）；失败走 recovery 写 rootfs |
| 2 | 无 EDL/9008 兜底 | 高 | 电量>50%、别断电、保留 SD 与 PC 双备份；不急可先做 M0 spike |
| 3 | 6.15.11 补丁/充电移植编译不过 | 中 | 先 dry-run apply（`git apply --check`）；充电移植单独分支、逐个文件 rebase；保留 6.13 boot 兜底 |
| 4 | GNOME Wayland 选 XR30 → 半屏 | 中 | 先测 KMS format；备选 Xorg 会话；再不行加 dpu_plane 格式屏蔽补丁 |
| 5 | 指纹 userspace 在 noble 重编失败 | 中 | 指纹列为 v1 独立里程碑，失败不阻塞桌面；先保证 fprintd 可装 |
| 6 | 麦克风在 PipeWire 下路由不对 | 中 | 给 PipeWire 1–2 天；调不通切 PulseAudio（A 线已验证路径） |
| 7 | apt 网络（ports.ubuntu.com）慢/断 | 中 | 设备端 chroot 分步安装、可断点续传；备选 PC 下载 deb 离线装 |
| 8 | 忘装 `.boot-ok`/mark-success → 回退 ARCHRESCUE | 中 | 打包脚本强制包含，验收第 1 项覆盖 |
| 9 | SD 空间不足（20G 镜像 + 缓存放 SD） | 中 | 先清 SD；build 目录放 ext4 分区；预留 ≥35GB |
| 10 | 模块/内核不配套 → 黑屏 | 中 | 版本串固定 `6.15.11-j716f`，打包时校验 `uname -r` 与 `/lib/modules` 一致 |
| 11 | 24.04 桌面资源占用（8GB RAM） | 低 | zram 8G + GNOME 默认即可；必要时关动画 |
| 12 | 内核未开 AppArmor → snap 不可用（Firefox 默认是 snap） | 中 | v1 不用 snap：`ubuntu-desktop-minimal` + firefox-esr/chromium deb（§5.7） |
| 13 | 6.15.11 缺 `sdhc_2`/SMB5 充电节点 | 中 | 从 6.13 移植（§4.2）；不移植则无 SD/无快充，需明确是否接受 |
| 14 | 母本 UCM 缺 `SPK2-4 SPK Switch` cset → 四扬声器可能无声 | 低 | 补 UCM cset 或退回 `speaker-mixer.service` 脚本（§5.2） |

---

## 九、里程碑与工期（估算，先做 M0 spike 再校准）

| 里程碑 | 内容 | 交付 | 估算 |
|---|---|---|---|
| **M0** | 编 6.15.11（A 补丁）+ 打 boot.img + 用现成 6.13 先点亮"Ubuntu 24.04 GNOME"验证用户态 | 能进 GDM、触控/网/声/亮度基线 | 2–3 天 |
| **M1** | 6.15.11 内核启动 + 双 DSI/触控/音频/亮度回归；10-bit 判定 | 内核基线 | 2–3 天 |
| **M2** | 充电/电量移植（SMB5）+ SD 卡 `sdhc_2` 移植 + charge-guard；DTS 合并 | 快充/电量/SD 可用 | 2–4 天 |
| **M3** | 用户态合并：UCM/麦克风、指纹、BlueZ/手柄、ABL/qbootctl、zram/调频/USB gadget | 功能清单全绿 | 3–5 天 |
| **M4** | 打包（rootfs/boot/线刷+卡刷）→ 刷入 → 验证矩阵 → 回滚演练 | 可用系统 + 发布包 | 2–3 天 |
| **M5（可选）** | Steam-ARM/FEX/Proton、fcitx5、150% 调优 | 桌面日常 | 2–3 天 |

**总计约 8–14 个工作日**（不含 Steam 可选）。M0 是"风险前置"：用已验证的 6.13 boot 先把 24.04+GNOME 用户态跑通，再换 6.15.11。

---

## 十、需要你拍板的 9 件事

1. **版本**：接受 **24.04.5 LTS**（推荐）？还是坚持 26.04 LTS（Wayland-only，需重做显示/蓝牙/补丁迁移，工期 +1–2 周）？
2. **底座**：全新 `ubuntu-base-24.04.5` + 搬 A 线资产（推荐）vs 用 A 线脏备份清洗（省下载但残留多，见 §〇-1）。
3. **内核**：一次到位 **6.15.11 + B 线充电移植**（推荐，"一次装齐"）vs 先 6.13 点亮再升级（多一次刷写）。
4. **指纹**：v1 就上（推荐，需 1–2 天重编）还是 v1.1？
5. **音频**：v1 先做 **PipeWire**（给 1–2 天，调不通就切 PulseAudio 保底）——还是直接 PulseAudio？
6. **Steam/FEX**：v1 就要（+2–3 天，含 SDL3 方案）还是 v1.5？
7. **刷入路线**：首次线刷（PC，`userdata` 未验证）vs 卡刷（本机 mini-recovery，整盘写未回归）；或先做 M0 只刷 boot 验证？
8. **数据/用户**：确认清空 userdata、固定用户 `j716f` + 首启改密（推荐）；发布版自定义用户名留到 v1.1。
9. **范围确认**：SD 卡要（需移植 `sdhc_2`，工期 +0.5–1 天）？自动亮度（ALS）接受放到 v1.1？

---

## 附录 A：本轮新增/更正的关键事实

1. `backup/ubuntu-rootfs-20261106.tar.gz` = **Ubuntu 24.04.5 noble + XFCE**（lsb-release 实读），1143 包、用户 `yp` uid1001、
   `/home/yp` 21.5GB、`/boot` 空、模块 6.13.0-sm8250（完整树）+ 6.8.0-147 headers、**无指纹用户态/GDM/ubuntu-desktop/qbootctl**；
   含 A 线真正资产：麦克风用户态、UCM2、PulseAudio 配置、Xorg `10-gpu`/`20-touch`、modprobe/modules-load、J716F 全套固件、6.13 模块。
2. `docs/j716f-ubuntu/docs_STATUS.zh-CN.md:3` 写 22.04 是旧记录（实物已 24.04.5），以实物为准。
3. 本机现跑 6.13 内核由 **Ubuntu 24.04 gcc 13.3.0 / binutils 2.42** 编出（boot_a.raw 版本串可证）→ noble 编 6.15.11 无工具链风险。
4. 工作区所有 boot 镜像/raw 均为 6.13.0-sm8250；6.15.11 无可启动产物，必须自编。
5. A 线 6.15.11 补丁不含：SMB5 充电、qcom_fg、10-bit plane 屏蔽、btfix DTS、USB gadget 补丁；含 TEE/qseecom、goodix_fp、麦克风全套、DSI/DPU/panel、bq27541。
6. 26.04 LTS（2026-04）为 GNOME 50 + Linux 7.0 + Mesa 26 + PipeWire 1.6 + BlueZ 5.85，且 **移除 Xorg 会话** → 列为 v2。

## 附录 B：关键文件/素材索引

- 内核补丁/config/清单：`docs/j716f-ubuntu/{patches_kernel_linux-6.15.11-j716f-530.patch, configs_kernel_j716f-6.15.11.config, patches_kernel_snapshot.json, docs_UPSTREAMS.json}`
- A 线用户态素材：`backup/ubuntu-rootfs-20261106.tar.gz`（定向抽取，清单见 §5.2）
- B 线内核源（充电/电量/DTS）：`j716f-steamos/kernel/linux-6.13-j716f/src/drivers/power/supply/{qcom_pm8150b_charger.c,qcom_fg.c,power_supply_sysfs.c}`、`.../include/linux/power_supply.h`
- B 线服务/脚本：`j716f-steamos/configs/systemd/system/`、`j716f-steamos/scripts/`、`j716f-steamos/configs/ucm/`
- qbootctl：`backups/j716f-backups-20261111/j716f-backups/j716f/qbootctl`
- 刷机工具：`tools/{write_bcb.py,make-cardflash.py,init_patch.py}`、`release/rootfs/{trim_boot.py,fix_boot_cmdline.py}`、`j716f-steamos/recovery/build_mr.py`
- 镜像/备份：`backup/{boot_a.raw,boot_b.raw,boot-main.img,boot-stable.img,partitions/}`、`backups/j716f-backups-20261111/`
- 背景与历史结论：`docs/67,71,72,73,75,76,77,78,82,83,84,85,86,88,91`

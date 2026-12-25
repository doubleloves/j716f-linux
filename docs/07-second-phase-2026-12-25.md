# 二期记录（2026-12-25）：亮度/字体调整、显示校准失败与 USB-C DP 复查

> **同日后续更新**：在 QDCM/ICC 路线失败后，#119/#120 改用**中性对比度
> GC 曲线**（gamma 1.2→1.3），用户确认“更好，就选这个 1.3”。设备当前
> 是 #120；对比度成功记录见
> [`10-contrast-gamma-success-2026-12-25.md`](10-contrast-gamma-success-2026-12-25.md)。
> 本页下面关于 QDCM/ICC 的失败结论仍然成立。

本页记录 12-24 深夜到 12-25 上午的后续实验。设备已回到稳定 **#106**。

## 1. 自动亮度上调（已生效）

用户反馈“亮度不够”。把 `j716f-autobrightness` 曲线从
`(100,65) (500,80) (1000,90)` 改成：

```
(0.1,55) (1,57) (10,62) (100,72) (500,95) (1000,100) (10000,100)
```

实测环境光 ~453 lx 时 `brightness` 从 **1615/2047 (79%)** 提到
**1915/2047 (93.5%)**；服务 active、`dpu error=0`。
这是用户可感知的亮度改善，已写入 `system/bin/j716f-autobrightness`。

## 2. 字体渲染调整（已写入并读回）

此前 GNOME 50 的字体为 `Adwaita Sans 11`、`font-antialiasing=grayscale`、
`font-hinting=slight`、显示缩放 2.0、`text-scaling-factor=1.0`。
向 j716f 与 GDM 的 dconf 写入：

```
font-antialiasing='rgba'
font-rgba-order='rgb'
font-hinting='medium'
font-rendering='automatic'
```

系统 dconf 文件为 `system/dconf/02-j716f-fonts`（已同时装到
`/etc/dconf/db/local.d/` 与 `/etc/dconf/db/gdm.d/`），`dconf update`
后两者读回均为 `rgba` / `medium`。**实际像素级渲染效果尚未用截图/
放大器验证**；这是可逆的偏好设置。

## 3. 显示校准的第二轮：方向错了，全部回滚

### 关键结论：之前的“GC 完全无效”是错的

mainline `dpu_hw_ctl.c` 的 `DSPP_IDX=29` 是 **DPU 7.x+** 的位；SM8250
(DPU 6.0) 的 vendor `sde_hw_ctl.c` 没有 `DSPP_n_FLUSH`，它用
**整 DSPP 的 CTL_FLUSH bits 13/14/15/21**。#114 启用了
`DPU_CTL_DSPP_SUB_BLOCK_FLUSH`，导致 #115 的 GC LUT 从没被 flush。
恢复原整 DSPP flush 后（#116 起），**GC 真的能改变画面**。

### 结果

| 候选 | 改动 | 结果 |
|---|---|---|
| #113 | 修 PCC v4 3 平面写入 | 用户：颜色基本没变（flush 路径正确，PCC 未能确认生效） |
| #114/#115 | DSPP sub-block flush + QDCM GC | 无效（sub-block flush 对 SM8250 不适用） |
| #116 | 整 DSPP flush + QDCM(误按 B,G,R) + PCC .8/.9 | **偏青**，照片白场均值≈(169,198,205) |
| #118 | R,G,B 更正 + identity PCC + 强制 QDCM 默认 | 用户：**“更灰了/还不如之前”** |

### 通道顺序更正

公开 WOA QDCM 实现 `qdcm.h` 定义 `QDCM_FEATURE8 {Red[1024],Green[1024],
Blue[1024]}`。之前按 B,G,R 是错的；`sRGB_standard` 白端真实为
R=1023/G=967/B=931。已修正仓库脚本并重新生成 CSV。

### 为什么 QDCM Feature8 不能单独用

该表在输入 50% 时输出约 70%（输入 gamma≈1.4），直接喂给 mainline GC
会**抬高中间调/发灰**。Android 的 QDCM 还含 IGC/3D gamut 等
FeatureType 3/4/7/14；只取 Feature8 不能复现完整校准。这条路线停止，
不再盲试。

详细分析见
[`../display-calibration/docs/06-negative-results-2026-12-25.md`](../display-calibration/docs/06-negative-results-2026-12-25.md)。

### 自我测量尝试

- ALS 对全白/黑 tty2 无反应（446.6 / 448.0 / 446.4 lx）。
- 电池电流：白/黑屏差可达百 mA，但受充电切换/CPU 负载影响，`charge_now`
  只有 1 mAh 量化，不能当可靠光度计。
- 用户手机照片可做相对/均值参考（#116 的照片），但不是校准仪器。
- **没有把任何失败版本留在设备上**；最终 #106、dpu=0、DPMS On。

## 4. USB-C DP：硬件可行，软件还在路上

### 硬件确认支持

- Lenovo Tab P11 Pro（同平台）PSREF 写明 USB-C 3.2 Gen 1 支持
  **DisplayPort 1.4**；Lenovo 知识库与同机型社区实测也有 Type-C 转
  HDMI/DP 投屏。
- vendor DTB：`nb7vpq904m@19`（onsemi redriver，USB SS/DP lane 切换）
  + `fsa4480@43`（SBU/AUX 开关）；主板确为 DP 做了硬件。

### 本次重测 #108

重新刷入先前保存的 `boot-108-dp-redriver2.img`（md5
`aeeaf8c484474fb760a1fc648e9c6e54`：开启 `CONFIG_TYPEC_MUX_NB7VPQ904M`、
加 NB7 节点和标准 connector graph、FSA4480 补 mode-switch/orientation-switch/port）。

- #108 正常启动、`dpu error=0`，`/sys/class/typec` 为空（FSA4480 仍 probe
  失败：`fsa4480 15-0043: error -ENODEV: FSA4480 not found`）。
- 手动 `echo 15-0043 > /sys/bus/i2c/drivers/fsa4480/bind` →
  `typec/port0` 与 `port0-partner` 出现；`data_role=host [device]`、
  `power_role=source [sink]`、orientation=reverse、typec revision 1.2。
- 绑定 FSA 时仍触发 **6 条 DPU 错误**（`enc32 intf1 disable autorefresh
  failed` / frame done timeout），随后不再增长；DP-1 仍 disconnected/disabled。
- 当前接的 partner `supports_usb_power_delivery=no`、`type=not_dfp`，
  不是 DP sink；**没有外接 DP 显示器/扩展坞，无法做真正的 alt mode/
  link training 验证**。
- 已再次回滚到 #106。

### 还缺什么

1. 接一个真实的 USB-C → HDMI/DP 显示器/扩展坞（确认对端支持 PD + DP alt mode）；
2. 解决 FSA4480 开机 probe 时序（driver 无 regulator，probe 立即读 ID；
   可做 delayed rebind systemd service 或驱动内延时重试）；
3. 查清绑定 FSA 时 6 条 DPU 错误的因果（HPD/aux-bridge 事件？）；
4. 再接 sink 验证 DP altmode 与 DP-1 link training/出图。

在这些完成前，USB-C DP 的状态是：**硬件支持已确认；软件部分进入
Typec 层，但外接输出尚未打通/未验证。**

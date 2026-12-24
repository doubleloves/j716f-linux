# Lenovo TB-J716F / EDO RM69380 — display calibration research

**Status: research result, no confirmed visual improvement.**

目标是给 Lenovo 小新 Pad Pro 2021（TB-J716F，SM8250，EDO RM69380 AMOLED，
2560×1600 90 Hz 双 DSI command mode）做一次比“调亮度下限”更深入的软件校准，
处理用户反馈的**发黄、发灰、对比度不足、低亮度抹布屏**。

> **结论先行**：从原厂 Android vendor 分区找到了真实的
> `qdcm_calib_data_rm69380_amoled_wqxga_cmd_mode_dsi_edo_panel.xml`
> （3,799,059 字节），确认其中是 1024-point、每通道 10-bit 的 GC/gamma
> LUT。我们做了 3 个内核候选（#113/#114/#115）和一次 Mutter
> `SetCrtcGamma` 用户态测试。参数写入和回读都成功，**连“红色通道减半”
> 这种必然看得出的强变换都没有改变屏幕实际输出**。因此不能声称“校准
> 生效”，也不能把这份 LUT 当成已验证的显示方案。实验已回滚，设备当前
> 运行稳定的 #106。

English abstract: The stock RM69380 QDCM calibration file was recovered and
parsed. Two mainline-DPU routes (corrected PCC v4, GC + QDCM LUT) and one
userspace route (Mutter `SetCrtcGamma`) were exercised. All paths showed
successful writes/readbacks, but a decisive red-channel-halving test produced
no visible change on the display. No effective display calibration could be
confirmed. Only readback/state evidence exists; photometric evidence does not.

## 设备与基线

| 项 | 值 |
|---|---|
| 设备 | Lenovo TB-J716F（Lenovo Xiaoxin Pad Pro 2021） |
| SoC | Qualcomm SM8250 |
| 面板 | EDO AMOLED，2560×1600，90 Hz，双 DSI command mode |
| 面板驱动 IC | Raydium RM69380 |
| Linux | 6.15.11-j716f，**#106**（实验结束后已回滚） |
| 系统 | Ubuntu 26.04.1 LTS，GNOME Shell 50.1，Wayland / Mutter |
| 颜色相关 | colord 1.4.8、`gsd-color` 运行中，Mutter 有 `SetCrtcGamma` |
| 稳定状态 | `dpu error=0`、`dpms=On`、GDM active、自动亮度/自动息屏 active |

## 已经确认的事实

1. **原厂 QDCM 找到了。** 它不在 online 的 Linux 根文件系统里；从本机保存的
   ZUI `vendor_a.img` 的 `/etc/`（Android 中即 `/vendor/etc/`）提取得到，
   大小 3,799,059 字节，SHA-256
   `2f906a999cf374310328ec197b1668f2c8428783957d03664ba163103662238a`。
2. **QDCM 里确实有可解析的 LUT。** FeatureType 8 是 12,300 字节：
   3-word 头 + 3×1024 个 10-bit 单调表。`sRGB_standard` 的端点按 B/G/R
   顺序为 1023/967/931（≈1.0/0.945/0.910）；详细结构见
   [`docs/01-recovered-qdcm.md`](docs/01-recovered-qdcm.md)。
3. **内核侧的写入确有执行，回读也非零。** Candidate #113 修复了 SM8250
   PCC v4 的 3 平面写入并在 dmesg 里打印了写入；#114 又启用了 CTL 的
   DSPP sub-block flush；#115 启用 GC 后回读 `GC_EN=1`、`c0[0]=0x250000`，
   后者与从 QDCM 生成的 LUT 头两项（G: 0,37）吻合。
4. **用户态 `SetCrtcGamma` 也改变了 Mutter 的状态。** 写入 QDCM 后
   `GetCrtcGamma` 三通道末端回读为 59641/61948/65535；将红色减半后变成
   29820/61948/65535。
5. **但屏幕实际输出没有可确认的变化。** 上述 #113/#114/#115 三次启动，
   以及在 GDM greeter 上通过 Mutter 设 LUT、再做“红色减半”的强测试，观察者
   均报告屏幕基本/完全不变（原文见日志）。因此“参数改了”不等于“生效了”。

**没有**拿到的东西：屏幕发出的光的光度/色度测量（无分光色度计），因此
不能给出 ΔE、亮度、gamma 或白点测量结果。

## 目录

| 路径 | 内容 |
|---|---|
| [`docs/01-recovered-qdcm.md`](docs/01-recovered-qdcm.md) | 原厂 QDCM 的提取、结构、模式与 FeatureType 8 数据布局 |
| [`docs/02-kernel-experiments.md`](docs/02-kernel-experiments.md) | #113/#114/#115 内核候选具体改了什么、日志和结果 |
| [`docs/03-mutter-vcgt-test.md`](docs/03-mutter-vcgt-test.md) | Mutter `SetCrtcGamma` 用户态测试与红色减半决定性测试 |
| [`docs/04-next-steps.md`](docs/04-next-steps.md) | 根因假设、后续取证方法、专业测量方案 |
| [`docs/05-reproduce.md`](docs/05-reproduce.md) | 复现步骤与命令 |
| [`patches/`](patches/) | 3 个候选改动的 diff（#106 基线 → #113/#114/#115） |
| [`scripts/`](scripts/) | QDCM 解析、头文件生成、Mutter LUT 测试脚本 |
| [`data/`](data/) | QDCM 模式摘要、白点端点、归一化后的 1024 点 sRGB_standard LUT CSV |
| [`logs/`](logs/) | 裁剪后的实验日志与观察记录 |

原始 vendor QDCM XML 含 Qualcomm/厂商版权声明，**不纳入本仓库**。脚本需要
用户从自己设备的固件/分区中提供该文件；`data/` 只保留从数值中导出的摘要和
一张 CSV。

## 可直接复现的几个检查

从自己的 `vendor_a.img` 提取（只读，`debugfs`）：

```bash
debugfs -R "ls -p /etc" vendor_a.img | grep rm69380
debugfs -R "dump /etc/qdcm_calib_data_rm69380_amoled_wqxga_cmd_mode_dsi_edo_panel.xml /tmp/qdcm_rm69380.xml" vendor_a.img
sha256sum /tmp/qdcm_rm69380.xml
```

解析模式和 LUT 端点：

```bash
python3 scripts/qdcm-summary.py /tmp/qdcm_rm69380.xml
python3 scripts/qdcm-white-point.py /tmp/qdcm_rm69380.xml
```

生成 GC 头文件或 CSV：

```bash
python3 scripts/qdcm-to-gc-header.py /tmp/qdcm_rm69380.xml sRGB_standard out.h
python3 scripts/qdcm-dump-csv.py /tmp/qdcm_rm69380.xml sRGB_standard out.csv
```

`SetCrtcGamma` 测试需要当前图形会话的 D-Bus 环境，并会临时改变屏幕 gamma；
详见 `docs/03-mutter-vcgt-test.md`。这些脚本是**研究/验证工具**，不是
已验证的自动校准方案。

## 不建议做什么

- **不要把“寄存器回读非零”当成校准生效的证明。** 在本机的这次实验里，
  PCC/GC 的软件状态变了、屏幕却没有响应。
- 不要把它当成可发布的色彩配置文件或“已修复抹布屏”。抹布是空间不均匀，
  全局 1D LUT 原理上也不能消除；LUT 最多只处理白点、gamma 和对比度。
- 不要在未恢复原状前就把 #113–#115 的 boot image 留在 `boot_a`。实验结束
  已写回 #106 并确认 `dpu error=0`。
- 不要在没有测量仪器的情况下宣称“专业校准完成”。本仓库记录的是一个专业
  的**排查过程**和负结果，而不是完成的校准。

## 后续真正可行的方向

详见 [`docs/04-next-steps.md`](docs/04-next-steps.md)。简短版：

1. 用分光色度计（ArgyllCMS/DisplayCAL + i1Display 等）建立基线，否则无法分辨
   轻微色差和“没有效果”。
2. 对 SM8250 DPU 6.0 的 DSPP 做真正的通路确认：查 `DSPP_TOP`、reg-DMA、
   实际 active path；当前证据显示即便 GC/PCC 写入成功也到不了像素。
3. 找到 RM69380 面板级 gamma/DBV 寄存器命令（需要厂商资料或从 vendor 内核
   二进制/驱动反推），它是另一条可能的路线，但不要盲发未知 DSI 命令。
4. Android 的 QDCM 还含 FeatureType 3/4/7/14（可能是 gamut/IGC/其他校准），
   本次只碰了 FeatureType 8；完整 QDCM 需要的硬件能力也尚未在 mainline 暴露。

## License

本仓库自己的脚本、文档、patch 采用 MIT License（见 `LICENSE`）。
Qualcomm/厂商原始 QDCM 文件不随仓库分发；CSV 是从中计算得到的数值派生结果，
请在再分发前自行确认法律与授权。

# 原厂 QDCM：找回、结构和初步解释

## 1. 来源与提取

本地保存的一个 ZUI 官方固件 `vendor_a.img`（ext4）里带有一个完整的
RM69380 QDCM 校准文件：

```
/etc/qdcm_calib_data_rm69380_amoled_wqxga_cmd_mode_dsi_edo_panel.xml
```

在 Android 语境中 `/etc` 对应 `/vendor/etc`。只读列出/导出：

```bash
debugfs -R "ls -p /etc" vendor_a.img | grep rm69380
# inode 849, size 3799059
debugfs -R "dump /etc/qdcm_calib_data_rm69380_amoled_wqxga_cmd_mode_dsi_edo_panel.xml /tmp/qdcm_rm69380.xml" vendor_a.img
sha256sum /tmp/qdcm_rm69380.xml
```

结果：

| 项 | 值 |
|---|---|
| 文件名 | `qdcm_calib_data_rm69380_amoled_wqxga_cmd_mode_dsi_edo_panel.xml` |
| 大小 | 3,799,059 字节 |
| SHA-256 | `2f906a999cf374310328ec197b1668f2c8428783957d03664ba163103662238a` |
| 文件头 | 2015 Qualcomm "Proprietary and Confidential" |

原 XML 不提交到本仓库。`scripts/qdcm-*.py` 只接受用户自己提供的路径。
`data/rm69380_srgb_standard_gc_1024.csv` 是其中一张表的数值派生结果。

## 2. 模式与 Feature

`Disp_Modes` 有 10 个模式。模式名与标称属性：

| ModeID | Name | Gamut | PictureQuality |
|---:|---|---|---|
| 0 | native_vivid | native | standard |
| 13 | sRGB_standard | srgb | standard |
| 15 | sRGB_vivid | srgb | vivid |
| 16 | sRGB_natural | srgb | natural |
| 9 | P3_standard | dcip3 | standard |
| 11 | P3_vivid | dcip3 | vivid |
| 12 | p3_natural | dcip3 | natural |
| 1 | HDR_standard | dcip3 | standard |
| 2 | HDR_vivid | dcip3 | vivid |
| 3 | HDR_natural | dcip3 | natural |

每个模式有 14/15 个 `Feature`。出现的 FeatureType 有 2、3、4、7、8、14、
20、22、23。关键规律（`scripts/qdcm-summary.py`）：

- `native_vivid` / `sRGB_vivid` / `P3_vivid` / `HDR_vivid` 只启用
  FeatureType 14；其它都是 Disable=true。
- `sRGB_standard`、`sRGB_natural`、`P3_standard`、`p3_natural` 和 HDR 的
  standard/natural 模式启用了 3、4、7、8、14。
- FeatureType 7 和 8 都是 12,300 字节。
- 我们只对 FeatureType 8 做了解析/应用；对 3、4、7、14 等没有可靠语义，
  没有应用。

这个结构说明：**Android 的 QDCM 远不只是一条 gamma 表**。只把
FeatureType 8 写到 mainline 的 GC，最多是在复刻完整校准链中的一段。

## 3. FeatureType 8：1024 点 GC LUT

### 数据布局

12,300 字节 = 3 个 uint32 头 + 3072 个 uint32。按小端解析：

```
header = [0, 1024, 6]
block0 = vals[3:1027]      # 1024 x 10-bit
block1 = vals[1027:2051]   # 1024 x 10-bit
block2 = vals[2051:3075]   # 1024 x 10-bit
```

三个 block 都是单调升（`scripts/qdcm-gamma-runs.py`），值在 0..1023。
块顺序的判定：

- `sRGB_standard` 的末项（白端）分别是 1023、967、931。
- 面板已知是暖白点，校正要把 R/G 压得比 B 多；因此把
  **block0→B、block1→G、block2→R** 是最一致的解释。
- 这个解释也刚好得到 R/G/B = 0.910 / 0.945 / 1.000。

这是基于端点关系的推断，不是 Qualcomm 文档给出的顺序。`sRGB_natural`
对应端点为 1023/967/935，R 略高。

`scripts/qdcm-to-gc-header.py` 按 R/G/B 通道导出 1024 个 u16，供 mainline
`dpu_hw_gc_lut` 使用；`scripts/qdcm-dump-csv.py` 导出 CSV。

### 白端数据（归一化到 1023）

| 模式 | B | G | R |
|---|---:|---:|---:|
| sRGB_standard / P3_standard | 1.000 | 0.945 | 0.910 |
| sRGB_natural / p3_natural / HDR | 1.000 | 0.945 | 0.914 |
| native_vivid / sRGB_vivid / P3_vivid / HDR_vivid | FeatureType 8 被禁用 | | |

早期笔记里引用过一组“QDCM 白点增益 R=943/1023≈0.922、G=981/1023≈0.959、
B=1.0”。**本 XML 的 sRGB_standard FeatureType 8 端点并不等于这组数**；
不要用那组旧数当这个模式的精确 LUT。但方向和量级一致：暖白点需要把
R/G 压向 B。

### FeatureType 7（未解决）

它也是 12,300 字节，但按三种常见 1024-entry 布局试解析都不能单调。它是
另一个校准块（可能是 IGC/色调映射/其他），语义未知；本仓库没有把它送给
硬件。不要把其数据当成第二张 gamma 表使用。

## 4. 不能从 QDCM 推出什么

- 没有光度计，无法知道这些表的实际光学结果、误差或是否仍与面板老化匹配。
- QDCM 是 Android + downstream SDE 的校准数据，未必能直接套到 mainline
  DPU 6.0 的寄存器/管线。
- FeatureType 8 是 1D LUT，不会修复局部抹布/条纹；它主要能改变 gamma、
  对比度与色彩平衡（白点）。
- `native_vivid` 模式里 FeatureType 8 是关的。即使“完整移植 QDCM”，也
  得先明确 Android 实际用哪个 mode。

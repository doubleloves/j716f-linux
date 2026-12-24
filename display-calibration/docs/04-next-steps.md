# 根因假设、下一步与测量方案

## 结论边界

本仓库可以证明：QDCM 找到了，数据读出来了，内核/Mutter 的软件状态改到了
预期的数值。它**不能**证明显示屏的光学输出发生了变化；恰恰相反，红色
减半的强测试没有可见变化。当前首要任务不是继续猜 LUT，而是找到“为什么
DSPP/GC 状态改了、像素没变”。

## 之前已经排除/尝试过的路线

（本地 2026-11 的旧实验，仅作背景）

- DPU DSPP PCC（sdm845/PCC v4 布局）、GC/GAMMA_LUT：写入后无可观测变化；
  部分配置曾伴随撕裂。
- GNOME Night Light：依赖 DRM CTM，同样没有可见效果。
- colord/ICC、GNOME Color panel：当时判断无 EDID 而不可用；本次发现
  GNOME 50 下 colord 确实建了 `xrandr-DSI-1` 并分配了 AdobeRGB1998 profile，
  这个旧结论需要重新核对。
- 直接读 DSPP 寄存器曾导致 panic；本次 #115 在 GC 之后能读到 `GC_EN=1` 和
  非零 LUT 数据，因此“读寄存器就 panic”也不是一个可以泛化到所有寄存器/
  所有阶段的结论。
- 以上均没有用色度计做过定量测量。

## 最可能的根因假设

1. **DSPP 块不在实际输出路径里**（或不在活跃 mixer 的 pipeline 中）。
   写入/回读正常但最终像素不变，最直接的解释。
   - 已验证的：`_dpu_crtc_setup_cp_blocks()` 在启动时对 DSPP1/2 执行了
     `setup_pcc`，GC 回读非零；`dpu error=0`。
   - 没验证的：这些 DSPP 是否真的被 LM 读入、是否需要 `DSPP_TOP` /
     `top` 的额外链路使能，是否有 mainline 漏掉的电源/时钟/路由。
2. **SM8250 的 DSPP 需要 downstream 的 reg-DMA v1 引擎**。
   Qualcomm 下游代码在可用时优先使用
   `reg_dmav1_setup_dspp_pccv4/gcv18`，AHB 直写只是回退路径。上游
   mainline 没有实现这条 reg-DMA。可能存在“AHB 能改寄存器，但不触发
   LUT 生效/没有对应的 sub-block 更新”的情况。
3. **DPU 6.0 的 mainline 颜色管线不完整。** 社区资料（[Nova-Deck #106](https://github.com/Nova-Deck/os-build/issues/106)）提到 SM8250 的 DPU 6.0
   没有 DPU 9.0+ 那套 LUTDMA/output LUT 通路；`IGC`、3D gamut 没有在
   mainline catalog 中暴露（本机 `DPU_DSPP` features 只有 PCC/GC 位）。
   QDCM 的完整模式还包含 FeatureType 3、4、7、14，缺的不只是 GC。
4. **Mutter/GNOME 50 的 `SetCrtcGamma` 兼容路径已变化。**
   方法仍可调用且可回读，但强变换没有可见效果；可能在 GNOME 50 中它只
   被保存、不再实际作用到 KMS，或者被新的 color pipeline 覆盖。
5. **面板级参数。** RM69380 可能有独立的 gamma/DBV/亮度补偿寄存器；当前
   面板驱动只发了初始化序列和 DCS 亮度（0x51）。这一路线需要面板命令集/
   厂商资料，不能盲写。

以上假设互不排斥；现有证据不足以区分 1、2、4。

## 下一步（按信息量排序）

### A. 先把“实际生效”做成可测量的

1. 准备一台可用的显示色度计/分光辐射计（例如 i1Display 系列、Spyder 或
   更高预算的色度计），配合 ArgyllCMS/DisplayCAL。
2. 测一个明确的基线（见下节），不要只靠人眼。
3. 再跑一个**极端测试**（例如 red 通道 ×0.5），必须能在仪器上看到坐标/
   亮度变化；否则任何“校准”都不成立。

### B. 确认 DSPP 实际链路

- 对照 downstream kona 的 `sde_hw_catalog`、`sde_hw_dspp.c`、
  `sde_hw_reg_dma_v1_color_proc.c`：
  - SM8250 实际的 `dspp_top` 基址/使能位；
  - PCC v4 三个 lane 的正式定义（本仓库的 3×3 线性项映射是根据源码推断的）；
  - GC 是否必须经 reg-DMA 才可生效；
  - DSPP 对应的 `LM`/`CTL`/`flush` 路由。
- 考虑在 #106 上用 `dpu_hw_ctl_setup_blendstage` 的同一份“active path”
  日志，把实际 `mixer/hw_dspp/ctlm` 的全部 ID 打出来，排除“写到了未被
  扫描出的 DSPP”。
- 尝试将 `DPU_DSPP_IGC` 或 `3D gamut` 等 catalog feature 补齐之前，先确认
  硬件是否有这些块；不要只按下游编译开关推断。

### C. 继续找厂家校准资料

- Android 的 `vendor` 里还有 FeatureType 3/4/7/14；特别是 FeatureType 7
  (同 12,300 字节但布局不是 3×1024 单调) 需要正式定义。
- 从 Android vendor kernel/driver 找 RM69380 panel command set：
  是否有 gamma / DBV / ACL / demura 的命令。
- 任何新的 DSI 命令先在能回滚的 boot 候选上验证，并记录完整原厂命令流。
  不要盲发未知命令。

## 如果拿到色度计：最小测量协议

环境：暗室/遮光罩，面板预热 ≥20 分钟；固定刷新率、固定亮度档位。
每次测前清空自动亮度，记录 `backlight/brightness` 的 sysfs 数值。

1. **白点**：全屏 100% 白，在中心测 `x,y` / CCT / ΔE2000 到 D65。
2. **灰阶**：黑（0%）、2%、5%、10%、20%、30%、50%、70%、90%、100%；
   计算每档亮度、gamma（拟合 20–80%）和每档 ΔE2000（目标是 sRGB 或
   Display P3，取决于所选模式）。
3. **色彩**：R/G/B/青/品红/黄 100% 场；验色域覆盖与色彩误差。
4. **均匀性**：全屏 50% 灰/白，九点亮度与色坐标，报告最大/最小和
   ΔE；这一步才能量化“抹布”。
5. **低亮度**：背光 5%、10%、20%、30%、50%；对比度和灰阶误差；同时拍
   均匀场照片记录 mura（注意相机响应非线性）。
6. 记录基线（#106）和候选在同一亮度档下的原始读数，而非只看屏幕。

说明：全局面板 LUT 只能改变每通道的传递函数，**不会消除局部像素不均匀**；
“低亮度抹布屏”需靠面板算法的 demura/DBV 或硬件制造质量，不能承诺 LUT
可以修好。若“对比度”指的其实是灰阶/暗部，先把 gamma 和黑位测出来，
不要再靠 YUV/命名去猜。

## 一个更现实的验收顺序

1. 仪器能测到强变换（red-half）→ 通路成立；
2. 能测到 QDCM 的 LUT 改变白点和灰阶 → 校准数据生效；
3. 和白点/D65、sRGB gamma 目标比，再迭代生成匹配显示器的 LUT；
4. 最后才谈“该不该发布 profile”。

在这 1–3 完成之前，本仓库的结论保持为：**未生效，不回退到宣传或自动部署。**

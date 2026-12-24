# 内核候选 #113–#115：改了什么、看到什么

所有候选都以稳定 #106 的 DPU 源文件为基线（本地源码树在构建前已核对
`dpu_encoder.c` / `dpu_encoder_phys_cmd.c` 与 #106 快照一致）。每个候选
只用来做一次现场测试；没有发现可确认的视觉改变后，都已回滚。

| 候选 | 增量 | 镜像 SHA-256（前 16 位） | 启动结果 | 观察者看到的屏幕 |
|---|---|---|---|---|
| #113 | 修正 PCC v4 的 3 平面写入 | `6085468e6ed9fc37` | `dpu error=0`，GDM active | “颜色基本没变” |
| #114 | #113 + SM8250 CTL 的 DSPP sub-block flush | `18579655a5ad0107` | `dpu error=0`，GDM active | “颜色和之前一样，发黄发灰没变” |
| #115 | #114 + 启用 GC 并写入真实 QDCM sRGB_standard LUT | `dc6b16cdc0106eec` | `dpu error=0`，GDM active | “基本没变，仍然发黄发灰” |

这些是同一个观察者在 GDM greeter（深灰背景）上做的定性判断，**不是**
测色仪器结果；但是下面的红色减半测试把“可能太轻微”这个解释排除了。

## #113：修正 DSPP PCC v4

### 起始代码的两个问题

1. `_setup_dspp_ops()` 先检测 `pcc.version == 0x40000` 并设置
   `ops.setup_pcc = dpu_setup_dspp_pcc_v4`，紧接着一个无条件的
   `if (test_bit(DPU_DSPP_PCC, &features))` 又把它覆盖成 sdm845 的
   `dpu_setup_dspp_pcc`。`dpu_6_0_sm8250.h` 的 DSPP features 正是
   `DSPP_SC7180_MASK = BIT(DPU_DSPP_PCC)`，所以 v4 分支会被覆盖。
2. 旧 `dpu_setup_dspp_pcc_v4()` 按一遍 v4 定义头文件里的 11 个 offset，
   只用 `rr/gg/bb` 三个位置写了白点增益；这既没有写三个平面，也把
   “二次项”槽位当成了一阶增益。对照 downstream
   `sde_setup_dspp_pccv4()`（`sde_hw_color_proc_v4.c`）后可知，v4 的
   寄存器是 **三个 lane（base+0/+4/+8）**，每个 lane 的 11 类系数各占
   一个 u32；3×3 线性项在各 lane 的 `R/G/B_OFF` 里。

### 改法

- `_setup_dspp_ops()` 变成 `if (v4) ... else if (DPU_DSPP_PCC) ...`，
  让 v4 map 真正被调用。
- `dpu_setup_dspp_pcc_v4()` 对 i=0..2 以 `base + i*4` 为 lane 基址，
  将 `cfg->{r,g,b}.{r,g,b}` 写入对应的 3×3 线性项；把 C、
  RG/RB/GB/RGB、RR/GG/BB 都清 0；最后写 `PCC_EN`。
- 默认值仍是 #106 里留着的测试值 `R=0.80 / G=0.90 / B=1.00`
  （对应 `0x6666/0x7333/0x8000`）。这是一次**通路测试**，不是最终白点。

### 运行日志

```
J716F_PCC_V4: using v4 PCC register map for dspp1 ... dspp4
J716F_PCC_V4: wrote dspp1 base=0x1700 rg 0x6666/7333/8000
J716F_PCC_V4: wrote dspp2 base=0x1700 rg 0x6666/7333/8000
```

`dpu error=0`；但观察者报告颜色**基本没变**。

镜像：`boot-113-pccv4.img`，SHA-256
`6085468e6ed9fc37123bfc83356884e7ec490b8adf766f8c7b87ca2d1b843198`。
补丁：`patches/0001-dsp-pcc-v4-fix.patch`。

## #114：启用 DPU_CTL_DSPP_SUB_BLOCK_FLUSH

### 动机

SM8250 的 `sm8250_ctl[]` 只有 `BIT(DPU_CTL_ACTIVE_CFG)`。这样
`dpu_hw_ctl_update_pending_flush_dspp()` 会选 old whole-DSPP 函数；它只
设置 `pending_flush_mask` 的 DSPP0..3 位。ACTIVE_CFG 的
`dpu_hw_ctl_trigger_flush_v1()` 则看 `pending_dspp_flush_mask[]` 和
`BIT(DSPP_IDX)`，而这个数组只有 sub-block 版本会填。

### 改法

把 `catalog/dpu_6_0_sm8250.h` 的六个 `sm8250_ctl` 的 features 改成：

```c
.features = BIT(DPU_CTL_ACTIVE_CFG) |
            BIT(DPU_CTL_DSPP_SUB_BLOCK_FLUSH),
```

这样 PCC 的 flush 位是 sub-block `BIT(4)`（GC 为 `BIT(5)`），并设置总分
flush 的 `BIT(DSPP_IDX)`。

### 结果

`dpu error=0`，日志里仍有 `wrote dspp1/2 ...`；观察者报告
“颜色和之前一样，发黄发灰没变”。所以 **flush 不是唯一缺口**。

镜像：`boot-114-pccv4-subflush.img`，SHA-256
`18579655a5ad0107bfd293fd5f0ccc500f587b926ecbd53eaf8dfc3b1df3c2c9`。
补丁：`patches/0002-enable-dspp-sub-block-flush.patch`（相对于
#106，包含 #113 的改动）。

## #115：启用 GC，并送入真实 QDCM 的 sRGB_standard LUT

### 改法

- 保留 #113/#114。
- 用 `scripts/qdcm-to-gc-header.py` 把 QDCM FeatureType 8 的
  sRGB_standard 1024-point 表变成三张 `u16[1024]` 数组
  （R/G/B）。
- 替换 `dpu_crtc.c` 里的 `j716f_gc_r/g/b` 默认映射，全部指向 QDCM 表。
- 把 `if (0 && dspp->ops.setup_gc)` 的 `0 &&` 去掉，让 GC 的默认配置在
  每次 modeset/color_mgmt_changed 时下发。
- mainline `_dpu_crtc_get_default_gc_lut()` 打包数组的映射是
  `c0=G, c1=B, c2=R`；这一点沿用原代码，没有改。

### 运行日志

GC 路径的 `pr_info` 仍在 `dpu_setup_dspp_gc()` 中。启动时可见：

```
J716F-GCREAD: base=0x17c0 wrote=0x1 read=0x1 c0[0]=0x250000 c2[511]=0x240000
```

（这里的 `c2[511]` 是旧日志标签；代码实际读的是 `base + GC_C2_OFF` 的
第 0 个 u32。`0x250000` = G 表前两项 0,37 打包；`0x240000` = R 表前两项
0,36 打包。第一次写时还看到过 boot 阶段的其他值，说明该状态会被不同
commit 覆盖，需以最终状态为准。）

这至少证明 GC_LUT 值确实写进去了，且 `GC_EN` 读回 1。可是观察者仍报告
**“基本没变，仍然发黄发灰”**。

镜像：`boot-115-qdcm-gc.img`，SHA-256
`dc6b16cdc0106eec9947bebe7b27354bbe72aec4daac893d8750b17d600e4ec3`。
补丁：`patches/0003-enable-qdcm-gc.patch`。

## 回滚

上述实验后，boot_a 写回 `boot-106-goodix-wakeonly.img`（md5
`db50df72e787c707034ee3c230cf3ebc`），重启确认：

```
#106 SMP ...
dpu error=0; dpms=On; GDM active;
j716f-autobrightness / j716f-auto-blank / j716f-pwrkey active
```

## 解释与边界

- 这三个内核候选都只改变了显示颜色相关的寄存器/状态；`dpu error` 保持 0，
  没有引入 DPU timeout 或 GDM 失败。
- 所有日志都能证明“CPU 调用了写寄存器的函数”，最多证明“寄存器能读回”。
  它们不能证明硬件把 DSPP 输出接入了实际像素通路；**#115 后的红色减半
  测试证明实际输出没有随软件 gamma 状态变化**（见
  `docs/03-mutter-vcgt-test.md`）。
- #115 是组合改动（v4 + subblock flush + GC），没有单独验证“GC 在不改
  subblock 时是否有反应”。但就算 GC 的部分可能生效，也没有观察到任何
  视觉变化，因此不能拿它作为校准方案。

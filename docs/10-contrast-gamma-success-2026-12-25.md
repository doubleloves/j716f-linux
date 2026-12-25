# 显示对比度改善：中性 GC gamma 1.3（#119/#120，2026-12-25）

这是 12-25 的第二个显示候选方向，**用户确认有效**；设备当前运行 **#120**。

## 结果（用户实际观察）

- **#119**：中性 GC 曲线 gamma **1.2**（50% 输入 → 43.6%）。
  用户回答：**“更好，没那么灰了。”**
- **#120**：把同一条曲线加重到 gamma **1.3**（50% 输入 → 40.7%）。
  用户回答：**“更好，就选这个 1.3。”**

所以保留 #120 作为新的对比度基线（不自动回滚 #106）。

## 做了什么

1. 沿用 #116 之后正确的 **整 DSPP flush**（不用 #114 的 DPU 7.x+
   sub-block flush）。
2. 不再直接使用 QDCM FeatureType 8。改用一条自编的、三通道相同的
   1024 点 10-bit GC LUT：

   ```text
   out[i] = round(1023 * (i / 1023) ^ 1.3)   i = 0..1023
   ```

   - 白点不变：LUT[0]=0，LUT[1023]=1023，R=G=B；
   - 中间调轻微压暗：LUT[256]=169（16.5%），LUT[512]=416（40.7%）；
   - 与 QDCM 的“抬亮中灰 → 更灰”方向相反。
3. `_dpu_crtc_get_default_pcc_cfg()` 的 R/G/B 线性增益从旧的测试值
   `0.8/0.9/1.0` 改回 **identity**（1/1/1）。
4. 强制采用这条默认 GC（此前 Mutter 的 `state->gamma_lut` 存在时会覆盖
   QDCM 默认；#118 的 `if (true)` 改动延续到 #119/#120）。
5. `dpu_hw_dspp.c` 的 SM8250 PCC v4 修正、whole-DSPP flush 与其余
   前序改动的完整 diff 见：
   [display-calibration/patches/0004-contrast-gamma-1.3-120.patch](../display-calibration/patches/0004-contrast-gamma-1.3-120.patch)
   （含新文件 `j716f_qdcm_gc_lut.h` 的 1024 点数据）。

## 候选与校验

| 候选 | 内容 | 结果 |
|---|---|---|
| #119 | gamma 1.2 中性 GC | 用户：更好，没那么灰了 |
| #120 | gamma 1.3 中性 GC | **用户：更好，就选这个 1.3** |

- #120 启动日志：`Linux version 6.15.11-j716f ... #120 SMP Fri Dec 25
  12:04:59 CST 2026`；`dpu error=0`；`active=tty1`；自动亮度服务 active。
- #120 boot image md5：`5379f6dc162c28fc3c8381e9126acf3f`
  （`boot-120-contrast13.img`）。
- #119 保留为回退：`eef474224389776c1e0aa16257b06020`
  （`boot-119-contrast12.img`）。
- 旧稳定基线 #106：`db50df72e787c707034ee3c230cf3ebc`。

## 没有解决的问题

- **低亮度抹布屏**仍在；gamma 1.3 只改善整体对比度/发灰，不会消除
  面板空间不均匀。
- **偏黄**没有被单独测量/修正：这条 LUT 是三通道相同的，白点不动；
  若之后用户觉得仍黄，可在 GC 上叠加轻微 R/G 增益或另试白点。
- 色彩改善的“自证”目前来自用户对 #119/#120 的对比反馈，仍没有
  色度计/光度测量。DRM CRC（LM，DSPP 之前）不能反映 GC 后的效果。

## 与之前失败路线的关系

- #113–#118 的结论仍是负结果：
  - SM8250 没有 DPU 7.x 的 DSPP sub-block flush；#114/#115 无效。
  - QDCM Feature8 单独当 GC 会抬亮中灰（指数约 1.4），用户评价更差。
  - colord 默认 ICC 改为 sRGB：用户“整体变化不大”；随后用 DRM CRC
    比较 sRGB↔AdobeRGB 切换（先空/回 VT 强制重绘）CRC 不变，说明
    该 ICC 没有进入 LM 之前的像素通路。
- #119/#120 首次得到用户的正面确认；它和 QDCM 无关，是一条中性的
  对比度 gamma。

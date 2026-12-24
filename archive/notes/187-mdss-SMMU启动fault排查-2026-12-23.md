# mdss 启动 SMMU context fault 排查（2026-12-23）

## 现象

每次启动约 13.05 秒出现 10 条：

```
arm-smmu 15000000.iommu: Unhandled context fault: fsr=0x402,
  iova=0x9c000100, fsynr=0x6d0021, cbfrsynra=0xc20, cb=13
```

解析这一组 10 条（#106 当前启动）：

- cb=13（mdss 的 IOMMU group 13）
- SID 0xc20 ×6、0x820 ×4
- fsr=0x402（Format=2 TF），fsynr=0x6d0021（S1CBNDX=109 PNU PLVL=1）
- IOVA 范围 **0x9c000100 .. 0x9c0b7b00**（跨度 0xb7a00），全在同一段
- 时间全在 13.0528–13.0532 左右，之后没有新的 SMMU fault

## 地址归属

`/sys/firmware/devicetree/base/chosen/framebuffer@9c000000` 存在；
启动日志：

```
OF: reserved mem: 0x9c000000..0x9e2fffff (35840 KiB) nomap non-reusable memory@9c000000
[drm] Initialized simpledrm 1.0.0 for 9c000000.framebuffer on minor 0
simple-framebuffer 9c000000.framebuffer: [drm] fb0: simpledrmdrmfb frame buffer device
```

所以这 10 个 IOVA **全部落在 bootloader 留给 simpledrm 的启动 framebuffer
区间内**。

## 时间顺序

1. 0.16s：simpledrm 用 chosen frame buffer 显示启动画面；
2. 12.87s：MSM DRM 绑定、fbcon 第一次 modeset；这时的旧栈显示
   `dsi_link_clk_set_rate_6g → msm_dsi_host_power_on → dsi_mgr_bridge_pre_enable`
   和一个已知的 `update_config` (Rcg without update) 警告；
3. 13.0528–13.0532s：10 条 SMMU fault，iova 正在 simpledrm framebuffer 内；
4. 13.136s：`Console: switching to colour frame buffer device 320x100`；
   13.28s：`msm_dpu … fb0: msmdrmfb frame buffer device`；
5. 之后 0 条 SMMU fault；#106 的 `[dpu error]` 计数也是 0。

## 结论

这是 **simpledrm → msmdrm 交接期间，显示扫描仍在读旧启动 framebuffer（0x9c…）
而 SMMU 已改用翻译域**产生的瞬时 fault；不是内存压力、崩溃或运行期
显示问题的来源。全部 10 个地址都在旧 framebuffer 保留区内，fail 一次
就停。**判定为无害，不需要改内核。**

若以后追求 0 告警，需要在 MDSS 绑定期间临时保留旧 framebuffer 的 IOMMU
映射/identity domain；风险大于收益，暂不做。

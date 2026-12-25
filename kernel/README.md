# kernel/ — #106 内核补丁与配置

基线：mainline Linux **6.15.11** + J716F 既有本地修改，最终版本
`6.15.11-j716f #106`
（`SMP Wed Dec 23 16:01:02 CST 2026`）。

## 内容

```
kernel/
├── patches/
│   ├── README.md                原始 #106 系列说明（build/hash/重放验证）
│   ├── series                   0001..0006
│   ├── 0001..0006-*.patch       2026-12-23 的 6 个提交
│   └── 0000-all-j716f-changes.patch   早期整理的全量 diff（注意下文）
└── config/config-106            正式使用的 #106 配置
                                 sha256 4aa12093476ce21439e97686fcb7ca26bf3999a62ee3cd37a2300627d3ac743a
```

## 重要：两种补丁不是同一基线

1. **0000 全量 diff**：这是 2026-11-30 前后整理的一份 `diff -u`
   快照（基线 `/opt/j716f/linux-6.15.11` → 当时的构建树
   `/opt/kbuild-clean`），曾用于把早期的 11 月改动整体带过来。
   它不是 git 提交格式，路径是旧绝对路径，且可能包含开发过程中的
   调试/试验残留；**只作历史参考**。要重建 #106 请以 git 系列的
   6 个 patch 和（如可得的）`j716f-95-base` 快照为准。
2. **0001–0006 git 系列**：从 `j716f-95-base` 到 `j716f-106` 的
   六个提交，**不能**直接 `git am` 到 pristine 6.15.11，因为基线本身
   已包含大量 J716F 补丁（见 `patches/README.md`）。

更早的 J716F bring-up 补丁（2026-11）不在本仓库的补丁文件中；本仓库的
基线是已经能启动的 J716F 树。如果你从 pristine 6.15.11 开始，
需要先找 sm8250-mainline / 你自己的早期 bring-up 补丁。

## #106 的主要改动

以 `patches/README.md` 为准，6 个提交包括：

- ARM64 Cortex-A77 TLBI erratum 4118414（repeat-TLBI workaround）；
- 12-23 累计板级 DTS：传感器、摄像头、显示、4MB no-map 等；
- `socinfo` 暴露 hw_platform / platform_subtype / subtype_id / version；
- Goodix 触摸屏：suspend 恢复 upstream + resume wake-only；
- 4MB 空洞归属注释（vendor removed_region@80b00000 尾部）。

更早的 #95 基线（未拆成主题提交）还包含：

- DPU 双 DSI split-flush 修复；
- DPU/DSI 双链路 PLL、rm69380 面板；
- RPMh 超时/refcount、WFI/idle、TLBI；
- ath11k、venus GDSC、音频 ES7210、摄像头、USB Type-C 等大量驱动/DTS 修改。

完整列表见 `patches/0000-all-j716f-changes.patch`（约 85 KB）。

## 构建

```bash
cp kernel/config/config-106 .config
make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- olddefconfig
make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=-j716f \
     KBUILD_BUILD_VERSION=106 -j8 Image qcom/sm8250-lenovo-j716f.dtb
make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=-j716f \
     KBUILD_BUILD_VERSION=106 -j8 modules
```

参考工具链：`aarch64-linux-gnu-gcc (Ubuntu 13.3.0-6ubuntu2~24.04.2) 13.3.0`。
`socinfo.ko` 需要单独安装到设备模块目录；其余相关驱动为内建。

参考产物：`boot-106-goodix-wakeonly.img` md5
`db50df72e787c707034ee3c230cf3ebc`；config sha256
`4aa12093476ce21439e97686fcb7ca26bf3999a62ee3cd37a2300627d3ac743a`。

## 关于校准实验

`display-calibration/patches/` 里 0001–0003 是 2026-12-24 的 PCC/GC/QDCM
实验补丁（#113–#115），**均为负结果，未合入 #106**。
`0004-contrast-gamma-1.3-120.patch` 是 12-25 由用户确认有效的
**中性对比度 GC gamma 1.3**（#120，基于 #106 + whole-DSPP flush）。
`0005-contrast-1.3-cool-121.patch` 在此基础上加 R/G/B 增益 0.96/0.98/1.00
轻微降温，用户“就这样吧，定型吧，不要变动了”。当前设备运行 **#121**；
#106 是旧基线。这些还没有重新整理成 kernel/patches 的 git 系列。

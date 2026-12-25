# j716f-linux — Lenovo TB-J716F 的 Ubuntu 26.04 移植与日常可用化

Lenovo 小新 Pad Pro 2021（TB-J716F，SM8250，EDO RM69380 AMOLED）上把
mainline Linux 做到**可以当平板日常使用**的整套工程记录：
内核补丁、板级 DTS 改动、运行时脚本、systemd 服务、桌面/输入法设置、
逐步排查笔记，以及显示对比度校准的成功与失败研究。

> 语言：中文为主。这是一个个人研究项目，不是 Lenovo 官方支持。
> 刷机有变砖风险，请先读完 [docs/02-build-and-install.md](docs/02-build-and-install.md)。

## 一句话现状

**内核 6.15.11-j716f #121 + Ubuntu 26.04.1 LTS（GNOME 50 / Wayland）**。
（#106 是旧稳定基线；#120 增加用户确认有效的**中性对比度 GC 曲线**
gamma 1.3；#121 再叠加**轻微 R/G 降温**并定型。详见
[docs/10](docs/10-contrast-gamma-success-2026-12-25.md)。）
显示、触摸、键盘套、Wi‑Fi、蓝牙、音频、摄像头、传感器、GPU 硬解、
自动亮度、安全自动息屏、中文输入法、虚拟键盘自动开关都已落地。
电源键不再 suspend，而是走**安全 VT 黑屏**绕过已知的 DPU resume 根因。
USB-C DP、指纹、DPMS/suspend 根因、长时间空闲死机仍是已知未解项。

## 功能状态

| 子系统 | 状态 | 说明 |
|---|---|---|
| 显示输出 | ✅ | 2560×1600@90Hz，双 DSI command mode；split-flush 修复竖线/撕裂；正常运行时 DPU error=0 |
| 触摸 | ✅ | Goodix GT738x；偶发 checksum 丢帧（见已知问题） |
| 键盘套 / 合盖 | ✅ | i2c-HID `17EF:610B`，`j716f-lid` 检测合盖；按 by-path 切换 OSK |
| Wi‑Fi / 蓝牙 | ✅ | QCA6390 ath11k / hci_uart；省电关闭 + 看门狗自动恢复 |
| 音频 | ✅ | 4×CS35L41 扬声器、ES7210 麦克风；启动/恢复时 q6asm DSP 会刷错误日志（不影响录音） |
| 前后摄像头 | ✅ | libcamera / PipeWire；后置 13MP，前置；负载下 AE 收敛较慢 |
| 传感器（SLPI） | ✅ | 加速度、环境光、距离、磁场、旋转向量；`hexagonrpcd-sdsp` + libssc/ssccli |
| GPU / 视频硬解 | ✅ | Adreno 650；Venus VAAPI（Chromium 硬解），GDSC 固定开启避免扰动 DSI PLL |
| 自动亮度 | ✅ | SLPI 环境光 → DSI 背光；下限 55% + log10 曲线；可一键开关/手动滑块（docs/08） |
| 安全自动息屏 | ✅ | GNOME idle ≥300s → 切黑色 tty2；不触发 DPMS/suspend；电源键/解锁可恢复 |
| 中文输入法 | ✅ | IBus + ibus-libpinyin（`us` + `libpinyin` 输入源） |
| 虚拟键盘自动开关 | ✅ | 键盘套在→OSK 关；不在→OSK 开（GDM greeter 与用户会话全局 autostart） |
| 人脸解锁 | ⚠️ | OpenCV LBPH + PAM；照片可骗，仅便捷不是安全边界 |
| 电源键 | ✅（安全黑屏） | 短按安全黑屏/恢复；长按电源菜单。**不 suspend** |
| 电源档位 | ✅ | `j716f-power`；空载/满载实测数据见历史笔记 |
| USB-C DP 外接显示 | ⚠️ 实验 | 硬件确认支持 DP 1.4（NB7VPQ904M + FSA4480）；#108 能让 Type-C port0 起来，但触发 DPU 错误且缺 DP sink 验证，已回滚 #106 |
| 指纹 | ❌ | TEE/TA 依赖未解决；按指纹调试笔记暂缓 |
| suspend / DPMS off→on | ❌ 根因未修 | 命令模式 PP0 首个 done IRQ 会丢；靠安全黑屏绕过 |
| 长时间空闲死机 | ⚠️ 未复现 | 20:31 旧死机未定位；新方案已长时间（含 4h50m 黑屏）恢复成功 |
| 显示对比度校准 | ✅ | #120 中性 GC gamma 1.3（用户：更好，就选这个 1.3）；#121 加轻微 R/G 降温定型；低亮度抹布未解。QDCM 直套失败（负结果）见 `display-calibration/` |

## 仓库结构

```
j716f-linux/
├── README.md
├── docs/                    总览、构建安装、验证、已知问题
├── kernel/                  #106 内核补丁系列、config、pack-boot 工具
├── system/                  在 Ubuntu 上实际部署的服务、脚本、配置
├── display-calibration/     RM69380 显示深度校准（含 QDCM 负结果与 #120 对比度成功）
├── archive/notes/           130 篇按时间排序的历史排查笔记（已脱敏）
└── tools/                   pack-boot.py 等
```

## 快速导航

- 想了解全貌与状态机 → [docs/01-overview.md](docs/01-overview.md)
- 想在自己机器上复现 → [docs/02-build-and-install.md](docs/02-build-and-install.md)
- 想看我验证了什么 → [docs/03-validation.md](docs/03-validation.md)
- 想知道哪些还没好 → [docs/04-known-issues.md](docs/04-known-issues.md)
- 历史笔记怎么读 → [docs/05-notes-index.md](docs/05-notes-index.md)
- 12-25 二期记录：亮度/字体调整、显示校准失败、USB-C DP 复查 →
  [docs/07-second-phase-2026-12-25.md](docs/07-second-phase-2026-12-25.md)
- 自动亮度开关（GTK 面板 + CLI）→
  [docs/08-autobrightness-switch-2026-12-25.md](docs/08-autobrightness-switch-2026-12-25.md)
- colord 默认 ICC 由 AdobeRGB 改为 sRGB（实测无显著变化）→
  [docs/09-colord-profile-srgb-2026-12-25.md](docs/09-colord-profile-srgb-2026-12-25.md)
- **显示对比度+白点定型**：#119→#121 中性 GC gamma 1.3 + 轻微降温 →
  [docs/10-contrast-gamma-success-2026-12-25.md](docs/10-contrast-gamma-success-2026-12-25.md)
- 虚拟键盘修复：强制开关 + 顶栏键盘按钮（GDM 已验证）→
  [docs/11-osk-button-force-on-2026-12-25.md](docs/11-osk-button-force-on-2026-12-25.md)
- 中文输入法修复：fcitx 环境变量残留 → IBus/libpinyin 真正启用 →
  [docs/12-chinese-ime-fix-2026-12-25.md](docs/12-chinese-ime-fix-2026-12-25.md)
- 屏幕校准研究 → [display-calibration/README.md](display-calibration/README.md)
- 上传到 GitHub → [docs/06-publish.md](docs/06-publish.md)

## 快速安装（概览）

仓库内 `system/` 是**从实际运行的平板上抓取**的最终文件。不要直接 cp 覆盖
所有路径，先读 [system/README.md](system/README.md)。

```bash
# 1) 内核：在 Linux 6.15.11 源码上应用 #106 补丁系列并用 config-106 构建
#    （详见 kernel/README.md）
# 2) 打包 boot.img 并写入 boot_a（务必先备份）
# 3) 安装系统服务/脚本/配置（system/README.md）
# 4) 重启并跑验收（docs/03-validation.md）
```

**恢复**：本仓库不包含 boot 镜像/固件。请务必保留你设备原厂的
`boot_a`、`super`/`userdata` 镜像与 EDL/串口救援手段，见
[docs/02-build-and-install.md](docs/02-build-and-install.md)。

## 关键结论与“不要相信什么”

1. **电源键不是 suspend**：短按只是切到全黑 tty2，DSP 仍点着；功耗不会降到
   suspend 水平。这是为了避免 resume 时 DPU 丢完成中断导致撕裂。
2. **自动亮度只写 backlight sysfs**，不改变 DPMS/模式；曲线不是相机校准。
3. **显示“深度校准”没有成功**：原厂 QDCM 已找到并解析，但 #113/#114/#115
   与 Mutter `SetCrtcGamma` 均“参数变了、回读变了、屏幕不变”，连红色通道
   减半都看不出。请不要把这个仓库当作“屏幕已校准”方案。
4. **没有硬件分光/色度计测量**。任何 ΔE、CCT、gamma 数字都不能声称是实测。
5. 历史笔记是**当时**的结论，可能被后续更新推翻（例如 docs/193 之后
   20:31 又死机）。以 `docs/04-known-issues.md` 与最新笔记为准。

## 许可

本仓库自己的脚本、文档与辅助工具为 MIT（见 [LICENSE](LICENSE)）。
`kernel/patches/` 的 Linux 内核补丁按 GPL-2.0-only 授权；本仓库不包含
Linux 源码树。原厂 QDCM/firmware/镜像因版权与隐私原因不随仓库分发。

## 致谢与上游

J716F mainline 工作来自 sm8250-mainline 社区（David Wronek 等）：
内核 6.15.11、RM69380 面板驱动、SM8250 机器 DTS 等。本仓库是在这些
上游基础上针对“日常可用”的本地改动与经验汇总，不代表上游立场。

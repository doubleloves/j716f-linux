# 验证记录（做得成什么、证据在哪）

> 时间以设备/日志的本地时间为准。历史笔记存在 RTC 跳变（同一时刻可能
> 显示 1 月 / 12 月），顺序以 `uptime` 和 bootid 为准。

## 基线版本

- 内核：`6.15.11-j716f #106`
  `SMP Wed Dec 23 16:01:02 CST 2026`
- boot 镜像 md5：`db50df72e787c707034ee3c230cf3ebc`
- `/proc/config.gz` sha256：
  `4aa12093476ce21439e97686fcb7ca26bf3999a62ee3cd37a2300627d3ac743a`
- 用户态：Ubuntu 26.04.1 LTS，GNOME Shell 50.1，Wayland

## 1. 功能验收（2026-11-30，docs/174）

当时 26/26 项通过：显示、前后摄像头、麦克风、人脸解锁、合盖、电源键、
触屏、键盘套、Wi‑Fi、蓝牙、USB-C、11 个服务 active。

压力与稳定：

| 测试 | 时长 | 结果 |
|---|---|---|
| 8 线程 + dd + find 极限压测 | 25 分钟 | 0 锁死 / 0 AMC / 0 stall / 0 DPU |
| 负载 + 摄像头 + 浏览器混合压测 | 21 分钟 | 0 锁死 / 0 AMC / 0 stall / 0 DPU |
| 纯空闲 | 42 分钟 | 0 错误，31°C |
| Chromium 150 秒 | — | 0 崩溃 |

**注意**：这些是 11-30 的状态，之后 12 月又发生了死机和 DPU 事件，
不能把该表当作最终“全部正常”的证明；后文有更新的验证。

## 2. 关键子系统

### 2.1 显示与 DPU

- 正常启动与正常使用时 `dpu error=0`。
- split-flush 修复启动竖线/撕裂（docs/159）。
- s2idle/DPMS off→on 的 DPU 根因未修：resume 时 PP0 首个 done
  IRQ 可能丢（docs/196–207）。
- 最终方案用安全 VT 黑屏，不让 DPMS/suspend 参与息屏。

### 2.2 电源键安全黑屏

2026-12-24 验证（docs/208）：

- 真实 `/dev/input/event7` 注入 KEY_POWER：tty1→tty2→tty1；
- `dpms=On`，`dpu=0`；
- 重启后 GDM autostart 自动拉起 idle inhibitor；
- 6 分钟黑屏驻留，DPU 不增，GDM 不重启；
- 用户亲自按物理电源键：“按了，正常了”。

### 2.3 自动亮度

- 453 lx 时目标从旧曲线 63% 调到新曲线 ≈79%，实测收敛到
  **1615/2047**（docs/212）。
- 服务 restarted 后 `active`、dpu=0。

### 2.4 安全自动息屏

- 15 秒阈值完整循环：空闲→自动黑 tty2→人工 unblank→IdleMonitor
  被 Reset→再次自动黑（docs/211）。
- 默认 300 秒：重启后 uptime≈300s 自动黑 tty2；
  真实 event7 单按后恢复 tty1，无反弹。
- 90 分钟安全息屏回归：90/90 采样正常（docs/209）。
- 用户实际黑屏 4h50m 后正常恢复（docs/210）。

> 4h50m 是一次成功恢复的记录，不是“长期死机根因已修”的证明。

### 2.5 中文输入法 / OSK

- `ibus list-engine` 出现 `libpinyin - Intelligent Pinyin`；
  私有会话 `ibus engine libpinyin` 成功。
- 最终 dconf 输入源 `[('xkb','us'), ('ibus','libpinyin')]`，current=1。
- GDM greeter 中临时移走键盘 by-path 链接：`screen-keyboard-enabled`
  false→true→false；重启后全局 autostart 自动运行。
- **未完成**：在 j716f 真实图形会话里使用中文候选词、以及在无键盘时
  点文本框弹出 OSK 的视觉确认（当时没有 j716f 桌面会话）。

### 2.6 其他

- 摄像头前后交替 3 轮 6/6，负载下 3/3（docs/174）。
- 传感器：`libssc`/`ssccli` 可读 ALS 等；socinfo hw_platform 属性修复
  后传感器配置能匹配（docs/180）。
- Venus VAAPI：Chromium 启用 `VaapiVideoDecoder` 并持有 `/dev/video15`
  （docs/179）。
- 合盖熄屏（docs/152）、麦克风（docs/149）、摄像头痛点修复（docs/173）。

## 3. 最终实际状态（2026-12-24 晚）

在多次显示/校准实验后已写回 #106：

- `uname -v`：`#106 SMP Wed Dec 23 16:01:02 CST 2026`
- `journalctl -k -b | grep -c dpu.error` = 0
- `dpms=On`、GDM active、`j716f-autobrightness` / `j716f-auto-blank` /
  `j716f-pwrkey` active
- 自动亮度读数约 1600+/2047（取决于环境光）
- 显示校准实验的 boot 已全部回滚

## 4. 验证口径/未验证项

- 没有色度计/分光辐射计测量，因此没有任何光学的 ΔE/CCT/gamma 数据。
- 用户报告“发黄发灰、对比度不够”是定性观察，不是测量。
- QDCM 校准实验是负结果（详见 `display-calibration/`）。
- 语言、候选词、OSK 视觉交互未完整验证。
- 长时间（>8 小时含 4h50m 黑屏）有成功记录，但旧 20:31 死机根因未定位。

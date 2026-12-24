# 全貌：硬件、软件栈与最终状态

## 设备事实

| 项 | 值 |
|---|---|
| 型号 | Lenovo 小新 Pad Pro 2021，TB-J716F |
| SoC | Qualcomm SM8250（Snapdragon 870） |
| 显示 | EDO AMOLED，2560×1600@90Hz，双 DSI command mode，RM69380 面板驱动 IC |
| 触摸 | Goodix GT738x |
| 键盘套 | i2c-HID `17EF:610B`（键盘）+ `04F3:3164`（触控板） |
| Wi‑Fi / BT | QCA6390（ath11k / hci_uart） |
| 音频 | 4× CS35L41 扬声器、ES7210 麦克风 ADC、WSA 类功放 |
| 相机 | 后置 OV13B10 等 + 前置 |
| 指纹 | Goodix（TEE/TA 依赖，未打通） |
| 内核 | mainline **6.15.11-j716f #106** |
| 用户态 | Ubuntu 26.04.1 LTS，GNOME Shell 50.1，Wayland |

## 软件栈分层

```
┌─────────────────────────────────────────────┐
│ GNOME 50 / Wayland / Mutter                  │
│  IBus+libpinyin  ·  OSK · GDM idle inhibit   │
├─────────────────────────────────────────────┤
│ systemd 服务 / 用户态工具（本仓库 system/）     │
│  pwrkey · screen-blank · auto-blank          │
│  autobrightness · lid · wifi-watchdog        │
│  venus-pm · microphone · power-profile       │
├─────────────────────────────────────────────┤
│ Linux 6.15.11-j716f #106（kernel/patches）     │
│  DRM/MSM DPU+DSI · panel-rm69380 · ath11k    │
│  camss · venus · slpi/hexagonrpc · goodix    │
├─────────────────────────────────────────────┤
│ SLPI / ADSP / CDSP 固件、TEE、UEFI（不随仓库）  │
└─────────────────────────────────────────────┘
```

## 最终部署的服务

`system/systemd/` 是从运行中平板抓取的最终 unit。13 个 `j716f-*` 服务：
**12 个 enabled，1 个（j716f-dpms-watch）disabled**。

| 服务 | 作用 | 状态 |
|---|---|---|
| `j716f-pwrkey` | 物理电源键（EVIOCGRAB）；短按安全黑屏/恢复，长按原电源菜单 | enabled |
| `j716f-lid` | 读键盘套 HID 的合盖报告 | enabled |
| `j716f-auto-blank` | 300s GNOME idle → `/usr/local/bin/j716f-screen-blank blank` | enabled |
| `j716f-autobrightness` | ssccli 环境光 → 背光 sysfs | enabled |
| `j716f-venus-pm` | 固定 Venus runtime PM，避免 GDSC 切换扰动 DSI PLL | enabled |
| `j716f-microphone` | 麦克风选择器/路由（oneshot + 后续） | enabled |
| `j716f-wifi-watchdog` | Wi‑Fi 失灵自动恢复 | enabled |
| `j716f-power-profile` | 开机应用性能档位（默认不限频） | enabled |
| `j716f-boot-health` | 启动健康快照 | enabled |
| `j716f-crashlog` | pstore 崩溃证据归档 | enabled |
| `j716f-firstboot` | 首启调整 rootfs / 初始化 | enabled |
| `j716f-mark-success` | A/B slot 标记成功 | enabled |
| `j716f-dpms-watch` | 旧 DPMS 卡死看门狗（会 restart gdm） | **disabled（废弃）** |

另有 2 个 XDG autostart（`j716f-idle-inhibit.desktop`、
`j716f-osk-auto.desktop`）在 GDM greeter 和登录会话中运行。

## 关键状态机（最终版）

### 空闲屏幕（安全黑屏）

```
GNOME 会话空闲
  ├─ gsd-idle-monitor 正常计时（inhibitor flags=8 阻止 GNOME 自己 DPMS/suspend）
  ├─ j716f-auto-blank 通过 Mutter IdleMonitor 读真实 idle
  └─ idle ≥ 300s 且无 /run/j716f-screen-blank.state
        → j716f-screen-blank blank
           VT_ACTIVATE + VT_WAITACTIVE 到 tty2（全黑、无 getty）
           保存 orig/target/printk 到 /run/j716f-screen-blank.state
           console_loglevel 暂设 0，隐藏光标
        （DPMS 保持 On，不发 suspend，不做 modeset）
```

恢复：

```
电源键短按（j716f-pwrkey 收到真实 event7 KEY_POWER）
  → j716f-screen-blank unblank（恢复原 VT、console_loglevel、光标）
  → 删除 state
  → j716f-auto-blank 发现 state 消失 → Mutter ResetIdletime
     （EVIOCGRAB 的按键不会天然重置 Mutter idle，不 Reset 会立刻又黑）
```

同一机制也用于手动短按电源键；长按（1.5s）弹出 GNOME 电源菜单
（黑屏时先 unblank）。

### 自动亮度

```
每轮:
  ssccli --sensor light --timeout 2   （SLPI 变化上报：必须短轮询，长时间会沉默）
  → 解析 "Light sensor measurement: <lux> Lux"
  → log10(lux) 曲线 → EMA(0.35) → 写 /sys/class/backlight/ae94000.dsi.0/brightness
```

最终曲线（为低亮度抹布屏加的下限）：

```
(0.1 lx, 50%) (1, 52%) (10, 56%) (100, 65%) (500, 80%) (1000, 90%) (10000, 100%)
```

只写 backlight sysfs，不碰 DPMS/suspend/modeset。

### GNOME 的空闲策略（dconf profile）

- GDM profile 与 `local.d` 均设为 `idle-delay=0`、
  `sleep-inactive-ac/battery-type='nothing'`、`power-button-action='nothing'`。
- j716f 会话的 `screen-keyboard-enabled` 由 OSK autostart 根据 by-path 切换。
- 这些是**阻止 GNOME 自己进入 DPMS/suspend** 的安全值。

### 键盘套 / OSK

```
/dev/input/by-path/platform-990000.i2c-event-kbd 存在 → screen-keyboard-enabled=false
                                                    不存在 → true
```

`j716f-osk-auto.sh` 用 `flock` 防止 GDM 与用户会话双重启动。
`/etc/xdg/autostart/j716f-osk-auto.desktop` 使其在 GDM greeter 也会启动，
并且继承 GDM 的 dconf profile（写的是 GDM 的 screen-keyboard-enabled）。
GNOME 的语义是“允许屏幕键盘”，真正的 OSK 在点输入框时弹出。

### 电源 / 稳定性

- `j716f-power` 默认 performance（不限频）。
- Venus runtime PM 固定 on，避免 MVS0/MVS0C GDSC 上下电干扰 DSI PLL。
- DTS 保留 4MB no-map 空洞（原厂 `removed_region@80b00000` 的尾部），
  避免内存压到该区导致随机锁死（docs/178/189）。
- RPMh、TLBI、idle 等改动都在 #106 DTS/内核补丁里。
- Wi‑Fi 省电关闭，watchdog 30s 检查并逐级恢复。

## 显示稳定性结论

- 正常启动、正常使用时 `dpu error=0`。
- 已知**未修根因**：DPMS off→on 或 s2idle resume 时，双 DSI command mode
  的 PP0 首个 done IRQ 会偶发丢失 → `enc32 frame done timeout` →
  撕裂。这发生在本仓库之外（mainline DPU 双 DSI 问题）。
- 所以最终方案**不使用 DPMS/suspend 做息屏**，改为安全 VT 黑屏。

## 显示校准研究（负结果）

详见 [../display-calibration/README.md](../display-calibration/README.md)。
简言之：原厂 QDCM 找到了，但 mainline DPU PCC/GC 写入成功、回读成功、
屏幕不变；Mutter `SetCrtcGamma` 也一样，连红色减半都看不出。所以
**不宣称屏幕已校准**。

## 与“长期空闲死机”的关系

- 2026-12-23 20:31 曾经在 GDM greeter 空闲后无日志死亡（pstore 无栈）。
  根因未定位。
- 之后的最终方案让 GNOME 不进入 DPMS/suspend、用安全 VT 黑屏，设备已
  连续运行多小时，并有过 4h50m 实际黑屏后正常恢复的记录。
- 这属于“未复现”，不是“根因已修”。详见
  [04-known-issues.md](04-known-issues.md)。

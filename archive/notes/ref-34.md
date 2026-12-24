# 34 · 恢复 Linux + 清理 Steam 内容（2026-10-27）

## 最终状态
| 项目 | 结果 |
|---|---|
| 启动 | ✅ 开机直接进 **XFCE 桌面**（不再自动启动 Steam） |
| Steam 内容 | ✅ 全部删除（客户端/游戏/Proton/FEX/兼容层 ~61GB） |
| 磁盘 | 76GB 已用 → **16GB 已用 / 87GB 可用** |
| 内存占用 | 2.5~4GB → **817MB**（大幅降低） |
| 原装键盘 | ✅ 支持（i2c HID `17EF:610B Keyboard`，i2c-4 @0x61） |
| 键盘保护套触摸板 | ✅ 支持（`04F3:3164 Touchpad`） |
| 触摸屏 | ✅ goodix_ts |
| WiFi / 蓝牙 | ✅ 正常 |
| SSH | ✅ 192.168.5.10（root 免密） |

## 本次操作
1. **EDL 刷回 Linux**：`inspect/boot-safe.img` → boot_a（14:32 完成）
2. **清理 Steam**：
   - 删除 `~/.local/share/steam-arm`（59GB：客户端+游戏+Proton+运行时）
   - 删除 `/opt/fex-rootfs`（1.9GB）及相关 FEX 包
   - 删除 `~/.steam`、`/etc/steam-arm`、`/usr/local/*steam-arm*`
   - 移除 Steam 自启动项/快捷方式/FEX binfmt 服务
3. **桌面改造**：
   - `.xinitrc` 改为纯 XFCE（dbus + pulseaudio + blueman + `exec xfce4-session`）
   - 保留 `~/.bash_profile` 的 `exec startx`（开机自动进桌面）
4. **重启验证**：✅ 开机 2 分钟进入 XFCE 桌面，无 Steam 进程

## 保留的内容
- Linux 内核（6.13.0-sm8250 #2，含 cs35l41 音频调试参数，不影响日常使用）
- 触摸屏/键盘/触摸板/蓝牙/WiFi/音频（蓝牙音频可用，扬声器仍无驱动）
- 87GB 可用磁盘空间
- UEFI 成果：`inspect/uefi-j716f.img`（RELEASE，编好可跑但会崩）、`inspect/uefi-j716f-debug.img`（DEBUG，**可正常启动到 UEFI Shell**）——以后想继续折腾 Windows-on-ARM 可以直接刷回 boot_a 继续

## 如要重装 Steam
```bash
# 需要时再装（之前用的是 Steam ARM 工具）
# 参考文档 26/30 或重新下载 steam-arm 安装脚本
```

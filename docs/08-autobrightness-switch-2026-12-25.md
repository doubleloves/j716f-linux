# 自动亮度开关（2026-12-25）

用户要求增加“自动亮度开关”。实现为一个 GTK4 控制面板 + 命令行开关 +
桌面/应用列表图标；关闭自动亮度后可以用面板滑块或 GNOME 自带亮度滑块
手动调节。

## 用法

在应用列表或桌面上打开 **“自动亮度开关”**：

- **开关打开**：`j716f-autobrightness` 服务按环境光自动调节亮度；
  下面的亮度滑块禁用。
- **开关关闭**：服务停止写背光；滑块启用，可以手动拖动调亮度
  （GNOME 系统亮度滑块也可以）。关闭状态用文件保存，重启后仍然有效。

命令行：

```bash
j716f-autobrightness-toggle status
j716f-autobrightness-toggle off
j716f-autobrightness-toggle on
j716f-autobrightness-toggle toggle
```

## 原理

- 开关状态文件：`/home/j716f/.local/state/j716f-autobrightness.disabled`
  （j716f 可写；root 服务可读）。
- `j716f-autobrightness` 每轮先检查该文件；存在时只 `sleep 1`，不调用
  ssccli、不写背光。删除后重新读取 `actual_brightness` 并恢复自动。
- GTK 应用直接以 j716f 身份写
  `/sys/class/backlight/ae94000.dsi.0/brightness`（该文件为
  `root:video` 0664，j716f 属于 video 组）。不需要 root/sudo。
- 文件位于用户 home，跨重启保留。如果关闭自动亮度时还手动改过亮度，
  后续 `systemd-backlight`（关机保存/开机恢复）会保留手动值。

## 安装位置

| 源 | 设备路径 |
|---|---|
| `system/bin/j716f-autobrightness-control.py` | `/usr/local/bin/j716f-autobrightness-control.py` |
| `system/bin/j716f-autobrightness-toggle` | `/usr/local/bin/j716f-autobrightness-toggle` |
| `system/applications/j716f-autobrightness.desktop` | `/usr/local/share/applications/j716f-autobrightness.desktop` |
| 同上 | `/home/j716f/Desktop/j716f-autobrightness.desktop` |
| `system/bin/j716f-autobrightness`（新版本） | `/usr/local/bin/j716f-autobrightness` |

## 验证（2026-12-25）

- 设备 #106，`dpu error=0`。
- `j716f-autobrightness-toggle off` → 日志 `autobrightness paused by user`。
- 以 j716f 身份将亮度写为 **600**：
  - 3 s 后 / 8 s 后均仍为 **600**（服务没再覆盖）。
- `... toggle on` → 日志 `autobrightness resumed by user`；
  12 秒后亮度从 600 收敛到 **1575/2047**，继续向着环境光目标上升
  （约 453 lx 时目标 95%≈1945）。
- GTK4 模块导入/脚本编译通过。真正的图形界面**尚未在 j716f 桌面会话里
  目视点击验证**（当前仅有 GDM greeter）；需登录后打开应用确认开关/滑块。

## 安全/回退

- 只有根服务读取该 flag 才改变行为；一个普通用户能创建它只会关掉自动
  亮度，不影响 DPMS/自动息屏/电源键状态机。
- 想彻底移除：删除上述安装文件、恢复旧 `/usr/local/bin/j716f-autobrightness`
  （不检查 flag），重启服务即可。旧脚本见 git 历史（commit 389e80f 之前）。

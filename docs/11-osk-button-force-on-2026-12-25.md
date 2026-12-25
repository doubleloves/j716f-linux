# 虚拟键盘修复：强制开启 + 顶栏键盘按钮（2026-12-25）

## 用户反馈

“虚拟键盘弄了么？我感觉还是没法用虚拟键盘啊” → 经确认是“已经拔掉
键盘套了，还是不弹”。

## 当时状态（关键）

- 设备侧仍看到键盘套两个 HID 设备：
  - `/dev/input/event4` `hid-over-i2c 17EF:610B Keyboard`
  - `/dev/input/event2` `hid-over-i2c 04F3:3164 Touchpad`
- 因此 `/usr/local/bin/j716f-osk-auto.sh` 的 by-path 判断为“键盘在位”，
  把 j716f 与 GDM 的 `org.gnome.desktop.a11y.applications
  screen-keyboard-enabled` 设成了 **false**。
- `org.gnome.desktop.interface toolkit-accessibility=false`（未单独验证
  是否为 OSK 的必需条件）。
- GNOME 50.1 的 OSK 自动弹出本身也存在已知问题；能明确看到的问题是
  “开关被自动脚本关掉了”。仅把 GSettings 设 true 不等于 OSK 就可用。

## 已做

1. **手动覆盖（force-on）**
   - 脚本 `j716f-osk-auto.sh` 现在除 by-path 外，还检查：
     - `$HOME/.local/state/j716f-osk.force-on`（j716f 用户）
     - `/etc/j716f-osk.force-on`（GDM greeter，$HOME 是每次重启的
       tmpfs，不能放用户 home）
   - 任一存在 → 强制 `want=true`，不再因“键盘套在位”关掉屏幕键盘。
   - 新 CLI `j716f-osk-toggle [on|auto|status]` 管用户的 home flag。
   - 当前 j716f 的 `j716f-osk.force-on` 已创建；`/etc/j716f-osk.force-on`
     已创建（root 644）；j716f 和 GDM 的 screen-keyboard-enabled 都是 true。
2. **顶栏“键盘”按钮 GNOME Shell 扩展**
   - 来源：[AverixCZ/Ubuntu-screen-keyboard](https://github.com/AverixCZ/Ubuntu-screen-keyboard)
     README 里的 `extension.js`（GNOME 46–50；调用 GNOME 原生 OSK）。
   - 安装：`system/gnome-extensions/osk-button@local/` →
     `/usr/share/gnome-shell/extensions/osk-button@local/`（系统级，
     metadata 加了 `session-modes: ["user", "gdm"]`）。
   - j716f：加入 `org.gnome.shell enabled-extensions`
     （`disable-user-extensions=false`）。
   - GDM：同样加入 gdm 的 enabled-extensions，并把 gdm 的
     `org.gnome.shell disable-user-extensions` 从默认 **true** 改为
     **false**（否则 GDM 不会加载该扩展）；重启 GDM。
3. 用户验证：GDM 登录界面上能看到顶栏键盘图标，**点一下原生虚拟键盘能
   弹出**（GDM 扩展状态 ACTIVE）。`screen-keyboard-enabled=true` 保持。

## 还没验证 / 注意

- j716f **用户会话**的同一扩展按钮还没有由用户目视确认；它已在
  j716f 的 enabled-extensions 里，重新登录后应同样出现。
- `screen-keyboard-enabled=true` 时触摸文本框仍然“自动弹出”与否没有
  单独确认（GNOME 50 有已知 OSK 自动弹出问题，Chromium/Electron 也
  需要额外处理）。目前的可靠用法是**点顶栏键盘图标手动调出**。
- 自动亮度开关/亮度等未受影响；GDM 的 disable-user-extensions 被改成
  false 是让扩展在登录界面生效所必需。
- 如果想恢复原来的自动逻辑（键盘套在→OSK 关）：删除两个 force-on 文件
  即可（`j716f-osk-toggle auto` 删用户 home 的那个；`/etc/j716f-osk.force-on`
  需 root 删除），脚本会再次按 by-path 判断。

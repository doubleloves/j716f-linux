# 中文输入法（IBus + libpinyin）与 OSK 全局自动开关（2026-12-24）

## 中文输入法

### 安装与配置

- `apt install ibus ibus-libpinyin`：ibus 1.5.34~rc2-1ubuntu0.1，
  ibus-libpinyin 1.16.5-2。
- **安装后发现 `/usr/share/ibus/component/libpinyin.xml` 是 0 字节**
  （`dpkg -V` 报 md5 不符），所以开始 `ibus engine libpinyin` 报
  “Cannot find engine libpinyin”。`apt-get install --reinstall
  ibus-libpinyin` 后 XML 变 684 字节，`dpkg -V` 只剩文档缺失提示。
  之后 `ibus list-engine` 出现 `libpinyin - Intelligent Pinyin`，
  `ibus engine libpinyin` 在私有会话中成功切到 libpinyin。
- 用户 j716f（UID1000）dconf：

  ```
  org.gnome.desktop.input-sources sources =
      [('xkb', 'us'), ('ibus', 'libpinyin')]
  mru-sources 同上，current=1
  org.gnome.desktop.interface gtk-im-module = 'ibus'
  ```

  用 `runuser -u j716f -- env XDG_RUNTIME_DIR=/tmp/j716f-rt
  dbus-run-session -- ...` 在无登录时写入并验证；重启后 sources 仍为
  `[('xkb', 'us'), ('ibus', 'libpinyin')]`。
- `im-config -n ibus` 已写 `/home/j716f/.xinputrc`（run_im ibus）；
  `/home/j716f/.config/environment.d/ibus.conf` 设置
  `GTK_IM_MODULE=ibus`、`QT_IM_MODULE=ibus`、`XMODIFIERS=@im=ibus`。
- 包安装自动建立了
  `/etc/systemd/user/gnome-session.target.wants/org.freedesktop.IBus.session.GNOME.service`
  → `/usr/lib/systemd/user/org.freedesktop.IBus.session.GNOME.service`。

### 使用方式

登录 j716f 桌面后，右上角输入源应有“中文（智能拼音）”；默认
Super+Space 切换输入源。由于当前只有 GDM greeter、没有 j716f 桌面会话，
**实际在桌面里用中文键入候选词还未经过视觉/人工验证**。

## 实体键盘不在位时启用/自动弹出 OSK

原有 `/usr/local/bin/j716f-osk-auto.sh` 只挂在
`/home/j716f/.config/autostart`，只在 j716f 登录后运行，GDM 登录界
没有。改动：

- 脚本加 `flock`（lock 在 `$XDG_RUNTIME_DIR/j716f-osk-auto.lock`），
  避免全局+用户两份 autostart 同时运行。
- 新增 `/etc/xdg/autostart/j716f-osk-auto.desktop`，这样 GDM greeter
  和 j716f 会话都会启动它；GDM 的 `DCONF_PROFILE=gdm` 由 autostart
  继承，因此写的是 GDM 的 screen-keyboard-enabled。
- 逻辑与之前一致：`/dev/input/by-path/platform-990000.i2c-event-kbd`
  存在→false；不存在→true。

### 验证

- 当前键盘套在位，link 存在，GDM 的 `screen-keyboard-enabled` 为 false。
- 把 by-path link 临时移走：GDM 值自动变 true；移回：自动变 false。
  日志（/run/gdm3/home/gdm-greeter/.local/state/j716f-osk-auto.log）：

  ```
  [22:11:20] keyboard=absent sysfs_state=true was=false
  [22:11:22] keyboard=present sysfs_state=false was=true
  ```

- 干净重启后 GDM 的全局 autostart 自动拉起了进程
  `/bin/bash /usr/local/bin/j716f-osk-auto.sh`，再次实际移走/恢复
  link 的 true→false 切换成功。DPU error=0。
- **视觉确认还差一步**：需要在无实体键盘时用手指点一个输入框，
  确认 GNOME 的屏幕键盘真的弹出。GNOME 的 screen-keyboard-enabled
  只负责“允许触摸输入时显示 OSK”，不会无条件在桌面常驻。

## 重启异常与网络小插曲

- 安装/配置输入法后的一次 reboot 命中了 boot 阶段的 DPU timeout 风暴
  （750 个 dpu error，enc32 ctl1 reset failure 循环，systemd 仍 running）；
  再次 reboot 后恢复干净：bootid `a13fd978…`、IP `<lan-ip>`、
  uptime 48s、dpu error=0、services active。首次 dpu error 在
  auto-brightness/gdm 启动之前，不能归因为输入法或本次服务。
- 该 boot 的 auto-blank 在 300s 触发（22:15:41→tty2）。之后发现
  wlp1s0 `power_save=on` 且 host ARP 项是随机 MAC；把
  <ssid> `802-11-wireless.powersave=2`、`iw set power_save off`，
  设备 ping host 一次刷新 Windows ARP 后 SSH 恢复。重启后电源
  save 设置要继续监视。

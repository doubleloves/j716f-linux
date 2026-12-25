# system/ — 在 Ubuntu 26.04 上实际部署的系统文件

这些文件是从最终设备上抓取的（2026-12-24）。它们针对 **Ubuntu 26.04.1 /
GNOME 50 / Wayland**，#106 内核。直接整目录覆盖到别的系统或别的内核
会有风险。

## 文件 → 目标位置

### `/usr/local/bin/` ← `system/bin/`

| 源文件 | 目标 | 作用 |
|---|---|---|
| `j716f-pwrkey`（需编译） | `/usr/local/bin/j716f-pwrkey` | 物理电源键 daemon，短按安全黑屏 |
| `j716f-screen-blank` | `/usr/local/bin/j716f-screen-blank` | VT 黑屏/恢复脚本 |
| `j716f-auto-blank.py` | `/usr/local/bin/j716f-auto-blank.py` | 300s 空闲自动黑屏 |
| `j716f-autobrightness` | `/usr/local/bin/j716f-autobrightness` | 环境光自动亮度 |
| `j716f-autobrightness-toggle` | `/usr/local/bin/j716f-autobrightness-toggle` | CLI 开/关自动亮度（flag 文件） |
| `j716f-autobrightness-control.py` | `/usr/local/bin/j716f-autobrightness-control.py` | GTK4 自动亮度开关 + 手动亮度滑块 |
| `j716f-gdm-idle-inhibit.py` | `/usr/local/bin/j716f-gdm-idle-inhibit.py` | GNOME idle inhibitor |
| `j716f-osk-auto.sh` | `/usr/local/bin/j716f-osk-auto.sh` | 键盘在位切换 OSK |
| `j716f-osk-toggle` | `/usr/local/bin/j716f-osk-toggle` | OSK 强制 on / 恢复 auto / 状态 |
| `j716f-ime-start.sh` | `/usr/local/bin/j716f-ime-start.sh` | 登录后把 IBus 切换到 libpinyin |
| `j716f-wifi-watchdog` | `/usr/local/bin/j716f-wifi-watchdog` | Wi‑Fi 恢复 watcher |
| `j716f-power` | `/usr/local/bin/j716f-power` | 性能档位 |
| `j716f-crashlog.sh` | `/usr/local/bin/j716f-crashlog.sh` | 崩溃日志归档 |
| `j716f-dpms-watch`（旧，默认不装） | `/usr/local/bin/j716f-dpms-watch` | **不要启用**：会重启 gdm |

> 最终设备上 `j716f-pwrkey` 与 `j716f-lid` 是 **arm64 二进制**，
> 本仓库不上传二进制；源码在 `system/src/`：
> - `j716f-pwrkey-vt.c` → 编出后安装为 `/usr/local/bin/j716f-pwrkey`
> - `j716f-lid.c` → 编出后安装为 `/usr/local/bin/j716f-lid`
>
> 参考二进制大小约 706 KB（静态）。用 aarch64 交叉编译器：
> `aarch64-linux-gnu-gcc -O2 -static -o j716f-pwrkey system/src/j716f-pwrkey-vt.c`
> （如你的工具链不支持静态，去掉 `-static` 并确认设备 glibc 兼容）。
> 参考的 `j716f-pwrkey` 二进制 md5：`22e2e00b41be2bf8a2a7b23bd8c4cef0`
> （VT-blank 版，2026-12-24）。

### `/usr/local/libexec/` ← `system/libexec/`

`j716f-boot-health.sh`、`j716f-configure-speakers.py`、`j716f-gpu-pm-pin.sh`、
`j716f-microphone-setup`。

### `/usr/local/sbin/` ← `system/sbin/`

`j716f-firstboot.sh`、`j716f-fw-retry.sh`、`j716f-reboot-recovery`、
`j716f-write-bcb.py`、`j716f-xsetup`。
（`j716f-firstboot`/`j716f-mark-success` 的 unit 还引用发布镜像里的
机制，本仓库只保存现有脚本，未提供完整打包链。）

### `/etc/systemd/system/` ← `system/systemd/`

安装最终方案需要：

```bash
sudo install -m644 system/systemd/j716f-*.service /etc/systemd/system/
# 关键：dpms-watch 是废弃的，禁用掉
sudo systemctl disable --now j716f-dpms-watch.service
sudo systemctl daemon-reload
sudo systemctl enable --now \
  j716f-auto-blank.service j716f-autobrightness.service \
  j716f-pwrkey.service j716f-lid.service j716f-venus-pm.service \
  j716f-microphone.service j716f-wifi-watchdog.service \
  j716f-power-profile.service
```

> `j716f-firstboot` / `j716f-mark-success` / `j716f-boot-health` /
> `j716f-crashlog` 与具体镜像的首次启动/A-B 流程耦合，按需启用；
> 千万不要在不知道后果的机器上直接 enable 全部。
>
> `j716f-autobrightness` 依赖 `hexagonrpcd-sdsp.service` 与
> `/usr/local/bin/ssccli`（libssc 工具，不在本仓库；由
> hexagonrpc/libssc 工程安装）。它依赖 SLPI 传感器已打通。
>
> 新版 `j716f-autobrightness` 在循环里检查
> `/home/j716f/.local/state/j716f-autobrightness.disabled`；文件存在时暂停
> 写背光，供“自动亮度开关”关闭状态使用。开关应用还提供手动亮度滑块。
> 桌面/应用列表图标：把 `system/applications/j716f-autobrightness.desktop`
> 安装到 `/usr/local/share/applications/` 与
> `/home/j716f/Desktop/j716f-autobrightness.desktop`。

### `/etc/xdg/autostart/` ← `system/autostart/`

```bash
sudo install -m644 system/autostart/j716f-idle-inhibit.desktop /etc/xdg/autostart/
sudo install -m644 system/autostart/j716f-osk-auto.desktop   /etc/xdg/autostart/
sudo install -m644 -o j716f -g j716f system/autostart/j716f-ime-start.desktop \
  /home/j716f/.config/autostart/j716f-ime-start.desktop
# 可选：用户会话再放一份（脚本有 flock，不会重复生效）
sudo install -m644 -o j716f -g j716f system/autostart/j716f-osk-auto.desktop \
  /home/j716f/.config/autostart/j716f-osk-auto.desktop
```

`user-j716f-osk-auto.desktop` 与系统级那个内容相同；保留它只是说明
原设备用户会话也有一份。

> **中文输入法环境**：`/etc/environment` 必须是
> `GTK_IM_MODULE=ibus` / `QT_IM_MODULE=ibus` / `XMODIFIERS=@im=ibus`
> （原机遗留的是 fcitx，导致 IBus/libpinyin 不生效）。还要安装
> `ibus-gtk3 ibus-gtk4`。`j716f-ime-start.desktop` autostart 会在登录后
> 运行 `ibus engine libpinyin`，因为 GNOME 50 登录时没有把已保存的
> `current=1` 自动应用到 IBus。详见 docs/12。

### 虚拟键盘顶栏按钮（`system/gnome-extensions/`）

```bash
sudo cp -r system/gnome-extensions/osk-button@local /usr/share/gnome-shell/extensions/
# j716f：把 osk-button@local 加入 enabled-extensions（disable-user-extensions=false）
# 强制 OSK（即使键盘套还在）：
sudo install -m644 -o j716f -g j716f /dev/null \
  /home/j716f/.local/state/j716f-osk.force-on
sudo install -m644 /dev/null /etc/j716f-osk.force-on   # 同样作用于 GDM greeter
# GDM 需要额外关闭 disable-user-extensions 并把扩展加入 gdm 的 enabled-extensions
# （GNOME 50 默认 true，会阻止扩展在登录界面加载）
```

顶栏键盘图标调用 GNOME 原生 OSK（`Main.keyboard.open`）；不自动弹时
可手动点。源码来源见 docs/11。`j716f-osk-toggle on|auto|status` 管理
用户 home 的 force-on 文件。

### dconf ← `system/dconf/`

```bash
sudo install -m644 system/dconf/00-j716f-no-blank system/dconf/01-j716f-session \
  /etc/dconf/db/local.d/
sudo dconf update
```

`00-j716f-dpi` 是缩放相关配置（按需）。

这些设置把 GDM/登录会话的 GNOME 自动空闲 DPMS/suspend 关掉，交给
`j716f-auto-blank` 的安全 VT 黑屏。**如果你的发行版/版本路径不同，
先自行确认；不要盲目覆盖你已有的 dconf。**

### 中文输入法 ← `system/ibus/`

```bash
sudo apt install ibus ibus-libpinyin
sudo install -m644 system/ibus/environment.d-ibus.conf \
  /home/j716f/.config/environment.d/ibus.conf
sudo install -m644 system/ibus/xinputrc /home/j716f/.xinputrc
```

还要设置 j716f 的 dconf 输入源（在真实会话或用临时私有 session bus）：

```bash
gsettings set org.gnome.desktop.input-sources sources "[('xkb','us'),('ibus','libpinyin')]"
gsettings set org.gnome.desktop.input-sources mru-sources "[('xkb','us'),('ibus','libpinyin')]"
gsettings set org.gnome.desktop.input-sources current 1
gsettings set org.gnome.desktop.interface gtk-im-module 'ibus'
```

**已知坑**：安装后检查 `/usr/share/ibus/component/libpinyin.xml`，如果是
0 字节，`apt-get install --reinstall ibus-libpinyin` 可修复；否则
`ibus engine libpinyin` 会报 “Cannot find engine libpinyin”。

## 卸载/关闭

- 全部 `systemctl disable --now j716f-*.service` 并删除对应文件；
- 删除 `/etc/xdg/autostart/j716f-*.desktop`；
- 恢复 dconf 或删除 local.d 下对应文件后 `dconf update`；
- 删除 `/usr/local/bin|libexec|sbin` 下的脚本；
- 内核刷回原 boot 镜像（见 docs/02）。

## 依赖与来源

| 依赖 | 用途 |
|---|---|
| Python 3 + PyGObject（`gi`） | auto-blank / autobrightness / idle-inhibit |
| loginctl、gdbus | 读取 session/IdleMonitor |
| `ssccli` + libssc | 环境光传感器 |
| IBus + ibus-libpinyin | 中文输入 |
| GNOME 50 / Mutter IdleMonitor | OSK、idle 判断 |
| aarch64 GCC | 编译 pwrkey / lid 二进制 |

所有脚本都按“root 或桌面会话用户”运行；权限由 systemd unit 指定，
`j716f-osk-auto.sh` 是用户级脚本，需要目标用户自己的 `gsettings` 会话。

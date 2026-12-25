# 中文输入法修复：fcitx 环境变量残留 → IBus / libpinyin 真正启用（2026-12-25）

用户报告：“没有中文输入法啊，虚拟键盘，实体键盘也需要中文输入法”。

## 根因

`/etc/environment` 里残留着 **fcitx** 的 IM 模块环境变量，而 fcitx 根本没装：

```text
GTK_IM_MODULE=fcitx
QT_IM_MODULE=fcitx
XMODIFIERS=@im=fcitx
SDL_IM_MODULE=fcitx
```

`/usr/lib/environment.d/99-environment.conf` 是 `/etc/environment` 的符号链接，
所以这些值进入了 j716f 的 GNOME 会话。即使：

- `org.gnome.desktop.input-sources sources = [('xkb','us'), ('ibus','libpinyin')]`
- `current = 1`、`mru-sources` 也含 libpinyin
- `org.gnome.desktop.interface gtk-im-module = 'ibus'`
- `~/.config/environment.d/ibus.conf` 写了 ibus

实际 `gnome-shell` 进程环境里仍是 `GTK_IM_MODULE=fcitx` /
`QT_IM_MODULE=fcitx`，IBus 的 libpinyin 引擎没被启动：
`ibus engine` 是 `xkb:us::eng`，进程里只有 `ibus-engine-simple`。
（`ibus-list-engine`/`ibus engine` 在不带 `DISPLAY=:0` 时还会报“无法连接 IBus”。）

另外 `ibus-gtk3`、`ibus-gtk4` 没有安装：GTK3 的 zenity 会警告
`No IM module matching GTK_IM_MODULE=ibus found`。

## 已做

1. 把 `/etc/environment` 的 fcitx 全部改为 ibus（保留 `/etc/environment.bak`）：
   ```
   GTK_IM_MODULE=ibus
   QT_IM_MODULE=ibus
   XMODIFIERS=@im=ibus
   SDL_IM_MODULE=ibus
   ```
2. `apt install ibus-gtk3 ibus-gtk4`（安装后 zenity 的 GTK 警告消失）。
3. 新增 `/usr/local/bin/j716f-ime-start.sh` + 用户 autostart
   `/home/j716f/.config/autostart/j716f-ime-start.desktop`：
   GNOME 登录后等 IBus 就绪，若 engine 不是 `libpinyin` 就执行
   `ibus engine libpinyin`（GNOME 50 登录时并未自动把 `current=1` 应用到 IBus）。
   - 日志：`/home/j716f/.local/state/j716f-ime-start.log`
   - 新登录后实测：`was=xkb:us::eng now=libpinyin`。

## 验证（2026-12-25，自动登录的 j716f 会话）

- 新会话环境查询：`GTK_IM_MODULE=ibus`、`QT_IM_MODULE=ibus`、
  `XMODIFIERS=@im=ibus`；`gnome-shell` 进程同样。
- `ibus engine` → **libpinyin**；进程里有
  `/usr/libexec/ibus-engine-libpinyin --ibus`。
- 用 uinput 合成键盘输入做端到端测试：
  - 启动 `zenity --entry`；
  - 发送 `nihao`、SPACE（选首候选）、ENTER；
  - **zenity 输出“你好”**，stderr 无 GTK IM 警告。
  - 这验证了实体键盘路径（经 IBus/libpinyin）真正能上中文。
- 合成 `Super+Space` 后 `ibus engine` 从 `libpinyin` 变为
  `xkb:us::eng`，说明 GNOME 的输入源切换键路径在工作（可再按切回）。
- 最后已恢复 GDM 自动登录为 `false`，回到 tty1 登录界面；
  以上配置对下一次正常登录持久生效。

## 说明 / 未单独确认

- 虚拟键盘（顶栏键盘按钮）与实体键盘共用同一 IBus 输入栈；键盘本身已在
  GDM 上确认可弹出。本次没有单独在 OSK 上逐键产出中文（依赖同一引擎）。
- 未做中文候选框的视觉截图确认；但 `zenity` 的真实文本输出已经证明
  libpinyin 合成能出中文。
- 这些改动不改显示/DPU，不影响安全黑屏。GDM 的 input-sources 未设置
  中文（登录界面仍以英文为主）。

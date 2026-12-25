# colord 默认显示 ICC 从 AdobeRGB 改为 sRGB（2026-12-25，待验证）

## 发现

在 #106 上查看 colord：

```
设备: xrandr-DSI-1 (owner gdm-greeter, Embedded=Yes)
默认配置: icc-958eb9... /usr/share/color/icc/colord/AdobeRGB1998.icc
```

内嵌 DSI 面板没有 EDID，但 colord/gsd-color 仍创建了 `xrandr-DSI-1`
设备，并把 **AdobeRGB1998** 设成了默认 profile。若 GNOME 50 的
gsd-color/Mutter 真的应用这个 profile，sRGB 内容会被当成在更广的
AdobeRGB 面板上显示——视觉效果正是 **颜色变淡/发灰、饱和度不足**。
此前旧笔记认为“没有 EDID，Mutter 不使用 ICC”，GNOME 50 下需要用
实际颜色反馈重验这个结论。

## 已做

```
colormgr device-add-profile xrandr-DSI-1 icc-51bc289d7e87339d64830e559c880013
colormgr device-make-profile-default xrandr-DSI-1 icc-51bc289d7e87339d64830e559c880013
```

该 id 对应 `/usr/share/color/icc/colord/sRGB.icc`。读回
`colormgr device-get-default-profile xrandr-DSI-1` 已显示 sRGB 为默认
（AdobeRGB 仍作为第二 profile 留在设备上）。

## 状态

- 改动已生效于 colord：GDM greeter 的默认 profile 变成 sRGB；随后
  临时自动登录的 j716f 会话里 `xrandr-DSI-1`（owner j716f）default
  profile 也是 sRGB，另外还列着旧的 `/home/j716f/.local/share/icc/j716f-d65.icc`
  与 AdobeRGB1998。
- **用户实际观察（登录后的 j716f 桌面）：“整体变化不大，还是改不了
  低亮度抹布屏的问题。”** 所以它不构成可见改善，也说明低亮度 mura
  这部分不能靠这个 ICC 默认值解决。
- 结论：GNOME 是否把这个 ICC 真正应用到内屏输出仍未证实；即使应用了，
  效果也不足以处理用户关心的发灰/抹布。
- 后续用 **DRM LM CRC** 做了更客观的检查：把默认 profile 在 sRGB ↔
  AdobeRGB 之间切换，每次通过切空白 VT 强制一次重绘（否则 GDM 静止时
  没有新帧），LM CRC 的三段值都是 `0x00000000 / 0x97bc0eb5`，完全不变。
  说明切换 ICC 没有改变进入 mixer 的像素（GNOME 可能根本没用这个 ICC，
  或者用的是 CRC 之后的硬件 CTM 且效果微弱）。这与用户“整体变化不大”一致。
- 目前保留 sRGB 为默认（标准 sRGB 对无 EDID 的内屏是更合理的默认值）；
  可以随时用 `colormgr device-make-profile-default xrandr-DSI-1 <id>`
  改回 AdobeRGB 或旧的 j716f-d65。
- 为了做这次观察临时打开的 GDM 自动登录已恢复：`AutomaticLoginEnable=false`
  （`/etc/gdm3/custom.conf` 的内容已恢复为修改前的两行），GDM 已重启回到
  greeter。

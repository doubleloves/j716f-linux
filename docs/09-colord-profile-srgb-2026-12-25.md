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

- 改动本身已生效于当前 GDM greeter 的 colord 设备。
- **用户尚未在图形桌面观察**（当时设备被 300s 自动息屏切到 tty2，
  已执行 `j716f-screen-blank unblank` 回到 tty1）。结果待确认。
- 若没有可见变化：说明 gsd-color/Mutter 确实没把这个 ICC 用到主屏，
  可把默认 profile 改回 AdobeRGB 或不管它。
- 若颜色/饱和度明显改善：后续应把 **sRGB profile 设为内屏默认** 并
  固化到安装流程（例如 j716f 会话启动时调用 colormgr，或生成一个
  无 VCGT 的 sRGB ICC 作为默认）。当前只是 colord 数据库中的一次性改动。

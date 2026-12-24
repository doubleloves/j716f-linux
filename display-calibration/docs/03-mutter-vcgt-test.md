# Mutter / colord 用户态路线与红色减半测试

## 环境

当时在 GDM greeter（gdm-greeter，Wayland）会话：

- `gnome-shell 50.1`，Mutter `org.gnome.Mutter.DisplayConfig`
- `gsd-color` 进程运行；`colord.service` active
- colord 设备 `xrandr-DSI-1` 存在，拥有者为 gdm-greeter；
  默认 profile 显示为 `AdobeRGB1998.icc`
- `colord` 并不依赖 EDID 才建 device（此机没有常规 EDID，但出现
  xrandr-DSI-1）。**“无 EDID → colord 不匹配”这个旧假设需要重审**。

`gdbus introspect` 确认 GNOME 50.1 的 DisplayConfig 仍有：

```
GetCurrentState(out u serial, ...)
GetCrtcGamma(in u serial, in u crtc, out aq red, out aq green, out aq blue)
SetCrtcGamma(in u serial, in u crtc, in aq red, in aq green, in aq blue)
```

`GetCurrentState` 返回 serial=1，DSI-1 所在逻辑显示器的 CRTC 索引为 0。

## 先是观察现状

`GetCrtcGamma(1, 0)` 返回三张 1024 项、16-bit 数组。当时读到的是：

- red：0..65535 线性；
- green：0..31247；
- blue：全 0。

这本身就是一个异常/未稳定状态（不能假定 Mutter 的 gamma 状态是标准
identity）；保留为原始观察。随后我们通过 `SetCrtcGamma` 做了下面的测试。

## 测试 A：设置 QDCM sRGB_standard 的 1024 点 gamma

脚本 `scripts/set-crtc-gamma-qdcm.py`：

1. 解析 QDCM FeatureType 8，取 sRGB_standard；
2. 把 10-bit 表按 `v * 65535 / 1023` 映射到 16-bit；
3. 通过 session bus `org.gnome.Mutter.DisplayConfig.SetCrtcGamma(1, 0, R, G, B)`。

执行结果：

```
mode sRGB_standard white R/G/B 10-bit 931 967 1023 16-bit 59641 61948 65535
serial 1
SetCrtcGamma ok ()
readback lens [1024, 1024, 1024] ends [59641, 61948, 65535]
at256 [31454, 32864, 34721]
```

即：软件 gamma 状态确实从“异常”变成了 QDCM 的 R/G/B 曲线末端，回读也
逐项匹配。**观察者报告：屏幕完全没变。**

## 测试 B：红色通道减半（决定性）

既然普通白点/gamma 变化可能不明显，就做一个必然可见的强变换：直接读
回当前的 1024 项 gamma 数组，把 red 元素全部 `// 2`，green/blue 原样，
再调用 `SetCrtcGamma`。若该通路真的作用在输出上，屏幕应明显偏青/偏绿。

```
set red-half ()
readback ends [29820, 61948, 65535] before [59641, 61948, 65535]
```

**观察者仍报告：“完全没变，还是原样”。**

这一步的意义：

- 参数写入成功（D-Bus 方法返回空成功、`GetCrtcGamma` 回读也确实变化）；
- 如果 DPU/Mutter 的 gamma 对实际像素生效，红通道减半不可能看不出来；
- 但屏幕未变 => **本机 mainline 路径下，至少这条 GC/SetCrtcGamma 通路
  在当前配置中不是有效输出的颜色控制点。**
- 它不是“QDCM 数值太接近原值”的问题。

## 恢复

没有让红色减半状态留存：随后回滚 #106 并重启；Mutter gamma 状态是运行时
状态，重启后由 colord/gsd-color 重新建立。目前设备运行 #106。

## 与已有开源工具的关系

[`gnome-gamma-tool`](https://github.com/zb3/gnome-gamma-tool) 的 README 说它在 GNOME 42–48 上通过 colord ICC 的
VCGT 让 `gsd-color` 调 Mutter `SetCrtcGamma`，从而改变屏幕；
GNOME 50 不在其测试范围内。本机 GNOME 50.1 的 `SetCrtcGamma` 可调用、
可回读，但强变换也没有可见效果。这个兼容性差异本身也是需要继续调查的
问题。

## 结论

**不能确认改了屏幕参数并生效。** 能确认的是：`SetCrtcGamma` 调用成功、
Mutter 状态回读被改、但用户看到的屏幕没有响应。更准确的说法是：
“参数改了，输出未证实生效”。

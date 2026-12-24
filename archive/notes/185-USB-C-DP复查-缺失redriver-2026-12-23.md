# USB-C DP 复查：发现缺失的 NB7VPQ904M redriver（2026-12-23）

docs/109–111 的旧结论是：DP 链路能进 DP_ONLY、AUX 正常，但 sink 始终报告
LANE1 时钟恢复成功、LANE0 失败，当时判断为平板侧物理 lane0 的硬件问题，
因此封存。

本轮复查找到了新的疑点，说明那个“物理 lane0 坏了”的结论下得太早：

## 1. 主线的 NB7VPQ904M redriver 驱动存在，但没启用

```
# CONFIG_TYPEC_MUX_NB7VPQ904M is not set
```

驱动 `drivers/usb/typec/mux/nb7vpq904m.c`（`onnn,nb7vpq904m`）是主线的
Type-C SuperSpeed / DP Alt Mode 线性 redriver 驱动，会做 lane 映射、
orientation switch 和 retimer 设置。

J716F 的 `&i2c4` 里只有一行注释：

```
/* onsemi NB7VPQ904M USB redriver @ 19 */
```

**没有设备节点**。原厂 DTS 里确有 `redriver@19`（vendor compatible
`onnn,redriver`，`vdd-supply = pm8150_l16` ≈3.0V）；同机型的 postmarketOS
wiki 也把 “USB-C Redriver: onsemi NB7VPQ904M” 列为未支持且注明
“Needed to get DP Alt mode working”。

主线已有同平台实例（`qrb5165-rb5.dts`、`sm8550-qrd.dts`、
`qcs8550-aim300-aiot.dts`），把 NB7VPQ904M 作为 SS retimer/orientation
switch 接在 QMP PHY 与 Type-C connector 之间。

## 2. 当前 J716F 的 Type-C graph 也不是主线标准接法

- 当前 connector 只有 `mode-switch = <&usb_1_qmpphy>;` 和
  `orientation-switch = <&usb_1_qmpphy>;` 的 phandle 引用，没有标准
  `ports@0/1/2`（HS / SS / SBU）。
- `mdss_dp_out` 的 remote-endpoint 指到了 connector 的 `dp_connector_ep`，
  不是 `usb_1_qmpphy_dp_in`；`usb_1_qmpphy_dp_in` 只有 data-lanes，没有反向
  endpoint；`usb_1_qmpphy_out` 也没有接到任何 redriver。
- 也就是说：当时开 DP 时，**USB-C SS lane 上的 redriver 从未由 Linux 配置**。
  这足以解释/至少部分解释 lane0 时钟恢复失败，不能用“改 lane 映射/反插”
  来排除。

## 3. FSA4480（SBU/AUX 开关）启动时绑定失败

dmesg 有：

```
fsa4480 15-0043: error -ENODEV: FSA4480 not found
```

但直接用 i2c 读 0x43 的 DEVICE_ID 得到 **0xf1**（芯片应答），并且把
`15-0043` 手动 bind 到 `fsa4480` 驱动后成功出现 driver 链接（probe 通过）。
说明启动早期读 ID 的时序/重试窗口不足；驱动里已加过
`J716F-FSA-RETRY`（10 次 ×50ms）仍失败。

另外当前 DTS 的 fsa4480 节点只有 compatible/reg，没有
`vcc-supply`、`mode-switch`、`orientation-switch`、`port`，所以即使 driver
bind 了，connector 也不通过 graph 找它。

## 4. 上游 2026-10 的相关补丁（参考，不是直接解）

`drm/msm/dp: fix dead link-training fallback on Type-C boards`（Jean-Francois
Bobier，2026-10）修了 Type-C 板 link-training fallback 死代码。
但我们的复现是 lane0 在 RBR/HBR2、1/2 lane 都 CR_DONE=0；该补丁主要让
失败后能降速/降 lane，不一定能解决。可作为后续一并回移的候选。

## 5. 下一步（尚未实施）

1. `CONFIG_TYPEC_MUX_NB7VPQ904M=y`。
2. 在 `&i2c4` 加 `typec-mux@19`（NB7VPQ904M）：vcc 用 `vreg_l16a_3p3`，
   `orientation-switch` + `retimer-switch`；port@0 接 connector SS，
   port@1 接 `usb_1_qmpphy_out`（`data-lanes` 两种映射可试）。
3. 把 connector 改成标准 `ports@0/1/2`：HS 接 `usb_1_dwc3_hs_out`，
   SS 接 redriver，SBU 接 fsa4480；把 fsa4480 补齐 port/switch 属性。
4. DP 图：`mdss_dp_out ↔ usb_1_qmpphy_dp_in`，`usb_1_qmpphy_out ↔ redriver`。
5. 构建、刷机后需接 USB-C DP sink/显示器验证 lane 状态；没有 sink 时只能
   看 probe/AUX 是否通，不能验证出图。

本轮只做了调查和一次 FSA4480 手动 bind（成功，当前绑定状态为已绑定），
没有刷机。下一轮按上面步骤做实验。

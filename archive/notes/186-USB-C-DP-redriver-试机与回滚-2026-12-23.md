# USB-C DP redriver 试机与回滚（2026-12-23）

接 docs/185 的新线索，本轮试了两个实验内核：

## #107：加 NB7VPQ904M 节点 + 标准 connector graph，但保留旧的
`mode-switch = <&usb_1_qmpphy>` / `orientation-switch = <&usb_1_qmpphy>`。

- 结果：启动时 NB7 probe **deferred**：
  `i2c 4-0019: deferred probe pending: nb7vpq904m: failed to acquire orientation-switch`。
- 原因：connector 上保留了 `orientation-switch` 属性；从 NB7 的 graph endpoint
  （port0）看 remote parent 就是 connector，fwnode 匹配认为 connector 是一个
  `typec switch provider`，但 connector 从未注册成 switch，于是永久 defer。
  Typec/charger 也全部 deferred，`/sys/class/typec` 为空。

## #108：删除 connector 上的两个直接 phandle 属性（标准 graph 做法）

改完 #108 后：

- **NB7VPQ904M 绑定成功**：`/sys/bus/i2c/devices/4-0019/driver → nb7vpq904m`；
- **FSA4480 仍开机 probe 失败**：
  `fsa4480 15-0043: error -ENODEV: FSA4480 not found`；
- 因为 FSA4480 没绑定，TCPM 仍 defer，`/sys/class/typec` 为空；
- 手动 `echo 15-0043 > /sys/bus/i2c/drivers/fsa4480/bind` 后：
  - FSA4480 bind 成功，`/sys/class/typec/port0` 出现，orientation=reverse，
    power_role=source [sink]，data_role=host [device]；
  - charger、tcpm-source 重新出现，约 5 秒后 battery 恢复 Charging；
  - 但接着出现 **大量 DPU 错误**（约 266 条）：`enc32 ctl 1 reset failure`、
    `enc32 frame done timeout`、`kickoff timeout`、`wait for commit done -110`，
    `systemd-backlight@backlight:ae94000.dsi.0.service` 失败；
  - dmesg 有 `J716F-BRIDGE-HPD: status=2`。DP-1 仍是 disconnected/disabled。
- 该状态不适合留在设备上，已立即回滚：
  - `boot_a` 回写 `boot-106-goodix-wakeonly.img`（md5
    `db50df72e787c707034ee3c230cf3ebc`），重启。
  - 回滚后确认：`#106`、`[dpu error]` 计数 0、typec=reverse、DP disconnected、
    battery Charging 89%、failed units 0。
  - source 也恢复：DTS = `sm8250-lenovo-j716f.dts.before-107-dp`；
    `CONFIG_TYPEC_MUX_NB7VPQ904M` 改回 not set。

## 保存的实验材料

- `work/kernel-build/dp-redriver-108.dts.diff`
- `work/kernel-build/sm8250-lenovo-j716f.dts.dp-redriver-108`
- `work/kernel-build/boot-107-dp-redriver.img`（md5 2ed65ea05ef6e45d426751e115e193c8）
- `work/kernel-build/boot-108-dp-redriver2.img`（md5 aeeaf8c484474fb760a1fc648e9c6e54）

## 下一步要查的

1. FSA4480 开机 probe 的时序问题（手动 bind 即可成功）：做一个 late rebind
   service，或改驱动在更晚的时间重试。
2. 手动 bind FSA4480/typec 起来后为什么引发大量 `enc32` DPU 错误和
   `J716F-BRIDGE-HPD: status=2`。可能和 NB7 注册的 `drm_aux_bridge` 产生
   HPD 事件、tcpm altmode 与显示 modeset 相互作用有关；需要继续隔离：
   - 不接外接显示器时的 HPD 来源；
   - 是否禁用 aux_bridge HPD / 把 DP-1 保持 disabled 下仍错；
   - 是否 NB7 redriver 的 lane 映射/寄存器配置影响了 display PHY。
3. DP-1 没有 external sink 时无法验证 lane 训练；下次要接 USB-C 显示器/hub。

**结论：暂把 #106 作为稳定镜像；DP 实验保留在离线材料中，不再在修好
HPD/DPU 交互前刷到设备。**

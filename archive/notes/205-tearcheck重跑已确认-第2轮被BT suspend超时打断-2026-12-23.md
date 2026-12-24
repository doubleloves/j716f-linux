# tearcheck 重跑已确认；第2轮被 BT suspend 超时打断（2026-12-23）

## ftrace 设置

在 #106 上启用 function tracer，只记录：
`dpu_encoder_phys_cmd_{enable,enable_helper,disable,irq_enable,irq_disable,
atomic_mode_set,ctl_start_irq,pp_tx_done_irq}`。跑了最多 3 轮 E2E。

## 第 1 轮通过：tearcheck 重新运行

成功 iteration 的 trace：

```
191.793380/89  dpu_encoder_phys_cmd_disable
224.457375/76  dpu_encoder_phys_cmd_atomic_mode_set
224.696644     dpu_encoder_phys_cmd_enable
224.696647     dpu_encoder_phys_cmd_enable_helper
224.696663     dpu_encoder_phys_cmd_enable
224.696669     dpu_encoder_phys_cmd_enable_helper
224.696689/97  dpu_encoder_phys_cmd_irq_enable
224.696872     dpu_encoder_phys_cmd_ctl_start_irq
```

`enable_helper` 会调用
`_dpu_encoder_phys_cmd_pingpong_config` → `dpu_encoder_phys_cmd_tearcheck_config`。
即 **resume 后两条 phys 都重新做了 atomic_mode_set 和 enable_helper**，
`tearcheck_config` 也因 inlined 不能单列，但路径肯定被执行。
此前的“resume 后没重配 tearcheck”假设不成立。

## 第 2 轮：停在 suspend 10 分钟，不是 DPU 根因的新证据

第 2 轮从 23:46:43 开始：

- 23:46:47 `PM: suspend entry (s2idle)`；
- 23:46:49 ttyGS0 上的 `login` 又新建了一个 root session（serial getty
  的运行痕迹）；
- 23:47:18 `hci_uart_qca ... qca_suspend [hci_uart] returns -110`；
- `PM: Some devices failed to suspend, or early wake event detected`；
- 23:47:18 `PM: suspend exit` 后**同一秒又 `PM: suspend entry`**；
- 此后没有 RTC 唤醒记录，设备一直失联到 23:57:26（用户按电源/重启）。

所以第 2 轮没有正常 resume，不能用于 PP line-count 对比；而且这是**另一次
Bluetooth suspend 超时 + 二次 suspend**。查了前几个运行 DPU 失败的那些
boot，`qca_suspend` 并**不是**它们的共因（历史失败 boot 里没有这个报错），
所以不能把 DPU 的 PP0 卡 66 行归到蓝牙上。

## 用户重启后状态

用户已重启。新 bootid `f99c9870…`（本次会话保存的是 f99c 开头），
IP `192.168.0.127`；uptime 41s 时 #106、dpms=On、failed=0、dpu=0。
旧 boot trace 文件还在 `/root/dpu-tear-ftrace-1.txt` /
`dpu-tear-ftrace-2.txt`，已本地归档到 `work/`。

## 下一步

- 成功 trace 里没有记录 `te_rd_ptr_irq`（vblank/TE）；下一轮把
  `dpu_encoder_phys_cmd_te_rd_ptr_irq`、`handle_post_kickoff`、
  `_dpu_encoder_phys_cmd_connect_te` 加进 ftrace，确认 resume 后 master
  INTF1 的 TE/rd-idle 是否正常。
- `qca_suspend -110` 作为独立的 suspend 可靠性问题记录，不与 DPU
  PP0 问题混在一起；它只在这一次 boot 出现。

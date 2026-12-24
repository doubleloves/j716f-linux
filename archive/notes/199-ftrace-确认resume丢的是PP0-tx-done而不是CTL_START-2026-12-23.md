# ftrace：resume 失败时缺的是 PP0 tx_done，不是 CTL_START（2026-12-23）

## 设置

#106 GDM greeter，无 j716f 会话。启用：

- function tracer，filter 仅 `dpu_encoder_phys_cmd_ctl_start_irq` 与
  `dpu_encoder_phys_cmd_pp_tx_done_irq`；
- DPU tracepoints：`dpu_enc_irq_wait_success`、`dpu_enc_wait_event_timeout`、
  `dpu_enc_frame_done_timeout`、`dpu_enc_kickoff`、`dpu_enc_trigger_flush`、
  `dpu_kms_wait_for_commit_done`、`dpu_enc_phys_cmd_irq_enable/disable`、
  `dpu_enc_prepare_kickoff`、`dpu_enc_phys_cmd_pdone_timeout`、
  `dpu_enc_phys_cmd_pp_tx_done`。
- 用同一个 #111 pwrkey E2E + RTC 循环，第1次成功、第2次失败后停止。
- 完整 trace：`work/dpu-ftrace-iter-1.txt`、`work/dpu-ftrace-iter-2.txt`。

## 第1次：resume 成功

resume 后首帧（trace 时间 139.2265–139.2390）：

- `irq_enable` 了 pp=0 与 pp=1；
- kickoff/flush，然后 `ctl_start_irq` 调用**一次**，wait_event_timeout
  `rc=21 cnt=0` success；
- 随即 **pp_tx_done_irq 两次**：pp=0（139.238993）与 pp=1
  （139.239031）；
- `dpu error=0`，循环继续。

## 第2次：resume 失败

resume 后首帧（trace 时间 183.2585–183.3185）：

```
183.258542  dpu_enc_phys_cmd_irq_enable: pp=0
183.258560  dpu_enc_phys_cmd_irq_enable: pp=1
183.258901  dpu_enc_kickoff
183.258908  dpu_enc_trigger_flush: pending_kickoff_cnt=1 ctl_idx=1
            extra_flush_bits=0x800260c1 pending_flush_ret=0x800260c1
183.258925  dpu_kms_wait_for_commit_done
183.258930  dpu_encoder_phys_cmd_ctl_start_irq <- dpu_core_irq   ← 来了
183.258987  dpu_enc_wait_event_timeout: IRQ=[1,9] rc=21 cnt=0  ← 成功
183.278388  dpu_encoder_phys_cmd_pp_tx_done_irq  ← 只来一次
183.278391  dpu_enc_frame_done_cb: idx=1 frame_busy_mask=1
183.278394  dpu_enc_phys_cmd_pp_tx_done: pp=1 new_count=0
183.318488  dpu_enc_frame_done_timeout: id=32, event=2
```

**没有 pp=0 的 `pp_tx_done_irq`。** 3.5 秒后重试：

```
186.846420  dpu_enc_wait_event_timeout: IRQ=[0,8] rc=0 cnt=1
186.846431  dpu_enc_phys_cmd_pdone_timeout: pp=0, timeout_count=1,
            kickoff_count=1
```

之后 `dpu_kms_wait_for_commit_done` 等 `ctl_start` 已经 `cnt=0` 成功，
说明 **ctl_start 中断本身不是丢失的**。

## 修正上一轮的解释

上一轮动态调试里看到 `ctl_start_irq ... pending_cnt=1`，那是
wait 开始时的计数值，不能说明中断没来。ftrace 显示 ctl_start_irq
在等待前/等待中确实被调用过（第2次在同一毫秒内 cnt 变 0）。
真正缺的是 **第一次 resume 后双 DSI 的一块 pingpong 的 tx_done**：

- 失败帧只有 pp=1 的 done，pp=0 的 done 根本没触发/没被确认；
- 成功帧 pp=0、pp=1 都有 done；
- 因而 `frame_busy_mask` 的 bit 没有全清，frame_done timer 40ms 后
  触发 `dpu_enc_frame_done_timeout`，随后才进入 commit_done/ctl reset
  的次级错误链。

## 后续方向（未改动）

1. 现在要查的是 PP0 的完成事件/中断，而不是 ctl_start：
   - 双 DSI 下的 PP0 是否在首帧只收到单侧 DONE；
   - PP0 的 IRQ 寄存器状态、IRQ enable 与 pending 位在 resume 首帧
     的时序；
   - suspend 前残留的 frame_busy_mask/PP 状态是否影响 resume 首帧。
2. 这仍可能是“恢复后硬件只完成了一侧 DSI”的通用状态问题；与
   command-mode cleanup 的关系需要单独验证，不能再把 0403/0405 的
   噪声当根因。
3. 试完后未改内核；失败帧后重启清除 DPU error。当前回到 #106、
   GDM greeter、dpms=On、dpu=0，IP `192.168.0.174`，bootid
   `9a072621…`，event7 正常。

## 补充检查：PP0 callback 的注册/使能

读了 `dpu_hw_interrupts.c` 的 `dpu_core_irq_register_callback()`：

- 若该 IRQ 已有 callback，会 `WARN_ON(irq_entry->cb)` 并返回 -EBUSY；
- 若底层 `dpu_hw_intr_enable_irq_locked()` 失败会打
  `DPU_ERROR("Failed/ to enable IRQ...")`；
- 失败 boot 的完整 `journalctl -b -1 -k`（1118 行）里，没有 resume
  后的 `WARNING:`、`invalid IRQ` 或 enable IRQ 失败日志；只有 boot 时
  已有的 clk-rcg2 WARNING。

因此暂时不像“PP0 callback 注册冲突/使能失败”；还需下一轮在失败时读
`dpu_debugfs_core_irq`（每个 IRQ 的 count/cb）和
`dpu_irq_register_success` tracepoint 直接确认。重点转为 PP0 的
硬件 done 事件为什么没有在 resume 首帧产生。

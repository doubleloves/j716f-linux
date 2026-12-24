# TE/Vblank 路径正常：resume 后 te_rd_ptr_irq 持续触发（2026-12-23）

## 设置

#106，function tracer filter：
`dpu_encoder_phys_cmd_te_rd_ptr_irq`、
`_dpu_encoder_phys_cmd_connect_te`、
`dpu_encoder_phys_cmd_handle_post_kickoff`、
`dpu_encoder_phys_cmd_ctl_start_irq`、
`dpu_encoder_phys_cmd_pp_tx_done_irq`。
重新跑 RTC E2E，第一轮即出现 DPU error。

## view

resume 后的日志：

```
[ 201.691304] PM: suspend exit
[ 201.700] sensor_process crash → slpi recover
202.163129/137  dpu_encoder_phys_cmd_handle_post_kickoff   ×2
202.163133/138  _dpu_encoder_phys_cmd_connect_te          ×2
202.172394      dpu_encoder_phys_cmd_te_rd_ptr_irq
202.183353      dpu_encoder_phys_cmd_te_rd_ptr_irq
... 约每 11ms 一次，持续到 timeout 之后 ...
[ 202.222590] [dpu error] enc32 frame done timeout
[ 205.782] _handle_ppdone_timeout ... ret:-110
```

trace 里 `te_rd_ptr_irq` 从 resume 后第一帧开始一直高频触发到 205.77+，
说明：

- `handle_post_kickoff` 对两条 phys 都执行了；
- `connect_te` 对两条 phys 都执行了；
- **master 的 TE/rd-pointer 中断路径在 resume 后是正常的，并没有停掉**。
- 所以 PP0 的 INTF1 停在 66 行不是因为没有 TE 中断（至少不是整体没有）。

仍有反复出现的 `sensor_process`/SLPI crash，但成功与失败 iteration 都有。

## 状态恢复

本轮失败后还没重启（写文档时）。下一步：重启回 #106；继续从
PP0 的 INTF1 完成信号本身查（包括 DSI0 link、CTL/INTF 状态），
不再假设 TE 未恢复。

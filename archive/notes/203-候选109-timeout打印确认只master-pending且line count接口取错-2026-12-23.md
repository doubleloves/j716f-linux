# 候选 #109：timeout 打印确认只有 master pending（2026-12-23）

## 改动

#109 = #106 仅在 `dpu_encoder_frame_done_timeout()` 里加一条
`pr_err("J716F_TIMEOUT ...")`：打印 frame_busy_mask、每个 phys 的
idx/master/enable_state、pp 编号、line count、pending_kickoff_cnt、
pending_ctlstart_cnt。除超时路径的打印外无行为改动。

- 镜像：`boot-109-timeoutprint.img`，md5 `f1a2470128dc982090892931c0cac096`
- #109 启动正常，第一条 RTC E2E 就复现（23:35:43 开始，23:36:24 结束）

## 第一次抓到 timeout 时的 phys 状态

```
J716F_TIMEOUT busy=1 i=0 master=1 state=3 pp=0 line=-1 pk=1 ctlstart=0
J716F_TIMEOUT busy=1 i=1 master=0 state=3 pp=1 line=-1 pk=0 ctlstart=0

[dpu error] enc32 frame done timeout
... wait_for_idle ret:-110
```

解读：

- 两个 phys 的 enable_state 都是 3（`DPU_ENC_ENABLED`）；
- `pending_kickoff_cnt`：master/PP0 = 1，slave/PP1 = 0 —— 与
  “PP1 done 已到，PP0 未到”完全一致；
- `pending_ctlstart_cnt` 两者都是 0，CTL_START 已经被消费；
- `line=-1` 是因为打印里用的
  `phys->hw_pp->ops.get_line_count` 在 DPU major≥5 上本来就是 NULL：
  看 `dpu_hw_pingpong.c` 的 `dpu_hw_pp_init()`，它只在
  `mdss_rev->core_major_ver < 5` 才安装
  `get_line_count`/tearcheck/autorefresh 等 pingpong ops；
  SM8250 是 DPU 6.0，line count 在 **INTF** 侧。

## 下一步：改读 INTF 的 line count（#110）

不能用 pingpong 的 `get_line_count`。下一次诊断应直接调用
`phys->hw_intf->ops.get_line_count(phys->hw_intf)`（对两个 phys 都调，
不经过 cmd-mode 的 is_master 检查），以对比 timeout 时 PP0/PP1 的
line count；同时保留 state/pending 打印。

该候选仍只加诊断打印，不应改正常路径行为。之后需重启回 #106 并
再执行同样的失败捕获。

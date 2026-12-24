# DPU resume timeout：dynamic debug 对照（2026-12-23）

目标：区分 `encoder is disabled` 这一类的 wait_flush 噪声与真正的
kickoff timeout。未改内核。

## 设置

- 设备 `#106`，GDM greeter，dpms=On，无 j716f 会话。
- `/sys/module/drm/parameters/debug = 4`（DRM_UT_KMS），并用
  `/sys/kernel/debug/dynamic_debug/control` 打开
  `dpu_encoder.c` / `dpu_encoder_phys_cmd.c` / `msm_atomic.c` 的 debug。
- 跑 `/root/pwrkey109-e2e-test.py`：停正式服务 → 假 pwrkey → RTC +30s
  → suspend success → 假 wake press 被消费 → 还原。pwrkey 是 #111。
- 两次真实 RTC suspend/resume：第一次成功，第二次失败。

## 第一次：成功（22:32:32–22:33:13）

- `PM: suspend entry` 22:32:40，`PM: suspend exit` 22:33:05。
- 两侧都有 `sensor_process crash` / SLPI recover，仍成功。
- resume 后首个成功帧的关键序列（22:33:06）：
  - `cdm_irq enable=true/0`
  - `prepare_for_kickoff pp:0 pending_cnt:0`
  - `pp_tx_done_irq` 各 pingpong pending_cnt=0
  - `ctl_start_irq pending_cnt=0` 后正常完成
- `dpu error` = 0，dpms=On，假 wake press 消费成功，无二次 suspend。

## 第二次：失败（22:34:03–22:34:45）

- 同一套测试同样得到 `suspend success 0->1`、假 wake press 被消费；
  **但 resume 后出现 `dpu error`**。
- `PM: suspend exit` 22:34:36；之后的失败链：

```
dpu_encoder_phys_cmd_control_vblank_irq  enable=true/0
prepare_for_kickoff                      pp:0 pending_cnt:0
control_vblank_irq                       enable=true/1
helper_wait_for_irq pp_tx_done_irq       pending_cnt=0
prepare_for_kickoff                      pp:1 pending_cnt=0
helper_wait_for_irq pp_tx_done_irq       pending_cnt=0
helper_wait_for_irq ctl_start_irq        pending_cnt=1
control_vblank_irq                       enable=false/2
dpu_encoder_frame_done_timeout           enc32 frame done timeout
...（约 9 秒后再次 kickoff 时）
prepare_for_kickoff pp:0 pending_cnt:1
wait_for_irq pp_tx_done                 timeout, atomic_cnt=1
handle_ppdone_timeout                   kickoff timeout cnt 1 koff_cnt 1
prepare_for_kickoff                     failed wait_for_idle ret:-110
dpu_encoder_prepare_for_kickoff         ctl 1 reset
```

- 对失败窗口和成功窗口都搜索：**没有**
  `encoder is disabled`、`ctl start interrupt wait failed`、
  `wait for commit done returned -22`；这次唯一的第一现场是
  `ctl_start_irq pending_cnt=1` 之后 `frame_done_timeout`。
  因此之前把“encoder is disabled”当主因的推论不成立；0403
  的 wait_flush-before-enable 至多是次生日志/噪声。
- 两次 resume 后都有同一个 SLPI `sensor_process` crash。不能把
  失败归因于它（成功那次也有），但时序上它可能改变 DPU 恢复节奏。
- 失败之后没有立刻重新 suspend；dpms 仍 On，uptime 继续增长。
  #111 守护进程逻辑本身（awaiting_wake、无二次 suspend）再次成功。
  DPU 计时器/重试约 9 秒后才进入 ctl reset 链。

## 结论与下一步

- 目前最明确的现场是：**resume 后某次 `pending_ctlstart_cnt` 记为 1，
  但 `ctl_start` 中断在等待窗口内没有把它清 0（或在
  frame_done_timeout 之前被覆盖）**。这是间歇性事件，1/2。
- 仍需验证：
  1. 是 ctl_start IRQ 根本没来，还是 IRQ 来了但 counter/handler
     状态不对；
  2. `is_started()` 在此之前是 true/false，哪个分支；
  3. 与 `dpu_encoder_phys_cmd_disable()` 没有做 CTL cleanup、以及
     我们自定义 split-flush（同一 CTL 合并两侧 flush）是否有关；
  4. sensor crash/recovery 与 DPU 首帧的精确时间关系。
- 没有新补丁。第一次成功、第二次失败，说明任何单次“通过”都不能
  作为修好的证据；必须用重复 resume + 统一验收矩阵。
- 本轮临时启用了 DRM/debug；记录了 trace 文件到 `work/`，之后重启
  清除调试状态并恢复显示（见下）。

## 清理状态

复现后已 `systemctl reboot`。新 bootid `400cd5b5…`，uptime 105s 时
复查：dpms=On、failed=0、dpu_error=0、`/sys/module/drm/parameters/debug=0`，
Wi-Fi 已连上 `<ssid>`，新 IP `192.168.0.222`，wifi-watchdog active。
系统回到干净的 GDM greeter 状态，无残留 debug 参数。

# DPU 根因候选：CMD cleanup 与 old-active wait（2026-12-23）

只做上游对照，不改 #106。目标是把“enc32 timeout / encoder is disabled”
放回整个 msm_atomic/DPU 状态机里看，而不是再叠一个单点 workaround。

## 源码事实

- `msm_atomic_commit_tail()`（6.15.11 `msm_atomic.c:230-233`）在
  modeset enables 之前，对本次 commit 的所有 CRTC 调 `wait_flush(kms, crtc_mask)`。
- `dpu_encoder_phys_cmd_wait_for_commit_done()`：
  - `hw_ctl->ops.is_started()` 为真 → `wait_tx_complete()`；
  - 否则 → `_wait_for_ctl_start()`。
- `dpu_encoder_helper_wait_for_irq()` 发现 `enable_state == DPU_ENC_DISABLED`
  就立即返回 `-EWOULDBLOCK` 并打印 `encoder is disabled id=32 ...`。
- 6.15.11 的 `dpu_encoder_phys_cmd_disable()` 只做 tearcheck 关闭 +
  `bind_pingpong_blk(PINGPONG_NONE)` + `update_pending_flush_intf()`，
  **没有**对主 command-mode encoder 做 CTL reset、mixer 清空等共享 cleanup。
  这是视频模式和 command 模式的差别。

## 上游候选 1：wait_flush 只看 old active 的 CRTC

retroforge-linux/os-build `0403-drm-msm-wait-for-a-previous-flush-only-on-crtcs-that-were-on.patch`：

```
msm_atomic_commit_tail() 在所有 CRTC 上等 previous flush（在 enable 之前）。
一个刚被打开的 CRTC 此时 encoder 还是 disabled，所以 DPU 打 "encoder is disabled"。
改为只等 old_crtc_state->active 的 CRTC：
  wait_flush(kms, crtc_mask & get_old_active_crtc_mask(state))
```

这与我们 log 中的 `encoder is disabled ... dpu_encoder_phys_cmd_ctl_start_irq`
同名现象吻合。但 `msm_atomic_commit_tail` 对 wait_flush 的返回值是忽略的，
所以这个补丁主要去噪声；它不能单独解释后来的 frame done timeout。
是否用来定位/清理状态，要区分“误报”与“真正的 kickoff timeout”。

## 上游候选 2：command-mode disable 时做共享 cleanup

Xi Zhang，2026-10-26 系列
`drm/msm/dpu: various dpu resource allocation/release mismatch fix`（8-patch，
测试机 SM8550）第 3 个：

```
drm/msm/dpu: use common helper cleanup function in cmd mode disable
cmd mode encoder previously did not clean up dsc, or LMs during disable.
Change to use the common dpu_encoder_helper_phys_cleanup function for cmd mode disable.
```

此外 retroforge `0405` 在同一 cleanup 前加了
`hw_ctl->ops.clear_pending_flush(hw_ctl)`，并缓存 hw_mixer 以避免全局
state 在 disabling modeset 时已释放。

这比 0403 更接近“DPMS Off 后状态没有收干净，dpms_on 第一次 kickoff
frame_done_timeout”的假设。但必须谨慎：

- 它来自 SM8750/SM8550，DPU 版本高于 SM8250；
- 该系列主要是多 display 资源释放不匹配，不是 resume-specific；
- 可能影响 split DSI、DSC、CWB 等，不可直接把整套 8 个 patch 套到 #106。

## 下一步应做的统一实验（不是单点补丁）

1. 用 dynamic debug 抓一次真实 DPMS Off→On 或 s2idle resume 时的
   `enable_state`、`pending_kickoff_cnt`、`pending_ctlstart_cnt`、
   `hw_ctl->is_started`，确认日志中的 `-EWOULDBLOCK` 是否只是
   wait_flush-before-enable 的误报，以及是否另有真正 kickoff timeout。
2. 若确认是 command-mode disable 的遗留状态，再按统一 display state
   machine 设计候选组合：
   - old-active wait 去误报（低风险）；
   - command-mode cleanup（高影响，单独 A/B）；
   - `clear_pending_flush` 与 mixer 缓存（与 cleanup 同批，避免单独引入）；
   - 保留 J716F split-flush，另做 seam/DPU 回归。
3. 逐条对照 6.15.11 的函数签名与 DPU 4.x 资源布局，先写补丁但不刷。
4. 通过后只用一个 build 做 A/B；验收必须包含 DPMS 循环、s2idle 多次
   上下、双 DSI seam、电源键、OSK、传感器、内存阶梯，不以单个修复为准。

## 参考 URL

- https://github.com/retroforge-linux/os-build/pull/76
- https://github.com/retroforge-linux/os-build/blob/main/kernel/patches/0403-drm-msm-wait-for-a-previous-flush-only-on-crtcs-that-were-on.patch
- https://github.com/retroforge-linux/os-build/blob/main/kernel/patches/0405-drm-msm-dpu-reset-the-ctl-when-a-command-mode-encoder-stops.patch
- https://lists.freedesktop.org/archives/dri-devel/2026-October/608059.html
- https://lkml.iu.edu/hypermail/linux/kernel/2610.3/04337.html
- https://github.com/aaronsb/sm-x800-linux/issues/51

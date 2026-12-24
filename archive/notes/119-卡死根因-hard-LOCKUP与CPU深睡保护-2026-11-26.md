# 卡死根因排查：hard LOCKUP 与 CPU 深睡保护（2026-11-26 晚）

- 设备：Lenovo TB-J716F（SM8250-AC / 骁龙 870）
- 起点：设备反复卡死 → 已进 9008 → EDL 刷回 **`2026-11-26-golden23-nortcspam`**
- 关联：`117`（完整交接）、`118`（撕裂根因/venus）、`116`（指纹第三轮）

---

## 一、刷回过程（已完成）

| 步骤 | 结果 |
|---|---|
| 9008 端口确认 | `Qualcomm HS-USB QDLoader 9008 (COM10)` |
| 基线校验 | `boot.img` SHA256 = `f230804d…88a0`，与 MANIFEST 一致 |
| EDL 写入 | boot_a LUN4/130566 + boot_b LUN4/301434 均 `{SUCCESS}` |
| 复位启动 | `6.15.11-j716f`，`systemctl is-system-running = running`，failed=0 |
| 设备 IP | 192.168.0.65 → 之后 DHCP 变为 **192.168.0.66** |
| 服务状态 | venus 节点不存在、`j716f-venus-pm` disabled、指纹两服务 disabled |

> 刷回只动 boot 分区，userdata / 根文件系统完好（journal 历史都在）。

---

## 二、⭐ 卡死根因：证据链

### 2.1 现场一：19:55 那次（golden24，usb 供电）

```
watchdog: CPU2: Watchdog detected hard LOCKUP on cpu 3
watchdog: CPU5: Watchdog detected hard LOCKUP on cpu 6
Sending NMI from CPU 2 to CPUs 3:
rcu: 6-...0: (27 ticks this GP) idle=842c/1/0x4000000000000000 softirq=4886/4887
rcu: 7-...0: (13 ticks this GP) idle=adec/1/0x4000000000000000 softirq=14787/14789
```

- **CPU3、CPU6 同时锁死**（一个 silver + 一个 gold，说明不是单核问题）
- 从 CPU2 向 CPU3 发了 NMI，但**没有任何 `NMI backtrace for cpu 3` 输出** → 死掉的 CPU 连 NMI 都不应答，属于"核已经不在线"级别，不是普通死循环

### 2.2 现场二：20:13 刷回 golden23 之后（venus 关闭！）

pstore 的 `console-ramoops-0`（83 KB，已备份）完整记录了这次：

```
[   96.017494] watchdog: CPU6: Watchdog detected hard LOCKUP on cpu 7
[  412.157260] watchdog: CPU3: Watchdog detected hard LOCKUP on cpu 4
...
[  112.014949] watchdog: BUG: soft lockup - CPU#5 stuck for 26s! [kworker/5:0:43]
```

- 开机 **96 秒**后 CPU7 先死，412 秒时 CPU4 死
- `Modules linked in:` 里**没有 venus**（golden23 已禁）→ **直接排除"venus 引起卡死"**
- 那一串 `CPU#5 stuck [kworker/5:0:43]` 是**连锁反应**，不是独立故障：

```
smp_call_function_many_cond  ← kick_all_cpus_sync ← __text_poke
  ← aarch64_insn_set ← bpf_arch_text_invalidate ← bpf_prog_pack_free
  ← bpf_jit_free ← bpf_prog_free_deferred
```

BPF JIT 释放时要 `text_poke` 打补丁，必须 `kick_all_cpus_sync` 让**所有 CPU** 应答 IPI；
死掉的 CPU 永远不应答 → 这个 worker 在自旋里卡到 246 秒。

> 同理，20:07 那次 `soft lockup CPU#2 [sshd-auth]`（seccomp → BPF JIT）也是同一个机制。

### 2.3 关键判据：CPU 是死在 **idle** 里

- RCU stall 行里 CPU 的 `idle=XXXX/1/0x4000000000000000` 表明它处于 dyntick-idle
- 崩溃前内核日志**长时间空白**（27s → 96s 无输出），不是 panic、不是 Oops
- pstore 里没有 panic / SError / abort

→ **CPU 进入深睡后没有被唤醒**，等于"睡死"。

---

## 三、已排除的方向

| 假设 | 排除依据 |
|---|---|
| venus 引起（`118` 的结论） | golden23 已 `status="disabled"`，照样 96 秒锁死；modules 里无 venus |
| DTB 改动引起 | 反编译对比：golden20→23 只删了 3.19GHz OPP；22→23 只删 `allow-set-time`；23→24 只改 venus status。其余完全一致 |
| 3.19GHz 超频 | 已撤（`scaling_max_freq=2841600`），仍锁死 |
| 温度 | 31–35 °C，全部 thermal zone 正常 |
| 供电不足 | 电量 51%，PD 5V/3A 合约，`bq27541` 3.93V / 773mA Charging 正常 |
| 文件系统损坏 | 无 EXT4 error；`/lib/firmware`、`/usr/bin`、`/usr/sbin` 均无 0 字节文件（仅 tar/包管理常见的空文件） |
| 挂起/唤醒失败（s2idle） | 4 次启动的 journal 里 `PM: suspend` 记录为 0 条，从未挂起过 |
| 3 次内核 Oops（14:23/14:57） | 是当天 DP 调试 `unbind` 触发的 `drm_bridge_connector_*` 空指针（见 dmesg-ramoops-0/1/2），属另一条线，与本次锁死时间/形态不同 |

---

## 四、当前最可信的机制

```
psci: PSCIv1.1 detected in firmware.
psci: OSI mode supported.
psci: [Firmware Bug]: failed to set PC mode: -3        ← 固件拒绝回 PC 模式(DENIED)
CPUidle PSCI: Initialized CPU PM domain topology using OSI mode
```

> `failed to set PC mode: -3` 本身**不是**问题：SC8280XP 等 Qualcomm 平台同样如此，
> 上游已把这条从 warning 降为 info（[LKML 补丁](https://lkml.org/lkml/2022/10/26/523)），
> 标注为"固件行为，用户无从处理"。它只说明固件**只跑 OSI 模式**。

- 空闲驱动 `psci_idle`，governor `menu`，两个状态：
  - `WFI`
  - `cpu-sleep-0-0` / `cpu-sleep-1-0`（`arm,psci-suspend-param = <0x40000004>`，带 `local-timer-stop`）
- **原厂 Android DTB 里 idle-states 与主线逐字段一致**（`0x40000004`、`0x4100c244`、
  entry/exit/min-residency 360/531/3934、702/1061/4488 全同）→ 不是 DT 抄错参数
- **深睡使用频率极高**：9 分钟内 cpu0 从 38,583 次涨到 52,257 次，约 **25 次/秒**
- 固件跑在 **OSI（OS-initiated）模式**且拒绝 PC 模式；OSI + power-collapse + `local-timer-stop`
  一旦丢一次唤醒，CPU 就永远不回来（正是观测到的形态）

**结论（待验证）**：不是某个驱动崩，而是 **CPU 深睡（PSCI power-collapse）路径上的固件/时序竞态**，
频率随"进深睡次数"累积，所以表现为"用一阵子就卡死"。

---

## 五、本轮已做的处置（都在设备上）

### 5.1 锁死自愈（不再需要长按电源）

`/etc/sysctl.d/99-j716f-lockup.conf`：

```
kernel.hardlockup_panic = 1     # 检测到 hard LOCKUP → panic
kernel.softlockup_panic = 1     # 软锁死同理
kernel.panic = 10               # 10 秒后自动重启
kernel.panic_print = 16         # panic 时打印所有 CPU 回溯（为下次取证）
```

效果：再遇到锁死 → 10 秒后自动重启，且 pstore 会留下**全部 CPU 的栈**。

### 5.2 关闭深睡（对照实验 + 临时规避）

- `/usr/local/bin/j716f-cpuidle-guard.sh`：把所有 CPU 的 `cpuidle/state[1-9]*/disable` 置 1，只留 WFI
- `j716f-cpuidle-guard.service`（已 enable + 启动）
- 验证：`cpu-sleep-0-0` / `cpu-sleep-1-0` 全部 `disable=1`
- 代价：待机功耗略升（少了个位数百分比），换来不睡死
- 恢复深睡：改脚本里 `DISABLE_DEEP=0`

### 5.3 关闭 GNOME 自动挂起（防"黑屏唤不醒"这一类假卡死）

- 检查过 4 次启动的 journal：**没有任何 `PM: suspend` 记录** → 之前的卡死不是挂起造成的
- 但 GNOME 电池策略原本是 `suspend`（AC 是 `nothing`），而 `s2idle` 从未实测（见 `117` §一）
- 已改成：`sleep-inactive-battery-type = 'nothing'`（需用用户会话 D-Bus 才能写）
- 等 s2idle 真正验证过再打开

---

## 六、浸泡观测（截至 2026-11-26 20:56）

| 时间点 | uptime | 状态 |
|---|---|---|
| 20:44 部署处置 | ~960s | 之前 16 分钟深睡开着也没锁死（说明是概率性竞态，不是必现） |
| 20:56 | **1665s（27.7 分钟）** | 在线、failed=0、本次启动 `hard/soft LOCKUP = 0` 条、pstore 无新增 |

> 历史锁死间隔：短的 96 秒（开机即死），长的 67 分钟。所以 **30 分钟不锁死还不算结论**，
> 需要继续跑到 1.5–2 小时。

---

## 七、待办

| 优先级 | 事项 |
|---|---|
| P0 | 继续浸泡到 1.5–2 小时：确认关深睡后不再锁死 |
| P0 | 若仍锁死：`/var/lib/systemd/pstore/` 里会有 panic 全栈（已开 `panic_print=16`），据此定位 |
| P1 | 对照实验：临时 `echo 0 > /sys/devices/system/cpu/cpu*/cpuidle/state1/disable` 恢复深睡 → 若很快锁死，则根因坐实 |
| P2 | 正式修法方向：① 只关大核深睡（折中，省电）② 查 OSI 下 `0x40000004` 与 `0x4100c244` 的实际语义 ③ 向 sm8250-mainline 上游反馈该机型固件只跑 OSI |
| P3 | s2idle 挂起实测（现在 GNOME 自动挂起已关，不会踩雷） |

---

## 八、恢复成原样的方法

```bash
# 恢复深睡
sed -i 's/^DISABLE_DEEP=1/DISABLE_DEEP=0/' /usr/local/bin/j716f-cpuidle-guard.sh
# 恢复 GNOME 电池自动挂起（不推荐，s2idle 未验证）
#   gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-battery-type 'suspend'
# 去掉锁死自愈（不推荐）
rm /etc/sysctl.d/99-j716f-lockup.conf && sysctl --system
```

---

## 九、本轮新增/使用的脚本

| 脚本 | 用途 |
|---|---|
| `tools/edl-write-boot.ps1` | EDL 写 boot_a/boot_b（本次救砖） |
| `tools/diag-lockup.sh` | 一次抓：boots 列表、pstore、锁死关键词、服务状态 |
| `tools/diag-lockup2.sh` | 多 boot 的锁死计数与 venus/DTB 关联 |
| `tools/lockup-context.sh <boot>` | 打印指定 boot 里 hard LOCKUP 前后 130 行 |
| `tools/lockup-fetch.sh` | 各 boot 的 hard/soft/RCU 计数 |
| `tools/pstore-replay.sh` | 从 journal 里取 pstore 崩溃转存 |
| `tools/fs-integrity.sh` | EXT4 / 0 字节文件 / 固件完整性 |
| `tools/idle-inspect.sh` | cpuidle 状态、PSCI、频率、idle-states 全貌 |
| `tools/probe/deploy-guard.sh` | 部署 5.1 + 5.2 的处置 |
| `tools/probe/soak.sh [轮数]` | 浸泡观测（每 60s 记 uptime/重启/失联） |
| `tools/tab-run.sh <脚本>` | 把本地脚本推到平板执行（统一入口） |

## 十、证据归档

```
_dumps/pstore-20261126/
  console-ramoops-0      20:19 崩溃的完整 console（96s / 412s 两次 hard LOCKUP）
  dmesg-ramoops-0/1/2    14:23、14:57 的 DP unbind 空指针 Oops（另一条线）
```

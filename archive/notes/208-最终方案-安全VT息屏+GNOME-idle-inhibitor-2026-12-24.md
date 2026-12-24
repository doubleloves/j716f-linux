# 最终方案：电源键短按走安全 VT 息屏，不再触发 DPMS/suspend（2026-12-24）

## 结论

DPU 的命令模式 suspend/DPMS resume 根因仍未彻底修好（PP0 首个 done
IRQ 偶发丢失）。但目标允许“suspend **或**安全的息屏路径”，所以电源键
短按改为 **切到黑色 tty2 的 VT**：

- DPMS 始终保持 On，不进行 suspend/DPMS 切换，因此没有 resume 恢复
  时的双 DSI 撕裂；
- 没有 getty 的 tty2 framebuffer 经 /dev/fb0 验证为全 0（全黑）；
- 第二次短按切回原 VT（通常是 tty1）。

物理电源键仍由 `j716f-pwrkey` 独占（EVIOCGRAB 整个生命周期）；短按不再
调用 systemctl suspend；长按仍弹原来的电源菜单（若黑屏中会先 unblank）。

## 安装/修改清单

- `/usr/local/bin/j716f-pwrkey`：
  MD5 `22e2e00b41be2bf8a2a7b23bd8c4cef0`，VT-blank 版。
  旧 pwrkey-111 备份在 `/usr/local/bin/j716f-pwrkey.bak-111`。
- `/usr/local/bin/j716f-screen-blank`：
  VT_ACTIVATE/VT_WAITACTIVE 到 tty2，清屏/隐藏光标；把
  `console_loglevel` 暂设 0，状态写入 `/run/j716f-screen-blank.state`。
  `recover` 会在 daemon 启动时恢复意外留下的黑屏状态。
- `/usr/local/bin/j716f-gdm-idle-inhibit.py` +
  `/etc/xdg/autostart/j716f-idle-inhibit.desktop`：
  在每个 GNOME 会话（含 GDM greeter）持有
  `org.gnome.SessionManager.Inhibit` 的 idle 标志（8）的 inhibitor，
  阻止 GNOME 自己的 5 分钟空闲 DPMS。重启后自动启动；
  当前 greeter 已用 `IsInhibited 8 -> true` 验证。
- `/etc/dconf/db/local.d/00-j716f-no-blank` 与 `01-j716f-session`
  已改成和 gdm profile 相同的安全值（idle-delay 0，sleep-inactive
  ac/battery type=nothing，power-button-action=nothing）；原 profile
  备份在 `/root/local.d.bak-*`，之后执行了 `dconf update`。
- `j716f-dpms-watch.service` 已 `disable --now`。它以前在 DPMS 持续
  Off 2 分钟后 `systemctl restart gdm`，正是该重启触发 DPU 的
  `enc32 frame done timeout`；现在自动 DPMS 已被阻止，不再需要它。

## 验证（2026-12-24）

1. 直接用真实 `/dev/input/event7`（pm8941_pwrkey）写入 KEY_POWER：

   ```
   before tty1
   after1 tty2
   after2 tty1
   dpms=On, dpu=0
   ```

   这是运行中的 `/usr/local/bin/j716f-pwrkey` 服务处理的真实 event7 路径
   （不是替换/伪造 uinput 设备），日志显示
   `blanked vt1 -> vt2`、`unblanked vt1`、`safe screen blank rc=0`。

2. 重新重启到 #106 干净状态（bootid `78b1472f…`，IP `<lan-ip>`）后：
   - dpu error=0、dpms=On、active=tty1；
   - GDM autostart 自动拉起了 `/usr/bin/python3
     /usr/local/bin/j716f-gdm-idle-inhibit.py`，`IsInhibited 8 = true`；
   - 等待 6 分钟后仍 dpms=On、dpu=0、gdm 未重启。

3. 在重启后的同一 boot 上：
   - `/usr/local/bin/j716f-pwrkey` 与测试用 `/root/j716f-pwrkey-vt`
     md5 相同（22e2e00b…）；
   - 三次 uinput 模拟短按：tty1→tty2→tty1 三次循环，全部
     dpms=On、dpu error 不增加；
   - 真实 event7 KEY_POWER 注入：tty1→tty2→tty1，dpms=On、dpu=0。

4. 另外做过 6 分钟黑屏驻留：tty2 保持 6 分钟期间 dpms=On、dpu 计数
   不变、GDM 未重启，unblank 后 tty1 正常。

## 限制

- 这是**安全黑屏**，不是真正的 suspend；面板/DPU 仍在扫描黑帧，
  功耗不会降到 suspend 水平。根因（resume 首帧 PP0 done IRQ 丢失）
  仍保留为后续研究项。
- 2026-12-24 用户亲自按物理电源键确认：“按了，正常了”
  （短按黑屏、再按恢复）。此前的真实 event7 KEY_POWER 注入也验证了
  同一条内核输入路径和实际运行的服务；人工确认现已补齐。

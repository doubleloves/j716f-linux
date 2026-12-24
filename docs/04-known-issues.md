# 已知问题、未解根因与不要过度声称的事

## 1. 根因未修的显示问题

### DPMS / suspend resume 的 DPU 丢完成中断

- 现象：双 DSI command mode 下，DPMS off→on 或 suspend/resume 后，
  `enc32 frame done timeout` / `PP0 kickoff timeout` / `wait for idle
  -110`，屏幕可能撕裂。
- 已做的排查：split-flush、CMD cleanup、ftrace、timeout 延长、
  IRQ 状态打印等（docs/196–207）。均未彻底修好。
- 结论：**根因未修**。最终方案绕过——不使用 DPMS/suspend 息屏。
- 仍有：正常启动偶发 boot 阶段 DPU timeout 风暴，重新重启可恢复。

### 启动阶段 DPU 失败

多次重启中见 `enc32 ctl 1 reset failure` 循环，但 systemd 仍能
`running`；再 reboot 一次回到 dpu=0。这不是某个新服务的错（故障在
服务启动之前就出现）。

## 2. 长时间空闲死机（未定位）

- 2026-12-23 20:31 左右，GDM greeter 空闲后系统无日志死亡；pstore 无栈。
- 根因未定位。
- 新方案（不 DPMS/suspend、安全 VT 黑屏、idle inhibitor）之后长期运行
  通过，并有 4h50m 黑屏恢复记录。
- 结论是“未复现”，不是“已修”。任何“长期稳定”的声称都要用新的
  长时测试证据更新。

## 3. 显示“偏灰 / 发黄 / 对比度 / 抹布”

- 低亮度抹布是 EDO 面板固有特性；全局 LUT 无法消除空间不均匀。
- 目前已经做的缓解：自动亮度下限 50%、常用室内亮度约 79%。
- 深度校准研究：“参数能改/回读，但屏幕实际不变” **负结果**。
  PCC v4 修正、sub-block flush、真实 QDCM GC、Mutter `SetCrtcGamma`
  都试过；红色减半都没有可见效果。详见 `display-calibration/`。
- 因此本仓库**不提供**任何可声称生效的显示器 ICC/LUT 修复。

## 4. 外设与功能缺口

| 项 | 状态 | 说明 |
|---|---|---|
| USB-C DP 外接显示 | 封存 | 缺 redriver/DP PHY 链路；先前尝试回滚 |
| 指纹 | 未打通 | TEE/TA 依赖；已暂缓 |
| 摄像头 Checksum | 偶发 | Goodix 触摸 checksum 丢帧；滑动可能丢采样 |
| 摄像头负载下 AE | 慢 | 负载下拍摄 19–52s 属正常；超时设长 |
| 音频 DSP 错误 | 日志噪音 | 启动/恢复时 q6asm/q6dsp 错误，录音/播放实际正常 |
| 传感器 resume | 慢 | resume 后 SLPI 恢复需要数十秒 |
| 屏幕键盘视觉验证 | 未做 | 仅验证 gsettings 切换，未实际点输入框确认 |
| 中文候选词验证 | 未做 | 仅验证引擎安装和切换 |
| 声学/色彩测量 | 无 | 没有色度计；不能给 ΔE/CCT 数值 |

## 5. 千万不要做的事

1. 不要把“寄存器回读非零”当成颜色生效证明。
2. 不要把安全 VT 黑屏说成 suspend 或省电。
3. 不要删除 `j716f-dpms-watch` 后忘记它是**禁用**状态——如果你
   重新启用 GNOME 的 DPMS，可能重新遇到 dpms-watch 重启 gdm 的循环。
4. 不要同时改多个显示状态机变量（DPMS、suspend、DSC、PLL、venus PM）。
5. 不要直接在 root shell 里用未验证的 `reg` 读 DSPP 寄存器；
   之前读到未上电块会 panic。
6. 不要把一个短时测试叫“最终验收”；docs/193 曾“定版”后 2h 刚过死机。

## 6. 后续优先方向

- 用硬件色度计 + ArgyllCMS/DisplayCAL 建立显示基线；再验证任何 LUT。
- 对照下游 SM8250/kona 的 SDE，确认 DSPP 实际输出通路 / reg-DMA。
- 找 RM69380 面板级 gamma/DBV 命令集（不要盲发 DSI 命令）。
- 调查 long-idle 死机：记录 console/pstore/心跳；抓 `pp`/SError。
- 继续 DPU 双 DSI resume 首帧 PP0 IRQ 丢失的根因。
- 指纹 TEE/TA 与 USB-C DP redriver 是更独立的项目。

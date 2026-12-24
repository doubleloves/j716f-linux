# 63 · 剩余工作清单与本次音频调查总结

日期：2026-11-03
范围：2026-11-02 21:40 ~ 11-03 09:30 的麦克风调查 + 全机遗留项刷新

---

# 第一部分 · 音频（麦克风）调查总结

## 1. 结论速览

| 路径 | 结论 |
|---|---|
| LSM（语音/唤醒采集） | **不可行**：固件拒绝所有 v1 `OPEN_TX` 参数；v2 需要厂商 topology + ACDB 加载 |
| ADM/ASM（普通录音） | **DSP 侧不交付数据**：所有 TX 端口（QUAT/TER/PRI MI2S TX）`read_done` 均为 0 字节 |
| ES7210 codec | 寄存器已逐项对齐 Espressif 参考实现，**不是根因** |
| ACDB | 已从 `super` 分区提取到真正的厂商 ACDB（1.18MB），但解析/加载依赖闭源 `libacdbloader.so`，暂不可用 |

**最终判断**：SM8250 的 ADSP 固件在 mainline 下 TX（采集）方向不工作。
同一套 mainline 代码在 MSM8916 上录音正常（LKML 有实测），本机维基也把
ES7210 麦克风标为未通（N）。**短期建议用 USB 麦克风。**

## 2. 修复清单（本次真正改对的 bug）

| # | 问题 | 文件 | 现象 | 修复 |
|---|---|---|---|---|
| 1 | `tx_zero_copps=1` 让 TX matrix map 的 `num_copps=0` | `q6routing.c`（参数） | 所有采集 `read_done size=0` | 加 `/etc/modprobe.d/q6routing.conf`，设为 0；曾观察到一次 68 字节数据 |
| 2 | ES7210 主从位写错 | `es7210.c` | codec 实际一直是 slave（bit0），而驱动写 bit6（属于通道配置） | 改为 `reg 0x08 bit0` |
| 3 | ES7210 `0x12` 模式值非法 | `es7210.c` | 写 `0x01`（参考实现是 0x00=I2S / 0x02=TDM） | 已在线改为 0x00（驱动待改） |
| 4 | ADC 静音未解除 | 运行时寄存器 | `0x14/0x15=0x03` | 已在线清 0（驱动 mute 逻辑待改） |
| 5 | BE 被强制 48k | `sm8250.c` `sm8250_be_hw_params_fixup()` | FE 16k / BE 48k 不一致 | `QUAT MI2S Capture` 跟随 FE 速率 |
| 6 | LSM `OPEN_TX` app_id/参数错误 | `q6lsm.c` | 旧代码让 DSP 硬复位（整机重启） | app_id=2、param_size=8、等应答；但固件仍拒绝 |

## 3. 关键实验矩阵

### 3.1 LSM
| app_id | rate | 结果 |
|---|---|---|
| 2 | 16000 / 48000 | `ADSP_EFAILED (0x1)` |
| 1 | 16000 / 48000 | `ADSP_EFAILED (0x1)` |

### 3.2 ADM 采集
| 变量 | 取值 | 结果 |
|---|---|---|
| 端口 | QUAT MI2S TX (0x1007) / TER MI2S TX (0x1005) / PRI MI2S TX (0x1001) | 全部 0 字节 |
| codec | ES7210 / 无（dummy/无 codec） | 无差别 |
| 时钟主从 | codec 主 / AFE 主 | 无差别 |
| topology | NULL_COPP / NULL_POPP / DEFAULT_COPP / DEFAULT_POPP | 无差别 |
| 路由时机 `map_order` | 0 / 1 / 2 | 无差别 |
| 采样率 | 8k / 16k / 32k / 44.1k / 48k | 无差别 |
| 通道 | 1 / 2 / 4 | 无差别 |

### 3.3 正常项（已排除）
- 引脚复用：LPI `pin0-4` → `qua_mi2s_sclk/ws/data`（owner=sound），无 pinctrl 错误
- LPI MCLK：`LPASS_CLK_ID_MCLK_1` 使能、12.288MHz、用户 `15-0040`
- ADM 报文：`adm open port_id/path/topology` 正常；`matrix_id=1`、`session=1`、`copp_id=9`；DSP 无报错
- ASM：`open_read ret=0`、`enc_cfg ret=0`、`run_nowait ret=0`、read 命令均被应答（status=0x0）
- AFE：`port_start ret=0`（0x1001/0x1005/0x1007 都成功）

## 4. 资产

| 资产 | 路径 | 说明 |
|---|---|---|
| 厂商 ACDB（真） | `/home/yp/acdb/adsp_avs_config.vendor.acdb` | 1,180,989 字节，从 `super`(sda17) 偏移 ~4.5GB 提取，含 LSM 校准表 |
| 其他 ACDB | `/home/yp/acdb/extract/` | 14 个（7KB–1.1MB） |
| vendor 源码 | `/home/yp/refs/vendor-audio/` | q6asm.c(9396 行)、q6adm.c、q6afe.c、q6lsm.c、msm-lsm-client.c、apr_audio-v2.h 等 |
| 上游 ES7210 参考 | `/home/yp/refs/es7210-upstream.c`（未取到，网络受限） | 用 docs.rs 的 Espressif 实现替代 |
| 详细调查记录 | `docs/61-*.md`、`docs/62-*.md` | 时间线、dmesg、每步推理 |
| 上游报告草稿 | `docs/upstream-report-es7210-sm8250.md` | 英文，可直接发邮件/issue |

## 5. 未验证的假设（留给后来者）

1. SM8250 ADSP 的 TX 是否需要 ACDB 校准才启动 DMA（自检结果倾向于“不是”，但不能 100% 排除）
2. 是否需要 `ADM_CMD_STREAM_DEVICE_MAP_ROUTINGS_V5`（vendor 仅用于 LISTEN/压缩路径）
3. AFE TX 是否需要额外 LPASS 电源投票（RX 已证明可用）
4. 是否有 vendor-only 的 "audio PD" 初始化（q6core 侧）

---

# 第二部分 · 其他遗留项（2026-11-03 刷新）

| # | 项目 | 状态 | 备注 |
|---|---|---|---|
| 1 | **自动旋转** | ✅ 已实现（2026-11-03） | 守护进程 `j716f-rotate.py`：SLPI 加速度 → xrandr，已开机自启，详见 `docs/65-自动旋转.md` |
| 2 | **麦克风** | 已归档（2026-11-03 22:15） | ES7210/QUAT 与 WCD938x DMIC 两条路都已穷尽：前者 DSP 不出帧、后者 DMIC 无信号。需厂商内核 #522 或 USB 麦克风。详见 `docs/62-*.md` 第 25–26 节 |
| 3 | IRS2381C ToF | 暂停 | 缺厂商 imager 配置/标定/face3d 服务 |
| 4 | 三摄并发 | 未做 | 目前靠互斥脚本；需研究 CAMSS 电源/带宽/CSID 分配 |
| 5 | 相机画质 | 未调 | 需按会议软件实际观感调 AE/AWB/降噪 |
| 6 | **快充热安全** | ✅ 已实现（2026-11-03） | 软件温控服务 `j716f-charge-thermal`：按电池/PMIC 温度分级限流 + 极端断电，详见 `docs/64-快充软件温控.md` |
| 7 | A/B 重试计数 | 有缓解 | 计数器在 RPMB；PC 端 fastboot 看门狗可兜底 |
| 8 | 主线 DTS upstream | 未做 | 本机 DTS 仍是本地维护 |
| 9 | 音频自检链路清理 | ✅ 已完成（2026-11-03 09:46） | 两条自检链路已从 DTS/机器驱动删除并重刷；声卡恢复 5 条链路 |

## 当前系统状态（2026-11-03 10:10）

- **播放**：正常（自检链路清理并重启后已恢复）
- 声卡：`card 0: L2021`，5 条 DAI link（MM1–3 + Primary MI2S Playback + QUAT MI2S Capture）
- 快充温控服务 `j716f-charge-thermal.service`：enabled / active
- 麦克风服务 `j716f-microphone.service`：已 **disabled**（避免静音源/选通脚干扰）
- PulseAudio 麦克风源片段已移到 `/home/yp/backup/60-j716f-microphone.pa.disabled`
- 自动旋转守护进程 `j716f-rotate.py`：运行中，已加入 `.xinitrc` 开机自启
- `tx_zero_copps=0` 已持久化

## 建议的收尾动作（按顺序）

1. 重启恢复播放
2. 删除 DTS 里的两条自检链路（`ter-mi2s-capture-dai-link`、`pri-mi2s-capture-dai-link`）并重刷
3. 若继续音频：优先 USB 麦克风；内核方向改为“把上游报告发给社区”
4. 若做自动旋转：装 `iio-sensor-proxy` 不可行（无 IIO 设备），需写 libssc → XRandR 桥接

# 67 · 麦克风新方案：厂商原配 DEC2 单声道测试 + 备选路径

日期：2026-11-04
背景：AMIC 测试未通（doc 66）。复核厂商 mixer_paths 后发现此前测试存在盲区。

## 1. 关键发现：厂商只用 DEC2 单声道，zip 方案带我们走了 DEC0/DEC1

厂商 `android-mixer_paths.xml` 中全部麦克风路径（handset-mic/dmic2、
speaker-mic/dmic1、dmic3/dmic4…）都是同一个模式：

```
DMIC EN = Off, DMIC SEL = On
TX_CDC_DMA_TX_3 Channels = One        ← 单声道
TX_AIF1_CAP Mixer DEC2 = 1            ← 只用 DEC2
TX DMIC MUX2 = DMIC2 (或 DMIC0/DMIC3)
```

而 audio.zip（#522 内核的方案）用 DEC0+DEC1 双声道。doc 62 §25 按 zip 实测
采到"DC 台阶后归零"——**很可能 DEC0/DEC1 根本不是接麦克风的抽取器**。

时间线上的盲区：
- 11-02 用 DEC2 测过（doc 56 §4.1），但那时 DSP 还没修（read_done 全 0）；
- 11-03 DSP 修复后开始交付数据，但测试用的是 zip 的 DEC0/DEC1 路由；
- **修复后的"厂商原配 DEC2 单声道"组合从未测过。**

另外：厂商 mixer_paths 里没有任何 AMIC/MIC BIAS 字样 → Android 不使用
WCD 模拟麦，AMIC 路线（doc 66）硬件依据弱，失败符合预期，可归档。

## 2. 第一优先：厂商原配 DEC2 单声道测试（零内核改动）

注意：`wcd_capture_channels` 保持默认 **1**（若之前设成 2 请恢复，
`/sys/module/snd_soc_sm8250/parameters/wcd_capture_channels`）。

```sh
# 清掉旧路由
amixer -c L2021 cset 'MultiMedia3 Mixer TX_CODEC_DMA_TX_3' off
for dec in 0 1 3 4 5 6 7; do amixer -c L2021 cset "TX_AIF1_CAP Mixer DEC$dec" off; done

# 厂商 handset-mic 原配：DEC2 + DMIC2 + 单声道
amixer -c L2021 cset 'TX DEC2 MUX' MSM_DMIC
amixer -c L2021 cset 'TX DMIC MUX2' DMIC2
amixer -c L2021 cset 'TX_AIF1_CAP Mixer DEC2' on
amixer -c L2021 cset 'TX_DEC2 Volume' 84
amixer -c L2021 cset 'MultiMedia3 Mixer TX_CODEC_DMA_TX_3' on

# 单声道录音 10 秒，边录边说话/敲击机身
arecord -D hw:L2021,2 -c 1 -r 48000 -f S16_LE -d 10 /tmp/mic-dec2-dmic2.wav
```

判断：波形是否随声音变化。若仍是 DC/静音，依次变体重测：
1. `TX DMIC MUX2` 改 `DMIC0`（厂商 speaker-mic 用的就是 DMIC0）；
2. `TX DMIC MUX2` 改 `DMIC3`（厂商 dmic4 路径）；
3. `TX_DEC2 Volume` 试 96（+12dB）。

全部变体都无效，才能最终确认"DMIC 未贴片/无信号"，关闭此路线。

## 3. 第二优先：ES7210 改 TDM 模式（从未真正试过）

doc 62 §3 已列出但未执行：目前 `ES7210_TDM_ENABLE = DISABLE`（I2S 模式）。
4 麦阵列在厂商 Android 上很可能以 TDM 4ch 跑在 QUAT 总线上。改动：
- ES7210 驱动：reg 0x12 = 0x02（TDM），按参考实现配 TDM 时隙；
- 机器驱动/DTS：QUAT 采集链路从 MI2S 改为 QUATERNARY TDM TX 端口
  （mainline q6afe 有 TDM 端口配置），sd_mask/slot 按 4ch 对齐。
- 注意：doc 62 §21 的"所有 MI2S TX 零帧"结论若对 TDM 端口同样成立，
  则仍是 DSP 层问题，此路也会卡住——但 TDM 端口是不同配置代码路径，
  值得单独验证一次。

## 4. 第三优先：VA Capture（VA_CODEC_DMA_TX_0 + vamacro）

mainline `sm8250-mtp.dts` 用这条采板载数字麦，本机有 vamacro 节点但没建链路。
zip 脚本里也有 `VA_CODEC_DMA_TX_0` 控件（说明 #522 内核有此链路）。
加一条 `va-capture-dai-link`（cpu = VA_CODEC_DMA_TX_0，codec = &vamacro），
路由 `MultiMedia2 Mixer VA_CODEC_DMA_TX_0` + vamacro 的 DMIC 控件。
若也是 DC/静音，进一步佐证"本机没有可用的数字麦"。

## 5. 若内置麦最终仍不通：可用的替代输入

- **蓝牙耳机/耳麦（HFP/HSP）**：蓝牙已修复（doc 20/22），PulseAudio 下
  切到 HSP/HFP profile 即有麦克风，无需任何内核改动；
- **USB 麦克风/耳麦**：最稳妥；
- **USB-C 模拟耳麦**：厂商 headset-mic 走 TX_CDC_DMA_TX_4（与内置麦不同
  端口），FSA4480 + WCD MBHC 路线，需另行适配。

## 6. 附：若以后要再试 AMIC

本机 wcd938x.c 的 DAPM 路由表中 ADC→AMIC 路径**没有接 MIC BIAS 供电**，
模拟麦无偏置必然静音。其他主板的标准做法是在 audio-routing 里加
`"AMIC1", "MIC BIAS1"` 这样的连接（本机 micbias 电压已配 1.8V）。
但鉴于厂商从不使用 AMIC，此项仅作记录。

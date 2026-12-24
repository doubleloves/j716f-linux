# 54 · 内置麦克风复盘：从哪里开始更好（2026-11-01）

## 一、先把问题分层

内置麦这条链路现在有三层，必须分清“哪一层没通”：

```text
第一层：麦克风 -> ES7210（ADC）
第二层：ES7210 -> ? -> SoC QUAT MI2S
第三层：SoC QUAT MI2S -> ADSP -> ALSA
```

- 第一层：ES7210 的 I2C/驱动已经通。
- 第三层：QUAT MI2S 的 DAI/声卡/路由已经通，能 prepare。
- **第二层是未知的**：ES7210 的 I2S 到底是直接进 SoC，还是先进 DBMD8，再由 DBMD8 出 PCM。

## 二、已证实 / 已排除

| 项 | 结论 |
|---|---|
| WCD938x / TX macro DMIC2 / ACDB | ❌ 硬件不存在，之前方向错误 |
| ES7210 I2C 0x40 | ✅ 存在，驱动 probe/init 成功 |
| ES7210 直接 -> QUAT MI2S | ⚠️ 四种主从/时钟组合都 `size=0`，基本可排除“直接接 SoC” |
| DBMD8 SPI `spi0.0` | ✅ probe 成功（但 probe 只代表 SPI 控制器/子设备注册成功） |
| DBMD8 位置 | ✅ `spi@980000` = mainline `spi0`，CS0 |
| DBMD8 vdd | ✅ `vreg_l6a_1p2` 1.2V 已 enable，`dbmdx-dbmdx_regulator` 已挂上 |
| DBMD8 chip ID | ❌ 读回全 0 |
| DBMD8 VA 固件 | ❌ 因 chip ID 失败，未加载 |
| `dbmdx` platform probe | ✅ 已过 `feature-va` 检查 |

## 三、当前最可疑的点

`spi0.0` probe 成功但 chip ID 全 0，说明：

1. SPI 控制器/子设备注册没问题；
2. **DBMD8 本身没有正确响应**。

可能原因按概率排序：

1. **SPI CS/MISO/CLK 引脚或 CS 极性不对**：`spi0` 的 pinctrl 是 mainline 默认 `qup_spi0_cs/data_clk`，需要和 stock `spi@980000` 的 pinctrl 对照。
2. **reset GPIO 10 / wake GPIO 15 时序或极性不对**：驱动日志里 reset 是 `gpio560`，但没确认 DBMD8 是否真的退出复位。
3. **DBMD8 vdd 电压不对**：stock `pm8150a_l3` 反编译出的 min 值异常，需要确认是 1.2V 还是 1.8V；现在用 1.2V。
4. **DBMD8 需要特定的 boot 模式**：SPI CS/reset/wake 的上电顺序。
5. **DBMD8 根本不在录音主路径**：它可能只做 voice wake，真正录音是 ES7210 直连或另一条路。

## 四、两个假设

### 假设 A：ES7210 -> DBMD8 -> QUAT MI2S

支持：

- stock DTBO 有完整 DBMD8 节点、`va-mic-config`、`va-speeds`、固件；
- ES7210 的 QUAT pinctrl 没有 MCLK 引脚，ES7210 很可能只是 DBMD8 的 ADC；
- 厂商 `dbmdx` 驱动存在，DBMD8 是语音处理器。

反对/未知：

- 厂商 `audio_platform_info` 的 handset mic 是 `TX_CDC_DMA_TX_3`/`dmic2`，不是 DBMD8/QUAT；
- DBMD8 chip ID 一直读不到。

### 假设 B：ES7210 直连 QUAT MI2S，DBMD8 只做 voice wake

支持：

- ES7210 是四通道 ADC，本身就能直接出 I2S；
- 之前四种主从/时钟组合都失败，也可能是 SD 线/BCLK/MCLK 还没对上，而不是 DBMD8 挡住。

反对：

- ES7210 的 MCLK 来源不明；
- stock 的 `va-mic-config` 又明确把麦克风配置给 DBMD8。

### 假设 C：两条都不是，内置麦需要厂商 HAL/固件

如果 A/B 都证伪，就回到 USB 麦克风，不再投入。

## 五、从哪里开始更好

**建议先做“DBMD8 是否真的活着”的系统性验证，而不是继续调 ES7210/QUAT。**

按这个顺序，每步只回答一个问题：

### Step 1：SPI 物理层

- 对照 stock `spi@980000` 的 pinctrl（`pinctrl-0 = <0x291>`）和 mainline `spi0` 的 `qup_spi0_cs`/`qup_spi0_data_clk`；
- 确认 CS 是硬件 CS0 还是 GPIO CS；
- 确认 MISO/MOSI/CLK 的引脚号和 function；
- 用 `spi0.0` 读一个已知寄存器，看 MISO 是否有任何非 0 数据。

### Step 2：reset / wake

- reset GPIO 10：确认极性、上电时序、释放时间；
- wake GPIO 15：确认 DBMD8 是否需要 wake 才响应；
- 对照 stock 的 `reset-gpio`/`wakeup-gpio` 和 `reset_gpio_shared`。

### Step 3：vdd

- 确认 stock `pm8150a_l3` 的真实电压（1.2V 还是 1.8V）；
- 现在 `vreg_l6a_1p2` 是 1.2V，若 DBMD8 需要 1.8V，chip ID 仍然读不到。

### Step 4：DBMD8 boot 模式

- 看 stock `dbmdx` 驱动的 `spi_verify_chip_id` 期望的 IDR 值；
- 确认 DBMD8 是否需要先拉 wake/复位再读 ID；
- 用 `spi0.0` 的 `spi_verify_chip_id` 日志逐字节对比。

### Step 5：如果 chip ID 仍为 0

**停止 DBMD8 方向**，回到假设 B：

- 重新检查 ES7210 的 I2S 到 QUAT 的 SD/BCLK/MCLK；
- 用 `qua_mi2s_active` 的 pinctrl 和 stock `quat_mi2s` 对照；
- 如果还是不行，就用 USB 麦克风，不再投入。

## 六、判断

- **不建议**继续在 ES7210/QUAT 上盲试参数；
- **建议**先花一轮把 DBMD8 的 SPI/CS/reset/wake/vdd 系统核对完；
- 如果 DBMD8 仍不响应，就明确放弃 DBMD8，回到 ES7210 直连或 USB。

## 七、当前系统状态

- 声卡正常，CS35L41 播放链路正常。
- ES7210 驱动、QUAT MI2S link、DBMD8 SPI/`dbmdx` platform、vdd 都已就位。
- DBMD8 chip ID 仍为 0，内置麦未通。
- 没有待重启；下一轮先核对 DBMD8 的 SPI/CS/reset/wake/vdd。

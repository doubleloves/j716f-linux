# 226 · J716F 摄像头与传感器（IMU/ALS/霍尔等）逐文件、逐启动流程 vs 官方对照

- 设备：Lenovo TB-J716F（SM8250/Kona，iPadOS 17.7.11 21H461，UniXNU 官方 source-storage 链 + 本移植）
- 结论口径：**只读离线分析**，未构建、未刷机、未改镜像；所有证据来自本地已有镜像/固件/日志，路径见各表。
- 标注：**【已证实】**=本地文件/命令输出直接可复核；**【推断】**=多证据交叉；**【需实测】**=必须上机或在真机 rootfs 才能确认。
- 本文档路径：`/mnt/d/xiaoxinpadpro/docs/226-part-camera-sensors.md`（Windows：`D:\xiaoxinpadpro\docs\226-part-camera-sensors.md`）。

---

## 0. 一句话结论

1. **摄像头、传感器都“不驱动、不可用”，但都不会直接阻止启动。** 官方 iPadOS 用户态在完全没有这些 kext/硬件的情况下（UniXNU-qemu 同一 OS 镜像）能启动到约 120–210 进程、30 分钟无 panic；我们实测日志里也没有这些 daemon 的崩溃循环。当前启动失败点是 **SpringBoard 在 ~112–190s 的 NSInvalidArgumentException**、`IOMFBPROBE` 错误等，与本主题无关。
2. **摄像头**：硬件存在且在 Linux 下三路已验证（OV13B10 / GC5035 / S5K4H7）；但 iPadOS 相机要的是 **Apple ISP 私有栈**（`AppleH9CameraInterface.kext` / IOClass `AppleH9CamIn`，匹配 ADT `isp,s5l8960x`，用户态 `dietapplecamerad`/`mediaserverd`）。我们的 kernel prelink 里**没有**该 kext、ADT 里**没有** `isp` 节点、OS 卷里**没有** AppleH9CameraInterface.kext 文件、ISP 固件目录也不在 OS 卷。**Qualcomm CAMSS 与 Apple ISP 是两套硬件**，即使强行加 Apple kext 也不能驱动；要“能用”等价于重写 AppleCamIn/ISP 语义（数十人月级）或自写用户态相机栈。
3. **传感器**：全部运动/ALS/霍尔类传感器挂在 **SLPI（Sensor DSP）** 的 I2C/SPI 上（vendor SSC 配置：ICM4x6xx、LTR308、SX932x、BU52053NVX 霍尔、TMF8801 ToF、MMC56x3x/AK991x 磁力计等），**AP 侧 DT 没有任何 sensor 节点**；我们的 kernel **没有 SLPI/PIL/FastRPC 组件**，SLPI 固件（`slpi.mdt+b00..b20`，在 NON-HLOS.bin）从不加载 → 任何 AP 内核驱动都拿不到数据。iOS 传感器栈又依赖 `AppleSPU.kext`（SPU/IOHIDInterface）+ `AppleEmbeddedLightSensor`/`AppleALSColorSensor`，均不在我们 prelink 中。
4. **“能驱动”的最低成本**：传感器先做 **HID 事件桥 + 假数据**（可离线在 qemu 验证，3–5 人日）证明 iOS 侧链路；真数据要补 SLPI/FastRPC（90–170 人日）。摄像头先做 **CAMSS 出帧 + 自定义预览**（60–100 人日，不含平台基础设施），“iPadOS 相机 App 可用”基本不可行（数月+低成功率）。
5. **官方支持矩阵：0。** 官方 UniXNU 28 个组件、14 个 driver 目录、47 篇 driver 文档、全部 board prelink roots 中都没有 camera/CAMSS/CSIPHY/IMX/OV/S5K/SPU/IMU/ALS 相关项；官方 qemu/sheng/tb128fu 的设备记录也从未声称相机或传感器可用。

---

## 1. 方法与证据清单（本地、可复核）

### 1.1 命令/位置
- 官方组件目录：`/opt/UniXNU/components.toml`（28 个 `[[component]]`）、`/opt/UniXNU/drivers/`（14 个目录）、`/opt/UniXNU/kits/`（6 个）、`/opt/UniXNU/docs/drivers/`（47 篇 md）、`/opt/UniXNU/package/`（33 项）。
- 官方参考 board：`/opt/UniXNU-qemu/board.toml`、`/opt/UniXNU-sheng/board.toml`、`/opt/UniXNU-tb128fu/board.toml`。
- 我们设备仓库：`/opt/UniXNU-j716f/board.toml`、`/opt/UniXNU-j716f/dts/j716f.dts`。
- 我们的 EFI payload（v250）：`/tmp/v250-payload.img`，只读挂载于 `/mnt/payload`；含 `EFI/UniXNU/Payloads/kernel.macho`、`kernel.macho.adt`、`kernel.macho.trustcache`、`unixnu.toml`。
- 我们的 kernel prelink kext 清单：从 `kernel.macho` 内嵌 `CFBundleIdentifier` 字符串提取（命令见 §8）。
- iPad7 官方 kernelcache（同 OS）：`/opt/UniXNU/out/ipsw/21H461/kernelcache.decompressed`（`board.toml` 记 `kernelcache_sha256=f18b4df865405f2a287b84977d7aca745e056d656d9fc9df1662970ce2969de7`）。
- OS 卷（只读）：`/tmp/vr/os-raw.img` → `fsapfsmount -o 17408 ... /mnt/osvol`（已挂载）；SystemOS：`/tmp/vr/systemos-raw.img`（见 §1.3 限制）。
- stock 固件/DTB：`/opt/uefi-j716f/Resources/DTBs/j716f.dtb`；`/mnt/d/xiaoxinpadpro/scratch/j716f-stock.dts`（反编译，sha256 见下表）；`.../TB-J716F_..._qpst/dtbo.img`（sha256 见下表）。
- vendor 镜像：`/mnt/d/xiaoxinpadpro/scratch/super/vendor_a.img`（从 stock `super.img` 按 liblp 解出，700.7MB ext4），只读挂 `/mnt/vendor-ro`；`/mnt/nonhlos-ro` 为 stock `NON-HLOS.bin`（FAT16，TA/SLPI 固件所在）。
- Linux 侧参考（已有成功先例）：`/opt/j716f/linux-6.15.11/.../sm8250-lenovo-j716f.dts`、`docs/j716f-ubuntu/patches_kernel_linux-6.15.11-j716f-530.patch`、`/mnt/d/xiaoxinpadpro/scratch/camboots/boot-camera-wide-final.img-fdt1.dts`（历史上从工作版 boot 镜像抽出的最终相机 DTB）。
- 我们的启动日志：`/mnt/d/xiaoxinpadpro/macos-depac/work/v243-boot1.log`、`v245-full.log`、`v245-legacy.log`、`v246-chain.log`、`v246-check.log`、`v224-full.log`、`178-cdc-replay2.log`。

### 1.2 关键证据文件 SHA-256（本轮复核）
| 文件 | SHA-256 |
|---|---|
| `scratch/j716f-stock.dts`（stock boot DTB 反编译） | `3a52e083b08ac70568a327300474bc17f45ceb6430e81c1a1fc47b9ea5c0856f` |
| `scratch/stock-boot.dts`（stock boot.img 内 DTB） | `8f6702022fc91bb617a373a66e135a3678103b9770a4beb38d069126314d58c6` |
| `/opt/uefi-j716f/Resources/DTBs/j716f.dtb` | `2c0d57deb7f99a081fe4994535c51ca0362bf44b6ad5422a7300f01496f6b3ec` |
| stock `dtbo.img`（25,165,824 B） | `88ac6a7bdd30c4717819c436b73a51f7ab04612a9233270deaf13cc4a8ccae68` |
| Linux 6.15.11 J716F DTS | `69ecacb320242368fa69b9dbf3aba9b8ce7ce2221b5cfde1c9d789de84615119` |
| 我们的 `kernel.macho.adt`（v250） | `3f1817aed72042d2fdbfca4badef59c156156e6918ec3f996ec9c9c3af7f4929` |
| 我们的 `kernel.macho`（v250） | `c02eb96a9b8fe8536b13aeb58d98b0c793a73c3ce14095207d24b8349f507275` |
| 我们的 `board.toml` | `9ff0db08c0db392bcfedcff7ff4f7b5991bcf38449ed4a3c8b9dc4a1a1ca7ed7` |
| stock QPST `image/persist.img`（ZUI13） | `af5118c4cc159a59832d941b19d5a1584488a5f1302b09d11bb6576ab37e33ba` |
| vendor `kona_icm4x6xx_0.json` | `ea79cfb21fec233614b53f75581018491e68280767d025ccd2d40809f542a152` |
| vendor `kona_ltr308_0.json` | `8e83401e0aab46da011acdca9f162e0593501b76f337106f620f08ec57b423e7` |
| vendor `kona_sx932x_0.json` | `231f8d35eb25369987299476788d2afe1487b6b31702019b08f7ee6482c7c9bc` |
| vendor `kona_bu52053nvx_0.json` | `523ade4591b06a9f1799e8ca6b4d655b085e7b67cafede11f5606ee73ff8a7f0` |
| vendor `kona_tmf8801_0.json` | `fa9e06c38f5d15e4bbda94aca81e88edea57b314662ffc8e15d17c6e186feed7` |
| 相机 module bin（ofilm_ov13b10） | `aa2fb1c5e6d0e9ec2b9910109c01c77a4bace73789b5958888ffeea7b41e80ac` |
| 相机 module bin（kingcome_gc5035） | `acd8f2bbb1607d2bacc2aa37ee469ab0a43ca7f5f47b56e4b731a11edd81573d` |
| 相机 module bin（lce_s5k4h7rgb） | `503054f0b0ba55de03b97386dd7eeff6a92fdcd9982618b8d550632d9a2c887a` |
| 相机 module bin（ofilm_s5k4h7irof） | `c531515394f818e5cfcd4641c82a5d407a9a4106045eff13e5ed02062e144b75` |

### 1.3 本轮取证限制（已在正文中标注）
- `/mnt/osvol` 为 APFS FUSE 挂载，部分文件（`com.apple.dietapplecamerad.plist`、`realitycamerad.plist`、`ptpcamerad.plist`、`motiontrackingd.plist`、`locationd.plist`）读取报 `Input/output error`，只能记录**路径与文件名**；`/mnt/sysos2` 用 `fsapfsmount -o 3637248 /tmp/vr/systemos-raw.img` 可“挂上”但卷内容不可读/FUSE 服务器退出（与 lead 已知一致）；`fsapfsinfo -o 3637248` 可读元数据（卷名 `DawnUpdate21H461.J120J121J207J208SystemCryptex`，UUID `8846fe78-2910-4297-af97-d59bb6f8fc16`）。
- 历史相机工作目录 `downloads/a-camera`、`downloads/J716F-ubuntu-main` 在本轮复核时已不在原位置；相机硬件证据改用 `scratch/camboots/boot-camera-wide-final.img-fdt1.dts`（历史工作版 boot DTB 抽出）+ `scratch/dtbo/*.dts` + `/opt/j716f` Linux 树。**相机 sensor 型号/地址/电源仍可复核**（见 §2.1）。
- stock QPST 的 `persist.img` 是**空工厂默认**（`/sensors/registry/sensors_registry` 0 字节、`/sensors/sensors_settings` 0 字节），无法离线读出 J716F 实际传感器注册表；实际 sensor 列表需真机 `/mnt/vendor/persist/sensors/registry/registry/sensors_registry` 或 Android `dumpsys sensorservice`（**需实测**）。本文给出的运动传感器候选来自 vendor SSC 配置集 + 平台过滤，标【推断】。

---

## 2. 硬件事实表

### 2.1 摄像头（AP 侧 Qualcomm CAMSS，非 Apple ISP）

数据来源：`scratch/camboots/boot-camera-wide-final.img-fdt1.dts`（历史工作版最终相机 DTB）、`/opt/j716f/linux-6.15.11/.../sm8250-lenovo-j716f.dts:1118-1397`（Linux 移植最终 DTS）、`scratch/dtbo/*.dts`（stock dtbo 11 个 entry）、vendor sensor module bin（`/vendor/lib64/camera/com.qti.sensormodule.*.bin`）、`/opt/j716f` Linux 驱动。

| 位置 | 型号 / 模块 | 总线（CCI/I2C）与地址 | CSI PHY / lane / link | MCLK / RESET(GPIO) / 供电 rail | 额外器件 | 证据 |
|---|---|---|---|---|---|---|
| 后主摄 13MP AF | **OV13B10**，`ofilm_ov13b10` 或 `qtech_ov13b10`（bin 内 `ov13b10_dw9763_actuator`、`ov13b10_pdaf`） | cci0 bus0（Linux i2c-20），7-bit **0x36** | csiphy0 / 4 lane / **560 MHz**（0x2160ec00） | MCLK0 = **GPIO94** 19.2MHz；RESET = **GPIO93**；VANA=PM8009 L5 2.8V、VDIG=L1 1.2V、VIO=L7 1.8V | DW9763 VCM（AF）、PDAF；模块 bin 含 EEPROM 段 | 【已证实】Linux 6.15.11 DTS:1122-1299；working DTB:4055-4090；module bin 字符串【已证实】 |
| 后副摄 5MP 超广角 | **GC5035**，`kingcome_gc5035`（bin 内 `gc5035_eeprom`） | cci1 bus1（Linux i2c-23），7-bit **0x3f** | csiphy3 / 2 lane / 422.4–438 MHz | MCLK3 = **GPIO97**；RESET = **GPIO109**；VANA=PM8009 L6 2.8V、VDIG=L2 1.2V、VIO=L7 1.8V；另需 PM8009 **BOB** 升压 | EEPROM（`com.qti.eeprom.gc5035_eeprom.so`） | 【已证实】6.15.11 DTS:1301-1336；working DTB:4088-4234 |
| 前摄 8MP RGB | **S5K4H7**，`lce_s5k4h7rgb` | cci1 bus0（Linux i2c-22），7-bit **0x10**（最终 DTS；旧注释 0x35 为过时值） | csiphy2 / 4 lane / 366–480 MHz | MCLK2 = **GPIO96**；RESET = **GPIO78**；VANA=PM8009 L6 2.8V、VDIG=L3 1.2V、VIO=L7 1.8V | 部分模块带 EEPROM（`com.qti.eeprom.lce_s5k4h7rgb.so`） | 【已证实】6.15.11 DTS:1338-1381；working DTB:4136-4234 |
| 第 4 摄（IR？） | **未证实**。vendor ROM 同时提供 `ofilm_s5k4h7irof`、`kingcome_s5k4h7irkc` 两个 S5K4H7-IR 模块；6.15.11 DTS 注释里“parked”了一个 0x2d 的 IR 节点（csiphy1，MCLK1=GPIO95，RESET1=GPIO92），但从未 probe 成功（`-110`, chip id 读不到），最终工作版 DTB 中 csiphy1 端口为空 | 推测 cci0 bus1 或 cci1 / 0x2d | csiphy1（未启用） | MCLK1=GPIO95、RESET=GPIO92（**需实测**） | 测试 DTB 中有 `regulator-vdd-tof`（3.6V）但未链接到任何生效节点 | 【推断/需实测】6.15.11 DTS:1383-1397；working DTB 中 port@1 无 endpoint |
| 闪光灯 | **PM8150L 闪光 LED 控制器**（SPMI `pmic@5` 子节点 `led-controller@d300`，`qcom,pm8150l-flash-led`） | SPMI 0x5/0xd300 | — | — | 最终工作版 DTB 中该节点 `status="disabled"`；Linux 移植未实现闪光灯 | 【已证实】working DTB:5098-5102；【需实测】J716F 实际 LED 通道/GPIO |

**AP 侧 CAMSS/CCI 寄存器与中断**（stock boot DTB：`scratch/j716f-stock.dts`；地址/IRQ 行号见 §8）：
- `camss` 不作为一个大节点，而是分散：6×CSIPHY v1.2.1 @ `0xac6a000 / 0xac6c000 / 0xac6e000 / 0xac70000 / 0xac72000 / 0xac74000`，IRQ 477/478/479/448/86/89；`csi-vdd-voltage=1.2V`、refgen/GDSCR 供电；时钟 `cphy_rx_clk_src`/`csiphyN_clk`/`csiNphytimer_clk_src`/`csiNphytimer_clk`。
- CCI：`cci@0xac4f000`（cci0，IRQ 460，i2c0/i2c1，GPIO101–104=CCI_I2C_DATA0/CLK0/DATA1/CLK1）、`cci@0xac50000`（cci1，IRQ 271）。
- CSID/VFE：`csid0@acb5200` IRQ 464、`csid1@acc4200` IRQ 466、`csid-lite0@acd9200` IRQ 468、`csid-lite1@acdb400` IRQ 359；`ife0@acb4000`（+cam_camnoc 0xac42000）IRQ 465、`ife1@acc3000` IRQ 467、`ife-lite0@acd9000` IRQ 469、`ife-lite1@acdb200` IRQ 360；ife_0/ife_1 GDSC。
- CAMCC：`qcom,camcc@0xad00000`（`camcc-kona-v2`），提供 MCLK0–3、csiphy/csid/ife 时钟与 GDSC；`camcc` 也是 sensor MCLK 的直接 parent。
- IOMMU：CAMSS 有独立 SMMU 上下文（`client-names` 含 csiphy/cci/csid/ife）；UniXNU 已有 `ArmSmmu4K` 组件可复用（但 CAMSS 相关 SID 需实测）。
- 结论：**Qualcomm 相机链路 = CCI(I2C) + CSIPHY(MIPI D-PHY) + CSID + VFE(IFE)**；Apple 相机链路 = Apple ISP，两者寄存器/固件/用户态 ABI 完全不同。

### 2.2 传感器（全部在 SLPI/Sensor DSP 上，AP 无总线）

数据来源：vendor `/vendor/etc/sensors/config/kona_*.json`（SLPI/SSC 的 sensor 配置，`bus_type/bus_instance/slave_config/dri_irq_num` 直接给出总线与中断）、`/vendor/etc/sensors/sns_reg_config`（registry 在 `/mnt/vendor/persist/sensors/registry/registry`）、stock `NON-HLOS.bin` 内 SLPI 固件（`/image/slpi.mdt+b00..b20`，共 24 个文件）、stock AP DTB 的 SLPI PIL 节点（`scratch/j716f-stock.dts:4964/4968/5836/5852`，`qcom,firmware-name="slpi"`、`mbox-names="slpi-pil"`）。

| 候选器件 | 角色 | SLPI 总线/地址/IRQ（vendor JSON 原值） | 平台过滤（hw_platform） | 证据 / 置信度 |
|---|---|---|---|---|
| **ICM4x6xx**（InvenSense/TDK IMU） | 加速度+陀螺+温度+运动检测 | `bus_type=1`(SPI) `bus_instance=3`，`slave_config=0`，DRI IRQ **123**，`vddio_rail=/pmic/client/sensor_vddio`；orient `-x,-y,+z` | `MTP,Dragon,Surf,HDK,QRD,RCM` | `kona_icm4x6xx_0.json`；【推断】J716F(QRD) 使用 |
| **LTR308**（Lite-On ALS） | 环境光 | `bus_type=0`(I2C) `bus_instance=5`，`slave_config=83`（=0x53），DRI IRQ **122**，`vdd_rail=sensor_vdd`/`vddio_rail=sensor_vddio` | `MTP,Surf,RCM,HDK,QRD` | `kona_ltr308_0.json`；**A 线 Linux 通过 SLPI SSC 读 ALS 成功**（`docs/94...md:19`），【已证实】ALS 存在；型号 LTR308 为【推断】 |
| **SX932x**（Semtech SAR/prox） | 接近/人体检测 | `bus_type=0`(I2C) bus5，`slave_config=40`（=0x28），IRQ **64**，双 rail | `MTP,Surf,QRD,HDK` | `kona_sx932x_0.json`；J716F 是否焊有【需实测】 |
| **BU52053NVX**（Rohm 霍尔） | 霍尔（键盘/保护套） | `bus_type=0`(I2C) bus5，`slave_config=0`，IRQ **121**，单 rail | `MTP,Surf,RCM,QRD,HDK` | `kona_bu52053nvx_0.json`；平板键盘套场景【推断】存在 |
| **TMF8801**（ams ToF） | ToF 测距（可能用于人脸/唤醒） | `bus_type=0`(I2C) bus1，`slave_config=65`（=0x41），IRQ **118**，`vdd_rail=sensor_vdd`、`vddio_rail=/see/rail/eLDO` | `MTP,Dragon,Surf,HDK,QRD` | `kona_tmf8801_0.json`；与“第 4 摄/IR”可能相关【推断】 |
| **MMC56x3x**（MEMSIC 磁力计） | 磁力计 | `bus_type=0`(I2C) bus1，`slave_config=48`（=0x30），`i3c_address=20`，单 rail | `MTP,RCM,Surf,HDK,QRD` | `kona_mmc56x3x_0.json`；与 AK991x 二选一【推断】 |
| **AK991x**（AKM 磁力计，QRD 版本） | 磁力计 | `bus_type=0`(I2C) bus1，`slave_config=12`（=0x0C），单 rail | `MTP,QRD` | `kona_qrd_ak991x_0.json`；QRD 专配【推断】 |
| **BMI26x**（Bosch IMU） | 加速度/陀螺（HDK 参考） | SPI bus3，IRQ123 | `MTP,HDK`（**不含 QRD**） | `kona_hdk_bmi26x_0.json`；J716F 不太可能（QRD）【推断】 |

要点：
- vendor 的 `bus_type=0/1` 分别对应 I2C/SPI，`bus_instance`/`dri_irq_num` 是 **SLPI 侧**的 SE 编号与 SLPI GPIO，不是 AP 的 TLMM/QUP；AP DT 里也确实没有任何 sensor/i2c-sensor 节点（`scratch/j716f-stock.dts` 中 `bmi160|lsm6|icm4|ak0991|ltr308|sx932|mmc56|tmf880|bu52053|sensor@` 命中数 = **0**）。
- AP 只负责通过 **PIL/SCM 把 `slpi.mdt` 族固件加载到 Sensor DSP**，再通过 `smem/glink/qrtr + fastrpc` 与 SSC 通信；Linux 侧正是 `hexagonrpcd + libssc + ssccli` 才读到了 ALS（`docs/94...md:19`、`docs/92...md:108,259`、`docs/93...md:68-70`），且 **没有内核 IIO 驱动**（`docs/93...md:68`）——即“AP 没有直接 I2C 路径”的又一直接证据。
- J716F 究竟焊了上表中的哪几颗，必须读真机 `persist` 的 sensors registry；本地 stock `persist.img` 是空工厂模板（registry 0 字节），**无法离线确认**（【需实测】）。

---

## 3. 官方支持矩阵（相机 / 传感器）

### 3.1 官方 UniXNU：确实没有相机/传感器驱动（检索证据）

| 检索对象 | 结果 |
|---|---|
| `/opt/UniXNU/components.toml` | 28 个组件：`ArmCpu, ArmDTPlatform, ArmVirtPlatform, DarwinBoot, Adreno740, AdrenoMetal, ShengUfs, ShengHidInput, ShengNovatekTouch, QcomGeniSpi, GopFramebuffer, SoftwareAES, AppleKeyStoreState, RamBlock, VirtioMmioBlock, VirtioMmioConsole, XnuPrelink, AdrenoPM4, AdrenoFirmware, ArmSmmu4K, AirNir, VerifiedRoot, Sm8550Platform, Ath12kWifi, QcaBluetooth, QcomDwc3, ShengPreflight, QcomBaseband`。**无 camera/camss/csiphy/ISP/sensor/IMU/ALS/SPU/TEE 组件。** |
| `/opt/UniXNU/drivers/` | 14 个目录：Adreno740、AdrenoMetal、AppleKeyStoreState、ArmCpu、ArmDTPlatform、ArmVirtPlatform、DarwinBoot、GopFramebuffer、QcomBaseband、QcomGeniSpi、RamBlock、SoftwareAES、VirtioMmioBlock、VirtioMmioConsole。**无 camera/sensor 相关。** |
| `/opt/UniXNU/kits/` | AdrenoFirmware、AdrenoPM4、AirNir、ArmSmmu4K、VerifiedRoot、XnuPrelink。**无。** |
| `/opt/UniXNU/docs/drivers/` | 47 篇 md（adreno*/arm*/ath12k/qca-bluetooth/qcom-dwc3/qcom-geni-spi/sheng-*/gop-framebuffer/kexts/…）。**无 camera/camss/sensor/IMU/ALS/SPU 文档。** |
| `/opt/UniXNU/package/`（33 项） | 只有 boot/display/HID/key-store 等 C 源（BootLog、BootUiTrace、HidInput、LegacyDisplay、NativeRamBlock 等）。**无 camera/sensor。** |
| 关键词检索（限定官方源码/文档/配置） | `camss`=0 文件、`csiphy`=0、`ov13`=0、`gc5035`=0、`imx[0-9]`=0、`s5k`=0、`bmi160/lsm6/icm4x6/akm`=0；`camera` 只出现在 `/opt/UniXNU/docs/devices/*.md` 的**移植记录**里（描述“相机拍到画面”等 boot 观测），不是驱动/组件；`spu`/`iio` 的命中为误报（例如 `display-subsystem`/`PciIO`/`compiled` 的子串）。 |
| 官方参考 board prelink roots | `/opt/UniXNU-qemu/board.toml` 31 个 com.apple roots 中仅有 `com.apple.iokit.IOHIDFamily`、`com.apple.iokit.IOHIDEventDriver` 与显示/存储/网络类；**无 AppleSPU、无 AppleH9CameraInterface、无 ALS 类 kext**。`UniXNU-sheng` 在其 `os_overrides` 中 `remove` 了 `kernel.prelink.roots`（不使用 prelink roots）；`tb128fu` 的 31 项里同样只有 IOHID 两项相关。 |
| 官方 devices 表 | `/opt/UniXNU/devices.toml` 中相机相关词只命中设备代号 `camellia`；没有任何设备记录声称 camera/sensor 支持。 |

**结论【已证实】：官方没有可复用的相机或传感器组件/驱动/文档/kext root。**

### 3.2 iOS 相机/传感器栈需要的内核接口与 kext（Apple iPad7,1 / 21H461）

从 iPad7 kernelcache 的 prelink 信息提取（`/opt/UniXNU/out/ipsw/21H461/kernelcache.decompressed`，共 **238** 个 `CFBundleIdentifier` 字符串（含 kpi.* 伪 kext，下同）；我们 kernel 只有 **42** 个）：

| 栈 | Apple 官方 kext / 类 | 依赖 / 匹配 | 我们 kernel（v250 prelink） |
|---|---|---|---|
| **相机** | `com.apple.driver.AppleH9CameraInterface`（`AppleH9CameraInterface.kext`） | IOClass=`AppleH9CamIn`，IOProviderClass=`AppleARMIODevice`，IONameMatch=`isp,s5l8960x`；依赖 `IOSurface`、`corecrypto`、`IOReportFamily`、`AppleARMPlatform`；内含 `AppleH9CamInUserClient`（字符串 `09NCamInUserClient`），CISP 命令通道、ISP 固件加载、共享内存 surface/DART 映射 | ❌ 不在 42 个 kext 中；kernel 中 `AppleH9` 字符串=0、`camss/csiphy`=0 |
| **相机（显示共用）** | `com.apple.driver.AppleM2ScalerCSCDriver`（`AppleM2ScalerCSC.kext`） | IOClass=`AppleM2ScalerCSCDriver`，IONameMatch=`scaler,s5l8960x`，iOS AV/显示共用 CSC | ✅ 在我们 prelink roots（`board.toml:85`），但 provider `scaler` ADT 节点不存在，是否 probe 需查启动日志/ioreg |
| **相机用户态** | `dietapplecamerad`、`mediaserverd`、`ptpcamerad`、`realitycamerad`；框架 `CameraKit/CameraUI/CameraImagingFramework/CameraColorProcessing` 等；ISP 固件 `/usr/local/share/firmware/isp/*.dat`（dietapplecamerad 字符串内） | 通过 IOKit 打开 AppleH9CamInUserClient；由用户态把 ISPCPU 固件送内核（“Using ISPCPU firmware override file”“could not read ISPCPU Firmware file”） | OS 卷：`/usr/libexec/dietapplecamerad`(2,975,312 B)、`/usr/sbin/mediaserverd`(210,592 B)、`/usr/libexec/ptpcamerad`(405,296 B) 存在；`realitycamerad` 二进制不在 OS 卷（SystemOS/dyld 缓存，**不可读**）；frameworks 目录存在但二进制多在 dyld 共享缓存；ISP 固件目录在 OS 卷不存在 |
| **传感器（运动）** | `com.apple.driver.AppleSPU`（`AppleSPU.kext`） | 内含 `AppleSPUHIDDriver`（provider=`IOHIDInterface`，Transport=SPU）、`AppleSPUALSSealionDriver`（provider=`IOHIDInterface`）、`AppleSPUGestureDriver`，以及 AOP/haptics/ADC 等 personality；总入口 provider=`AppleARMIODevice`（`spu` 节点） | ❌ 不在 42 个中；kernel 里 `com.apple.driver.AppleSPU`/`AppleSPU.kext` 均无（仅有 IOHIDFamily 里同名类字符串的引用） |
| **传感器（ALS 等）** | `com.apple.driver.AppleEmbeddedLightSensor`、`com.apple.driver.AppleALSColorSensor`、`com.apple.driver.AppleEmbeddedTempSensor` | ALS 双路径：I2C（`AppleARMIICDevice` + `als,ct821`/`isl29023`/`tsl2561`/`tsl2581`，以及 `AppleCT711`/`AppleCT821`）或 **IOHIDInterface（SPU/CT 系列）**；温度传感器多种 I2C | ❌ 均不在 42 个中 |
| **传感器（用户态）** | `motiontrackingd`（Accessibility）、`locationd`、`CoreMotion*`/`SensorKit*`/`MotionSensorLogging` 框架（`biometrickitd` 属指纹，不在本主题） | 用户态通过 IOHIDEventSystem 从 IOHID sensor 事件取数；AppleSPU/AppleEmbeddedLightSensor 产生 HID 设备/事件 | `motiontrackingd.plist` 存在（内容不可读），二进制不在 OS 卷；`/usr/libexec/locationd` 存在（37,972,352 B）；CoreMotion/SensorKit 框架目录存在，二进制在 dyld 缓存 |
| **HID 基础设施** | `com.apple.iokit.IOHIDFamily`、`com.apple.iokit.IOHIDEventDriver` | 通用 HID 事件栈；支持 HID sensor usage（内核字符串里有 `keyboard...gyro...accel...` 汇总打印） | ✅ 两项都在我们 prelink roots；触摸/Home 已经通过 `ShengHidInput`/`NativeHidInput` 喂给原版 IOHIDEventDriver（qemu README 有描述） |

**解读**：
- 相机缺的是**整套私有 ISP kext + 用户态 daemon + ISP 固件 + ADT isp 节点**；不是单个驱动。且 Apple ISP 与 Qualcomm CAMSS 硬件不同，不能“装个 kext 就用”。
- 传感器缺的是 **AppleSPU 这一条 Apple 专用总线**；我们的设备没有 SPU 硬件。理论上可用 **自定义 kext 发布 HID sensor 设备/事件**（因为 IOHIDFamily/IOHIDEventDriver 已在），但数据来源仍需解决（SLPI/SSC，见 §4.2）。
- ALS 在 vendor 侧走 SLPI，Apple 侧走 SPU 的 HID（`AppleSPUALSSealionDriver`）或 AP I2C（我们两者都没有），所以同样要自建桥。

### 3.3 逐文件状态总表（相机 / 传感器）

| 文件/对象 | Apple iPad7 21H461 | 官方 UniXNU 参考 | 我们 OS 卷（`/mnt/osvol`，可读部分） | 我们 kernel/ADT（v250） | 结论/差距 |
|---|---|---|---|---|---|
| `AppleH9CameraInterface.kext`（`AppleH9CamIn`） | ✅ 在 kernelcache prelink（238 kext 中） | ❌ 无 | ❌ 无该 kext 文件（相机 kext 只随 kernelcache 分发） | ❌ 不在 42 个 prelink kext；kernel `AppleH9`=0 | 需加 prelink root + provider 节点；但硬件是 Apple ISP |
| `AppleH9`/`AppleH10CamIn` 相关字符串 | 仅作为用户态字符串出现 | ❌ | `dietapplecamerad` 内含 H10 ISP 服务字符串 | ❌ | J120AP 实际用 H9（kext 层）；daemon 平台选择【需实测】 |
| ADT `isp` 节点（`isp,s5l8960x`） | ✅（Apple DeviceTree 有 isp） | ❌ | — | ❌ ADT 只有 wlan/display-subsystem/bluetooth | 无 provider → AppleH9CamIn 不会匹配 |
| `dietapplecamerad` 二进制 | ✅（用户态） | 同 OS 镜像（无相机硬件） | ✅ `/usr/libexec/dietapplecamerad`（2,975,312 B） | —（用户态可执行） | daemon 在，但无 kernel 服务可打开 |
| `mediaserverd` 二进制 | ✅ | 同 OS 镜像 | ✅ `/usr/sbin/mediaserverd`（210,592 B） | — | 已在我们日志中正常启动（仅 AGX sandbox deny） |
| `ptpcamerad` 二进制 | ✅（PTP/USB 相机） | 同 OS 镜像 | ✅ `/usr/libexec/ptpcamerad`（405,296 B） | — | 与内置相机无关 |
| `realitycamerad`（plist/二进制） | ✅ plist；二进制 OS 卷未见 | 同 OS 镜像 | ✅ plist；❌ 二进制不在 OS 卷（SystemOS/dyld） | — | 需 SystemOS 可读后确认 |
| ISP 固件 `/usr/local/share/firmware/isp/*.dat` | ✅（`dietapplecamerad` 字符串列出 1820/2021/2561/…/7151） | 同 OS 镜像 | ❌ 目录不存在（可能位于不可读 SystemOS） | — | 内核侧也没有 Apple ISP 消费者 |
| Camera 框架（CameraKit/CameraUI/CameraImagingFramework 等） | ✅ | 同 OS 镜像 | ✅ 目录/Info.plist/资源；二进制多在 dyld 共享缓存 | — | 框架在，但没有相机服务 |
| `AppleSPU.kext` | ✅ 在 kernelcache prelink | ❌ 无 | ✅ 目录存在（PlugIns 可见；Contents/Info.plist 读取受限，sealed/部分不可读） | ❌ 不在 42 个 prelink kext | 无 SPU 硬件；kext 加进去也 probe 不到 |
| `AppleEmbeddedLightSensor.kext` | ✅ 在 kernelcache prelink | ❌ 无 | 未见（随 kernelcache 分发） | ❌ | Apple SPU/CT 路径不可用 |
| `AppleALSColorSensor.kext` | ✅ 在 kernelcache prelink | ❌ 无 | 未见 | ❌ | 同上 |
| `AppleEmbeddedTempSensor.kext` | ✅ | ❌ 无 | 未见（`AppleTemperatureSensor.kext` 在本 OS 卷是否有文件未作为重点核验） | ❌ | 非本任务重点 |
| `IOHIDFamily.kext` / `IOHIDEventDriver` | ✅ | ✅（官方 roots 两项） | ✅ 目录存在 | ✅ 在 42 个 prelink kext；触摸路径已工作 | **唯一现成的传感器落点** |
| ADT `spu`/`sensor` 节点 | ✅ Apple DeviceTree 有 SPU/HID sensor 设备 | ❌ | — | ❌（`spu`/`sensor` 字符串命中 0） | 无 provider；AppleSPU 不匹配 |
| `motiontrackingd`（plist/二进制） | ✅ plist；二进制 OS 卷未见 | 同 OS 镜像 | ✅ plist（内容 I/O error）；❌ 二进制不在 OS 卷 | — | 需 SystemOS；当前日志未见其 exec |
| `locationd` 二进制 | ✅ | 同 OS 镜像 | ✅ `/usr/libexec/locationd`（37,972,352 B） | — | 无 sensor 数据时功能缺失 |
| CoreMotion / SensorKit / MotionSensorLogging 框架 | ✅ | 同 OS 镜像 | ✅ 目录存在；二进制在 dyld 缓存 | — | 等待 sensor 事件 |
| 我们自定义 HID sensor kext（计划） | — | — | — | ❌ 尚未实现 | 建议第一个离线实验（S0） |
| SLPI 固件 `slpi.mdt + slpi.b00..b20 (+jsn)` | 24 个匹配文件在 stock NON-HLOS（`/image/`） | 同 stock 固件 | —（固件在 modem/NON-HLOS，不在 OS 卷） | ❌ 我们的 kernel 无 PIL/SLPI 驱动，不加载 | 传感器数据源缺失的关键 |
| vendor SSC 配置（`kona_*.json`） | 同 stock vendor | 同 stock vendor | vendor 镜像 `/etc/sensors/config/`（可从 `scratch/super/vendor_a.img` 只读挂载） | —（我们未使用） | 已确认 6 类候选器件与 SLPI 总线/IRQ |
| 真机 sensors registry（persist） | 设备 `/mnt/vendor/persist/sensors/registry/registry/sensors_registry` | — | 本地 stock QPST `persist.img` 中为空（0 字节） | — | **需实测**：才能确定实际焊了哪几颗 |

---

## 4. 逐启动流程对比（相机 / 传感器）

### 4.1 相机：Apple 原厂 vs UniXNU 官方参考 vs 我们（逐步骤）

| # | 步骤/所需文件 | Apple iPad7 21H461 | UniXNU 官方参考（qemu/sheng/tb128fu） | 我们 j716f（v250） | 缺失/风险 |
|---|---|---|---|---|---|
| C1 | 启动器把 ADT 交给 XNU；ADT 含相机节点 | Apple DeviceTree（j120ap）有 `isp`/camera 相关节点 | qemu ADT 只有平台/显示/HID；无 isp | `kernel.macho.adt`（sha 见 §1.2）只有 `wlan/display-subsystem/bluetooth` 三个 arm-io 子设备；`isp` 节点 **不存在**（“isp”字符串命中均为 `display-subsystem` 子串） | ❌ 无 isp 节点 → AppleH9CamIn 无 provider |
| C2 | kernel prelink 含相机 kext | `com.apple.driver.AppleH9CameraInterface` 在 238 kext 中 | ❌ 不在官方 roots（qemu 31 个 com.apple roots） | ❌ 不在我们 42 个 prelink kext 中 | ❌ 需加入 prelink roots；但加入后仍无匹配 provider（见 C1）与 ISP 硬件（见 C7） |
| C3 | IOKit 匹配：`AppleH9CamIn` 绑到 `AppleARMIODevice` 的 `isp,s5l8960x` | 由 Apple ISP 设备节点匹配 | —（无） | 无节点、无 kext → 无 `AppleH9CamIn` 服务 | ❌ 无服务 |
| C4 | 用户态 launchd 启动相机 daemon | `dietapplecamerad`（本 OS 卷里是这条，二进制含 H10 系列 ISP 字符串）、`mediaserverd`、`ptpcamerad`、`realitycamerad`（plist 存在） | 官方 qemu 同 OS 用户态，无相机硬件/kext 时系统仍启动 | OS 卷有 dietapplecamerad/mediaserverd/ptpcamerad 二进制与 plist；`realitycamerad` 二进制不在 OS 卷；我们的启动日志（v243/v245/v246）在捕获窗口内**没有**这些 daemon 的 exec 记录（相机 daemon 多为按需启动，非 boot 必需） | 无服务可打开时 daemon 会失败但**未观察到 boot 期崩溃循环**；打开相机 App 时的行为【需实测】 |
| C5 | 相机 daemon 读取 ISPCPU 固件 | 从 `/usr/local/share/firmware/isp/<arch>_XX.dat`（dietapplecamerad 字符串列出 1820/2021/2561/…/7151 等）读取，送 kernel | — | OS 卷 `/usr/local/share/firmware` 不存在；SystemOS cryptex 不可读（无法确认固件是否在那里） | ❌ 固件路径缺失/不可确认；且即使有，内核侧无 Apple ISP 消费者 |
| C6 | 打开 `AppleH9CamInUserClient`、CISP 命令、IOSurface 取帧 | 用户态 `AppleH9CamInUserClient` + IOSurface + 共享内存 | — | 无 user client 类、无 IOSurface 相机服务（IOSurface 本身在 prelink 中） | ❌ 无私有 ABI |
| C7 | 硬件：ISP/CSI/传感器 | Apple ISP（A10X H9）+ 相机 sensor 走 Apple ISP 通道 | — | Qualcomm CAMSS/CCI/CSIPHY；stock DTS 节点齐全；Linux 有实机成功先例（OV13B10/GC5035/S5K4H7） | ❌ XNU 无 CAMSS/CCI/CSIPHY/CSID/VFE 驱动，也无 GPIO/RPMh/regulator/CAMCC 通用基础设施；Linux 驱动可作参考（camss.c 3578 行、vfe 2130、csiphy 845、csid 1441、cci 821、sensor 每颗 ~1–1.7k 行） |
| C8 | 相机 App/AVFoundation 枚举与预览 | 有摄像头 | qemu 无相机，无 panic | `mediaserverd` 正常启动（日志有 exec/signature accepted），但无相机设备可枚举 | 【推断】App 会表现为“无相机/黑屏/不可用”，不会崩系统；需实测确认 Camera/FaceTime/扫码行为 |

**相机结论**：
- 缺的不是“一个驱动”，而是 **Apple ISP 栈 + 用户态 ABI + ISP 固件 + ADT 节点** 一整条；而且 Qualcomm CAMSS 与 Apple ISP 硬件不兼容。
- 可做的是“**另起炉灶**”：XNU 写 CAMSS 驱动（CCI/CSIPHY/CSID/VFE），出 Bayer 帧，再自写用户态预览/拍照 App（不经过 AVFoundation）。这与“iPadOS 正常用相机”不是一回事。

### 4.2 传感器：逐步骤对比

| # | 步骤/所需文件 | Apple iPad7 21H461 | UniXNU 官方参考 | 我们 j716f（v250） | 缺失/风险 |
|---|---|---|---|---|---|
| S1 | ADT 节点 | Apple DeviceTree 有 `spu`（SPU 协处理器）与 SPU/HID sensor 子节点、ALS/I2C 节点 | 无 | 我们的 ADT 无 `spu`/`sensor`/`als` 节点（`spu`/`sensor`/camera 字符串命中 0；`isp` 为 `display-subsystem` 误报） | ❌ 无 provider 节点 |
| S2 | 内核 kext | `AppleSPU.kext`（`AppleSPUHIDDriver`/`AppleSPUALSSealionDriver`/`AppleSPUGestureDriver`…）、`AppleEmbeddedLightSensor.kext`、`AppleALSColorSensor.kext`、`AppleEmbeddedTempSensor.kext` 在 iPad7 prelink 中 | 无（官方 roots 只有 IOHIDFamily/HIDEventDriver） | ❌ 均不在我们 42 个 prelink kext 中 | ❌ 无 Apple SPU/ALS kext；且无 SPU 硬件（即使加 kext 也 probe 不到） |
| S3 | IOHID 事件栈 | IOHIDFamily/IOHIDEventDriver 接收 SPU/ALS HID 设备事件；CoreMotion/IOHIDEventSystemClient 消费 | 官方 roots 含 IOHIDFamily/IOHIDEventDriver（qemu 以此接 virtio 输入） | ✅ 我们 prelink 也含这两项；`ShengHidInput`/`NativeHidInput` 已把触摸/Home 喂给原版 IOHIDEventDriver；内核字符串中有 `keyboard...gyro...accel...` 的 HID 汇总格式，说明通用 HID sensor 事件类型存在 | ✅ HID 基础设施可用；**可作为“自定义 sensor kext → iOS 事件系统”的落点** |
| S4 | 硬件数据源 | Apple SPU（A10X 传感器协处理器）+ 传感器 I2C/SPI 到 SPU | 无（qemu 无传感器硬件） | 传感器全部在 **SLPI/SSC**：vendor SSC JSON 的 bus/IRQ 是 SLPI 侧；AP DT 无 sensor 节点；`slpi.mdt+b00..b20` 在 NON-HLOS.bin（24 个文件）；我们 kernel 无 PIL/SLPI/rpmsg/glink/fastrpc 组件 → **SLPI 固件不加载、SSC 不可达** | ❌ 无数据通路；这是传感器“能用”的最大前置（比写 HID kext 大得多） |
| S5 | 用户态 daemon/框架 | `motiontrackingd`（plist 在 OS 卷，内容不可读；二进制不在 OS 卷→SystemOS/dyld）、`locationd`（OS 卷有 37.9MB 二进制）、CoreMotion/SensorKit/SensorKitSupport 框架（`biometrickitd` 属指纹，不算传感器） | qemu 同 OS 用户态无这些 kext/硬件时仍能启动（README 记录 120–210 进程、30 分钟无 panic） | 我们的 v243/v245/v246 日志捕获窗口内**没有** motiontrackingd/locationd 的 exec 记录（可能与捕获时长/按需启动有关）；OS 卷中 locationd 存在 | 【推断】无 sensor 事件时 CoreMotion/motiontracking/自动旋转不可用；未见 boot 崩溃循环；具体 daemon 何时启动、是否报错【需实测】 |
| S6 | 传感器专用能力（自动旋转/指南针/霍尔键盘检测/环境光） | 通过 SPU HID / CoreMotion / 对应 daemon | 无 | 无数据通路 + 无 Apple kext → 全部不可用。A 线 Linux 通过 `hexagonrpcd+libssc+ssccli` 读到了 ALS（自动亮度），证明 **SLPI/SSC 是唯一现实路径**（`docs/94...md:19`）；B 线没有启用 | 【已证实】Linux 侧 ALS 可用；XNU 侧需 SLPI/FastRPC + 自建 HID 桥【推断】 |
| S7 | 霍尔/键盘套（BU52053NVX） | Apple 用自身 HID/传感器路径（本项目未在 OS 卷找到对应 daemon 细节） | 无 | vendor 有霍尔配置（SLPI I2C bus5/IRQ121）；UniXNU 键盘套/触控板路径未涉及霍尔（我们的 `ShengHidInput` 只做触摸） | ❌ 需 SLPI 数据 + 自定义 HID 事件（或 vendor 专用 usage）；**需实测** J716F 是否有霍尔 |

**传感器结论**：
- iOS 原厂栈（AppleSPU + AppleEmbeddedLightSensor/ALSColorSensor）不可移植（无 SPU 硬件）；
- 但 **IOHIDFamily/HIDEventDriver 在我们 kernel 中是现成的**，所以“自定义 kext 发 HID sensor 事件”在协议层可行；
- 真正瓶颈是**数据源**：所有 sensor 在 SLPI 上，必须先把 SLPI 固件加载 + QRTR/GLINK/FastRPC/SSC 客户端打通（Linux 的 `hexagonrpcd+libssc+ssccli` 就是这条通路的用户态部分）。

---

## 5. 启动风险分析（缺失驱动 = 无功能，还是拖慢/崩溃循环？）

### 5.1 结论
- **不会阻止启动（强证据）**：UniXNU-qemu 使用同一份 iPadOS 17.7.11 用户态，`board.toml` prelink roots 中没有 AppleSPU/相机/ALS kext，也没有相应硬件；README 记录“约 120 进程（无显示）/ 约 210 进程（HVF+显示）”“30 分钟无 panic”。官方 qemu 的 panic 表只覆盖 trustcache/SystemOS/Data/watchdogd(vmm-present)，**没有相机/传感器**。
- **我们自己的日志同样没有出现相机/传感器 daemon 的崩溃循环**：`v243-boot1.log`、`v245-full.log`、`v245-legacy.log`、`v246-chain.log`、`v246-check.log` 中 `dietapplecamerad`、`motiontrackingd`、`AppleSPU` 等关键字命中均为 0；`mediaserverd` 正常 exec/signature accepted（仅有 AGX/Metal 的 sandbox deny，与相机无关）。`v224-full.log`（能进系统的旧链）中同样没有这些 daemon 的启动记录。
- **相机/传感器 daemon 大多是按需/延迟启动**：dietapplecamerad 通常由相机使用触发（launchd on-demand/XPC），因此“开机时不崩”不代表“用相机时不崩”；打开 Camera App/扫码/视频通话时会走到缺失的 IOService，表现为失败/黑屏/功能不可用，是否触发 daemon 反复重启**【需实测】**。
- **当前真正的启动失败与本主题无关**：`v246-chain.log`/`v246-check.log` 显示 SpringBoard 在 ~112–190s 因 `NSInvalidArgumentException: *** -[__NSSetM removeObject:]: object cannot be nil` 崩溃（`exit 235/218 SpringBoard status 0x6 reason 2/0x6`），另有 `IOMFBPROBE pid=56 sel=6 st=0xe00002d5`；`v245-full` 也类似。这是当前链条的独立 bug，不应归因于相机/传感器缺失。
- **需要警惕的新增风险**（若我们主动加 Apple kext）：
  - 只把 `AppleH9CameraInterface`/`AppleSPU` 等加入 prelink roots、**不建 provider 节点** → kext 不会 probe（安全，可作为离线 A/B 实验）；
  - 若在 ADT 里伪造 `isp`/`spu` 节点并把 Apple kext 匹配上 → 它会访问不存在的 Apple ISP/SPU 寄存器/固件，可能 panic（**禁止**）；
  - 若自行实现 `AppleH9CamInUserClient` 假 ABI，需保证 user client 生命周期/共享内存正确，否则 daemon 可能陷入崩溃循环（设计上要 fail 干净）。

### 5.2 关于内核 strings 计数的解释（lead 的起点数据）
我们 v250 `kernel.macho`（sha 见 §1.2）里：
```
camss=0  csiphy=0  camera=51  cami=12  imx=5  s5k=0  ov13=0  gc5035=0
bmi160=0 lsm6=0 icm4=0 gyro=4 accelerometer=0 sensor=55 spu=66 AppleSPU=12
IOHID=178 IOHIDEventDriver=7 IOHIDFamily=5 als=320（“also/false” 误报）
```
- `camera`/`sensor`/`IOHID` 大量命中来自 **prelinked 的 Apple 用户态兼容 kext**（Sandbox 的 profile/entitlement 字符串、IOHIDFamily 的 HID sensor usage/事件格式、XNU 的 exclaves_sensor.c 等），**不是相机/传感器驱动**；
- `spu`/`AppleSPU` 命中来自 **IOHIDFamily/内核中的 AppleSPU HID 类名字符串**（`AppleSPUHIDDriver/Device` 等）以及显示/电源相关字符串（`iomfb_RuntimeProperty_*SPUC*`），**AppleSPU.kext 本身不在我们的 42 个 prelink kext 中**（`com.apple.driver.AppleSPU` 精确搜索=0）；
- `gyro=4` 来自 HID 汇总打印与相关字符串；`imx=5` 为无关子串误报；**camss/csiphy/sensor 型号全为 0** 的结论不变。

---

## 6. 可行性工作清单（达到“能驱动、能使用”）

> 工作量按“单人、熟悉本平台、有 Linux 参考代码”估计，单位人日；风险：低/中/高。

### 6.1 摄像头

| 阶段 | 内容/文件 | 可离线验证 | 人日 | 风险/依赖 |
|---|---|---|---|---|
| K0 | 平台基础：TLMM GPIO/pinctrl（CCI pin GPIO101–104、reset 93/78/109、MCLK 94/96/97）、RPMh regulator（PM8009 L5/L1/L2/L3/L6/L7、BOB；PM8150 L5A/L9A）、CAMCC 时钟/PLL（MCLK0–3，csiphy/csid/ife 门控） | 寄存器初值可对 Linux/stock DTS 离线比对 | 15–25 | 高；当前 UniXNU 无通用 GPIO/时钟/regulator 组件，需新建 |
| K1 | CCI 控制器驱动（`i2c-qcom-cci` 语义）：cci0/cci1、IRQ 460/271、i2c0/1 速率 100k/400k/1M | 逻辑仿真/寄存器序列审查 | 5–8 | 中 |
| K2 | CSIPHY v1.2.1（6 实例，先用 csiphy0/2/3）初始化、PLL/lane 配置、上电时序 | 离线检查序列 vs Linux | 8–12 | 中 |
| K3 | CSID480 + VFE480/lite（csid0/1、ife0/1/lite0/1）配置、RDI 到内存 DMA、中断处理 | qemu 不能模拟，需实机；可用 Linux 等价序列先审 | 15–25 | 高 |
| K4 | sensor 驱动（先 OV13B10；后 GC5035/S5K4H7）：I2C 寄存器序列、MCLK/rail/reset 控制、stream on/off | Linux 驱动/已实测序列可作对照 | 每颗 5–10 | 中 |
| K5 | 帧输出与用户态接口：IOUserClient 暴露帧缓冲（IOSurface 或自定义）、简单去马赛克（CPU/GPU）、预览/拍照工具 | 可先做“GOP 帧缓冲显示/串口 dump” | 10–15 | 中 |
| K6 | （可选）AF/闪光灯/EEPROM：DW9763 VCM、PM8150L flash LED、EEPROM 校准 | 离线比对 vendor bin | 5–10 | 低–中 |
| C-APPLE | Apple 相机 App/AVFoundation 可用：需要 AppleH9CamIn ABI + CISP 协议 + ISP 固件语义重写/仿真 | 只建议先做 **5–10 人日协议侦察 spike** | 60–150+，成功率低 | 高；不建议近期投入 |
| **合计** | 自定义相机（单路 → 三路预览） | — | **60–100 人日（不含平台基础）** | 高 |

### 6.2 传感器

| 阶段 | 内容/文件 | 可离线验证 | 人日 | 风险/依赖 |
|---|---|---|---|---|
| S0 | HID 传感器桥（假数据）：自定义 kext（payload `[[entry.kext]]`，见 `docs/drivers/kexts.md`）发布 IOHIDEventService/IOHIDDevice，按 HID sensor usage 发 accelerometer/gyro/ALS 事件；先接固定/正弦数据 | **可以**：用 UniXNU-qemu + 同一 OS 镜像启动，验证 CoreMotion/IOHIDEventSystem 是否收到事件（现有 NativeHidInput 已成功路径） | 3–5 | 低–中；需确认 kext 加载路径（prelink vs kext bundle loader revision） |
| S1 | SLPI 固件加载：PIL/SCM（`qcom,pil-tz-generic`，firmware `slpi.mdt+b00..b20`，来自 stock NON-HLOS）、SMEM/IPCC mailbox（`slpi-pil`）、GLINK/QRTR | 无实机不可验；可离线核对 stock DTS 与固件文件 | 40–80 | 高；依赖 SCM/SMEM/IPCC 基础设施（当前都没有） |
| S2 | FastRPC 驱动（ADSP/SLPI 的 fastrpc 通道） | 同上 | 15–40 | 高 |
| S3 | SSC/Sensor 客户端：移植/重写 `libssc`/`ssccli`/`hexagonrpcd` 的 Darwin 版，读 vendor SSC 配置（ICM4x6xx/LTR308/SX932x/BU52053NVX/TMF8801/MMC56x3x），把样本送 S0 桥 | 需 S1+S2 完成 | 20–40 | 高 |
| S4 | 每颗 sensor 的标定/坐标系/用途接入（自动旋转、指南针、霍尔键盘、环境光） | 实机 | 5–10/功能 | 中 |
| **合计** | 传感器“能用”（先 accel/gyro/ALS） | — | **90–170 人日** | 高 |

### 6.3 最小可用顺序（建议）
1. **先做 S0（HID 假数据桥）**：3–5 人日，qemu 可完全离线验证，能确认 iOS 侧 CoreMotion/HID 是否需要额外 entitlement/标识；这是整个传感器路线的“协议可行性”探针。
2. **摄像头离线 spike（2–3 人日）**：从 Linux 6.15.11 回归差分出 CAMSS/CCI/CSIPHY/CSID/VFE 的寄存器上下电序列；检查 UniXNU 现有 Adreno/显示驱动里是否已有可复用的 clock/regulator 硬编码模式。
3. 若目标是“iPadOS 正常用”，**建议优先 WiFi/BT/音频/电源**；相机排在其后；传感器/相机都作为独立里程碑，不阻塞主线。
4. 不要做：把 AppleH9CameraInterface/AppleSPU 塞进 prelink 并伪造 provider 节点；不要把 ISP 固件/Apple 相机 ABI 逆向作为近期承诺。

### 6.4 可离线验证项（无需真机）
- 官方/我们预链接 kext 集合差分（已在本轮完成，见 §3.2）。
- 把我们自己的“假 sensor HID kext”或“CAMSS 寄存器桩”打进 payload，在 UniXNU-qemu 上验证加载/不 panic；检查 `ioreg`/日志。
- 解析 stock DTS/dtbo、vendor SSC JSON、sensor module bin、SLPI 固件文件列表与 hash（本轮已完成）。
- 对比 Linux 6.15.11 相机驱动的寄存器序列与 stock DTS 的时钟/电源/GPIO 定义，产出 XNU 驱动寄存器清单。
- 解包 iPad7 kernelcache 的 prelink 信息，静态检查 AppleH9CamIn/AppleSPU 的依赖/匹配类（本轮已完成）。
- 检查 launchd plists 的平台限制（需 SystemOS 可读；当前受限）。

---

## 7. 最终结论：当前是否阻启动？离“能用”差哪些文件/流程？

### 7.1 会不会阻启动？
**不会。** 证据链：
1. 官方 qemu 用**同一 OS 用户态**、无相机/传感器 kext、无对应硬件，能长期稳定启动（`/opt/UniXNU-qemu/README.md` “State” 表；并明确列出其它缺失项才会 panic，未列相机/传感器）。
2. 我们 v243/v245/v246 启动日志中相机/传感器 daemon 没有出现、更无崩溃循环；`mediaserverd` 正常启动。
3. 我们 kernel 的缺失项是“功能 kext”而非“启动必需 kext”；ADT 无相应节点，kext 不会 probe（未加载 ≠ panic）。
4. 当前真实失败点是 SpringBoard 崩溃（NSInvalidArgumentException）和 `IOMFBPROBE` 错误，与相机/传感器无关（【已证实】v246/v245 日志）。
5. 需要在“用相机/用运动传感器”时才会暴露的失败（App 打开相机、自动旋转、指南针、键盘霍尔）应表现为功能缺失/黑屏，是否触发 daemon 重启循环【需实测】。

### 7.2 离“能用”差哪些文件/流程
**相机（差整条 Apple ISP 栈，且硬件不兼容）：**
1. iPad7 kernelcache 中的 `AppleH9CameraInterface.kext`（含 `AppleH9CamIn`/`AppleH9CamInUserClient`）——**未加入我们 prelink**；
2. ADT 中的 `isp` 设备节点（`isp,s5l8960x`）——**没有**；
3. 用户态 `dietapplecamerad`/`mediaserverd`/`ptpcamerad` 等对我们设备可用——daemon/框架**存在**，但缺少可打开的 kernel 服务；
4. ISPCPU 固件文件 `/usr/local/share/firmware/isp/*.dat`——OS 卷**没有**（可能在 SystemOS，当前不可读）；
5. 内核侧没有 Apple ISP/AAP 的 MMIO/固件消费者（也不会有，硬件不同）；
6. 若走自研路线：CAMSS/CCI/CSIPHY/CSID/VFE 驱动、平台 clock/regulator/GPIO、sensor 驱动、DMA/IOMMU、用户态预览——**全部要新写**。
→ 结论：**“iPadOS 相机 App 能用”在当前硬件上不可行（除非重写 AppleCamIn ABI 的等价物，风险极高）；能做的是自研 XNU 相机通路 + 自定义 App。**

**传感器（差 SLPI/SSC 通路 + Apple SPU 等价桥）：**
1. Apple 侧 `AppleSPU.kext` + `AppleEmbeddedLightSensor`/`AppleALSColorSensor` 等——**不在我们 prelink**，且硬件没有 SPU；
2. ADT `spu`/sensor HID 节点——没有；
3. HID 基础设施（`IOHIDFamily`/`IOHIDEventDriver`）——**有**，是唯一现成的落点；
4. SLPI 固件加载（PIL/SCM→SLPI，`slpi.mdt+b00..b20` 存在于 stock NON-HLOS）——**未实现**；
5. SMEM/IPCC/GLINK/QRTR/FastRPC/SSC 客户端——**全部没有**；
6. vendor SSC 配置（ICM4x6xx/LTR308/SX932x/BU52053NVX/TMF8801/MMC56x3x）——配置已确认存在，但哪几颗实际焊在 J716F 需真机 persist registry【需实测】。
→ 结论：**传感器在 XNU 上“能驱动”需要先补 SLPI/FastRPC（90–170 人日）；短期可先用 HID 假数据桥验证 iOS 侧链路（3–5 人日，可离线）。**

---

## 8. 附：复现命令与行号索引

### 8.1 官方“无相机/传感器”检索
```bash
grep -n '^id = ' /opt/UniXNU/components.toml                      # 28 个组件
ls /opt/UniXNU/drivers/                                          # 14 个目录
ls /opt/UniXNU/kits/                                             # 6 个 kit
ls /opt/UniXNU/docs/drivers/                                     # 47 篇，无 camera/sensor（cam/isp 命中为 display 子串误报）
for p in camss csiphy camera imx s5k ov13 gc5035 bmi160 lsm6 icm4x6 sensor 'spu'; do
  echo "$p: $(grep -rIil --include='*.c' --include='*.cpp' --include='*.h' --include='*.md' \
    --include='*.toml' --include='*.py' --include='*.dts' --include='*.dtsi' -E "$p" \
    /opt/UniXNU/components.toml /opt/UniXNU/drivers /opt/UniXNU/docs /opt/UniXNU/kits /opt/UniXNU/package 2>/dev/null | wc -l)"; done
python3 - <<'PY'   # 官方/我们 prelink roots 对比
import re
def roots(p):
    s=open(p).read(); m=re.search(r'\[kernel\.prelink\](.*?)(?=\n\[[a-z]|\Z)',s,re.S)
    return re.findall(r'"([^"]+)"',m.group(1)) if m else []
a=roots('/opt/UniXNU-j716f/board.toml'); b=roots('/opt/UniXNU-qemu/board.toml')
print('j716f',len(a),'qemu',len(b))
print('j716f 独有:',sorted(set(a)-set(b)))
print('qemu 独有:',sorted(set(b)-set(a)))
PY
```

### 8.2 我们 kernel 的 prelink kext 清单与差异（本轮结果）
- 我们：42 个 `CFBundleIdentifier`（含 `IOHIDFamily`/`IOHIDEventDriver`、`AppleM2ScalerCSCDriver`、`IOSurface`、`IOMobileGraphicsFamily`、`IOAVFamily` 等）；**无** `AppleSPU`、`AppleH9CameraInterface`、`AppleBiometricSensor`、`AppleEmbeddedLightSensor`、`AppleALSColorSensor`。
- iPad7 官方：238 个；多出且与本主题相关的有：
  `com.apple.driver.AppleH9CameraInterface`、`com.apple.driver.AppleSPU`、`com.apple.driver.AppleALSColorSensor`、`com.apple.driver.AppleEmbeddedLightSensor`、`com.apple.driver.AppleEmbeddedTempSensor`、`com.apple.driver.AppleBiometricSensor`/`AppleBiometricServices`、`com.apple.driver.AppleMesaSEPDriver`、`com.apple.iokit.IOBiometricFamily` 等（相关多出项，完整 kernelcache kext id 列表可用 §8.1/§8.2 命令导出）。
- 复现：对 `kernel.macho`/`kernelcache.decompressed` 做
  `strings -a | grep -oE 'com\.apple\.[A-Za-z0-9._-]+' | sort -u`，
  或解析 prelink XML 的 `CFBundleIdentifier</key>\s*<string>…`（脚本保存在 `scratch/e226_24.sh`）。

### 8.3 关键行号
- stock boot DTB 反编译 `scratch/j716f-stock.dts`：
  - CSIPHY 6 个：**19304 / 19326 / 19348 / 19370 / 19392 / 19414**；CCI：**19436 / 19526**；CSID/IFE：**20336 / 20383 / 20430 / 20450 / 20470 / 20490**（及 `ife0@acb4000`/`ife1@acc3000` 在 20360–20430 段）；SLPI PIL：**4964 / 4968 / 5836 / 5852**；camcc：**3127**。
  - 全文 `bmi160|lsm6|icm4|ak0991|ltr308|sx932|mmc56|tmf880|bu52053|sensor@` 命中 **0**。
- Linux 6.15.11 DTS：相机 **1118–1397**（含 OV13B10/GC5035/S5K4H7/IR parked 注释），`goodix_fp` **80–97**。
- 历史工作版相机 DTB：`scratch/camboots/boot-camera-wide-final.img-fdt1.dts`：OV13B10 **4055**、GC5035 **4088/4172/4201**、S5K4H7 **4138**、flash LED **5098**、vdd_tof **7738**。
- vendor SSC 配置：`/mnt/vendor-ro/etc/sensors/config/kona_icm4x6xx_0.json`、`kona_ltr308_0.json`、`kona_sx932x_0.json`、`kona_bu52053nvx_0.json`、`kona_tmf8801_0.json`、`kona_mmc56x3x_0.json`、`kona_qrd_ak991x_0.json`、`kona_hdk_bmi26x_0.json`、`kona_default_sensors.json`。
- 相机 module bin：`/mnt/vendor-ro/lib64/camera/com.qti.sensormodule.{ofilm_ov13b10,kingcome_gc5035,lce_s5k4h7rgb,ofilm_s5k4h7irof}.bin`（hash 见 §1.2）。

### 8.4 未决/需实测清单（按优先级）
1. J716F 实际焊有哪些传感器：读真机 `persist` 的 `sensors_registry`（或 Android `dumpsys sensorservice`）。
2. 第 4 摄是否 IR/ToF：拆机/看镜头/看 Android camera id 数；同时核对 TMF8801 与 s5k4h7irof 哪个真正存在。
3. 相机工作版最终寄存器值：以 `scratch/camboots/boot-camera-wide-final.img-fdt1.dts` vs Linux 6.15.11 DTS 的差异（MCLK 19.2/24MHz、link freq 366/480MHz 等）为线索，上机确认。
4. SystemOS cryptex 内容：当前 FUSE 不可读；需在可读环境确认 `/usr/local/share/firmware/isp/*.dat` 与 `motiontrackingd`/`realitycamerad` 实际位置。
5. 缺失相机 daemon 在实际打开 Camera App/视频通话时的行为（会否重启循环）——上机观察 launchd 日志。
6. 我们 kernel 加“假 HID sensor kext”在 qemu 上的可行性（是否被 CoreMotion/IOHIDEventSystem 接收）——本轮建议的**第一个离线实验**。

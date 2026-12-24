# 70 · 路线 B 实现设计：LSM 采集移植（ES7210 四麦阵列）

日期：2026-11-04
前置：doc 61（LSM v1 被拒）、doc 62（普通 ADM capture 零帧）、
doc 68（AFE topology 假说证伪）、doc 69（ACDB 格式已破解）。

## 1. 原理：厂商怎么用 LSM 采集四麦阵列

从 refs/vendor-audio/q6lsm.c 完整还原的采集链（行号为该文件）：

```
sound trigger HAL
  → /dev/msm_lsm (msm-lsm-client.c)
  → q6lsm:
    ① LSM_CMD_ADD_TOPOLOGIES (q6lsm_send_custom_topology, :441)
       - 把 LSM_CUST_TOPOLOGY cal 的 blob 通过共享内存注册给 ADSP
       - 需要 q6lsm_memory_map_regions(:1143, pool=ADSP_MEMORY_MAP_SHMEM8_4K_POOL)
    ② LSM_SESSION_CMD_OPEN_TX_V2 (q6lsm_do_open_v2, :529)
       - payload 只有 {topology_id}
       - topology_id + app_type 来自 LSM_TOPOLOGY cal 的 cal_info
         (struct audio_cal_info_lsm_top {topology, acdb_id, app_type})
    ③ 会话参数 (q6lsm_set_param_common, LSM_SESSION_CMD_SET_PARAMS_V2):
       - LSM_PARAM_ID_CONNECT_TO_PORT (:764)  ← 绑 QUAT_MI2S_TX AFE 端口
       - LSM_PARAM_ID_MEDIA_FMT (:948)
       - LSM_PARAM_ID_OPERATION_MODE / FWK_MODE_CONFIG / MIN_CONFIDENCE
       - LSM_PARAM_ID_POLLING_ENABLE / LAB_ENABLE
    ④ LSM_DATA_CMD_READ 轮询取数据
```

关键结论：**v1 OPEN_TX 被拒是因为固件要求"先注册自定义拓扑"**，
而拓扑 blob 和 topology_id 都在 ACDB 里 —— mainline 没有 cal 基础设施，
所以 doc 61 的所有 v1/v2 尝试注定失败。

## 2. ACDB 侧原料清单（提取目标）

| 目标 | ACDB 位置 | 状态 |
|---|---|---|
| LSM_CUSTOM_TOP blob（拓扑二进制） | Global_cal 的 ASTILUT0/ASTICDFT/ASTICDOT（Sound Trigger 表） | MTP_Global_cal.acdb 在本地 acdb/MTP/，待提取 |
| LSM_TOPOLOGY cal_info {topology, acdb_id, app_type} | Handset LSMILUT0(16条) + 属性图 | LSMILUT0 已定位(0x09557F) |
| LSM_CAL per-device 参数 | LSMICDFT/LSMICDOT → DATAPOOL | 已定位(0x09568F/0x095737) |
| QUAT_MI2S_TX 对应的 acdb_dev_id | AFEILUT0/属性图（0x64/0x68/0x69 候选） | 待确认 |

工具链：tools/acdb_scan.py（已验证）+ libaudcal.so 反汇编（capstone 流程已打通）。

## 3. mainline 现状与移植缺口

mainline q6lsm.c 仅 403 行：只有 v1 OPEN_TX 的 (app_id, rate) 枚举探针。
缺失（按依赖顺序）：

1. **共享内存映射**：q6lsm_memory_map_regions/unmap（APR→ASM service，
   ADSP_MEMORY_MAP_SHMEM8_4K_POOL，物理连续内存用 dma_alloc_coherent）；
2. **LSM_CMD_ADD_TOPOLOGIES**（需要 1）；
3. **OPEN_TX_V2 + topology_id 注入**（模块参数或 debugfs）；
4. **会话参数序列**（③ 的五个 LSM_PARAM_ID_*）；
5. **数据读取通路**：LSM_DATA_CMD_READ + APR event → 到用户态
   （PoC 可用最简 misc 设备或 debugfs + kfifo）。

## 4. 分阶段实施计划

### 阶段 1：ACDB 提取（无需设备操作）
- 解析 MTP_Global_cal.acdb 的 ASTI 表 → LSM custom topology blob；
- 解析 Handset LSMI/LSMICDFT/LSMICDOT → topology_id/app_type/参数 blob；
- 产出：lsm_topo.bin、lsm_cal.bin、topology_id/app_type/acdb_id 数值。

### 阶段 2：内核 q6lsm 扩展（设备端可编译，模块热替换）
- 扩展 mainline q6lsm.c（保持现有探针兼容）：
  - module 参数：`lsm_topology_id`、`lsm_app_type`、`lsm_acdb_id`；
  - debugfs `/sys/kernel/debug/q6lsm/topo_blob` 写入拓扑 blob；
  - 实现 memory_map + ADD_TOPOLOGIES + OPEN_TX_V2；
  - CONNECT_TO_PORT 固定 QUAT_MI2S_TX(0x1007) + MEDIA_FMT 16k/16bit；
- 依赖的 APR 应答等待机制照抄现有 afe_apr_send_pkt 模式。

### 阶段 3：采集验证
- dmesg 观察 ADD_TOPOLOGIES / OPEN_TX_V2 / SET_PARAMS 的 DSP 应答；
- READ 拿到非零数据 → 接 arecord 式用户态读取或直接 dump；
- 失败则对照 vendor 逐字段排查（现成 dump 全在 q6lsm.c）。

### 阶段 4：固化
- 可用后写 UCM/服务；上游化评估。

## 5. 风险与备选

- LSM custom topology blob 若不在 Global_cal（ASTI 表为空），则在
  Handset 属性图里继续挖（属性图机制已解一半）；
- ADSP 可能还要求 LSM cal（LSM_CAL_IDX）先行下发 —— vendor
  q6lsm_set_params 会带 per-device cal（:1237 LSM_CAL_IDX），一并提取；
- 若 LSM 固件路径同样需要 ACDB"注册拓扑"之外的校准，退路是
  USB 麦克风（结论不变，工程意义为上游报告补全）。

## 6. 进度追踪

- [x] 厂商 LSM 流程逆向（本文档 §1）
- [x] mainline 缺口清单（§3）
- [ ] 阶段 1：ACDB 提取
- [ ] 阶段 2：q6lsm 扩展
- [ ] 阶段 3：采集验证
- [ ] 阶段 4：固化


---

## 7. 阶段 1 执行记录（2026-11-04 夜）

1. 拿到官方 cal 类型枚举（LineageOS android_kernel_xiaomi_sm8250 的
   techpack uapi msm_audio_calibration.h，已存 refs/vendor-audio/）：
   LSM_CUST_TOPOLOGY=25 / LSM_TOPOLOGY=26 / LSM_CAL=27；
   AFE_TOPOLOGY=23、ADM_TOPOLOGY=9、ADM_AUDPROC=11。
2. 厂商 LSM 流程逐行确认（q6lsm.c）：
   - `LSM_CMD_ADD_TOPOLOGIES`：{addr_lsw/msw, mem_map_handle, buffer_size}，
     blob 来自 LSM_CUST_TOPOLOGY cal，需先 memory_map（SHMEM8_4K_POOL）；
   - `LSM_SESSION_CMD_OPEN_TX_V2`：payload 仅 {topology_id}，
     topology_id 与 app_type 来自 LSM_TOPOLOGY cal_info；
   - 会话参数：CONNECT_TO_PORT / MEDIA_FMT / OPERATION_MODE /
     MIN_CONFIDENCE / POLLING_ENABLE / LAB_ENABLE。
3. mainline q6lsm.c 仅 403 行（v1 探针），五项能力全部缺失（§3）。
4. ASTI 表（Global_cal）解码：ASTILUT0 = 13 条 {绝对偏移, 大小, flag}，
   指向合并镜像 0x11130-0x11135 区域 —— **与 DPROPLUT 同一张属性图**
   （整个校准库是一张嵌套属性图，AVOLLUT0 是其大容器）。
   ⇒ LSM custom topology blob 的提取必须完成 libaudcal.so 属性图
   遍历逻辑的逆向（ACDB_CMD_GET_DEVICE_PROPERTY / GET_LSM_TOPOLOGY_ID
   handler，分发表在 0xED00）。
5. 旁证确认方向正确：LineageOS logcat 显示 AFE topology id 0x112FB
   形态，与属性图 prop_id 段位吻合。

## 8. 下一步（顺序）

1. 反汇编 libaudcal.so 分发表（0xED00 起 (cmd,handler) 对），
   重点 handler：GET_DEVICE_PROPERTY、GET_LSM_TOPOLOGY_ID、
   GET_LSM_TABLE、GET_AFE_TOPOLOGY_ID；
2. 用 handler 逻辑实现 Python 版属性图遍历器（合并镜像已就绪）；
3. 产出：lsm_topo.bin + {topology_id, app_type} + LSM cal blob；
4. 按本文档 §4 阶段 2 扩展 q6lsm.c（设备端编译热替换流程已验证）。


---

## 9. 阶段 1.5：真高通解析库原生运行（2026-11-04 深夜，重大突破）

### 9.1 已实现

1. **4 个厂商库打补丁移除 bionic 版本依赖**（VERSYM/VERNEED → RELACOUNT），
   glibc 可加载；
2. **完整 shim**（tools/acdb_shim.c）：log/diag/ion/tinyalsa/property 等 30+ 桩，
   注意 acph_*/acdb_rtac_* 不能桩（要用 libaudcal/libacdbrtac 真实现）；
3. **探测程序**（tools/probe3.c）：dlopen libacdbloader → 运行时补丁两个
   未初始化全局（0x1E270 互斥锁指针 / 0x1E278 链表头，mprotect 后指向
   本进程静态对象）→ acdb_loader_init_v3；
4. **真解析器已完整跑起来**：/vendor/etc/acdbdata/{,MTP/} 放入 ACDB 文件后，
   loader 扫描并加载全部 8 个文件，进入 ACDB_CMD_INITIALIZE_V2！

### 9.2 API 完全解码（机器码直接读出）

- `acdb_ioctl(cmd, in, in_size, out, out_size)`
- `0x130D8` GET_AFE_TOPOLOGY_ID：in={u32 acdb_id} out={u32 topology}
- `0x130D9` GET_LSM_TOPOLOGY_ID：in={8 字节} out={u32 topology}
- `0x11111` INITIALIZE、`0x1138C` INITIALIZE_V2
- **INIT_V2 payload = {u32 num_files; 每文件 260 字节条目（路径名在 +8）}**
  （4+20×260=0x1454 吻合；运行时确认 8 个文件路径全部正确传入）

### 9.3 当前卡点（最后一环）

INIT_V2 → AcdbCmdInitializeAcdb → 对每文件调 `acdb_init(文件名,…)` 递归，
在 audcal 全局 0x402D8（数据节点堆根，.bss 全零、无重定位、libaudcal 自身
无写入代码）解引用崩溃。该堆应由 `CreateDataNodeOnHeap`/`acdbdata_ioctl`
体系建立，但触发条件未明。

### 9.4 下一轮动作

1. gdb 断 acdb_init 入口打印 7 个参数（确认调用约定）；
2. 单步观察递归第一层，确认 0x402D8 期望的初始化者；
3. 若为"Android 上由 HAL 先行调用某接口"，在 probe 中补等价调用；
4. 初始化打通后：AcdbCmdGetLsmTopId / AcdbCmdGetLsmTopologyData 直接
   拿 LSM topology_id + blob → 接 q6lsm 移植（阶段 2）。


---

## 10. 阶段 1.6：不再崩溃，只剩数据校验（2026-11-04 夜）

probe4 新增：向 audcal .bss 0x402D8 手工注入数据节点
`{prefix="/vendor/etc/acdbdata/", 0,0,0}`（acdb_init 用 strstr(filename, node->field0)
匹配文件归属）。结果：

- ✅ 无任何段错误，全链路执行完毕
- ✅ ACDB_CMD_INITIALIZE_V2 → AcdbCmdInitializeAcdb → AcdbGetFileData
  （读盘成功，data ptr/size 经 x1/x2 数组返回）→ 节点匹配 ✓
- ❌ acdb_init 的文件数据校验返回 -1（QCMSNDDB 魔数/AMDB/长度检查之一未过）

### AcdbDataCmdSetData 签名（已解码）

`AcdbDataCmdSetData(struct entry*)`，entry 0x110 字节：
`{char name[0x100]; u32; u32; void *data_ptr}`，内部表 0x41FAC，最多 20 项。
（Android 上 HAL/loader 应在 INIT_V2 前逐文件调用它注册数据——我们的
loader 没调，所以我们手工构造节点绕过。）

### 下一轮

1. gdb 断 acdb_init 校验点（static 0x36a94 附近），dump arr[0] 实际数据
   头 32 字节，确认 AcdbGetFileData 返回的数据是否正确（可能是
   mprotect 只读页、或返回了错误文件的数据）；
2. 修正数据来源后 INIT_V2 应返回 0；
3. 然后立即查询：AcdbCmdGetLsmTopId / AcdbCmdGetLsmTopologyData /
   AcdbCmdGetAfeTopId → 拿 LSM topology_id + blob（阶段 1 完成）；
4. 接阶段 2：q6lsm 移植。


---

## 11. 阶段 1.7：绕过 loader，直连 audcal 引擎（2026-11-04 深夜）

### 11.1 新突破

1. **ACDB 文件格式校验条件完全破解**（acdb_init @0x36a94）：
   - magic == "QCMSNDDB"
   - data[8:16] == 0
   - **data[0x10:0x14] == "AMDB"**（AVDB/GCDB 文件被拒——所以 MTP_*.acdb
     在这台 loader 上必须改标签）
   - size == data[0x1c] + 0x20（MTP 文件天然满足；提取的
     adsp_avs_config.vendor.acdb 缺 32 字节 → 被拒）
2. **MTP 文件标签补丁（AVDB/GCDB → AMDB）后全部注册成功**：
   probe5 用 `AcdbDataCmdSetData` 直接注册 7 个文件（rc=0），完全绕过 loader；
3. **查询已打通到文件管理器**：AcdbCmdGetAfeTopId/LsmTopId 的请求到达
   ACDBFILE_MGR（日志 "CmnDevinfo for devid N not found"）——引擎在真实
   解析我们注册的数据，只差请求结构体格式。

### 11.2 AcdbCmdGetAfeTopId / AcdbCmdGetLsmTopId 签名

`(struct req *req, struct resp *resp)`；req 第一个 u32 = acdb_id；
内部命令：AFE=0x13150、LSM=0x130E0（构建 {acdb_id, cmd} 后走内部分发）。
resp 结构与 req 完整字段待解。

### 11.3 J716F Android 真实布局的推断

- /vendor/etc/acdbdata/ 里**只有一个 1436 字节的 AMDB 文件**
  （adsp_avs_config.acdb，内容 = 模块注册表 MREGINFO + capi .so 清单）；
- super 里的 14 个 QCMSNDDB/AVDB 文件是遗留物（新 loader 拒绝它们）；
- ⇒ J716F 的 Android 校准实际来自 ADSP 固件内置数据库 + AMDB 清单，
  ACDB 文件里没有设备特定的麦克风校准！（这也解释了为什么
  MTP 参考板文件和"vendor 提取件"内容一致——都是默认值。）

### 11.4 probe5 工具

`tools/probe5.c`：dlopen libaudcal → AcdbDataCmdSetData 注册目录下所有
QCMSNDDB 文件 → 遍历 acdb_id 查询 AFE/LSM topology。已验证注册路径。

### 11.5 下一轮

1. 从 libacdbloader 里找 AcdbCmdGetLsmTopId 的调用点（PLT 引用），
   反汇编得到 req 结构体完整字段（预计含 sample_rate/path）；
2. 用正确 req 重查 → LSM topology_id + 数据 blob；
3. INIT_V2 数据链也用 SetData+正确标签重建（供 loader 路线对照）。


---

## 12. 阶段 1.8：查询链路追到属性数据库（2026-11-05 凌晨）

### 12.1 关键解码

1. **`acdb_loader_send_listen_lsm_cal_v1` = 公开导出 API**（STHAL 直接调用）：
   payload = {x0, x1} 8 字节，cal 类型由 x3 选择：0→41(ULP_LSM_TOPOLOGY_ID)、
   非 0→26(LSM_TOPOLOGY)；先在 meta-key 链表按 (cal_type, key=w4) 找节点；
2. 查询内部走 **`AcdbDataGetDevPropData`**（设备属性数据库 = DPROPLUT
   属性图），即 "CmnDevinfo for devid N not found" 的来源——查询先取
   该 devid 的 AFE 通用设备信息，再取 topology；
3. devid 空间确认 = ACDB 设备号（0x64/0x68/0x69 在 AFEILUT0 中有表项），
   但 "CmnDevinfo not found" —— AFE 通用设备信息表可能来自别的子文件
   （General_cal 的 AFE 部分为空）或需要 (devid, sample_rate, path) 全字段。

### 12.2 格式要求（最终版）

| 偏移 | 要求 | 说明 |
|---|---|---|
| 0x00 | "QCMSNDDB" | 魔数 |
| 0x08 | 全 0 | |
| 0x10 | "AMDB" | 新格式标签（AVDB 被拒） |
| 0x1C | u32 N | |
| 尾部 | size == N + 0x20 | MTP 文件天然满足；提取件缺 0x20 |

### 12.3 下轮

1. gdb dump "CmnDevinfo" 查询时 ACDBFILE_MGR 的实际查找参数；
2. 尝试 req = {devid, sample_rate=48000, path=TX} 多字段版本；
3. 若属性图仍不通：回退方案 = 用 probe5 已打通的 SetData 注册 +
   从 ACDB 数据直接手工解析 LSMILUT0（我们已能完整解码其结构，
   LSM topology 表 16 条就在 Handset 文件 0x09557F）。


---

## 13. 阶段 2 首战：OPEN_TX_V2 拓扑扫描与"毒化"现象（2026-11-05）

### 13.1 实验设计

q6lsm.c 新增（已编译安装，源码双端同步）：
- 模块参数 `lsm_topology_id` / `lsm_autorun`（1=v2 扫描、2=v1 对照）；
- probe 后 20s 自动扫描；会话用完即 CLOSE，可重复触发；
- 无需 PCM/DTB 改动，热重载即可。

### 13.2 结果

| 场景 | 结果 |
|---|---|
| 干净 ADSP + OPEN_TX_V2（8 个候选拓扑逐一） | **全部超时（无任何回应）** |
| v2 超时后再发 v1 OPEN_TX | **也超时**（LSM 服务被"毒化"） |
| 重启后干净 ADSP + v1 OPEN_TX（4 组合） | `status=0x1` ADSP_EFAILED（服务活着，正常回应） |

### 13.3 结论

1. **ADSP LSM 服务对 OPEN_TX_V2 直接挂起**（不回应），且挂起后整个
   LSM 服务不可用直到重启——"毒化"现象确认；
2. 干净启动下 v1 仍有 EFAILED 回应 → 服务本身是活的；
3. 推断：**OPEN_TX_V2 需要 topology 已注册**（LSM_CMD_ADD_TOPOLOGIES
   先行）。ADSP 自己的 ACDB 里没有可用拓扑（J716F 只加载 1436B
   模块注册表）→ ADSP 内部等待拓扑资源 → 挂起。这与
   "v2 需要厂商 topology + ACDB"（doc 61）完全吻合，但机制更清楚了。

### 13.4 拓扑 blob 追踪现状

- Global_cal 的 ASTI 表指向 merged blob 0x10719-0x10911（504B）：
  是一张 key-value LUT（{id=0x5b, group=0x1130/1131/1132, tag, 0x14, value}
  20 字节记录），value 字段（0x138/0x15c/0x180…）疑为指向真正拓扑 blob
  的二级索引——还差一层间接；
- Handset LSMILUT0（16 条）的 blob 是设备属性记录（非拓扑）。

### 13.5 下一步（按序）

1. 解析 Global ASTICDOT（60B）——它是 {off, size} 对表，与 ASTICDFT
   配合应能解出真正的拓扑 blob 位置与大小；
2. 拿到 blob 后实现 LSM_CMD_ADD_TOPOLOGIES（需要
   LSM_SESSION_CMD_SHARED_MEM_MAP_REGIONS 0x12A7F 共享内存注册，
   或改用 audcal 内存）+ 重试 OPEN_TX_V2（此时不应再挂起）；
3. 若拓扑 blob 是 ADSP 内置（即 ACDB 只引用内置 ID），则改用
   "v2 + 内置 ID"——但需先解 ADD_TOPOLOGIES 为何缺失时挂起。

### 13.6 环境说明

- modprobe.d/q6lsm-test.conf 已配置 lsm_autorun=2（v1 模式），
  恢复 v2 测试时删除该文件即可；
- q6lsm.ko 备份 /tmp/q6lsm.ko.bak；模块热重载流程已验证
  （rmmod + modprobe，无需重启）。


---

## 14. 阶段 2.2：根因确认与属性图瓶颈（2026-11-05）

### 14.1 毒化现象的机制确认

| 实验 | 结果 |
|---|---|
| 干净启动 + v1 OPEN_TX（自动） | `status=0x1` EFAILED（服务活，正常回应） |
| 任何 OPEN_TX_V2 尝试后 | LSM 服务对所有后续命令（含 v1）全部超时 |

结论链：v2 → ADSP 内部查找 topology → 未注册 → 挂起（不回错误）→ 服务死。
与 doc 61 "v2 需要厂商 topology + ACDB" 完全吻合，但根因级确认。

### 14.2 拓扑 blob 的去向（重要推断）

**J716F 的 Android 校准文件只有一个 1436B AMDB（模块注册表）**，
里面没有 LSM 拓扑 blob；Handset 的大文件（AVDB 格式）被该 loader 拒绝。
 LSM 拓扑 blob 的可能来源：
1. ADSP 固件内置（如果 stock Android 的 SVA 用 ADSP LSM）；
2. J716F 的 SVA 可能走 DBMD8 硬件（可能未贴片）→ ADSP LSM 图未用；
3. 需要从一台"SVA 正常工作"的 SM8250 设备 dump 真实拓扑 blob
   （ACDB 里 LSM_TOPOLOGY 的 cal blob）作对照。

### 14.3 查询链路最终形态

`AcdbCmdGetLsmTopId(req, resp)` → 内部 {devid, cmd=0x130E0} →
`AcdbDataGetDevPropData`（设备属性数据库）→ "CmnDevinfo not found"。
req 结构首 u32 = devid；AFE/LSM topo 查询都先取该 devid 的
"instance common" 设备信息。

### 14.4 下一步

1. 解析 libaudcal 的 `AcdbDataGetDevPropData`（属性图遍历逻辑，
   定位 DPROPLUT 613 条记录的 {dev_id, prop} 语义）；
2. 或从公开渠道找一份 SM8250 的 LSM topology blob（其他设备 dump）
   作为对照/直接使用；
3. 实现 LSM_CMD_ADD_TOPOLOGIES（需共享内存注册 0x12A7F）。


---

## 15. 阶段 3：DPROPLUT 语义破解 + GetDevPropData 解码（2026-11-05）

### 15.1 DPROPLUT 语义完全破解（重大）

DPROPLUT = **{u32 devid; u32 blob_offset; u32 blob_size} × 613**——
每个 ACDB 设备号 → 一块专属属性/校准 blob！

- 60 个唯一 devid；devid 100/104/105 各 11-12 条（与 AFEILUT0 互证）；
- **devid 100 的 blob = 653KB**（merged 0x13150, size 0x9F808）——
  单设备的完整校准数据库；104/105 类似；
- 小 blob（0x113xx 区域）= GKV 风格 20 字节记录
  {key=0x5b, group=0x1130/1131/1132, tag, size=0x14, value}；
- 大 blob 开头：{key=0x11010009, 0, 0, 0x67, 0x3d}、{0x1101000a, …}——
  递增键值的 GKV 条目。

### 15.2 AcdbDataGetDevPropData 入口解码

1. 遍历 SetData 注册表（0x41FAC，stride 0x110）：取每文件的
   {data_ptr(name+0x10c), size(name+0x108)}；
2. 调 GetMidPidCalibTable(data, size, **magic=0x54554C504F525044**（
   "DPORLPUT" 字节序，疑为 "DPROPLUT" 变体）, &out1, &out2)——
   即注册的数据必须以该 magic 开头才会被解析；
3. 解析成功后 out1 指向 {count, 12B 记录×N} 的匹配表；
4. 查询匹配：req = {u32 f0, u32 f1}，遍历 12B 记录
   比对 (rec.a==f0 && rec.b==f1) → 命中后取 rec.value →
   定位 table 条目输出。

### 15.3 矛盾与解释

注册的 QCMSNDDB 文件以 "QCMSNDDB" 开头而非 "DPORPLUT" →
GetMidPidCalibTable 解析失败 → 查询必败。解释：**Android 上
QCMSNDDB 文件走的是另一条 audcal 内部路径**（acdbdata 子系统，
非 MidPid 表）——AcdbDataGetDevPropData 的这条 MidPid 路径服务于
AMDB/WDSP 数据。真正的 QCMSNDDB 查询路径在 audcal 更深处
（acdbdata_ioctl / AcdbData* 系列）。

### 15.4 下一轮

1. 反汇编 audcal 的 `acdbdata_ioctl`（0x3e9ec）与 `AcdbDataGetTableInfo`
   ——QCMSNDDB 文件的查询路径（这是 probe5 注册的数据被查询的真正路径）；
2. 解出 "CmnDevinfo"（AFE instance common table）的查找逻辑后，
   probe5 的 req 补全字段 → LSM topology_id 直出；
3. 并行：在 Qualcomm 公开 ACDB dump（其他设备）里找 LSM topology
   cal blob 作参照。


---

## 16. 里程碑：ACDB 数据管线全线打通 + ADSP 有回应（2026-11-05）

### 16.1 probe7：acdb_ioctl LSM 拓扑查询成功

`acdb_ioctl(0x130D9, {app_type, acdb_id}, 8, &topo, 4)` 在 SetData
注册的 7 个文件上直接返回真实 LSM topology ID：

| app_type | topology |
|---|---|
| 1 (VOICE_WAKEUP) | **0x12E1B**（全部 LSM 设备一致） |
| 2 (VOICE_WAKEUP_V2) | 0x1002A002 |
| 3 | 0x10030FFF |
| 4 | 0x1002A001（例外：dev=157 → 0x12E1B） |

（LSMILUT0 的 {dev, f2=2/4, off, size} 中 f2 即 app_type 维度。）

**修复细节**：SetData entry 的 f2 字段 = 文件大小（GetMidPidCalibTable
的 size 参数）——probe5 之前设 0 导致解析失败，修正后引擎全通。

### 16.2 内核 OPEN_TX_V2 + 真拓扑 0x12E1B

重启获得干净 ADSP → `lsm_topology_id=77339` → v2 打开：
`rsp cmd=0x12a8b status=0x1` = ADSP_EFAILED——**ADSP 处理了命令并回应**
（此前 8 个随机候选拓扑全部挂起无回应 + 毒化服务）。

### 16.3 结论

1. "毒化" = ADSP 不认识那些拓扑 ID（挂起而非报错——固件缺陷）；
2. 0x12E1B 是 ACDB 里真实的 LSM topology，ADSP 认识但 EFAILED：
   下一步是补齐 LSM 会话的前置条件——最大嫌疑 =
   **LSM_CMD_ADD_TOPOLOGIES（拓扑 blob 注册）** 与
   **LSM_SESSION_CMD_SHARED_MEM_MAP_REGIONS（共享内存注册）**；
3. probe7 的查询方法可用于继续提取 LSM cal blob
   （LSMILUT0 {dev, app, off, size} → blob 内容 → 含 LSM 参数）。

### 16.4 下一步

1. probe7 扩展：提取 LSM cal blob（LSMILUT0 各条目的 off/size 数据，
   需确定偏移基准池）——这就是 ADD_TOPOLOGIES 需要的拓扑 blob 候选；
2. q6lsm 加 SHARED_MEM_MAP_REGIONS + ADD_TOPOLOGIES + OPEN_TX_V2 链；
3. 成功 open 后：CONNECT_TO_PORT → MEDIA_FMT → START → READ。

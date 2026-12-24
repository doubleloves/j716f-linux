# 撕裂根因、venus 启用、snap 移除、Firefox 安装（2026-11-26 晚）

- 基线：**`2026-11-26-golden24-venusenc`**
- 关联：`117`（完整交接文档）、`116`（指纹第三轮）

---

## 一、⭐ 屏幕撕裂根因：定位并永久解决

### 1.1 定位方法

分别拍「venus 关」和「venus 开」的系统快照（`tools/snap2.sh` + `tools/snap-diff.sh`），对比：
- 电源域 `pm_genpd_summary`
- 时钟 `clk_summary`
- 互联 `interconnect`
- DSI 调试

### 1.2 对比结果

| 项 | 差异 |
|---|---|
| **显示时钟** | **0 处变化** → 不是时钟问题 |
| 电源域 | venus 新增 genpd 消费者，状态在 `suspended ↔ active` 之间跳 |
| 互联 | venus 新增投票者，带宽 0 |
| DSI | 无差异 |

### 1.3 结论

**venus 的 GDSC 电源域（`mvs0c_gdsc`）反复 on/off → 电压跌落 → 干扰 DSI PLL → 撕裂。**

### 1.4 验证与永久修复

把 venus 的 runtime PM 从 `auto` 改成 `on`（保持上电）→ **撕裂立即消失**（用户确认）。

永久服务 `/etc/systemd/system/j716f-venus-pm.service`：
```ini
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh -c 'D=$(find /sys/devices -name "aa00000.video-codec" | head -1); [ -n "$D" ] && echo on > "$D/power/control"'
[Install]
WantedBy=multi-user.target
```

> **同类问题的通用规避手法**：任何"一启用就撕裂"的子系统（venus、指纹 TA），
> 都可以先尝试把这个设备的 `power/control` 钉成 `on`，消除电源域抖动。

---

## 二、venus 硬件编解码结论

| 固件 | 加载 | 编码 | 解码 |
|---|---|---|---|
| **厂商 `venus.mbn`（1.97MB）** | ✅ | ✅ 720p30 输出 607KB | ❌ `Exception IP=0x3bcd4 cause=0x6` |
| 上游 `venus-5.4`（179KB） | ✅ | ❌ | ❌ `recovery failed to init HFI` 循环 |
| 上游 `venus-6.0`（245KB） | ❌ `error -22` | — | — |

**关键发现**：`core.c` 里 `sm8250_res.hfi_version = HFI_VERSION_6XX`，
但上游 venus-6.0 固件反而加载失败。**只有厂商固件能被正确初始化**。

**现状**：厂商固件 + PM 常开 → **编码可用、无撕裂**；解码受驱动与固件 ABId 差异限制，暂不可用。

---

## 三、IR 摄像头：探测节点会导致系统挂死（已移除）

### 尝试

按 DTS 已有线索加了探测节点：`S5K4H7 IR @ 0x2d`、`cci0_i2c1`(i2c-21)、
MCLK1=gpio95、RESET=gpio92、无 camss port（避免阻塞 media0）。

### 结果

```
i2c-qcom-cci ac50000.cci: master 0 queue 0 timeout
```
随后**系统日志直接停止 → 挂死**。

**CCI master 0 事务超时把控制器卡死**，连带整个 camera 子系统阻塞。
这正是 DTS 原注释警告的"probe 不了的相机节点会拖死相机子系统"——即使没有 port 也一样。

### 处置

**节点已移除**，恢复 3 相机正常。

### 若以后要再试（风险自负）

1. 必须先确认传感器的**供电轨**（我们借用了 RGB 模组的 pm8009 l6/l3/l7，很可能不对）
2. 用**示波器**确认 MCLK1（gpio95）有 24MHz 输出、传感器 VDD 有电
3. 成功后**再**加 camss port
4. 每次试验前存基线，随时准备 EDL

---

## 四、snap 彻底移除

### 4.1 做了什么

```bash
# 1) 先加禁止规则（防止卸载过程中被拉回）
/etc/apt/preferences.d/nosnap.pref:
  Package: snapd            → Pin-Priority: -10
  Package: firefox (1:1snap*) → Pin-Priority: -10
  Package: ubuntu-desktop-minimal → Pin-Priority: -1

# 2) 停用并 mask 服务
systemctl stop/disable/mask snapd.service snapd.socket

# 3) apt purge snapd
# 4) 清理 /snap /var/snap /var/lib/snapd /usr/lib/snapd /etc/apt/apt.conf.d/*snap*
```

### 4.2 结果

```
snapd 包: （已卸载）
snap 命令: 不存在
/snap: 不存在
snap 服务: inactive
桌面完好: gnome-shell 50.1 / gdm3 50.1 / ubuntu-session 50.1
apt 里的 firefox 候选: （无）   ← snap 过渡包被钉死
```

**以后 `apt install` 任何东西都不会再拉 snap。**

---

## 五、Firefox 安装（deb，非 snap）

### 5.1 为什么不用 apt

Ubuntu 的 `firefox` deb 只是 **snap 过渡包**（`1:1snap1-0ubuntu9.1`）。
Mozilla 官方 APT 源在国内**索引下载失败**（4 B/s + SSL 错误）。

### 5.2 实际做法

用官方 **tar.xz**（用户已下载 `firefox-161.0.tar.xz`，80.6MB）：

```bash
tar xJf firefox.tar.xz -C /opt          # → /opt/firefox
ln -sf /opt/firefox/firefox /usr/local/bin/firefox
# 桌面项 /usr/share/applications/firefox.desktop
```

### 5.3 结果

```
Mozilla Firefox 161.0
缺失依赖库: 0 个
命令: /usr/local/bin/firefox
桌面项: 已建（应用菜单可见）
```

---

## 六、本轮三次"卡死"的归因汇总

| 时间 | 现象 | 根因 |
|---|---|---|
| 17:43 | 失联 | venus-5.4 固件 `recovery failed to init HFI` 循环（**系统其实活着**，只是 WiFi 掉线） |
| 18:19 | 挂死 | **IR 摄像头探测节点** → `cci master 0 queue timeout` → 日志停止 |
| 之前 | 黑屏挂死 | 指纹 TA 运行时；或 3.19GHz OPP 重负载 |

**共同规律**：任何"探测/加载一个不响应的硬件"都可能把整个子系统（CCI/TEE/GDSC）卡死。
**对策**：先确认硬件真的应答，再加节点；每次实验前存基线。

---

## 七、当前状态（golden24）

```
kernel : 6.15.11-j716f
venus  : 编码节点在（编码可用），PM 常开防撕裂
IR 节点: 已移除
相机   : 3 个绑定 + media0 正常
firefox: /opt/firefox（161.0）
snap   : 已删除，apt 永久禁止
CPU    : 2.8416 GHz
failed : 0
SPMI   : 0 条错误
撕裂   : 正常
```

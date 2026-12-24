# 41 · A/B 引导计数/回退问题解决

## 问题现象
用户反馈：每次重启后内核会"回退/计数"，刷入的新内核看起来没生效（`uname -v` 仍是旧版本）。

## 根因（两个叠加）
1. **机器驱动是模块**：`CONFIG_SND_SOC_SM8250=m` 等，改 `sm8250.c`/`q6afe.c` 后只 `make Image` 不会影响 Image，
   必须 `make modules && sudo make modules_install`。之前多次"改了没生效"其实是这个原因，不一定是 A/B 回退。
2. **A/B 槽只刷了 boot_a**：`flash-kernel.sh` 只写 `boot_a`，`boot_b` 保留着旧内核（boot-safe）。
   一旦 ABL 的启动计数判定 boot_a "未成功标记"（Linux 下没有 Android 的 `bootctl markBootSuccessful`），
   3 次尝试后会切换到 boot_b → 启动旧内核，看起来就是"计数后回退旧内核"。

## 修复内容
1. **boot_a 和 boot_b 都写入同一份镜像**（内容已验证完全一致）：
   - 即使 ABL 计数切换到 boot_b，启动的也是同一个内核
   - `boot_b` 原内容已备份为 `/home/yp/backup/boot_b-before-ablfix.img`（100MB）
2. **更新 `/home/yp/flash-kernel.sh`**：以后打包完会同时 `dd` 到 `boot_a` 和 `boot_b`
3. 验证：连续两次重启，均为同一内核 `#13`，键盘正常，`slot_suffix=_a` 稳定

## 使用说明
- 以后刷内核：`/home/yp/flash-kernel.sh`（自动双槽写入）
- 改模块驱动（sm8250/q6afe/cs35l41-lib 等）后：
  ```
  make -j8 modules
  sudo make modules_install
  sudo reboot
  ```
- 如果新内核起不来：
  - 长按电源强制重启，ABL 会自动回退到另一个槽（现在两槽同一镜像，回退无害）
  - 或 EDL 模式刷回 `/home/yp/backup/boot-safe.img`

## 当前状态
- 内核 #13，运行稳定
- boot_a == boot_b（同一镜像）
- 时钟：NTP 正常（RTC 硬件本身不可写，fake-hwclock 兜底）
- 音频：按用户要求暂时不再调整（TDM 链路已验证可启动，最后一环前端路由/功放静音未解决）

# J716F #106 内核 git 补丁序列（2026-12-23）

本目录是 `/opt/j716f/j716f-kernel.git` 仓库里 `j716f-95-base..j716f-106`
五个提交的 `git format-patch` 导出。基线是 12-23 之前的 J716F 工作树
`/opt/j716f/linux-6.15.11`（不是 pristine upstream 6.15.11）：

```
git dir : /opt/j716f/j716f-kernel.git     (外部 git dir，不在源码树里)
worktree: /opt/j716f/linux-6.15.11
baseline     : da5e49ec0db99a7f6e41eeb9c6a271fa7ce62d44 (tag j716f-95-base)
tag j716f-106: a559f76eb3c67280370f9429b7e86f2bb4123d10 (5 commits, #106 build)
HEAD         : fb215330474a4d4e8df0246feea392b514a891ac (tag j716f-106-docs)
tree         : cc5f12869fba6031d9629e60f0ed9e11d02c5ba5
```

git dir 的 `core.worktree` 已设为 `/opt/j716f/linux-6.15.11`，所以
`GIT_DIR=/opt/j716f/j716f-kernel.git git status` 单独就能工作。

| 补丁 | 文件 | 说明 |
|---|---|---|
| 0001 | `arch/arm64/Kconfig` | 新增 Cortex-A77 TLBI erratum 4118414，选中 repeat-TLBI workaround |
| 0002 | `arch/arm64/kernel/cpu_errata.c` | 把 Cortex-A77 加入 repeat-TLBI errata 表 |
| 0003 | `arch/arm64/boot/dts/qcom/sm8250-lenovo-j716f.dts` | 12-23 开发周期累计的板级 DTS（含 4MB no-map 保留等） |
| 0004 | `drivers/soc/qcom/socinfo.c` | 增加 hw_platform / platform_subtype / subtype_id / version 属性 |
| 0005 | `drivers/input/touchscreen/goodix.c` | #106 的 suspend 恢复 upstream、resume wake-only 方案 |
| 0006 | `arch/arm64/boot/dts/qcom/sm8250-lenovo-j716f.dts` | 纯注释：说明 4MB gap 是 vendor `removed_region@80b00000` 的尾部（vendor size 0x5700000 vs upstream 0x5300000） |

合计 5 files changed, 407 insertions(+), 22 deletions(-)。六个补丁按上表
顺序 `git am` 即可；每个提交只改一个文件，互不冲突。

## 重放验证（本轮已做）

从 `j716f-95-base` 拉了一个干净的 `git worktree`，`git am` 本目录的
6 个 patch，得到同样的 6 个提交；与 HEAD 比较：

```
git diff --quiet j716f-106-docs -- .
→ 空
REPLAY_TREE_MATCHES_TAG（0006 是纯注释提交，不改内核二进制）
```

五个源文件的 sha256 也和控制树 `/opt/kbuild-clean` 一致：

```
ad220fc471fe62431b50d4253b79234106eb40e4091a863ba849195ca1dd7f87  arch/arm64/Kconfig
2a588a71b79d3e661c008b3fea1b40af3358d78ad8a212af5a9ff0516a0977f1  arch/arm64/kernel/cpu_errata.c
65dc7556c80a6006f1310ed04ce668d8056e104d60de2a7f4c8b5bc6fc26d11f  arch/arm64/boot/dts/qcom/sm8250-lenovo-j716f.dts
1100565340d9983c4ada6ee9486e4d32f0fcd0c0aed3a0ce6f79257578f0160d  drivers/soc/qcom/socinfo.c
e04744f69f355b5d3d28fe4e860822c732fb1a047771897d0a2cfa3fee68268c  drivers/input/touchscreen/goodix.c
```

## 构建复现

`config-106` 是设备 `/proc/config.gz` 解压后逐字节相同的 `.config`
（sha256 `4aa12093476ce21439e97686fcb7ca26bf3999a62ee3cd37a2300627d3ac743a`）。
构建命令（先用配置覆盖 `.config`）：

```
make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=-j716f \
     KBUILD_BUILD_VERSION=106 -j8 Image qcom/sm8250-lenovo-j716f.dtb
make ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=-j716f \
     KBUILD_BUILD_VERSION=106 -j8 modules
```

编译器是 aarch64-linux-gnu-gcc (Ubuntu 13.3.0-6ubuntu2~24.04.2) 13.3.0。
产物为 `work/kernel-build/boot-106-goodix-wakeonly.img`，md5
`db50df72e787c707034ee3c230cf3ebc`，对应
`Linux version 6.15.11-j716f ... #106 SMP Wed Dec 23 16:01:02 CST 2026`。
`socinfo.ko` 必须单独安装到设备（不在 Image 里）；Goodix 是内建。

## 关于 `.git` 和版本字符串

git dir 放在 `/opt/j716f/j716f-kernel.git`，源码 worktree 内**没有**
`.git` 目录；`LOCALVERSION_AUTO=y` 仍保持 #106 配置原样。因此正常
`make` 时 `scripts/setlocalversion` 不会找到 git、不会追加 `-g<sha>`。
**不要在构建 shell 里 export GIT_DIR/GIT_WORK_TREE**；只在操作 git 时
临时指定这两个环境变量。

## 范围说明

这个序列记录的是 12-23 的增量（从 11-30 的 J716F 基线到 #106 源码；
最后的 0006 只加 gap 归属注释）。
11-30 之前的 37 个文件修改是快照提交 `da5e49e` 的内容，没有在这次
拆成更早的主题提交；如果再往后整理，可从该 baseline commit 继续分主题。

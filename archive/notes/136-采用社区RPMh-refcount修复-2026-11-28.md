# 采用社区成熟方案：RPMh refcount 生命周期修复（2026-11-28）

按《工作准则》：不自己发明方案，优先用社区已调通的做法。
本文记录把 **J716F 社区树 `phase-m12`（rpmh-uaf-fix）** 移植到我们的 6.15.11 的过程。

---

## 一、为什么选这个方案

社区（`j716f-mainline-linux`，7.3.1 内核，M15）在 RPMh 上是这么做的：

| 文件 | 社区改动量 |
|---|---|
| `drivers/soc/qcom/rpmh.c` | +200/-107 |
| `drivers/soc/qcom/rpmh-rsc.c` | +240/-2 |
| `drivers/soc/qcom/rpmh-internal.h` | +15/-3 |
| `drivers/pmdomain/qcom/rpmhpd.c` | +12/-4 |
| `drivers/regulator/qcom-rpmh-regulator.c` | +44/-1 |

他们的核心设计：**给每个 RPMh 请求加引用计数**，控制器持一份、等待者持一份，
超时不再 kfree，而是由 `rpmh_tx_done()` 在硬件真正完成时释放。

我们之前的 P0 补丁只是"超时就不释放"（泄漏换安全），是同一个问题的简化处理；
社区方案是**完整、可上游**的版本。

## 二、移植内容（6.15.11）

### `rpmh-internal.h`
```c
struct rpmh_request {
	struct tcs_request msg;
	struct tcs_cmd cmd[MAX_RPMH_PAYLOAD];
	struct completion completion;   /* 原为指针，超时后栈上对象会被回调用到 */
	const struct device *dev;
	refcount_t refcnt;              /* 原为 bool needs_free */
};
```

### `rpmh.c`
1. **删除** `DEFINE_RPMH_MSG_ONSTACK` 宏（它让 completion 指向栈变量）
2. **新增** `rpmh_alloc_req()`：kzalloc + `init_completion()` + `refcount_set(1)`
3. **新增** `rpmh_put_req()`：`refcount_dec_and_test()` 归零才 kfree
4. **`rpmh_tx_done()`**：`complete()` + `rpmh_put_req()`
5. **`__rpmh_write()`**：缓存失败/发送失败时正确回收引用
6. **`rpmh_write()`**：堆分配 + 等待者持一份引用 + 超时只丢自己的引用
7. **`rpmh_write_async()`**：堆分配，控制器那份负责释放
8. **`rpmh_write_batch()`**：拆成两条路径
   - 非 ACTIVE：沿用批量缓存（不发送）
   - ACTIVE：`rpmh_write_batch_active()`，每个请求单独分配、单独持引用
9. **`send_single()`**：不再用宏，改成显式初始化

保留了我们自己的面包屑埋点（`j716f_bc(J716F_BC_RPMH_IN/OUT)`）。

## 三、验证

- 编译通过（arm64，`-j8`）
- Image 内含新字符串：`rpmh: write timeout`、`rpmh: batch timeout`
- 刷入后：正常启动、GUI 正常、无 `rpmh` 相关报错、串口控制台在
- 已启动浸泡测试（Chromium 硬解循环）观察稳定性

## 四、这套方案解决了什么

| 之前 | 之后 |
|---|---|
| 超时后 kfree 请求 → 硬件稍后回调写已释放内存（UAF） | 引用计数保证硬件完成前内存有效 |
| `rpmh_write()` 的 completion 在栈上 → 超时后栈变量失效仍可能被回调 | completion 在堆对象里，随引用释放 |
| 用"泄漏"换安全（内存永远不回收） | 正常回收，无泄漏 |
| 自己发明的临时补丁 | 与社区一致、可上游的成熟实现 |

## 五、还没解决的

RPMh 只是**崩溃链路上的一环**。社区 M15 仍在查 **mm teardown（TLB/pgtable 释放）**，
说明冻结的根因可能不在 RPMh。

下一步按同一准则：**移植社区的 M15 mm teardown 面包屑**，用它抓真正卡死的路径，
而不是继续猜。

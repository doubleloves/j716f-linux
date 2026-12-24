# 定位：卡死在 tlb_finish_mmu()（2026-11-28 深夜）

按《工作准则》：先测量再改。用细粒度面包屑把死核位置从"schedule_idle 里"缩到**具体函数**。

---

## 一、埋点演进

| 阶段 | 埋点位置 | 最后记录 |
|---|---|---|
| v1 | idle 进出 | `idle_out`（退出 idle） |
| v2 | + tick 退出的每一步 | `sched_in`（进 `schedule_idle()` 之前） |
| v3 | + `__schedule` 内部（rq_lock/ctx/finish_task_switch）+ `exit_mmap`/`__mmput`/`__mmdrop`/`tlb_finish_mmu` | **`TLB_FINISH_IN`** |

## 二、关键证据

崩溃时（CPU5，mpv 循环硬解负载）：

```
cpu5 #0 TLB_FINISH_IN    ts=719028781776   ← 进入 tlb_finish_mmu()，再也没出来
cpu5 #1 TLB_FINISH_IN    ts=719028738026
cpu5 #2 TLB_FINISH_IN    ts=719028726880
cpu5 #3 TLB_FINISH_IN    ts=719028703651
cpu5 #4 TLB_FINISH_IN    ts=719028642453
cpu5 #5 TLB_FINISH_IN    ts=719028513755
```

最后一条 719.03s，崩溃检测 732.04s → **13 秒无任何记录**。

**结论：CPU 卡死在 `tlb_finish_mmu()` 内部**（mm 回收/TLB 批量刷新收尾）。

这与社区树 M15 的判断完全一致——他们当前也在查 **mm teardown（TLB/pgtable 释放）** 路径。

## 三、tlb_finish_mmu 里可能卡住的两段

```c
void tlb_finish_mmu(struct mmu_gather *tlb)
{
        ...
        tlb_flush_mmu(tlb);        // = tlb_flush_mmu_tlbonly() + tlb_flush_mmu_free()
        tlb_batch_list_free(tlb);
        dec_tlb_flush_pending(tlb->mm);
}
```

1. **`tlb_flush_mmu_tlbonly()`** → `tlb_flush()` → arm64 `flush_tlb_mm`/`flush_tlb_range`，
   里面是 `dsb(ish)`——**要等 inner-shareable 域内所有 CPU 确认**。
   如果某个 CPU 已不响应（被固件断电/卡死），`dsb ish` 可能永远等下去
2. **`tlb_flush_mmu_free()`** → `tlb_batch_pages_flush()` → `free_pages_and_swap_cache()`
   → `release_pages()`——要拿页/lru 锁，若锁被卡住的 CPU 持有则死等

已加下一级埋点区分这两段：
`TLBONLY_IN/OUT`、`TLB_FREE_IN/OUT`、`TLB_PAGES_IN/OUT`。

## 四、这个发现的意义

- 排除了"RPMh 投票风暴"作为**直接**死因（refcount 修复后仍崩，且死点不在 RPMh）
- 排除了"调度器锁自旋"（没停在 rq_lock/ctx/finish_switch）
- 把范围锁定到 **TLB 批量刷新/页释放**——与社区当前方向一致
- 如果卡在 `dsb(ish)`，那根因就是**某个 CPU 不响应导致的跨核同步永久等待**，
  与"CPU 被固件断电"的假说重新吻合（但这次有了直接的等待点）

## 五、下一步

1. 等下次崩溃读 `TLBONLY_*` / `TLB_FREE_*` / `TLB_PAGES_*`，确定是 DSB 等待还是页释放
2. 若是 DSB 等待：验证"死核是否同时存在另一个已失联 CPU"（`dsb ish` 等待的对象）
3. 若是页释放：查 `release_pages()` 的锁路径，看是否与某个卡住的 CPU 相关

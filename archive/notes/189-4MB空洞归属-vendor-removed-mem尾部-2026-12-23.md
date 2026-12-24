# 4MB 空洞归属：vendor `removed_region@80b00000` 的尾部（2026-12-23）

## 结论

`0x85e00000–0x861fffff` 不是独立的固件/DSP 区域，而是 **vendor 的
`removed_region@80b00000`（label `removed_mem`，`removed-dma-pool` /
`no-map`）的尾部 4MB**。上游 `sm8250.dtsi` 的 `removed_mem` 只保留了
0x5300000，少了 vendor 的 0x400000。

| 来源 | reg | 结束地址 |
|---|---|---|
| vendor `removed_region@80b00000`（stock DTS，label `removed_mem`） | `<0x0 0x80b00000 0x0 0x5700000>` | 0x86200000 |
| upstream `sm8250.dtsi` `removed_mem: memory@80b00000` | `<0x0 0x80b00000 0x0 0x5300000>` | 0x85e00000 |
| upstream `camera_mem: memory@86200000` | `<0x0 0x86200000 0x0 0x500000>` | 0x86700000 |

0x5700000 - 0x5300000 = 0x400000，正好是空洞大小；vacant 区结束在
0x86200000，紧随其后就是 `pil_camera_region@86200000`。vendor DTS 的
`removed_mem` 符号也直接指向这个 node。

因此可以确认：这是通用 SM8250 `removed_mem` 的 board-specific 大小差异，
不是漏掉某个有名字的 PIL 固件（如 adsp/cdsp/venus）。
`sm8250` 的其他板也有各自的 `removed_mem` 覆盖（如 OnePlus 系列把
`removed_mem` 扩大到 0xcd00000），说明这个值本来就需要按板覆盖。

## 当前处置

`sm8250-lenovo-j716f.dts` 保留已验证有效的独立节点：

```
j716f_gap_reserved: memory@85e00000 {
        reg = <0x0 0x85e00000 0x0 0x400000>;
        no-map;
};
```

本轮把这个归属写进了该节点上方的代码注释（vendor `removed_region`、
0x5700000 vs 0x5300000），作为 commit
`fb215330474a4d4e8df0246feea392b514a891ac` / tag `j716f-106-docs`。
这是纯注释提交，不改内核二进制；#106 的实际测试镜像仍是原来的 md5
`db50df72e787c707034ee3c230cf3ebc`。

长期看可以把这个 4MB 并回 `removed_mem`（overlay `reg = <...0x5700000>`），
与 vendor 完全一致；但现有独立节点已经过内存压力复测，暂不为了语义
改动已验证范围（两者合计的 no-map 范围相同）。

## upstream 报告草稿（尚未发送）

标题：`arm64: dts: qcom: sm8250-lenovo-j716f: reserve the full vendor removed_mem`

正文要点：

- Lenovo Xiaoxin Pad Pro 2021 (J716F) vendor DT has
  `removed_region@80b00000` with size `0x5700000`, ending at `0x86200000`.
- `sm8250.dtsi`'s generic `removed_mem` only reserves `0x5300000`, ending at
  `0x85e00000`; `camera_mem` begins at `0x86200000`.
- The 4MB gap is given to the page allocator. On J716F a THP anonymous fault
  allocated pfn `0x85e00` and the CPU hard-locked in `folio_zero_user()`.
- Reserving `0x85e00000..0x861fffff` as no-map fixes the lock-up; we used a
  separate `j716f_gap_reserved` node. Either this node or enlarging
  `removed_mem` to `0x5700000` makes the DT match the vendor memory map.

（未真的向邮件列表发信；只落成可提交的草稿。）

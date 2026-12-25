# 2026-12-24 experiment log (trimmed)

This is a condensed, human-written record of the on-device experiments. It is
not a verbatim kernel journal; only short excerpts relevant to the result are
kept. The device clock occasionally jumped (RTC), so order matters more than
exact wall time.

## Baseline

`#106 SMP Wed Dec 23 16:01:02 CST 2026`, 6.15.11-j716f, Ubuntu 26.04.1,
GNOME Shell 50.1. Before the tests: `dpu error=0`, `dpms=On`, GDM active.

## QDCM recovery

- Read-only `debugfs` search on stock `vendor_a.img`:
  `/etc/qdcm_calib_data_rm69380_amoled_wqxga_cmd_mode_dsi_edo_panel.xml`,
  inode 849, 3,799,059 bytes.
- SHA-256:
  `2f906a999cf374310328ec197b1668f2c8428783957d03664ba163103662238a`.
- Parsed FeatureType 8: 3-word header + 1024×3 10-bit blocks; sRGB_standard
  block endpoints 1023/967/931 (later corrected to **R/G/B/**, per WOA qdcm.h;
  see docs/06-negative-results-2026-12-25.md).

## Candidate #113 (PCC v4 correction)

```
#113 SMP Thu Dec 24 22:29:14 CST 2026
dpu error=0; GDM active; tty1; dpms=On
J716F_PCC_V4: using v4 PCC register map for dspp1 ... dspp4
J716F_PCC_V4: wrote dspp1 base=0x1700 rg 0x6666/7333/8000
J716F_PCC_V4: wrote dspp2 base=0x1700 rg 0x6666/7333/8000
```

Observer, when asked whether the colour changed: **“颜色基本没变”**.
Also reported the picture was still warm/grey, contrast insufficient.

## Candidate #114 (add SM8250 CTL DSPP sub-block flush)

```
#114 SMP Thu Dec 24 23:29:07 CST 2026
dpu error=0; GDM active; tty1; dpms=On
```

Observer: **“颜色和之前一样，发黄发灰没变”**.

## Candidate #115 (enable GC and load real QDCM sRGB_standard LUT)

```
#115 SMP Thu Dec 24 23:32:35 CST 2026
dpu error=0; GDM active; tty1; dpms=On
J716F-GCREAD: base=0x17c0 wrote=0x1 read=0x1 c0[0]=0x250000 c2[511]=0x240000
```

`0x250000` is the first two G entries 0,37 packed; `0x240000` is the first
two R entries 0,36 packed. Observer: **“基本没变，仍然发黄发灰”**.

## Mutter SetCrtcGamma tests (GNOME 50.1, gdm greeter)

- `GetCurrentState`: serial=1; DSI-1 logical monitor uses CRTC 0.
- `SetCrtcGamma(1, 0, qdcm_R, qdcm_G, qdcm_B)` returned `()`.
- `GetCrtcGamma` readback endpoints changed to **59641 / 61948 / 65535**.
  Observer: **“完全没变”**.
- Red-half test: readback endpoints **29820 / 61948 / 65535**.
  Observer: **“完全没变，还是原样”**.

The red-half test is the decisive one. Software state and readback changed;
the physical display did not visibly change.

## Rollback

- Wrote the backed-up #106 boot image (`boot-106-goodix-wakeonly.img`) to
  `boot_a`, readback md5 `db50df72e787c707034ee3c230cf3ebc`.
- Rebooted; `uname -v` reports `#106 SMP Wed Dec 23 16:01:02 CST 2026`.
- `dpu error=0`, `dpms=On`, GDM active, auto-brightness/auto-blank/pwrkey
  active.
- On rollback the tablet initially auto-connected another saved network;
  switched back to the host-reachable SSID for SSH verification. That is
  unrelated to display calibration.

## Final answer to “did it take effect?”

**No.** We can confirm the software parameters were written and read back.
We cannot confirm, and in fact the red-half test contradicts, that these
values change the actual emitted image on this mainline display stack.

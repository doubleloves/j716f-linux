# 2026-12-25 follow-up: channel order corrected, GC does work, still worse

> Later on the same day we stopped trying to use QDCM and applied a neutral
> contrast gamma on the GC block instead (#119 gamma 1.2, #120 gamma 1.3).
> The user confirmed #120 is visibly better; see
> [`07-contrast-gamma-success-2026-12-25.md`](07-contrast-gamma-success-2026-12-25.md).
> Everything below (QDCM FeatureType-8 failures, ICC no-op) still stands.

Follow-up to `02-kernel-experiments.md` and `03-mutter-vcgt-test.md`.
The previous conclusion “even red-half did not change the screen” is true
for the earlier builds and for Mutter SetCrtcGamma, but was NOT a complete
picture for the DPU GC block.

## 1. The #114 flush was invalid for SM8250

Mainline `dpu_hw_ctl.c` contains:

```
#define DSPP_IDX 29 /* From DPU hw rev 7.x.x */
```

`DPU_CTL_DSPP_SUB_BLOCK_FLUSH` makes `dpu_hw_ctl_trigger_flush_v1()` use
`pending_dspp_flush_mask[]` + `BIT(DSPP_IDX)` and write a `DSPP_n_FLUSH`
register. That is a DPU 7.x+ mechanism. The kona/OnePlus SM8250 vendor
`sde_hw_ctl.c` has no such register and uses **whole-DSPP CTL_FLUSH bits**:

```
dspp_tbl[DSPP_MAX] = {SDE_NONE, 13, 14, 15, 21};
```

So candidate #114 (and therefore #115) wrote GC/PCC into registers which
were never flushed to the active CTL. That explains why they had no effect.
The correct mainline path on SM8250 is the original non-sub-block
`dpu_hw_ctl_update_pending_flush_dspp()` (bits 13/14/15/21). This was
restored in #116 and onward.

## 2. With whole-DSPP flush, GC really does change the screen

After #116 (GC enabled with the real QDCM table and the old whole-DSPP
flush), the user saw a clear change. It was worse:

- user photo of white field: screen mean RGB ≈ **169 / 198 / 205**
  (R/G≈0.855), visibly cyan and uneven.
- user: “实际比这个还差”.

So the earlier statement “GC 完全没有效果” must be corrected: GC does
work once flushed correctly. The content we fed it was wrong.

## 3. Channel order was wrong in the first header

An independent open implementation,
[WOA-Project qdcm.h](https://github.com/WOA-Project/windows_oem_surface_dual_screen_oempanel/blob/main/SDPDriver/qdcm.h),
defines:

```c
typedef struct {
    UINT32 Header0, EntryCount, Header2, Reserved;
    UINT32 Red[1024];
    UINT32 Green[1024];
    UINT32 Blue[1024];
} QDCM_FEATURE8;
```

Our first `qdcm-to-gc-header.py` assumed B,G,R, i.e. R and B were swapped.
`sRGB_standard` is actually **R=1023, G=967, B=931** at white (R/G/B
order), not R=931/B=1023. The CSV and script in this repository were
regenerated with the corrected order.

## 4. With correct R,G,B order it became worse too — “更灰了”

Candidate #117 = #116 + correct RGB QDCM + PCC default changed to identity.
It still did not use the QDCM default because Mutter's `state->gamma_lut`
was present and `_dpu_crtc_setup_cp_blocks()` converted that instead.

Candidate #118 = #117 + `if (true)` to force the default QDCM GC LOOKUP
regardless of `state->gamma_lut` (PCC identity). User feedback:
**“更灰了” / “还不如之前”**. A photo after #118 showed the desktop very
pink/magenta-ish (though that photo includes the user's actual wallpaper,
so its absolute colour is not usable for quantitative comparison).

All candidates were immediately rolled back to #106 after the feedback.

## 5. Why QDCM FeatureType 8 is not a drop-in mainline GC LUT

The QDCM FeatureType-8 table shape in sRGB_standard is far above identity
in the midtones:

| input (10-bit) | R | G | B |
|---:|---:|---:|---:|
| 0 | 0 | 0 | 0 |
| 256 | ~542 | ~513 | ~491 |
| 512 | ~749 | ~710 | ~682 |
| 1023 | 1023 | 967 | 931 |

At 50% input it outputs about 70% — an input gamma around 1.4. Applying
that directly to already gamma-encoded desktop pixels **washes out** the
picture (exactly the “更灰了” observation). The Android QDCM pipeline
contains other features (IGC/3D gamut/etc, FeatureTypes 3/4/7/14) that
this simplified mainline GC test did not reproduce. It cannot be used
standalone.

## 6. Measurements attempted

- **ALS (ambient light)**: 446.6 lx on GDM vs 448.0 lx on full-white tty2
  vs 446.4 lx on black — no response. Not usable for screen measurement.
- **Battery current**: white vs black changes current massively (hundreds
  of mA) but readings are noisy/charging-dependent and the fuel gauge
  `charge_now` is 1 mAh quantised. We could detect gross changes, not
  reliable luminance/white-point calibration.
- **Mutter gamma**: GetCrtcGamma readback responded to SetCrtcGamma, but
  the actual screen did not change visibly — this path remains unproven
  (and likely not reaching hardware on GNOME 50).
- **User phone photographs**: usable for relative qualitative/mean-RGB
  checks (e.g. the #116 white field). Not a calibrated colorimeter.

## 7. Current state and next

Device is on **#106**: dpu_error=0, DPMS On, GDM active. #117/#118/#116
were removed.

Next real colour work needs a calibrated external measurement (colorimeter
or a fixed-camera white reference) before another kernel LUT experiment is
justified. QDCM directly is a dead end unless the full IGC + all features,
or a newly derived gamma for the actual mainline pipeline, can be measured
and validated.

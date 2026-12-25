# Data notes

- `qdcm-modes-summary.txt` — mode/feature summary generated from the vendor
  QDCM (`qdcm-summary.py`).
- `qdcm-white-points.txt` — endpoint of the enabled FeatureType-8 1024-point
  LUT for each mode (`qdcm-white-point.py`). The block order is **R, G, B**
  (confirmed by the public WOA `qdcm.h` QDCM_FEATURE8 layout; an earlier
  B,G,R assumption in this repo was wrong and has been corrected).
- `rm69380_srgb_standard_gc_1024.csv` — the sRGB_standard FeatureType-8 LUT,
  1024 rows: input, 10-bit R/G/B, then the equivalent 16-bit value scaled by
  65535/1023 for a 1024-entry DRM gamma table.

The raw XML `qdcm_calib_data_rm69380_amoled_wqxga_cmd_mode_dsi_edo_panel.xml`
(3,799,059 bytes, SHA-256
`2f906a999cf374310328ec197b1668f2c8428783957d03664ba163103662238a`)
was extracted from a local ZUI `vendor_a.img`. It carries a Qualcomm
"Proprietary and Confidential" notice, so it is intentionally not committed.
Use `docs/05-reproduce.md` to extract it from your own firmware.

These numbers are derived from vendor calibration data. Verify licensing before
redistributing them separately.

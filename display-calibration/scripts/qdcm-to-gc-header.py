#!/usr/bin/env python3
"""Convert a QDCM FeatureType-8 GC LUT (1024 entries/channel) to a C header.

Channel order is **R, G, B**, confirmed by an independent open QDCM
implementation (WOA-Project qdcm.h: QDCM_FEATURE8 { Red[1024], Green[1024],
Blue[1024] }).  sRGB_standard therefore has white-point endpoints
R=1023 (1.0), G=967 (0.945), B=931 (0.910).  The mainline DPU gc_lut
c0/c1/c2 order is G, B, R, so the caller maps by channel name.

NOTE: this is the raw QDCM "GC" table, not a drop-in mainline GC LUT.
Applying it alone brightens midtones (50% input -> ~70% output) and was
measured/worse on the actual device.  See docs/06-negative-results-2026-12-25.md.
"""
import sys
import xml.etree.ElementTree as ET

if len(sys.argv) < 4:
    sys.exit("usage: qdcm-to-gc-header.py <qdcm.xml> <mode-name> <out.h>")

qdcm, want_mode, out_path = sys.argv[1:4]
root = ET.parse(qdcm).getroot()
mode = None
for m in root.findall("./Disp_Modes/Mode"):
    if m.attrib.get("Name") == want_mode:
        mode = m
        break
if mode is None:
    sys.exit("mode not found: " + want_mode)

data = None
for f in mode.findall("Feature"):
    if f.attrib.get("FeatureType") == "8" and f.attrib.get("Disable") == "false":
        data = bytes.fromhex((f.text or "").strip())
        break
if data is None or len(data) != 12300:
    sys.exit("no enabled FeatureType=8 12300-byte LUT in mode " + want_mode)

vals = list(__import__("struct").unpack("<3075I", data))
r, g, b = vals[3:1027], vals[1027:2051], vals[2051:3075]
if len(r) != 1024:
    sys.exit("bad block lengths")
if any(v > 1023 for v in r + g + b):
    sys.exit("values exceed 10-bit")

lines = [
    "/* Generated from the stock RM69380 QDCM %s FeatureType 8. */" % want_mode,
    "/* 1024 entries each, 10-bit; channel order here is R/G/B. */",
]
for name, block in (("R", r), ("G", g), ("B", b)):
    lines.append("static const u16 j716f_qdcm_gc_%s[DPU_GAMMA_LUT_SIZE] = {" % name.lower())
    for i in range(0, 1024, 16):
        lines.append("\t" + ", ".join(str(v) for v in block[i:i+16]) + ",")
    lines.append("};")
open(out_path, "w").write("\n".join(lines) + "\n")
print("wrote", out_path, "mode", want_mode,
      "endpoints R/G/B", r[-1], g[-1], b[-1])

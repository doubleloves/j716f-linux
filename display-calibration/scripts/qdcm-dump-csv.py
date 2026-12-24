#!/usr/bin/env python3
"""Dump one QDCM FeatureType-8 LUT as CSV (10-bit and 16-bit columns)."""
import csv
import struct
import sys
import xml.etree.ElementTree as ET

xml_path, mode_name, out_csv = sys.argv[1:4]
root = ET.parse(xml_path).getroot()
mode = next(m for m in root.findall("./Disp_Modes/Mode")
            if m.attrib.get("Name") == mode_name)
feat = next(f for f in mode.findall("Feature")
            if f.attrib.get("FeatureType") == "8" and f.attrib.get("Disable") == "false")
vals = struct.unpack("<3075I", bytes.fromhex((feat.text or "").strip()))
b, g, r = vals[3:1027], vals[1027:2051], vals[2051:3075]
with open(out_csv, "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["input_10bit", "r_10bit", "g_10bit", "b_10bit",
                "r_16bit", "g_16bit", "b_16bit"])
    for i in range(1024):
        row = [i, r[i], g[i], b[i]]
        row += [(x[i] * 65535 + 511) // 1023 for x in (r, g, b)]
        w.writerow(row)
print("wrote", out_csv)

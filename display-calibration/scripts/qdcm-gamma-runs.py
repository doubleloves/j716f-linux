#!/usr/bin/env python3
"""Find monotonic runs in the 3075-value QDCM gamma payloads."""
import struct, sys
from pathlib import Path
import xml.etree.ElementTree as ET

root = ET.parse(sys.argv[1]).getroot()
for mode in root.findall("./Disp_Modes/Mode"):
    for f in mode.findall("Feature"):
        if f.attrib.get("FeatureType") in ("7", "8") and f.attrib.get("Disable") == "false":
            data = bytes.fromhex((f.text or "").strip())
            vals = struct.unpack("<3075I", data)
            runs = []
            s = 0
            for i in range(1, len(vals)):
                if vals[i] < vals[i - 1]:
                    runs.append((s, i - 1, i - s))
                    s = i
            runs.append((s, len(vals) - 1, len(vals) - s))
            print("mode", mode.attrib.get("ModeID"), mode.attrib.get("Name"),
                  "feature", f.attrib.get("FeatureType"), "runs", runs[:10])
            for a, b, n in runs[:5]:
                print("   run", a, b, n, "first", vals[a:a+4], "last", vals[b-3:b+1])
            if f.attrib.get("FeatureType") == "7":
                continue
            break
    else:
        continue
    # only first enabled occurrence per mode (Modes 13,16,9,12,1,2,3)

#!/usr/bin/env python3
"""Report the enabled 1024-entry gamma LUT endpoints per mode (block order B,G,R)."""
import struct, sys
import xml.etree.ElementTree as ET

root = ET.parse(sys.argv[1]).getroot()
for mode in root.findall("./Disp_Modes/Mode"):
    for f in mode.findall("Feature"):
        if f.attrib.get("FeatureType") != "8" or f.attrib.get("Disable") != "false":
            continue
        vals = struct.unpack("<3075I", bytes.fromhex((f.text or "").strip()))
        print(mode.attrib.get("ModeID"), mode.attrib.get("Name"),
              "header", vals[:3], "blockmax", [max(vals[s:s+1024]) for s in (3,1027,2051)],
              "blockends", [vals[s+1023] for s in (3,1027,2051)],
              "1023-normalized", [round(vals[s+1023] / 1023, 4) for s in (3,1027,2051)])

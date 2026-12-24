#!/usr/bin/env python3
"""Summarize QDCM modes and features (type, size, enabled)."""
import sys
import xml.etree.ElementTree as ET

root = ET.parse(sys.argv[1]).getroot()
for mode in root.findall("./Disp_Modes/Mode"):
    print("MODE", mode.attrib.get("ModeID"), mode.attrib.get("Name"),
          "default=", mode.attrib.get("IsDefaultMode"),
          "gamut=", mode.attrib.get("ColorGamut"),
          "pq=", mode.attrib.get("PictureQuality"),
          "nfeatures=", mode.attrib.get("NumOfFeatures"))
    for f in mode.findall("Feature"):
        data = f.text or ""
        print("   feat", f.attrib.get("FeatureType"), "disable=", f.attrib.get("Disable"),
              "size=", len(data)//2, "bytes")

#!/usr/bin/env python3
"""Test candidate layouts for QDCM FeatureType 7/8 12300-byte gamma LUTs."""
import re, struct, sys

t = open(sys.argv[1], "rb").read().decode("utf-8", "ignore")
feats = []
for m in re.finditer(r'<Feature FeatureType="(\d+)"([^>]*)>([^<]*)</Feature>', t, re.S):
    data = bytes.fromhex(m.group(3).strip()) if m.group(3).strip() else b""
    feats.append((int(m.group(1)), m.group(2), data))

for ftype in (7, 8):
    for i, (ft, attrs, data) in enumerate(feats):
        if ft == ftype and 'Disable="false"' in attrs and len(data) == 12300:
            vals = struct.unpack("<3075I", data)
            print("== FeatureType", ftype, "occ", i, "first24", vals[:24])
            for start in (0, 1, 2, 3):
                seqs = [vals[start+k::3] for k in range(3)]
                print(" start", start, "lens", [len(s) for s in seqs],
                      "mono", [all(s[j] <= s[j+1] for j in range(len(s)-1)) for s in seqs],
                      "first", [s[:4] for s in seqs],
                      "last", [s[-4:] for s in seqs])
            print(" tail", vals[-12:])
            break

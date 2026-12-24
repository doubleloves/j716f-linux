#!/usr/bin/env python3
"""Apply the RM69380 QDCM FeatureType-8 GC LUT through Mutter SetCrtcGamma.

Mutter exposes SetCrtcGamma (used by gsd-color) on its session bus.  The
arguments are 1024-entry 16-bit R/G/B LUTs.  We derive them from the vendor
sRGB_standard QDCM curve, scaling the 10-bit values to 16-bit.
"""
import sys
import xml.etree.ElementTree as ET
import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

xml_path = sys.argv[1]
mode_name = sys.argv[2] if len(sys.argv) > 2 else "sRGB_standard"

root = ET.parse(xml_path).getroot()
mode = next(m for m in root.findall("./Disp_Modes/Mode")
            if m.attrib.get("Name") == mode_name)
feat = next(f for f in mode.findall("Feature")
            if f.attrib.get("FeatureType") == "8" and f.attrib.get("Disable") == "false")
import struct
vals = struct.unpack("<3075I", bytes.fromhex((feat.text or "").strip()))
b, g, r = vals[3:1027], vals[1027:2051], vals[2051:3075]

def to16(v):
    return (v * 65535 + 511) // 1023

red, green, blue = [to16(v) for v in r], [to16(v) for v in g], [to16(v) for v in b]
print("mode", mode_name, "white R/G/B 10-bit", r[-1], g[-1], b[-1],
      "16-bit", red[-1], green[-1], blue[-1])

bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
proxy = Gio.DBusProxy.new_sync(
    bus, Gio.DBusProxyFlags.NONE, None,
    "org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig",
    "org.gnome.Mutter.DisplayConfig", None)

state = proxy.call_sync("GetCurrentState", None, Gio.DBusCallFlags.NONE, -1, None)
serial = state.unpack()[0]
print("serial", serial)

params = GLib.Variant.new_tuple(*[
    GLib.Variant("u", serial),
    GLib.Variant("u", 0),
    GLib.Variant("aq", red),
    GLib.Variant("aq", green),
    GLib.Variant("aq", blue),
])
reply = proxy.call_sync("SetCrtcGamma", params, Gio.DBusCallFlags.NONE, -1, None)
print("SetCrtcGamma ok", reply)

got = proxy.call_sync("GetCrtcGamma", GLib.Variant("(uu)", (serial, 0)),
                      Gio.DBusCallFlags.NONE, -1, None)
out = got.unpack()
print("readback lens", [len(x) for x in out], "ends",
      [x[-1] for x in out], "at256", [x[256] for x in out])

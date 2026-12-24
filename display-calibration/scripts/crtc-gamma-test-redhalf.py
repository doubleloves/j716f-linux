#!/usr/bin/env python3
"""Obvious-path test: read current gamma from Mutter, halve the red channel,
write it back through SetCrtcGamma.  A working DPU gamma path must visibly
turn a neutral screen cyan/pink.  The QDCM LUT is restored separately.
"""
import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
proxy = Gio.DBusProxy.new_sync(
    bus, Gio.DBusProxyFlags.NONE, None,
    "org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig",
    "org.gnome.Mutter.DisplayConfig", None)
serial = proxy.call_sync("GetCurrentState", None,
                         Gio.DBusCallFlags.NONE, -1, None).unpack()[0]
got = proxy.call_sync("GetCrtcGamma", GLib.Variant("(uu)", (serial, 0)),
                      Gio.DBusCallFlags.NONE, -1, None).unpack()
red = [x // 2 for x in got[0]]
green = list(got[1])
blue = list(got[2])
params = GLib.Variant.new_tuple(*[
    GLib.Variant("u", serial), GLib.Variant("u", 0),
    GLib.Variant("aq", red), GLib.Variant("aq", green),
    GLib.Variant("aq", blue)])
print("set red-half", proxy.call_sync("SetCrtcGamma", params, Gio.DBusCallFlags.NONE, -1, None))
got2 = proxy.call_sync("GetCrtcGamma", GLib.Variant("(uu)", (serial, 0)),
                       Gio.DBusCallFlags.NONE, -1, None).unpack()
print("readback ends", [x[-1] for x in got2], "before", [x[-1] for x in got])

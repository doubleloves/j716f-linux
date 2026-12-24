#!/usr/bin/python3
"""Hold a GNOME SessionManager idle inhibitor in the gdm-greeter session."""
import sys
import time

from gi.repository import Gio, GLib

conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
reply = conn.call_sync(
    "org.gnome.SessionManager",
    "/org/gnome/SessionManager",
    "org.gnome.SessionManager",
    "Inhibit",
    GLib.Variant("(susu)", ("j716f-idle-inhibit", 0, "screen blank is handled by pwrkey", 8)),
    GLib.VariantType.new("(u)"),
    Gio.DBusCallFlags.NONE,
    -1,
    None,
)
cookie = reply.unpack()[0]
print("INHIBIT_COOKIE", cookie, flush=True)
if len(sys.argv) > 1:
    time.sleep(int(sys.argv[1]))
else:
    while True:
        time.sleep(3600)
conn.call_sync(
    "org.gnome.SessionManager",
    "/org/gnome/SessionManager",
    "org.gnome.SessionManager",
    "Uninhibit",
    GLib.Variant("(u)", (cookie,)),
    None,
    Gio.DBusCallFlags.NONE,
    -1,
    None,
)
print("UNINHIBITED", flush=True)

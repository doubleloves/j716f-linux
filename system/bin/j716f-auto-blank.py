#!/usr/bin/python3
"""J716F safe auto-blank daemon.

Watches the GNOME/Mutter idle time for the active seat session and calls the
existing VT-blank helper after a configurable idle period. It never changes
DPMS or suspends. The helper switches to the unused black tty2, so the DPU
stays enabled and there is no DPU resume transition.
"""
import os
import pwd
import re
import subprocess
import time

STATE = "/run/j716f-screen-blank.state"
HELPER = "/usr/local/bin/j716f-screen-blank"
OBJECT = "/org/gnome/Mutter/IdleMonitor/Core"
DEST = "org.gnome.Mutter.IdleMonitor"
THRESHOLD = int(os.environ.get("J716F_AUTO_BLANK_SECONDS", "300"))
IDLE_RE = re.compile(r"uint64\s+(\d+)")


def log(msg):
    print(msg, flush=True)


def active_sessions():
    """Return [(uid, username)] for active seat0 greeter/user sessions."""
    out = subprocess.run(
        ["loginctl", "list-sessions", "--no-legend"],
        capture_output=True, text=True, timeout=5,
    ).stdout
    result = []
    for line in out.splitlines():
        parts = line.split()
        if not parts:
            continue
        sid = parts[0]
        try:
            props = subprocess.run(
                ["loginctl", "show-session", sid],
                capture_output=True, text=True, timeout=5,
            ).stdout
            d = dict(x.split("=", 1) for x in props.splitlines() if "=" in x)
            if d.get("Seat") == "seat0" and d.get("Active") == "yes" and d.get("Class") in ("greeter", "user"):
                uid = int(d["User"])
                if os.path.exists("/run/user/%d/bus" % uid):
                    result.append((uid, d["Name"]))
        except Exception:
            continue
    return result


def bus_call(uid, method):
    try:
        pw = pwd.getpwuid(uid)
    except KeyError:
        return None
    env = os.environ.copy()
    env["XDG_RUNTIME_DIR"] = "/run/user/%d" % uid
    env["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/run/user/%d/bus" % uid

    def drop_privileges():
        os.setgroups(os.getgrouplist(pw.pw_name, pw.pw_gid))
        os.setgid(pw.pw_gid)
        os.setuid(uid)

    cmd = [
        "gdbus", "call", "--session", "--dest", DEST, "--object-path", OBJECT,
        "--method", DEST + "." + method,
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=5,
                           env=env, preexec_fn=drop_privileges)
        if r.returncode != 0:
            return None
        return r.stdout.strip()
    except Exception:
        return None


def idle_ms(uid):
    out = bus_call(uid, "GetIdletime")
    if out:
        m = IDLE_RE.search(out)
        if m:
            return int(m.group(1))
    return None


def main():
    log("auto-blank start: threshold=%ds state=%s" % (THRESHOLD, STATE))
    was_blank = os.path.exists(STATE)
    sessions = active_sessions()
    last_scan = time.monotonic()

    while True:
        now = time.monotonic()
        if now - last_scan >= 2.0:
            sessions = active_sessions()
            last_scan = now

        blanked = os.path.exists(STATE)
        if was_blank and not blanked:
            # Power key (or another actor) unblanked us. IdleMonitor's timer
            # does not see the grabbed power key, so reset it explicitly;
            # otherwise auto-blank would fire again immediately.
            for uid, _ in sessions:
                bus_call(uid, "ResetIdletime")
            log("state cleared: reset idle timers")

        if not blanked:
            for uid, _ in sessions:
                idle = idle_ms(uid)
                if idle is not None and idle >= THRESHOLD * 1000:
                    r = subprocess.run([HELPER, "blank"], capture_output=True, text=True)
                    log("idle %d ms on uid %d -> blank rc=%d %s" % (idle, uid, r.returncode, r.stdout.strip()))
                    blanked = True
                    break

        was_blank = blanked
        time.sleep(1.0)


if __name__ == "__main__":
    main()

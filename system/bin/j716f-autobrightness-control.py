#!/usr/bin/python3
"""J716F auto-brightness switch and manual brightness control (GTK4)."""
import os
import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk

BACKLIGHT = "/sys/class/backlight/ae94000.dsi.0"
FLAG = "/home/j716f/.local/state/j716f-autobrightness.disabled"


def read_int(path):
    with open(path) as f:
        return int(f.read().strip())


def autoon():
    return not os.path.exists(FLAG)


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        self.set_title("自动亮度")
        self.set_default_size(480, 250)
        self.set_resizable(False)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, "set_margin_" + side)(24)

        title = Gtk.Label(label="自动亮度")
        title.add_css_class("title-1")
        title.set_halign(Gtk.Align.START)
        box.append(title)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        lbl = Gtk.Label(label="根据环境光自动调节")
        lbl.set_hexpand(True)
        lbl.set_halign(Gtk.Align.START)
        self.switch = Gtk.Switch()
        self.switch.set_valign(Gtk.Align.CENTER)
        self._sw_handler = self.switch.connect("state-set", self.on_switch)
        row.append(lbl)
        row.append(self.switch)
        box.append(row)

        self.state_label = Gtk.Label(label="")
        self.state_label.set_halign(Gtk.Align.START)
        box.append(self.state_label)

        bright_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        bl = Gtk.Label(label="亮度")
        bl.set_halign(Gtk.Align.START)
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 100, 1)
        self.scale.set_hexpand(True)
        self.scale.set_draw_value(True)
        self._scale_handler = self.scale.connect("value-changed", self.on_scale)
        bright_row.append(bl)
        bright_row.append(self.scale)
        box.append(bright_row)

        self.hint = Gtk.Label(label="关闭自动亮度后，可在此或系统亮度滑块中手动调亮度。")
        self.hint.set_halign(Gtk.Align.START)
        self.hint.set_wrap(True)
        self.hint.add_css_class("dim-label")
        box.append(self.hint)

        self.set_child(box)
        self._updating = True
        self.refresh()
        self._updating = False
        GLib.timeout_add(1000, self._tick)

    def current_pct(self):
        try:
            max_b = read_int(os.path.join(BACKLIGHT, "max_brightness"))
            cur = read_int(os.path.join(BACKLIGHT, "actual_brightness"))
            return max(1, min(100, round(cur * 100 / max_b)))
        except Exception:
            return None

    def refresh(self):
        on = autoon()
        pct = self.current_pct()
        self._updating = True
        self.switch.handler_block(self._sw_handler)
        self.switch.set_active(on)
        self.switch.handler_unblock(self._sw_handler)
        self.scale.set_sensitive(not on)
        if pct is not None:
            self.scale.set_value(pct)
        self.state_label.set_text("自动亮度：开" if on else "自动亮度：关（手动）")
        self.hint.set_visible(not on)
        self._updating = False

    def on_switch(self, _switch, state):
        if self._updating:
            return False
        try:
            if state:
                if os.path.exists(FLAG):
                    os.unlink(FLAG)
            else:
                os.makedirs(os.path.dirname(FLAG), exist_ok=True)
                with open(FLAG, "w") as f:
                    f.write("off\n")
        except Exception as e:
            self.state_label.set_text("无法切换：%s" % e)
            return False
        GLib.idle_add(self._refresh_idle)
        return False

    def _refresh_idle(self):
        self.refresh()
        return False

    def on_scale(self, scale, value):
        if self._updating or autoon():
            return
        try:
            max_b = read_int(os.path.join(BACKLIGHT, "max_brightness"))
            v = max(1, min(max_b, int(round(max_b * scale.get_value() / 100))))
            with open(os.path.join(BACKLIGHT, "brightness"), "w") as f:
                f.write(str(v))
        except Exception as e:
            self.state_label.set_text("写入亮度失败：%s" % e)

    def _tick(self):
        # Keep the switch/label in sync if another instance or the CLI changed
        # the flag.  Do not move the slider while auto is on if it is being
        # touched; simply refresh from hardware.
        self.refresh()
        return True


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.j716f.autobrightness")

    def do_activate(self):
        win = self.props.active_window
        if win is None:
            win = Window(self)
        win.present()


if __name__ == "__main__":
    App().run(sys.argv)

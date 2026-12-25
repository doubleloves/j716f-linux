import St from 'gi://St';
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';

export default class OskButtonExtension extends Extension {
    enable() {
        this._a11y = new Gio.Settings({schema_id: 'org.gnome.desktop.a11y.applications'});
        this._lastToggle = 0;
        this._enabledByMe = false;
        this._watchId = null;

        this._indicator = new PanelMenu.Button(0.0, 'OSK Button', true);
        const icon = new St.Icon({
            icon_name: 'input-keyboard-symbolic',
            style_class: 'system-status-icon',
        });
        this._indicator.add_child(icon);

        this._indicator.connect('button-press-event', () => {
            this._toggleKeyboard();
            return Clutter.EVENT_STOP;
        });
        this._indicator.connect('touch-event', (_actor, event) => {
            if (event.type() === Clutter.EventType.TOUCH_END) {
                this._toggleKeyboard();
                return Clutter.EVENT_STOP;
            }
            return Clutter.EVENT_PROPAGATE;
        });

        Main.panel.addToStatusArea(this.uuid, this._indicator, 0, 'right');
    }

    _stopWatch() {
        if (this._watchId) {
            GLib.source_remove(this._watchId);
            this._watchId = null;
        }
    }

    _cleanupA11y() {
        this._stopWatch();
        if (this._enabledByMe && this._a11y) {
            this._a11y.set_boolean('screen-keyboard-enabled', false);
            this._enabledByMe = false;
        }
    }

    _toggleKeyboard() {
        const now = Date.now();
        if (now - this._lastToggle < 300)
            return;
        this._lastToggle = now;

        if (Main.keyboard.visible) {
            Main.keyboard.close();
            this._cleanupA11y();
        } else {
            if (!this._a11y.get_boolean('screen-keyboard-enabled')) {
                this._a11y.set_boolean('screen-keyboard-enabled', true);
                this._enabledByMe = true;
            }
            GLib.timeout_add(GLib.PRIORITY_DEFAULT, 50, () => {
                Main.keyboard.open(Main.layoutManager.focusIndex);
                this._stopWatch();
                this._watchId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 500, () => {
                    if (!Main.keyboard.visible) {
                        this._cleanupA11y();
                        return GLib.SOURCE_REMOVE;
                    }
                    return GLib.SOURCE_CONTINUE;
                });
                return GLib.SOURCE_REMOVE;
            });
        }
    }

    disable() {
        this._cleanupA11y();
        this._indicator?.destroy();
        this._indicator = null;
        this._a11y = null;
    }
}

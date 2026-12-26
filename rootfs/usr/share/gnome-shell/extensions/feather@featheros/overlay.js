import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import Shell from 'gi://Shell';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {isDark} from './util.js';

/** A short-lived modal layer: Esc or a click outside closes it. Nothing exists while it is shut. */
export class Overlay {
    constructor() {
        this._iface = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._layer = null;
    }

    get isOpen() {
        return this._layer !== null;
    }

    open(card, rect = null) {
        this.close();
        const m = Main.layoutManager.currentMonitor;
        const layer = new St.Widget({reactive: true, x: m.x, y: m.y, width: m.width, height: m.height});
        if (isDark(this._iface))
            card.add_style_class_name('feather-dark');
        layer.add_child(card);
        Main.layoutManager.addTopChrome(layer);
        if (rect) {
            card.set_position(rect.x - m.x, rect.y - m.y);
            card.set_size(rect.width, rect.height);
        } else {
            const [, , w, h] = card.get_preferred_size();
            card.set_position(Math.round((m.width - w) / 2), Math.round((m.height - h) / 3));
        }
        const grab = Main.pushModal(layer, {actionMode: Shell.ActionMode.POPUP});
        layer.connect('button-press-event', (_a, event) => {
            const [x, y] = event.get_coords();
            const [cx, cy] = card.get_transformed_position();
            const [cw, ch] = card.get_transformed_size();
            if (x < cx || y < cy || x > cx + cw || y > cy + ch)
                this.close();
            return Clutter.EVENT_STOP;
        });
        layer.connect('key-press-event', (_a, event) => {
            if (event.get_key_symbol() !== Clutter.KEY_Escape)
                return Clutter.EVENT_PROPAGATE;
            this.close();
            return Clutter.EVENT_STOP;
        });
        this._layer = layer;
        this._grab = grab;
        card.navigate_focus(null, St.DirectionType.TAB_FORWARD, false);
    }

    close() {
        if (!this._layer)
            return;
        const layer = this._layer;
        this._layer = null;
        Main.popModal(this._grab);
        layer.destroy();
    }
}

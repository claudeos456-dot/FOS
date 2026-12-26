import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import Shell from 'gi://Shell';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

export const DOCK_H = 62;
export const MARGIN = 8;
export const UI_DIR = '/usr/share/featheros/ui';
// primary and secondary mouse buttons
export const BUTTONS = 1 | 4;

export function vbox(props = {}) {
    const box = new St.BoxLayout(props);
    box.layout_manager.orientation = Clutter.Orientation.VERTICAL;
    return box;
}

export function isDark(settings) {
    return settings.get_string('color-scheme') === 'prefer-dark';
}

export function svgIcon(name, size, dark) {
    const path = `${UI_DIR}/${name}${dark ? '-dark' : ''}.svg`;
    return new St.Icon({gicon: Gio.icon_new_for_string(path), icon_size: size});
}

export function blurEffect(radius = 40) {
    return new Shell.BlurEffect({mode: Shell.BlurMode.BACKGROUND, radius, brightness: 1.0});
}

/** Blur is redrawn by the CPU when there is no 3D acceleration (most VMs), so skip it there. */
export function canBlur(settings) {
    return settings.get_boolean('frosted-glass') &&
        (global.backend.is_rendering_hardware_accelerated?.() ?? true);
}

export function spawn(argv) {
    try {
        Gio.Subprocess.new(argv, Gio.SubprocessFlags.NONE);
    } catch (e) {
        Main.notifyError(`Could not run ${argv[0]}`, e.message);
    }
}

/** A popup anchored above an actor. The caller owns it and must call destroy(). */
export class Popup {
    constructor(anchor, dark) {
        this.menu = new PopupMenu.PopupMenu(anchor, 0.5, St.Side.BOTTOM);
        this.menu.actor.add_style_class_name('feather-menu');
        if (dark)
            this.menu.actor.add_style_class_name('feather-dark');
        Main.uiGroup.add_child(this.menu.actor);
        this.menu.actor.hide();
        this._manager = new PopupMenu.PopupMenuManager(anchor);
        this._manager.addMenu(this.menu);
    }

    destroy() {
        this._manager.removeMenu(this.menu);
        this.menu.destroy();
    }
}

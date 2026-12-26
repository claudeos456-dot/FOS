import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import GioUnix from 'gi://GioUnix';
import Pango from 'gi://Pango';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {DOCK_H, MARGIN, BUTTONS, Popup, vbox, isDark, spawn} from './util.js';

const CELL_W = 100;
const CELL_H = 96;

/** Icons for ~/Desktop, drawn just above the wallpaper. */
export class DesktopIcons {
    constructor() {
        this._iface = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._popup = null;
        this._idle = 0;
        const path = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DESKTOP) ??
            GLib.build_filenamev([GLib.get_home_dir(), 'Desktop']);
        this._dir = Gio.File.new_for_path(path);
        this.actor = new St.Widget();
        global.window_group.insert_child_above(this.actor, Main.layoutManager._backgroundGroup);
        try {
            this._monitor = this._dir.monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, null);
            this._monitor.connectObject('changed', () => this._queue(), this);
        } catch (e) {
            console.warn(`Feather: cannot watch the desktop folder: ${e.message}`);
        }
        Main.layoutManager.connectObject('monitors-changed', () => this._queue(), this);
        this._queue();
    }

    _queue() {
        if (this._idle)
            return;
        this._idle = GLib.timeout_add(GLib.PRIORITY_DEFAULT_IDLE, 200, () => {
            this._idle = 0;
            this._refresh();
            return GLib.SOURCE_REMOVE;
        });
    }

    _refresh() {
        this._popup?.destroy();
        this._popup = null;
        this.actor.destroy_all_children();
        const monitor = Main.layoutManager.primaryMonitor;
        if (!monitor)
            return;
        let files;
        try {
            const list = this._dir.enumerate_children('standard::name,standard::display-name,standard::icon,' +
                'standard::is-hidden', Gio.FileQueryInfoFlags.NONE, null);
            files = [];
            let info;
            while ((info = list.next_file(null))) {
                if (!info.get_is_hidden())
                    files.push(info);
            }
            list.close(null);
        } catch {
            return;
        }
        files.sort((a, b) => a.get_display_name().localeCompare(b.get_display_name()));
        const rows = Math.max(1, Math.floor((monitor.height - DOCK_H - 2 * MARGIN - 16) / CELL_H));
        files.forEach((info, i) => {
            const item = this._item(info);
            item.set_position(monitor.x + 8 + Math.floor(i / rows) * CELL_W, monitor.y + 8 + (i % rows) * CELL_H);
            this.actor.add_child(item);
        });
    }

    _item(info) {
        const file = this._dir.get_child(info.get_name());
        const app = info.get_name().endsWith('.desktop')
            ? GioUnix.DesktopAppInfo.new_from_filename(file.get_path()) : null;
        const box = vbox({style_class: 'feather-desktop-box'});
        box.add_child(new St.Icon({
            gicon: app?.get_icon() ?? info.get_icon(), icon_size: 48, x_align: Clutter.ActorAlign.CENTER,
        }));
        const label = new St.Label({
            text: app?.get_display_name() ?? info.get_display_name(), x_align: Clutter.ActorAlign.CENTER,
        });
        label.clutter_text.ellipsize = Pango.EllipsizeMode.END;
        box.add_child(label);
        const item = new St.Button({
            style_class: 'feather-desktop-item', child: box, width: CELL_W - 4, button_mask: BUTTONS,
            track_hover: true, can_focus: true,
        });
        const open = () => {
            try {
                if (app)
                    app.launch([], global.create_app_launch_context(0, -1));
                else
                    Gio.AppInfo.launch_default_for_uri(file.get_uri(), global.create_app_launch_context(0, -1));
            } catch (e) {
                Main.notifyError('Could not open', e.message);
            }
        };
        let last = 0;
        item.connect('clicked', (_b, clicked) => {
            if (clicked === Clutter.BUTTON_SECONDARY) {
                this._menu(item, file, open);
                return;
            }
            const now = GLib.get_monotonic_time();
            if (now - last < 500000)
                open();
            last = now;
        });
        return item;
    }

    _menu(item, file, open) {
        this._popup?.destroy();
        this._popup = new Popup(item, isDark(this._iface));
        this._popup.menu.addAction('Open', open);
        this._popup.menu.addAction('Open Desktop folder', () => spawn(['nautilus', this._dir.get_path()]));
        this._popup.menu.addAction('Move to Trash', () => file.trash_async(GLib.PRIORITY_DEFAULT, null, (f, res) => {
            try {
                f.trash_finish(res);
            } catch (e) {
                Main.notifyError('Could not move to Trash', e.message);
            }
        }));
        this._popup.menu.open();
    }

    destroy() {
        if (this._idle)
            GLib.source_remove(this._idle);
        this._popup?.destroy();
        this._monitor?.disconnectObject(this);
        this._monitor?.cancel();
        Main.layoutManager.disconnectObject(this);
        this.actor.destroy();
    }
}

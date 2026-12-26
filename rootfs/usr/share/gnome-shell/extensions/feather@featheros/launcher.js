import GLib from 'gi://GLib';
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import Shell from 'gi://Shell';
import St from 'gi://St';
import * as AppFavorites from 'resource:///org/gnome/shell/ui/appFavorites.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {calculate} from './calc.js';
import {frost} from './glass.js';
import {DOCK_H, MARGIN, BUTTONS, Popup, vbox, isDark, blurEffect} from './util.js';

// one tile (120px + 2 x 8px padding) plus the 8px gap, and the launcher's side padding
const CELL = 144;
const SIDES = 120;

export class Launcher {
    constructor(extension) {
        this._settings = extension.getSettings();
        this._iface = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._appSystem = Shell.AppSystem.get_default();
        this._actor = null;
        this._grab = null;
        this._popup = null;
        this._shown = [];
    }

    toggle() {
        if (this._actor)
            this.close();
        else
            this.open();
    }

    // Frosted glass. With 3D acceleration it is a live blur, which also softens open windows.
    // Without it (many virtual machines) a live blur is far too slow, so a blurred copy of the
    // wallpaper is put behind the launcher instead.
    _dress(actor, m) {
        const dark = isDark(this._iface);
        const blur = this._settings.get_boolean('frosted-glass');
        const strength = this._settings.get_int('launcher-blur-strength');
        const opacity = this._settings.get_int('launcher-opacity') / 100;
        const rgb = dark ? '14,18,26' : '240,245,251';
        actor.set_style(`background-color: rgba(${rgb},${blur ? Math.min(0.97, opacity + (dark ? 0.08 : 0)) : 0.94});`);
        if (!blur)
            return;
        if (global.backend.is_rendering_hardware_accelerated?.() ?? true) {
            actor.add_effect(blurEffect(strength * 10));
            return;
        }
        const background = new Gio.Settings({schema_id: 'org.gnome.desktop.background'});
        const path = Gio.File.new_for_uri(background.get_string(dark ? 'picture-uri-dark' : 'picture-uri')).get_path();
        if (!path?.match(/\.(jpe?g|png|webp)$/i))
            return;
        const height = m.height - DOCK_H - 2 * MARGIN;
        try {
            const picture = frost(path, m, {x: 0, y: 0, width: m.width, height}, strength, 0);
            this._file = `${GLib.get_user_runtime_dir()}/feather-launcher.png`;
            picture.savev(this._file, 'png', [], []);
            const scale = St.ThemeContext.get_for_stage(global.stage).scale_factor;
            this._backdrop = new St.Widget({x: m.x, y: m.y, width: m.width, height,
                style: `background-image: url("file://${this._file}"); ` +
                    `background-size: ${m.width / scale}px ${height / scale}px;`});
            // under the launcher, which is added after this
            Main.layoutManager.addTopChrome(this._backdrop);
            // the file name is reused, so drop the copy St may have kept from last time
            St.TextureCache.get_default().emit('texture-file-changed', Gio.File.new_for_path(this._file));
        } catch (e) {
            logError(e, 'Feather: could not blur the wallpaper');
        }
    }

    // built when opened and destroyed when closed, so it uses no memory in between
    open() {
        const m = Main.layoutManager.primaryMonitor;
        const actor = this._actor = vbox({style_class: 'feather-launcher', reactive: true});
        if (isDark(this._iface))
            actor.add_style_class_name('feather-dark');
        actor.set_position(m.x, m.y);
        actor.set_size(m.width, m.height - DOCK_H - 2 * MARGIN);
        this._dress(actor, m);

        const close = new St.Button({
            style_class: 'feather-close', x_align: Clutter.ActorAlign.END, x_expand: true,
            accessible_name: 'Close', child: new St.Icon({icon_name: 'window-close-symbolic', icon_size: 16}),
        });
        close.connect('clicked', () => this.close());
        actor.add_child(close);

        this._entry = new St.Entry({
            style_class: 'feather-search', hint_text: 'Search apps or calculate', can_focus: true,
            x_align: Clutter.ActorAlign.CENTER,
        });
        this._entry.clutter_text.connect('text-changed', () => this._fill());
        this._entry.clutter_text.connect('activate', () => this._enter());
        actor.add_child(this._entry);

        this._grid = vbox({style_class: 'feather-grid', x_align: Clutter.ActorAlign.CENTER, x_expand: true});
        const scroll = new St.ScrollView({x_expand: true, y_expand: true});
        const content = vbox({x_expand: true});
        content.add_child(this._grid);
        scroll.set_child(content);
        actor.add_child(scroll);

        const scale = St.ThemeContext.get_for_stage(global.stage).scale_factor;
        this._columns = Math.max(3, Math.min(9, Math.floor((m.width / scale - SIDES + 8) / CELL)));
        this._apps = this._appSystem.get_installed()
            .filter(info => info.should_show())
            .map(info => this._appSystem.lookup_app(info.get_id()))
            .filter(app => app)
            .sort((a, b) => a.get_name().localeCompare(b.get_name()));
        // search text and tiles are made once per opening, so typing only rearranges them
        this._words = new Map(this._apps.map(app => {
            const info = app.get_app_info();
            return [app, [app.get_name(), app.get_id(), info?.get_description?.() ?? '',
                ...info?.get_keywords?.() ?? []].join('\n').toLowerCase()];
        }));
        this._tiles = new Map();
        this._answer = null;

        Main.layoutManager.addTopChrome(actor);
        // grabbing the whole UI keeps the dock clickable while the launcher is open
        this._grab = Main.pushModal(Main.uiGroup, {actionMode: Shell.ActionMode.POPUP});
        this._stageId = global.stage.connect('captured-event', (_s, event) => {
            if (event.type() === Clutter.EventType.KEY_PRESS && event.get_key_symbol() === Clutter.KEY_Escape &&
                !this._popup?.menu.isOpen) {
                this.close();
                return Clutter.EVENT_STOP;
            }
            return Clutter.EVENT_PROPAGATE;
        });
        this._fill();
        this._entry.grab_key_focus();
        actor.opacity = 0;
        actor.ease({opacity: 255, duration: 120, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
    }

    _fill() {
        const q = this._entry.get_text().trim().toLowerCase();
        this._shown = this._apps.filter(app => !q || this._words.get(app).includes(q));
        // names that start with the text come first
        if (q) {
            const rank = app => app.get_name().toLowerCase().startsWith(q) ? 0 : 1;
            this._shown.sort((a, b) => rank(a) - rank(b));
        }
        this._popup?.destroy();
        this._popup = null;
        for (const row of this._grid.get_children()) {
            for (const child of row.get_children()) {
                if (child._featherTile)
                    row.remove_child(child);
            }
        }
        this._grid.destroy_all_children();
        this._answer = calculate(q);
        if (this._answer !== null) {
            const result = new St.Button({
                style_class: 'feather-result', label: `= ${this._answer}    (Enter to copy)`, can_focus: true,
                x_align: Clutter.ActorAlign.CENTER,
            });
            result.connect('clicked', () => this._enter());
            this._grid.add_child(result);
        }
        let row = null;
        this._shown.forEach((app, i) => {
            if (i % this._columns === 0) {
                row = new St.BoxLayout({style_class: 'feather-grid-row'});
                this._grid.add_child(row);
            }
            let tile = this._tiles.get(app);
            if (!tile) {
                tile = this._tile(app);
                tile._featherTile = true;
                this._tiles.set(app, tile);
            }
            row.add_child(tile);
        });
    }

    _enter() {
        if (this._answer !== null) {
            St.Clipboard.get_default().set_text(St.ClipboardType.CLIPBOARD, String(this._answer));
            this.close();
        } else if (this._shown[0]) {
            this._launch(this._shown[0]);
        }
    }

    _tile(app) {
        const box = vbox({style_class: 'feather-tile-box'});
        const icon = app.create_icon_texture(this._settings.get_int('launcher-icon-size'));
        icon.x_align = Clutter.ActorAlign.CENTER;
        box.add_child(icon);
        const name = new St.Label({text: app.get_name(), x_align: Clutter.ActorAlign.CENTER});
        box.add_child(name);
        const tile = new St.Button({
            style_class: 'feather-tile', child: box, can_focus: true, track_hover: true, button_mask: BUTTONS,
        });
        tile.connect('clicked', (_b, clicked) => {
            if (clicked === Clutter.BUTTON_SECONDARY)
                this._menu(app, tile);
            else
                this._launch(app);
        });
        return tile;
    }

    _menu(app, tile) {
        const favorites = AppFavorites.getAppFavorites();
        const pinned = favorites.isFavorite(app.get_id());
        this._popup?.destroy();
        this._popup = new Popup(tile, isDark(this._iface));
        this._popup.menu.addAction(pinned ? 'Remove from Dock' : 'Keep in Dock', () => {
            if (pinned)
                favorites.removeFavorite(app.get_id());
            else
                favorites.addFavorite(app.get_id());
        });
        this._popup.menu.open();
    }

    _launch(app) {
        this.close();
        app.activate();
    }

    close() {
        if (!this._actor)
            return;
        global.stage.disconnect(this._stageId);
        this._popup?.destroy();
        this._popup = null;
        Main.popModal(this._grab);
        this._grab = null;
        // tiles filtered out by a search are not inside the launcher any more
        for (const tile of this._tiles.values()) {
            if (!tile.get_parent())
                tile.destroy();
        }
        this._actor.destroy();
        this._actor = null;
        this._backdrop?.destroy();
        this._backdrop = null;
        this._tiles = this._words = this._apps = null;
        this._shown = [];
    }
}

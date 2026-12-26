import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import GnomeDesktop from 'gi://GnomeDesktop';
import NM from 'gi://NM';
import Shell from 'gi://Shell';
import St from 'gi://St';
import UPower from 'gi://UPowerGlib';
import * as AppFavorites from 'resource:///org/gnome/shell/ui/appFavorites.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {DOCK_H, MARGIN, BUTTONS, Popup, vbox, isDark, svgIcon} from './util.js';
import * as Panels from './panels.js';
import {DockGlass} from './glass.js';

export class Dock {
    constructor(extension) {
        this._ext = extension;
        this._settings = extension.getSettings();
        this._iface = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._appSystem = Shell.AppSystem.get_default();
        this._favorites = AppFavorites.getAppFavorites();
        this._popup = null;
        this._popupKey = null;
        this._items = new Map();
        this._separator = null;
        this._nm = null;
        this._cancel = new Gio.Cancellable();
        this._idle = 0;

        this.actor = new St.Widget({layout_manager: new Clutter.BinLayout()});
        const glass = new St.Widget({
            layout_manager: new Clutter.BinLayout(), x_expand: true, y_expand: true,
            style_class: 'feather-glass',
        });
        this.bar = new St.Widget({
            layout_manager: new Clutter.BinLayout(), x_expand: true, y_expand: true,
            style_class: 'feather-dock', reactive: true,
        });
        this._glass = new DockGlass(this.bar, this._settings, this._iface);
        glass.add_child(this._glass.actor);
        glass.add_child(this.bar);
        this.actor.add_child(glass);

        this._left = this._section(Clutter.ActorAlign.START);
        this._center = this._section(Clutter.ActorAlign.CENTER);
        this._right = this._section(Clutter.ActorAlign.END);

        this._ring = this._button('Apps', () => extension.launcher.toggle(), () => this._shellMenu());
        this._left.add_child(this._ring);
        this._buildStatus();

        Main.layoutManager.addChrome(this.actor, {affectsStruts: true, trackFullscreen: true});
        this.relayout();

        this._appSystem.connectObject('app-state-changed', () => this._queueRedock(),
            // icons may have changed on disk, so build them all again
            'installed-changed', () => {
                this._forget();
                this._queueRedock();
            }, this);
        this._favorites.connectObject('changed', () => this._queueRedock(), this);
        global.display.connectObject('notify::focus-window', () => this._syncFocus(), this);
        Main.layoutManager.connectObject('monitors-changed', () => this.relayout(), this);
        this._iface.connectObject('changed::color-scheme', () => this._syncTheme(),
            'changed::clock-format', () => this._syncClock(), this);
        this._settings.connectObject('changed::dock-icon-size', () => this._queueRedock(), this);

        this._syncTheme();
        this._redock();

        // glide up and fade in at login
        this.actor.opacity = 0;
        this.actor.translation_y = 22;
        this.actor.ease({opacity: 255, translation_y: 0, duration: 320, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
    }

    _section(align) {
        const box = new St.BoxLayout({
            x_expand: true, y_expand: true, x_align: align, y_align: Clutter.ActorAlign.CENTER,
            style_class: 'feather-section',
        });
        this.bar.add_child(box);
        return box;
    }

    _button(name, onClick, onMenu = null, onMiddle = null) {
        const button = new St.Button({
            style_class: 'feather-button', can_focus: true, track_hover: true,
            button_mask: BUTTONS, accessible_name: name, y_align: Clutter.ActorAlign.CENTER,
        });
        button.connect('clicked', (_b, clicked) => {
            this._hideTip();
            if (clicked === Clutter.BUTTON_MIDDLE)
                onMiddle?.();
            else if (clicked === Clutter.BUTTON_SECONDARY)
                onMenu?.();
            else
                onClick();
        });
        button.connect('notify::hover', () => button.hover ? this._showTip(button) : this._hideTip());
        return button;
    }

    _showTip(button) {
        this._hideTip();
        this._tip = new St.Label({style_class: 'feather-tooltip', text: button.accessible_name});
        if (isDark(this._iface))
            this._tip.add_style_class_name('feather-dark');
        Main.layoutManager.addTopChrome(this._tip);
        const [x, y] = button.get_transformed_position();
        const [w] = button.get_transformed_size();
        this._tip.set_position(Math.max(0, Math.round(x + w / 2 - this._tip.width / 2)),
            Math.round(y - this._tip.height - 10));
    }

    _hideTip() {
        this._tip?.destroy();
        this._tip = null;
    }

    relayout() {
        const m = Main.layoutManager.primaryMonitor;
        if (!m)
            return;
        this.actor.set_position(m.x, m.y + m.height - DOCK_H - 2 * MARGIN);
        this.actor.set_size(m.width, DOCK_H + 2 * MARGIN);
    }

    // ---------------------------------------------------------------- apps
    _queueRedock() {
        if (this._idle)
            return;
        this._idle = GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
            this._idle = 0;
            this._redock();
            return GLib.SOURCE_REMOVE;
        });
    }

    // Only add, remove or move what changed: rebuilding every icon makes the whole dock flicker.
    _redock() {
        const pinned = this._favorites.getFavorites();
        const extra = this._appSystem.get_running().filter(a => !this._favorites.isFavorite(a.get_id()));
        const apps = [...pinned, ...extra];
        const wanted = new Set(apps.map(a => a.get_id()));
        for (const id of [...this._items.keys()]) {
            if (!wanted.has(id))
                this._drop(id);
        }

        const order = apps.map(app => this._item(app).column);
        if (pinned.length && extra.length) {
            this._separator ??= new St.Widget({style_class: 'feather-separator'});
            order.splice(pinned.length, 0, this._separator);
        } else {
            this._separator?.destroy();
            this._separator = null;
        }
        order.forEach((actor, i) => {
            if (!actor.get_parent())
                this._center.insert_child_at_index(actor, i);
            else if (this._center.get_child_at_index(i) !== actor)
                this._center.set_child_at_index(actor, i);
        });
        this._syncFocus();
    }

    _item(app) {
        const id = app.get_id();
        const size = this._settings.get_int('dock-icon-size');
        let item = this._items.get(id);
        if (!item) {
            const column = vbox({style_class: 'feather-item'});
            const button = this._button(app.get_name(), () => this._activate(app), () => this._appMenu(app, button),
                () => app.can_open_new_window() && app.open_new_window(-1));
            const dot = new St.Widget({style_class: 'feather-dot', x_align: Clutter.ActorAlign.CENTER});
            column.add_child(button);
            column.add_child(dot);
            // middle click: new window. Scroll: switch between the app's windows
            button.button_mask = BUTTONS | 2;
            button.connect('scroll-event', (_b, event) => this._cycle(app, event.get_scroll_direction()));
            item = {app, column, button, dot, size: 0};
            this._items.set(id, item);
        }
        if (item.size !== size) {
            // the app's own icon, exactly as the app ships it
            item.button.set_child(app.create_icon_texture(size));
            item.size = size;
        }
        if (app.state !== Shell.AppState.STOPPED)
            item.dot.add_style_class_name('on');
        else
            item.dot.remove_style_class_name('on');
        return item;
    }

    _drop(id) {
        this._hideTip();
        if (this._popupKey === `app:${id}`)
            this._closePopup();
        this._items.get(id)?.column.destroy();
        this._items.delete(id);
    }

    _forget() {
        for (const id of [...this._items.keys()])
            this._drop(id);
    }

    _syncFocus() {
        const focused = Shell.WindowTracker.get_default().focus_app;
        for (const {app, button} of this._items.values()) {
            if (app === focused)
                button.add_style_pseudo_class('active');
            else
                button.remove_style_pseudo_class('active');
        }
    }

    _activate(app) {
        this._ext.launcher.close();
        const windows = app.get_windows();
        if (!windows.length)
            app.activate();
        else if (windows[0].has_focus())
            windows[0].minimize();
        else
            Main.activateWindow(windows[0]);
    }

    _cycle(app, direction) {
        const step = direction === Clutter.ScrollDirection.UP ? -1
            : direction === Clutter.ScrollDirection.DOWN ? 1 : 0;
        // a fixed order: the usual list is by recent use and would only flip between two
        const windows = app.get_windows().sort((a, b) => a.get_stable_sequence() - b.get_stable_sequence());
        if (!step || !windows.length)
            return Clutter.EVENT_PROPAGATE;
        const i = windows.indexOf(global.display.focus_window);
        Main.activateWindow(windows[i < 0 ? 0 : (i + step + windows.length) % windows.length]);
        return Clutter.EVENT_STOP;
    }

    _openPopup(key, anchor, fill) {
        const same = this._popupKey === key && this._popup?.menu.isOpen;
        this._closePopup();
        if (same)
            return;
        this._popup = new Popup(anchor, isDark(this._iface));
        this._popupKey = key;
        fill(this._popup.menu);
        this._popup.menu.open();
    }

    _closePopup() {
        this._popup?.destroy();
        this._popup = null;
        this._popupKey = null;
    }

    _appMenu(app, button) {
        const pinned = this._favorites.isFavorite(app.get_id());
        this._openPopup(`app:${app.get_id()}`, button, menu => {
            const windows = app.get_windows();
            if (windows.length > 1) {
                for (const w of windows.slice(0, 8))
                    menu.addAction((w.get_title() ?? app.get_name()).slice(0, 40), () => Main.activateWindow(w));
            }
            menu.addAction(windows.length ? 'Show' : 'Open', () => app.activate());
            if (app.can_open_new_window())
                menu.addAction('New Window', () => app.open_new_window(-1));
            if (windows.length)
                menu.addAction('Close', () => app.request_quit());
            menu.addAction(pinned ? 'Remove from Dock' : 'Keep in Dock', () => {
                if (pinned)
                    this._favorites.removeFavorite(app.get_id());
                else
                    this._favorites.addFavorite(app.get_id());
            });
        });
    }

    _shellMenu() {
        this._openPopup('shell', this._ring, menu => {
            for (const [label, size] of [['Small icons', 32], ['Medium icons', 40], ['Large icons', 46]])
                menu.addAction(label, () => this._settings.set_int('dock-icon-size', size));
            menu.addAction('Appearance options…', () => GLib.spawn_command_line_async('feather-appearance'));
        });
    }

    // ---------------------------------------------------------------- status area
    _buildStatus() {
        this._right.add_child(new St.Widget({style_class: 'feather-separator'}));

        this._clock = this._button('Calendar', () => this._openPopup('cal', this._clock, m => Panels.calendar(m)));
        this._clockLabel = new St.Label({y_align: Clutter.ActorAlign.CENTER});
        this._clock.set_child(this._clockLabel);
        this._wallClock = new GnomeDesktop.WallClock();
        this._wallClock.connectObject('notify::clock', () => this._syncClock(), this);

        this._net = this._button('Network', () => this._openPopup('wifi', this._net, m => Panels.wifi(m, this._nm, this)));
        this._vol = this._button('Sound', () => this._openPopup('vol', this._vol, m => Panels.sound(m, this)));
        this._battery = new St.BoxLayout({style_class: 'feather-battery', y_align: Clutter.ActorAlign.CENTER});
        this._batteryArea = new St.DrawingArea({width: 26, height: 14, y_align: Clutter.ActorAlign.CENTER});
        this._batteryLabel = new St.Label({y_align: Clutter.ActorAlign.CENTER});
        this._battery.add_child(this._batteryArea);
        this._battery.add_child(this._batteryLabel);
        this._ctl = this._button('Control Centre',
            () => this._openPopup('ctl', this._ctl, m => Panels.controlCentre(m, this._nm, this)));

        for (const actor of [this._clock, this._net, this._battery, this._vol, this._ctl])
            this._right.add_child(actor);

        this._upower = UPower.Client.new();
        this._device = this._upower.get_display_device();
        this._device.connectObject('notify::percentage', () => this._syncBattery(),
            'notify::state', () => this._syncBattery(), 'notify::is-present', () => this._syncBattery(), this);
        this._batteryArea.connect('repaint', area => this._drawBattery(area));

        this.mixer = Panels.mixer();
        this.mixer.connectObject('state-changed', () => this._watchSink(),
            'default-sink-changed', () => this._watchSink(), this);
        this._watchSink();

        NM.Client.new_async(this._cancel, (_o, res) => {
            try {
                this._nm = NM.Client.new_finish(res);
            } catch (e) {
                if (!e.matches(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED))
                    console.warn(`Feather: NetworkManager unavailable: ${e.message}`);
                return;
            }
            this._nm.connectObject('notify::primary-connection', () => this._syncNet(),
                'notify::wireless-enabled', () => this._syncNet(), this);
            this._syncNet();
        });
    }

    _watchSink() {
        this._sink?.disconnectObject(this);
        this._sink = this.mixer.get_default_sink();
        this._sink?.connectObject('notify::volume', () => this._syncVolume(),
            'notify::is-muted', () => this._syncVolume(), this);
        this._syncVolume();
    }

    _syncClock() {
        const format = this._iface.get_string('clock-format') === '24h' ? '%H:%M' : '%l:%M %p';
        this._clockLabel.text = GLib.DateTime.new_now_local().format(format).trim();
    }

    _syncNet() {
        const type = this._nm?.primary_connection?.get_connection_type();
        const icon = !type ? 'wifi-off' : type.includes('wireless') ? 'wifi' : 'ethernet';
        this._net.set_child(svgIcon(icon, 20, isDark(this._iface)));
        this._net.accessible_name = this._nm?.primary_connection?.get_id() ?? 'Not connected';
    }

    _syncVolume() {
        const silent = !this._sink || this._sink.is_muted || this._sink.volume === 0;
        this._vol.set_child(svgIcon(silent ? 'volume-muted' : 'volume', 20, isDark(this._iface)));
    }

    _syncBattery() {
        const present = this._device.is_present && this._device.kind === UPower.DeviceKind.BATTERY;
        this._battery.visible = present;
        if (!present)
            return;
        this._batteryLabel.text = `${Math.round(this._device.percentage)}%`;
        this._batteryArea.queue_repaint();
    }

    _drawBattery(area) {
        const cr = area.get_context();
        const pct = this._device.percentage;
        const base = isDark(this._iface) ? [0.87, 0.9, 0.93] : [0.23, 0.25, 0.29];
        const charging = this._device.state === UPower.DeviceState.CHARGING;
        const fill = charging ? [0.18, 0.66, 0.31] : pct <= 15 ? [0.9, 0.28, 0.3] : base;
        cr.setSourceRGBA(...base, 0.7);
        cr.setLineWidth(1.4);
        cr.rectangle(1, 1, 20, 12);
        cr.stroke();
        cr.rectangle(22, 4.5, 2, 5);
        cr.fill();
        cr.setSourceRGBA(...fill, 1);
        cr.rectangle(3, 3, Math.max(2, 16 * pct / 100), 8);
        cr.fill();
        cr.$dispose();
    }

    // ---------------------------------------------------------------- theme
    _syncTheme() {
        const dark = isDark(this._iface);
        if (dark)
            this.actor.add_style_class_name('feather-dark');
        else
            this.actor.remove_style_class_name('feather-dark');
        const ring = Gio.icon_new_for_string(`/usr/share/featheros/ui/${dark ? 'ring-white' : 'ring'}.svg`);
        this._ring.set_child(new St.Icon({gicon: ring, icon_size: 30}));
        this._ctl.set_child(svgIcon('controls', 22, dark));
        this._syncClock();
        this._syncNet();
        this._syncVolume();
        this._syncBattery();
    }

    destroy() {
        this._cancel.cancel();
        this._glass.destroy();
        if (this._idle)
            GLib.source_remove(this._idle);
        this._idle = 0;
        this._hideTip();
        this._closePopup();
        for (const obj of [this._appSystem, this._favorites, global.display, Main.layoutManager, this._iface,
            this._settings, this._wallClock, this._device, this.mixer, this._sink, this._nm])
            obj?.disconnectObject(this);
        this.actor.destroy();
    }
}

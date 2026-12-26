// Windows-style snapping: drag to an edge or corner, Super+arrows, Super+Z layouts and
// "snap assist" (pick the window for the other side). Only signal driven: no timers.
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {vbox} from './util.js';
import {Overlay} from './overlay.js';

// zone: [x, y, width, height] as fractions of the work area
const ZONES = {
    max: [0, 0, 1, 1],
    left: [0, 0, 1 / 2, 1], right: [1 / 2, 0, 1 / 2, 1],
    tl: [0, 0, 1 / 2, 1 / 2], tr: [1 / 2, 0, 1 / 2, 1 / 2],
    bl: [0, 1 / 2, 1 / 2, 1 / 2], br: [1 / 2, 1 / 2, 1 / 2, 1 / 2],
    third1: [0, 0, 1 / 3, 1], third2: [1 / 3, 0, 1 / 3, 1], third3: [2 / 3, 0, 1 / 3, 1],
    wide: [0, 0, 2 / 3, 1],
};
const LAYOUTS = [['left', 'right'], ['wide', 'third3'], ['third1', 'third2', 'third3'],
    ['left', 'tr', 'br'], ['tl', 'tr', 'bl', 'br']];
const OTHER_SIDE = {left: 'right', right: 'left', wide: 'third3', third3: 'wide'};
// what each arrow key does from the current zone, as Windows does it
const KEYS = {
    left: {from: {right: 'restore', tr: 'tl', br: 'bl'}, or: 'left'},
    right: {from: {left: 'restore', tl: 'tr', bl: 'br'}, or: 'right'},
    up: {from: {left: 'tl', right: 'tr', bl: 'left', br: 'right'}, or: 'max'},
    down: {from: {max: 'restore', left: 'bl', right: 'br', tl: 'left', tr: 'right'}, or: 'minimize'},
};
const EDGE = 6;
const CORNER = 48;

const isMax = w => w.is_maximized ? w.is_maximized() : w.get_maximized() !== 0;

function unmaximize(w) {
    if (w.get_maximized)
        w.unmaximize(Meta.MaximizeFlags.BOTH);
    else
        w.unmaximize();
}

function maximize(w) {
    if (w.get_maximized)
        w.maximize(Meta.MaximizeFlags.BOTH);
    else
        w.maximize();
}

// mutter calls a maximized window "not resizable", but it can still be snapped
const canSnap = w => w && w.window_type === Meta.WindowType.NORMAL && !w.fullscreen &&
    !w.skip_taskbar && (isMax(w) || w.allows_resize());

function zoneRect(area, zone) {
    const [x, y, w, h] = ZONES[zone];
    const x1 = Math.round(area.x + x * area.width);
    const y1 = Math.round(area.y + y * area.height);
    return {
        x: x1, y: y1,
        width: Math.round(area.x + (x + w) * area.width) - x1,
        height: Math.round(area.y + (y + h) * area.height) - y1,
    };
}

export class Tiling {
    constructor(settings) {
        this._settings = settings;
        this._overlay = new Overlay();
        this._state = new WeakMap(); // window -> {zone, restore}
        this._drag = null;
        this._preview = null;
        this._later = 0;
        this._keys = [];

        const bind = (name, handler) => {
            Main.wm.addKeybinding(name, settings, Meta.KeyBindingFlags.IGNORE_AUTOREPEAT,
                Shell.ActionMode.NORMAL | Shell.ActionMode.POPUP, () => {
                    // only act over the desktop or over this module's own layer
                    if (Main.actionMode === Shell.ActionMode.POPUP && !this._overlay.isOpen)
                        return;
                    this._overlay.close();
                    handler();
                });
            this._keys.push(name);
        };
        for (const dir of Object.keys(KEYS))
            bind(`snap-${dir}`, () => this._arrow(dir));
        bind('snap-layouts', () => this.showLayouts());

        global.display.connectObject(
            'grab-op-begin', (_d, window, op) => this._dragBegin(window, op),
            'grab-op-end', () => this._dragEnd(), this);
    }

    _zoneOf(window) {
        if (isMax(window))
            return 'max';
        const state = this._state.get(window);
        if (!state || state.zone === 'max')
            return null;
        // forget the zone if the window has been moved or resized since
        const want = zoneRect(window.get_work_area_current_monitor(), state.zone);
        const have = window.get_frame_rect();
        return Math.abs(have.x - want.x) < 24 && Math.abs(have.y - want.y) < 24 ? state.zone : null;
    }

    _remember(window, zone) {
        const state = this._state.get(window);
        // the size to go back to: the one before the first snap (unknown if already maximized)
        const restore = state && this._zoneOf(window) ? state.restore
            : isMax(window) ? null : window.get_frame_rect();
        this._state.set(window, {zone, restore});
    }

    snap(window, zone, monitor = window.get_monitor(), assist = true) {
        if (!canSnap(window))
            return;
        this._remember(window, zone);
        if (zone === 'max') {
            maximize(window);
            return;
        }
        if (isMax(window))
            unmaximize(window);
        const r = zoneRect(window.get_work_area_for_monitor(monitor), zone);
        window.move_resize_frame(true, r.x, r.y, r.width, r.height);
        if (assist && OTHER_SIDE[zone])
            this._assist(window, OTHER_SIDE[zone], monitor);
    }

    restore(window) {
        const state = this._state.get(window);
        this._state.delete(window);
        if (isMax(window))
            unmaximize(window);
        if (state?.restore)
            window.move_resize_frame(true, state.restore.x, state.restore.y, state.restore.width, state.restore.height);
    }

    _arrow(dir) {
        const window = global.display.focus_window;
        if (!window)
            return;
        const next = KEYS[dir].from[this._zoneOf(window)] ?? KEYS[dir].or;
        if (next === 'minimize')
            window.minimize();
        else if (next === 'restore')
            this.restore(window);
        else
            this.snap(window, next);
    }

    // ---------------------------------------------------------------- snap assist
    _assist(snapped, zone, monitor) {
        const windows = global.display.get_tab_list(Meta.TabList.NORMAL, snapped.get_workspace())
            .filter(w => w !== snapped && canSnap(w));
        if (!windows.length)
            return;
        const rect = zoneRect(snapped.get_work_area_for_monitor(monitor), zone);
        const card = vbox({style_class: 'feather-card feather-assist', reactive: true});
        const tracker = Shell.WindowTracker.get_default();
        const columns = windows.length > 2 && rect.width > 440 ? 2 : 1;
        const cell = Math.floor((rect.width - 60) / columns);
        let row = null;
        windows.slice(0, 6).forEach((w, i) => {
            if (i % columns === 0) {
                row = new St.BoxLayout({style_class: 'feather-assist-row', x_align: Clutter.ActorAlign.CENTER});
                card.add_child(row);
            }
            const box = vbox({style_class: 'feather-tile-box'});
            const frame = w.get_frame_rect();
            const texture = w.get_compositor_private();
            if (texture) {
                // a live copy of the window that costs no extra texture memory
                const scale = Math.min((cell - 24) / frame.width, 150 / frame.height, 1);
                box.add_child(new Clutter.Clone({
                    source: texture, width: Math.round(texture.width * scale),
                    height: Math.round(texture.height * scale), x_align: Clutter.ActorAlign.CENTER,
                }));
            }
            const title = new St.Label({
                text: w.get_title() ?? tracker.get_window_app(w)?.get_name() ?? '',
                x_align: Clutter.ActorAlign.CENTER,
                style: `max-width: ${Math.max(80, cell - 24)}px;`,
            });
            box.add_child(title);
            const tile = new St.Button({style_class: 'feather-assist-tile', child: box, can_focus: true});
            tile.connect('clicked', () => {
                this._overlay.close();
                this.snap(w, zone, monitor, false);
                Main.activateWindow(w);
            });
            row.add_child(tile);
        });
        this._overlay.open(card, rect);
    }

    // ---------------------------------------------------------------- Super+Z
    showLayouts() {
        const window = global.display.focus_window;
        if (!canSnap(window))
            return;
        const card = new St.BoxLayout({style_class: 'feather-card feather-layouts', reactive: true});
        for (const zones of LAYOUTS) {
            const map = new St.Widget({width: 112, height: 70});
            for (const zone of zones) {
                const [x, y, w, h] = ZONES[zone];
                const cell = new St.Button({
                    style_class: 'feather-zone', can_focus: true, track_hover: true,
                    accessible_name: `Snap ${zone}`,
                });
                cell.set_position(Math.round(x * 112) + 1, Math.round(y * 70) + 1);
                cell.set_size(Math.round(w * 112) - 2, Math.round(h * 70) - 2);
                cell.connect('clicked', () => {
                    this._overlay.close();
                    Main.activateWindow(window);
                    this.snap(window, zone);
                });
                map.add_child(cell);
            }
            card.add_child(map);
        }
        this._overlay.open(card);
    }

    // ---------------------------------------------------------------- dragging
    _dragBegin(window, op) {
        this._dragFinish();
        if (!canSnap(window) || (op !== Meta.GrabOp.MOVING && op !== Meta.GrabOp.MOVING_UNCONSTRAINED))
            return;
        this._drag = {window, start: window.get_frame_rect(), target: null,
            wasSnapped: !isMax(window) && this._zoneOf(window) !== null};
        window.connectObject('position-changed', () => this._dragMove(), this);
    }

    _target() {
        const [x, y] = global.get_pointer();
        const monitor = global.display.get_current_monitor();
        const m = global.display.get_monitor_geometry(monitor);
        const area = this._drag.window.get_work_area_for_monitor(monitor);
        const left = x <= m.x + EDGE, right = x >= m.x + m.width - 1 - EDGE;
        const top = y <= area.y + EDGE, bottom = y >= area.y + area.height - 1 - EDGE;
        const nearTop = y < area.y + CORNER, nearBottom = y > area.y + area.height - CORNER;
        const nearLeft = x < m.x + CORNER, nearRight = x > m.x + m.width - CORNER;
        let zone = null;
        if ((left && nearTop) || (top && nearLeft))
            zone = 'tl';
        else if ((right && nearTop) || (top && nearRight))
            zone = 'tr';
        else if ((left && nearBottom) || (bottom && nearLeft))
            zone = 'bl';
        else if ((right && nearBottom) || (bottom && nearRight))
            zone = 'br';
        else if (left)
            zone = 'left';
        else if (right)
            zone = 'right';
        else if (top)
            zone = 'max';
        return zone ? {zone, monitor, rect: zoneRect(area, zone)} : null;
    }

    _dragMove() {
        const target = this._target();
        if (target?.zone === this._drag.target?.zone && target?.monitor === this._drag.target?.monitor)
            return;
        this._drag.target = target;
        if (!target) {
            this._preview?.hide();
            return;
        }
        if (!this._preview) {
            this._preview = new St.Widget({style_class: 'feather-snap-preview'});
            global.window_group.add_child(this._preview);
        }
        global.window_group.set_child_below_sibling(this._preview, this._drag.window.get_compositor_private());
        const r = target.rect;
        this._preview.set_position(r.x, r.y);
        this._preview.set_size(r.width, r.height);
        this._preview.show();
    }

    _dragFinish() {
        this._drag?.window.disconnectObject(this);
        this._drag = null;
        this._preview?.destroy();
        this._preview = null;
    }

    _dragEnd() {
        if (!this._drag)
            return;
        const {window, target, wasSnapped, start} = this._drag;
        this._dragFinish();
        const moved = window.get_frame_rect();
        const dragged = Math.abs(moved.x - start.x) + Math.abs(moved.y - start.y) > 8;
        // act after mutter has finished its own grab handling
        if (this._later)
            GLib.source_remove(this._later);
        this._later = GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
            this._later = 0;
            if (target) {
                this.snap(window, target.zone, target.monitor);
            } else if (wasSnapped && dragged) {
                // dragged out of its zone: give the window its old size back under the pointer
                const old = this._state.get(window)?.restore;
                this._state.delete(window);
                if (old) {
                    const [px] = global.get_pointer();
                    window.move_resize_frame(true, Math.round(px - old.width / 2), moved.y, old.width, old.height);
                }
            }
            return GLib.SOURCE_REMOVE;
        });
    }

    destroy() {
        for (const name of this._keys)
            Main.wm.removeKeybinding(name);
        if (this._later)
            GLib.source_remove(this._later);
        this._dragFinish();
        this._overlay.close();
        global.display.disconnectObject(this);
    }
}

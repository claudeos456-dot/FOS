// The dock's frosted glass. Windows cannot go under the dock, so only the wallpaper is ever
// behind it: blur that strip once, round its corners, and show it as a picture. Nothing is
// redrawn per frame, and unlike Shell.BlurEffect the corners are truly round.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GdkPixbuf from 'gi://GdkPixbuf';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {DOCK_H, MARGIN, isDark} from './util.js';

const KEYS = ['dock-blur', 'dock-blur-strength', 'dock-opacity', 'dock-radius'];

/** One box blur pass along rows (step 1) or columns. */
function boxPass(src, dst, w, h, radius, vertical) {
    const lines = vertical ? w : h, length = vertical ? h : w;
    const step = (vertical ? w : 1) * 3, size = radius * 2 + 1;
    for (let line = 0; line < lines; line++) {
        const start = (vertical ? line : line * w) * 3;
        const at = i => start + Math.max(0, Math.min(length - 1, i)) * step;
        for (let c = 0; c < 3; c++) {
            let sum = 0;
            for (let i = -radius; i <= radius; i++)
                sum += src[at(i) + c];
            for (let i = 0; i < length; i++) {
                dst[at(i) + c] = sum / size;
                sum += src[at(i + radius + 1) + c] - src[at(i - radius) + c];
            }
        }
    }
}

/** Returns a w×h RGBA picture: the blurred `rect` of the wallpaper with round corners. */
export function frost(path, monitor, rect, strength, radius) {
    const image = GdkPixbuf.Pixbuf.new_from_file(path);
    // GNOME shows wallpapers in "zoom" mode: fill the screen, centred
    const zoom = Math.max(monitor.width / image.get_width(), monitor.height / image.get_height());
    const offX = (image.get_width() * zoom - monitor.width) / 2;
    const offY = (image.get_height() * zoom - monitor.height) / 2;
    const sx = Math.max(0, Math.floor((rect.x + offX) / zoom));
    const sy = Math.max(0, Math.floor((rect.y + offY) / zoom));
    const sw = Math.min(image.get_width() - sx, Math.ceil(rect.width / zoom));
    const sh = Math.min(image.get_height() - sy, Math.ceil(rect.height / zoom));

    // blur a small copy, then stretch it back: cheap and very smooth
    const shrink = 2 + strength;
    const w = Math.max(2, Math.round(rect.width / shrink)), h = Math.max(2, Math.round(rect.height / shrink));
    const small = image.new_subpixbuf(sx, sy, sw, sh).scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR);
    const pixels = small.get_pixels(), channels = small.get_n_channels(), stride = small.get_rowstride();
    const a = new Uint8Array(w * h * 3), b = new Uint8Array(w * h * 3);
    for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++)
            a.set(pixels.subarray(y * stride + x * channels, y * stride + x * channels + 3), (y * w + x) * 3);
    }
    for (let pass = 0; pass < 2; pass++) {
        boxPass(a, b, w, h, 1, false);
        boxPass(b, a, w, h, 1, true);
    }
    const bytes = (data, alpha, width, height) => GdkPixbuf.Pixbuf.new_from_bytes(new GLib.Bytes(data),
        GdkPixbuf.Colorspace.RGB, alpha, 8, width, height, width * (alpha ? 4 : 3));
    const big = bytes(a, false, w, h).scale_simple(rect.width, rect.height, GdkPixbuf.InterpType.BILINEAR)
        .add_alpha(false, 0, 0, 0);

    const out = new Uint8Array(big.get_pixels());
    const rowstride = big.get_rowstride();
    const r = Math.min(radius, Math.floor(rect.height / 2));
    for (let y = 0; y < r; y++) {
        for (let x = 0; x < r; x++) {
            const cover = Math.max(0, Math.min(1, r - Math.hypot(r - x - 0.5, r - y - 0.5) + 0.5));
            for (const [px, py] of [[x, y], [rect.width - 1 - x, y],
                [x, rect.height - 1 - y], [rect.width - 1 - x, rect.height - 1 - y]])
                out[py * rowstride + px * 4 + 3] = Math.round(cover * 255);
        }
    }
    return bytes(out, true, rect.width, rect.height);
}

export class DockGlass {
    constructor(bar, settings, iface) {
        this._bar = bar;
        this._settings = settings;
        this._iface = iface;
        this._background = new Gio.Settings({schema_id: 'org.gnome.desktop.background'});
        this._file = null;
        this._count = 0;
        this._later = 0;
        this.actor = new St.Widget({x_expand: true, y_expand: true});

        for (const key of KEYS)
            settings.connectObject(`changed::${key}`, () => this.update(), this);
        this._background.connectObject('changed', () => this.update(), this);
        iface.connectObject('changed::color-scheme', () => this.update(), this);
        Main.layoutManager.connectObject('monitors-changed', () => this.update(), this);
        this.update();
    }

    /** Several settings may change together, so redraw once, when idle. */
    update() {
        if (!this._later) {
            this._later = GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
                this._later = 0;
                this._draw();
                return GLib.SOURCE_REMOVE;
            });
        }
    }

    _draw() {
        const dark = isDark(this._iface);
        const blur = this._settings.get_boolean('dock-blur');
        const radius = this._settings.get_int('dock-radius');
        const opacity = this._settings.get_int('dock-opacity') / 100;

        // the tint over the blur (or over the bare wallpaper when blur is off)
        const rgba = (rgb, alpha) => `rgba(${rgb},${Math.min(1, alpha).toFixed(2)})`;
        const [top, bottom] = dark ? ['50,56,68', '20,24,32'] : ['255,255,255', '255,255,255'];
        this._bar.set_style(`border-radius: ${radius}px; background-gradient-direction: vertical; ` +
            `background-gradient-start: ${rgba(top, opacity * 1.2)}; background-gradient-end: ${rgba(bottom, opacity * 0.75)};`);

        this.actor.set_style(null);
        this._remove();
        const monitor = Main.layoutManager.primaryMonitor;
        if (!blur || !monitor)
            return;
        const uri = this._background.get_string(dark ? 'picture-uri-dark' : 'picture-uri');
        const path = Gio.File.new_for_uri(uri).get_path();
        if (!path || !path.match(/\.(jpe?g|png|webp)$/i))
            return;
        const scale = St.ThemeContext.get_for_stage(global.stage).scale_factor;
        const width = monitor.width - 2 * MARGIN * scale, height = DOCK_H * scale;
        try {
            const picture = frost(path, monitor, {
                x: MARGIN * scale, y: monitor.height - height - MARGIN * scale, width, height,
            }, this._settings.get_int('dock-blur-strength'), radius * scale);
            this._file = `${GLib.get_user_runtime_dir()}/feather-dock-${++this._count}.png`;
            picture.savev(this._file, 'png', [], []);
            this.actor.set_style(`background-image: url("file://${this._file}"); ` +
                `background-size: ${width / scale}px ${height / scale}px;`);
        } catch (e) {
            logError(e, 'Feather: could not blur the wallpaper');
        }
    }

    _remove() {
        if (this._file)
            GLib.unlink(this._file);
        this._file = null;
    }

    destroy() {
        if (this._later)
            GLib.source_remove(this._later);
        this._settings.disconnectObject(this);
        this._background.disconnectObject(this);
        this._iface.disconnectObject(this);
        Main.layoutManager.disconnectObject(this);
        this._remove();
    }
}

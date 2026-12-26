// Keeps the mouse pointer matched to the light or dark theme, or to the style picked in Settings.
import Gio from 'gi://Gio';

import {isDark} from './util.js';

export class CursorStyle {
    constructor(settings) {
        this._settings = settings;
        this._iface = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        settings.connectObject('changed::cursor-style', () => this._apply(), this);
        this._iface.connectObject('changed::color-scheme', () => this._apply(), this);
        this._apply();
    }

    _apply() {
        let theme = this._settings.get_string('cursor-style');
        // a dark pointer stands out on the light theme, a white one on the dark theme
        if (theme === 'auto')
            theme = isDark(this._iface) ? 'Glint-Light' : 'Glint-Dark';
        if (this._iface.get_string('cursor-theme') !== theme)
            this._iface.set_string('cursor-theme', theme);
    }

    destroy() {
        this._settings.disconnectObject(this);
        this._iface.disconnectObject(this);
    }
}

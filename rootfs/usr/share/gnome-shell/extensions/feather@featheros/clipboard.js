// Super+V: the last few copied texts. Kept in memory only, never written to disk.
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {vbox} from './util.js';
import {Overlay} from './overlay.js';

const KEEP = 15;
const MAX_LENGTH = 100000;
// password managers mark secrets with this type
const SECRET = 'x-kde-passwordManagerHint';

export class ClipboardHistory {
    constructor(settings) {
        this._items = [];
        this._overlay = new Overlay();
        this._selection = global.display.get_selection();
        this._selection.connectObject('owner-changed', (_s, type) => this._read(type), this);
        Main.wm.addKeybinding('clipboard-history', settings, Meta.KeyBindingFlags.IGNORE_AUTOREPEAT,
            Shell.ActionMode.NORMAL | Shell.ActionMode.POPUP, () => {
                if (this._overlay.isOpen)
                    this._overlay.close();
                else if (Main.actionMode === Shell.ActionMode.NORMAL)
                    this.show();
            });
    }

    _read(type) {
        if (type !== Meta.SelectionType.SELECTION_CLIPBOARD || this._selection.get_mimetypes(type).includes(SECRET))
            return;
        St.Clipboard.get_default().get_text(St.ClipboardType.CLIPBOARD, (_c, text) => {
            if (!this._items || !text?.trim() || text.length > MAX_LENGTH)
                return;
            this._items = [text, ...this._items.filter(t => t !== text)].slice(0, KEEP);
        });
    }

    show() {
        const card = vbox({style_class: 'feather-card feather-clipboard', reactive: true});
        card.add_child(new St.Label({text: this._items.length ? 'Clipboard' : 'Nothing copied yet'}));
        const list = vbox({style_class: 'feather-clip-list'});
        for (const text of this._items) {
            const button = new St.Button({
                style_class: 'feather-clip', can_focus: true, x_expand: true,
                child: new St.Label({text: text.trim().replace(/\s+/g, ' ').slice(0, 60)}),
            });
            button.connect('clicked', () => {
                this._overlay.close();
                St.Clipboard.get_default().set_text(St.ClipboardType.CLIPBOARD, text);
            });
            list.add_child(button);
        }
        const scroll = new St.ScrollView({style: 'max-height: 360px;'});
        scroll.set_child(list);
        card.add_child(scroll);
        if (this._items.length) {
            const clear = new St.Button({label: 'Clear all', style_class: 'feather-panel-button', can_focus: true});
            clear.connect('clicked', () => {
                this._items = [];
                this._overlay.close();
            });
            card.add_child(clear);
        }
        this._overlay.open(card);
    }

    destroy() {
        Main.wm.removeKeybinding('clipboard-history');
        this._overlay.close();
        this._selection.disconnectObject(this);
        this._items = null;
    }
}

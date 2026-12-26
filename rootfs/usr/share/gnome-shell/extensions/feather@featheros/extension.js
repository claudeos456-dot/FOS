import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

import {Dock} from './dock.js';
import {Launcher} from './launcher.js';
import {DesktopIcons} from './desktop.js';
import {Tiling} from './tiling.js';
import {CursorStyle} from './cursor.js';
import {ClipboardHistory} from './clipboard.js';

export default class FeatherShell extends Extension {
    enable() {
        // Feather has a dock instead of the GNOME top bar and overview.
        this._hadOverview = Main.sessionMode.hasOverview;
        Main.sessionMode.hasOverview = false;
        const panel = Main.layoutManager.panelBox;
        panel.connectObject('notify::visible', () => panel.visible && panel.hide(), this);
        panel.hide();
        Main.layoutManager.connectObject('startup-complete', () => Main.overview.hide(), this);

        this.launcher = new Launcher(this);
        this.dock = new Dock(this);
        this.desktop = new DesktopIcons();
        this.tiling = new Tiling(this.getSettings());
        this.clipboard = new ClipboardHistory(this.getSettings());
        this.cursor = new CursorStyle(this.getSettings());
        // every shell animation runs in 60% of the usual time
        this._slowDown = St.Settings.get().slow_down_factor;
        St.Settings.get().slow_down_factor = this._slowDown * 0.6;

        Main.wm.addKeybinding('toggle-launcher', this.getSettings(), Meta.KeyBindingFlags.NONE,
            Shell.ActionMode.NORMAL | Shell.ActionMode.POPUP, () => this.launcher.toggle());
    }

    disable() {
        Main.wm.removeKeybinding('toggle-launcher');
        this.launcher.close();
        this.dock.destroy();
        this.desktop.destroy();
        this.tiling.destroy();
        this.clipboard.destroy();
        this.cursor.destroy();
        this.cursor = null;
        St.Settings.get().slow_down_factor = this._slowDown;
        this.launcher = this.dock = this.desktop = this.tiling = this.clipboard = null;
        const panel = Main.layoutManager.panelBox;
        panel.disconnectObject(this);
        Main.layoutManager.disconnectObject(this);
        Main.sessionMode.hasOverview = this._hadOverview;
        panel.show();
    }
}

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';
import * as Calendar from 'resource:///org/gnome/shell/ui/calendar.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import * as Volume from 'resource:///org/gnome/shell/ui/status/volume.js';
import {Slider} from 'resource:///org/gnome/shell/ui/slider.js';

import {vbox, spawn} from './util.js';

export const mixer = () => Volume.getMixerControl();

function panel(menu) {
    const box = vbox({style_class: 'feather-panel'});
    menu.box.add_child(box);
    return box;
}

function label(text) {
    return new St.Label({text, x_expand: true, y_align: Clutter.ActorAlign.CENTER});
}

function button(text, onClick) {
    const b = new St.Button({label: text, style_class: 'feather-panel-button', can_focus: true, x_expand: true});
    b.connect('clicked', onClick);
    return b;
}

function toggle(state, onChange) {
    const sw = new PopupMenu.Switch(state);
    const b = new St.Button({child: sw, can_focus: true, accessible_name: 'Wi-Fi'});
    b.connect('clicked', () => {
        sw.state = !sw.state;
        onChange(sw.state);
    });
    return b;
}

function slider(value, onChange) {
    const s = new Slider(Math.min(1, value));
    s.x_expand = true;
    s.connect('notify::value', () => onChange(s.value));
    return s;
}

function wifiRow(box, nm) {
    const row = new St.BoxLayout({style_class: 'feather-row'});
    row.add_child(label('Wi-Fi'));
    if (nm) {
        row.add_child(toggle(nm.wireless_enabled, on => nm.dbus_set_property(
            '/org/freedesktop/NetworkManager', 'org.freedesktop.NetworkManager', 'WirelessEnabled',
            new GLib.Variant('b', on), -1, null, null)));
    }
    box.add_child(row);
}

function settingsButton(box, text, page, dock) {
    box.add_child(button(text, () => {
        dock._closePopup();
        spawn(['gnome-control-center', page]);
    }));
}

function soundRow(box, dock) {
    const sink = dock.mixer.get_default_sink();
    if (!sink) {
        box.add_child(label('No audio output'));
        return;
    }
    const max = dock.mixer.get_vol_max_norm();
    const row = new St.BoxLayout({style_class: 'feather-row'});
    row.add_child(slider(sink.volume / max, v => {
        sink.volume = v * max;
        sink.push_volume();
    }));
    const mute = button(sink.is_muted ? 'Unmute' : 'Mute', () => {
        const next = !sink.is_muted;
        sink.change_is_muted(next);
        mute.label = next ? 'Unmute' : 'Mute';
    });
    mute.x_expand = false;
    row.add_child(mute);
    box.add_child(row);
}

export function calendar(menu) {
    const box = panel(menu);
    const cal = new Calendar.Calendar();
    // without an event source the grid is never drawn; an empty one keeps calendar services unloaded
    cal.setEventSource(new Calendar.EmptyEventSource());
    cal.setDate(new Date());
    box.add_child(cal);
}

export function wifi(menu, nm, dock) {
    const box = panel(menu);
    wifiRow(box, nm);
    const conn = nm?.primary_connection;
    box.add_child(label(conn ? `Connected to ${conn.get_id()}` : 'Not connected'));
    settingsButton(box, 'Wi-Fi settings…', 'wifi', dock);
}

export function sound(menu, dock) {
    const box = panel(menu);
    box.add_child(label('Sound'));
    soundRow(box, dock);
    settingsButton(box, 'Sound settings…', 'sound', dock);
}

function chip(text, on, onClick) {
    const b = button(text, () => onClick(b));
    if (on)
        b.add_style_class_name('on');
    return b;
}

function mark(b, on) {
    if (on)
        b.add_style_class_name('on');
    else
        b.remove_style_class_name('on');
}

function switchChip(text, schema, key, value, other) {
    const settings = new Gio.Settings({schema_id: schema});
    const isOn = () => settings.get_value(key).deepUnpack() === value;
    return chip(text, isOn(), b => {
        settings.set_value(key, new GLib.Variant(typeof value === 'boolean' ? 'b' : 's', isOn() ? other : value));
        mark(b, isOn());
    });
}

const PROFILES = {'power-saver': 'Battery saver', 'balanced': 'Balanced', 'performance': 'Performance'};

// asks power-profiles-daemon only while the Control Centre is open
function powerChip() {
    const bus = Gio.DBus.system;
    const target = ['org.freedesktop.UPower.PowerProfiles', '/org/freedesktop/UPower/PowerProfiles',
        'org.freedesktop.DBus.Properties'];
    let profiles = [], active = null, alive = true;
    const b = chip('Power mode', false, () => {
        if (!profiles.length)
            return;
        active = profiles[(profiles.indexOf(active) + 1) % profiles.length];
        b.label = PROFILES[active] ?? active;
        bus.call(...target, 'Set', new GLib.Variant('(ssv)',
            [target[0], 'ActiveProfile', new GLib.Variant('s', active)]),
        null, Gio.DBusCallFlags.NONE, -1, null, null);
    });
    b.connect('destroy', () => (alive = false));
    bus.call(...target, 'GetAll', new GLib.Variant('(s)', [target[0]]), null, Gio.DBusCallFlags.NONE, -1, null,
        (_c, res) => {
            try {
                const [props] = bus.call_finish(res).recursiveUnpack();
                if (!alive)
                    return;
                profiles = props.Profiles.map(p => p.Profile);
                active = props.ActiveProfile;
                b.label = PROFILES[active] ?? active;
            } catch {
                if (alive)
                    b.hide(); // no power profiles on this computer
            }
        });
    return b;
}

function chipRow(box, chips) {
    const row = new St.BoxLayout({style_class: 'feather-row'});
    for (const c of chips)
        row.add_child(c);
    box.add_child(row);
}

export function controlCentre(menu, nm, dock) {
    const box = panel(menu);
    wifiRow(box, nm);
    settingsButton(box, 'Network settings…', 'network', dock);
    box.add_child(label('Sound'));
    soundRow(box, dock);

    const brightness = Main.brightnessManager?.globalScale;
    if (brightness) {
        box.add_child(label('Brightness'));
        box.add_child(slider(brightness.value, v => (brightness.value = Math.max(0.05, v))));
    }

    chipRow(box, [
        switchChip('Dark mode', 'org.gnome.desktop.interface', 'color-scheme', 'prefer-dark', 'default'),
        switchChip('Night light', 'org.gnome.settings-daemon.plugins.color', 'night-light-enabled', true, false),
    ]);
    chipRow(box, [
        switchChip('Do not disturb', 'org.gnome.desktop.notifications', 'show-banners', false, true),
        powerChip(),
    ]);
    chipRow(box, [chip('Screenshot', false, () => {
        dock._closePopup();
        Main.screenshotUI.open().catch(logError);
    })]);

    box.add_child(new St.Widget({style_class: 'feather-hline'}));
    const power = new St.BoxLayout({style_class: 'feather-row'});
    for (const [text, argv] of [
        ['Log out', ['gnome-session-quit', '--logout', '--no-prompt']],
        ['Restart', ['systemctl', 'reboot']],
        ['Shut down', ['systemctl', 'poweroff']],
    ]) {
        power.add_child(button(text, () => {
            dock._closePopup();
            spawn(argv);
        }));
    }
    box.add_child(power);
}

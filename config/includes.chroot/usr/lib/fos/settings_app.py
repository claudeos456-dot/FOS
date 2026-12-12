"""Feather OS Settings, GNOME-style.

A two-pane window like GNOME Settings: a sidebar of sections on the left, the section on the right in
rounded "cards" of rows, one header bar over each pane, a search for the sidebar. It is drawn from scratch with
GTK 3 and CSS; nothing of GNOME is installed or used. This file lives in /usr/lib/fos (not /usr/bin) so Python can
keep it compiled, which makes Settings open faster; pages are built the first time you open them for the same reason.
"""
import argparse, math, os, platform, re, shutil, string, subprocess, sys
sys.path.insert(0, "/usr/lib/fos")
import gi
gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GLib, GObject
import fos_common as fc

SIDE_W = 240        # sidebar (and the left header bar above it)
MAX_W = 640         # content column, like libadwaita's clamp

# --------------------------------------------------------------------------------------------- style
# Colours follow libadwaita: light #fafafa window / white cards, dark #242424 window / translucent-white cards,
# #3584e4 accent. One template, two palettes; the window swaps palettes when the theme changes.
_LIGHT = dict(win="#fafafa", side="#ebebeb", card="#ffffff", fg="rgba(0,0,0,0.80)", dim="rgba(0,0,0,0.55)",
              line="rgba(0,0,0,0.11)", hover="rgba(0,0,0,0.05)", sel="rgba(0,0,0,0.10)",
              btn="rgba(0,0,0,0.07)", btnh="rgba(0,0,0,0.11)", btna="rgba(0,0,0,0.17)",
              field="rgba(0,0,0,0.06)", trough="rgba(0,0,0,0.12)", swoff="rgba(0,0,0,0.18)",
              cardshadow="0 0 0 1px rgba(0,0,0,0.06), 0 1px 3px 1px rgba(0,0,0,0.07)", accent="#3584e4")
_DARK = dict(win="#242424", side="#2e2e32", card="#353535", fg="#ffffff", dim="rgba(255,255,255,0.55)",
             line="rgba(255,255,255,0.12)", hover="rgba(255,255,255,0.07)", sel="rgba(255,255,255,0.13)",
             btn="rgba(255,255,255,0.10)", btnh="rgba(255,255,255,0.16)", btna="rgba(255,255,255,0.24)",
             field="rgba(255,255,255,0.09)", trough="rgba(255,255,255,0.16)", swoff="rgba(255,255,255,0.22)",
             cardshadow="0 0 0 1px rgba(0,0,0,0.30)", accent="#3584e4")

_CSS = string.Template("""
window#fossettings { background-color: $win; background-image: none; color: $fg; }
window#fossettings label { color: $fg; }
window#fossettings label.dim { color: $dim; }
window#fossettings image { color: $fg; }
window#fossettings viewport, window#fossettings scrolledwindow, window#fossettings stack { background-color: transparent; background-image: none; }

/* ---- header bars: flat, one per pane */
window#fossettings headerbar { background-image: none; border: none; box-shadow: none; min-height: 46px; padding: 0 6px; }
window#fossettings headerbar#fs-head-side { background-color: $side; border-right: 1px solid $line; border-top-left-radius: 8px; }
window#fossettings headerbar#fs-head-main { background-color: $win; border-top-right-radius: 8px; }
window#fossettings.maximized headerbar#fs-head-side, window#fossettings.fullscreen headerbar#fs-head-side { border-top-left-radius: 0; }
window#fossettings.maximized headerbar#fs-head-main, window#fossettings.fullscreen headerbar#fs-head-main { border-top-right-radius: 0; }
window#fossettings headerbar .title { font-weight: 700; font-size: 14px; color: $fg; }
window#fossettings headerbar button.titlebutton { background-color: transparent; background-image: none; border: none; box-shadow: none;
        border-radius: 99px; min-width: 22px; min-height: 22px; padding: 4px; margin: 0 2px; }
window#fossettings headerbar button.titlebutton:hover { background-color: $btn; }
window#fossettings headerbar button.titlebutton:active { background-color: $btna; }

/* ---- sidebar */
window#fossettings #fs-side { background-color: $side; border-right: 1px solid $line; border-bottom-left-radius: 8px; }
window#fossettings.maximized #fs-side, window#fossettings.fullscreen #fs-side { border-bottom-left-radius: 0; }
window#fossettings list#fs-nav { background-color: transparent; padding: 6px 0; }
window#fossettings list#fs-nav row { background-color: transparent; background-image: none; border-radius: 8px; margin: 1px 8px; padding: 0;
        transition: background-color 120ms ease-out; }
window#fossettings list#fs-nav row:hover { background-color: $hover; }
window#fossettings list#fs-nav row:selected, window#fossettings list#fs-nav row:selected:hover { background-color: $sel; color: $fg; }
window#fossettings list#fs-nav row:focus { outline: none; }
window#fossettings .nav-box { padding: 8px 10px; }
window#fossettings searchbar, window#fossettings searchbar > revealer > box { background-color: transparent; background-image: none; border: none; box-shadow: none; }
window#fossettings searchbar > revealer > box { padding: 8px 10px 4px 10px; }

/* ---- content */
window#fossettings label.group-title { font-weight: 700; font-size: 15px; }
window#fossettings label.row-title { font-size: 14px; }
window#fossettings label.row-sub { font-size: 12px; }
window#fossettings label.page-title { font-size: 24px; font-weight: 800; }
window#fossettings label.big-value { font-size: 14px; }
window#fossettings .row-box { padding: 10px 14px; min-height: 32px; }
window#fossettings list.card { background-color: $card; background-image: none; border-radius: 12px; box-shadow: $cardshadow; }
window#fossettings list.card row { background-color: transparent; background-image: none; padding: 0; transition: background-color 120ms ease-out; }
window#fossettings list.card row:first-child { border-top-left-radius: 12px; border-top-right-radius: 12px; }
window#fossettings list.card row:last-child { border-bottom-left-radius: 12px; border-bottom-right-radius: 12px; }
window#fossettings list.card row.activatable:hover { background-color: $hover; }
window#fossettings list.card row.activatable:active { background-color: $sel; }
window#fossettings list.card row:focus { outline: none; }
window#fossettings list.card separator { background-color: $line; min-height: 1px; }

/* ---- controls */
window#fossettings button { background-image: none; background-color: $btn; color: $fg; border: none; box-shadow: none; text-shadow: none;
        border-radius: 8px; padding: 6px 14px; min-height: 22px; font-weight: 500; transition: background-color 120ms ease-out; }
window#fossettings button:hover { background-color: $btnh; }
window#fossettings button:active, window#fossettings button:checked { background-color: $btna; }
window#fossettings button:disabled { opacity: 0.45; }
window#fossettings button label { color: inherit; }
window#fossettings button image { color: inherit; }
window#fossettings button.suggested-action { background-color: $accent; color: #ffffff; }
window#fossettings button.suggested-action:hover { background-color: #4a93ea; }
window#fossettings button.flat { background-color: transparent; }
window#fossettings button.flat:hover { background-color: $btn; }
window#fossettings combobox button { padding: 5px 10px; }
window#fossettings entry { background-image: none; background-color: $field; color: $fg; border: none; box-shadow: none; border-radius: 8px;
        padding: 6px 10px; min-height: 22px; caret-color: $fg; transition: box-shadow 120ms ease-out; }
window#fossettings entry:focus { box-shadow: 0 0 0 2px rgba(53,132,228,0.60); }
window#fossettings entry selection { background-color: $accent; color: #ffffff; }
window#fossettings switch { background-image: none; background-color: $swoff; border: none; box-shadow: none; border-radius: 99px;
        min-width: 52px; min-height: 26px; color: transparent; text-shadow: none; transition: background-color 150ms ease-out; }
window#fossettings switch:checked { background-color: $accent; }
window#fossettings switch slider { background-image: none; background-color: #ffffff; border: none; border-radius: 99px;
        min-width: 20px; min-height: 20px; margin: 3px; box-shadow: 0 1px 3px rgba(0,0,0,0.30); }
window#fossettings scale trough { background-color: $trough; border: none; min-height: 6px; border-radius: 99px; }
window#fossettings scale highlight { background-color: $accent; border: none; border-radius: 99px; }
window#fossettings scale slider { background-image: none; background-color: #ffffff; border: 1px solid rgba(0,0,0,0.14); border-radius: 50%;
        min-width: 18px; min-height: 18px; box-shadow: 0 1px 3px rgba(0,0,0,0.25); }

/* ---- Appearance: style cards and wallpaper preview */
window#fossettings button.style-card { background-color: transparent; border: 2px solid transparent; border-radius: 14px; padding: 6px; }
window#fossettings button.style-card:hover { background-color: $hover; }
window#fossettings button.style-card.picked { border-color: $accent; }
window#fossettings .wallpaper { border-radius: 8px; box-shadow: 0 0 0 1px $line; }
""")


def settings_css(dark):
    return _CSS.substitute(_DARK if dark else _LIGHT).encode()


# --------------------------------------------------------------------------------------------- widgets
def cls(widget, *names):
    ctx = widget.get_style_context()
    for n in names:
        ctx.add_class(n)
    return widget


def dim_label(text="", **kw):
    return cls(Gtk.Label(label=text, xalign=kw.pop("xalign", 0), **kw), "dim")


def _separators(row, before, _data=None):
    if before is not None and row.get_header() is None:
        row.set_header(Gtk.Separator())


class Page(Gtk.ScrolledWindow):
    """A scrolling column of groups, centred and at most MAX_W wide (GTK 3 has no clamp, so margins do it)."""

    def __init__(self):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24, margin_top=24, margin_bottom=32)
        self.add(self.box)
        self._side, self._pending = None, False
        self.connect("size-allocate", self._on_size)

    def _on_size(self, _w, alloc):
        side = max(18, (alloc.width - MAX_W) // 2)
        if side != self._side and not self._pending:
            self._pending = True
            GLib.idle_add(self._apply_side, side)

    def _apply_side(self, side):
        self._pending = False
        self._side = side
        self.box.set_margin_start(side)
        self.box.set_margin_end(side)
        return False

    def append(self, widget):
        self.box.pack_start(widget, False, False, 0)
        return widget


class Group(Gtk.Box):
    """A heading, an optional note, and a rounded card of rows."""

    def __init__(self, title=None, note=None, header_suffix=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        if title or header_suffix:
            head = Gtk.Box(spacing=8)
            head.pack_start(cls(Gtk.Label(label=title or "", xalign=0), "group-title"), True, True, 0)
            if header_suffix is not None:
                head.pack_end(header_suffix, False, False, 0)
            self.pack_start(head, False, False, 0)
        if note:
            self.pack_start(dim_label(note, wrap=True, max_width_chars=60), False, False, 0)
        self.list = cls(Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE), "card")
        self.list.set_header_func(_separators, None)
        self.pack_start(self.list, False, False, 0)

    def append(self, row):
        self.list.add(row)
        return row


def make_row(title, subtitle=None, suffix=None, icon=None, activatable=False):
    """One row of a card: [icon] title / subtitle ........ suffix widget."""
    r = Gtk.ListBoxRow(activatable=activatable, selectable=False)
    box = cls(Gtk.Box(spacing=12), "row-box")
    if icon:
        img = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
        img.set_pixel_size(18)
        box.pack_start(img, False, False, 0)
    text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
    r.title_label = cls(Gtk.Label(label=title, xalign=0, wrap=True, max_width_chars=44), "row-title")
    text.pack_start(r.title_label, False, False, 0)
    r.sub_label = None
    if subtitle:
        r.sub_label = cls(Gtk.Label(label=subtitle, xalign=0, wrap=True, max_width_chars=52), "dim", "row-sub")
        text.pack_start(r.sub_label, False, False, 0)
    box.pack_start(text, True, True, 0)
    if suffix is not None:
        suffix.set_valign(Gtk.Align.CENTER)
        box.pack_end(suffix, False, False, 0)
    r.add(box)
    return r


def button_row(title, subtitle, label, callback, suggested=False):
    b = Gtk.Button(label=label)
    if suggested:
        cls(b, "suggested-action")
    b.connect("clicked", callback)
    r = make_row(title, subtitle, b)
    r.button = b
    return r


def link_row(title, subtitle, callback):
    """A row that opens something else (a bigger tool): whole row clickable, arrow on the right."""
    r = make_row(title, subtitle, Gtk.Image.new_from_icon_name("go-next-symbolic", Gtk.IconSize.BUTTON), activatable=True)
    r.callback = callback
    return r


def connect_links(group):
    group.list.connect("row-activated", lambda _lb, r: getattr(r, "callback", lambda: None)())


def switch_row(title, key, apply=None, subtitle=None):
    sw = Gtk.Switch(active=fc.load_prefs()[key])

    def changed(w, _):
        fc.save_pref(key, w.get_active())
        if apply:
            apply(fc.load_prefs())
    sw.connect("notify::active", changed)
    return make_row(title, subtitle, sw)


def choice_combo(key, options, apply=None, current=None):
    """Drop-down for a preference; options are (value, text)."""
    combo = Gtk.ComboBoxText()
    cur = fc.load_prefs()[key] if current is None else current
    for i, (value, text) in enumerate(options):
        combo.append_text(text)
        if value == cur:
            combo.set_active(i)

    def changed(c):
        if c.get_active() < 0:
            return
        fc.save_pref(key, options[c.get_active()][0])
        if apply:
            apply(fc.load_prefs())
    combo.connect("changed", changed)
    return combo


def choice_row(title, key, options, apply=None, current=None, subtitle=None):
    return make_row(title, subtitle, choice_combo(key, options, apply, current))


def slider_row(title, key, low, high, step, apply=None, subtitle=None):
    s = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, step)
    s.set_value(fc.load_prefs()[key]); s.set_draw_value(False); s.set_size_request(220, -1)

    def changed(w):
        fc.save_pref(key, type(fc.PREF_DEFAULTS[key])(round(w.get_value(), 2)))
        if apply:
            apply(fc.load_prefs())
    s.connect("value-changed", changed)
    return make_row(title, subtitle, s)


def value_row(title, value, selectable=True):
    return make_row(title, None, cls(Gtk.Label(label=value, xalign=1, selectable=selectable, wrap=True, max_width_chars=34,
                                               justify=Gtk.Justification.RIGHT), "dim", "big-value"))


def spawn(cmd):
    try:
        subprocess.Popen(cmd, start_new_session=True)
    except OSError:
        pass


# --------------------------------------------------------------------------------------------- pages
def signal_icon(pct):
    lvl = "excellent" if pct >= 75 else "good" if pct >= 50 else "ok" if pct >= 25 else "weak"
    return f"network-wireless-signal-{lvl}-symbolic"


class WifiGroup(Group):
    def __init__(self):
        switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        refresh = cls(Gtk.Button.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON), "flat")
        refresh.set_tooltip_text("Look for networks again")
        head = Gtk.Box(spacing=6)
        head.pack_start(refresh, False, False, 0)
        head.pack_start(switch, False, False, 0)
        super().__init__("Wi-Fi", header_suffix=head)
        self.switch = switch
        self._sw_id = switch.connect("notify::active", self._toggle)
        refresh.connect("clicked", lambda *_: self.scan())
        self.list.connect("row-activated", self._activate)
        self.msg = dim_label("", wrap=True)
        self.pack_start(self.msg, False, False, 0)
        self.sync()

    def sync(self):
        fc.in_thread(fc.wifi_enabled, self._synced)

    def _synced(self, on):
        self.switch.handler_block(self._sw_id)
        self.switch.set_active(on)
        self.switch.handler_unblock(self._sw_id)
        if on:
            self.scan(False)
        else:
            self._fill([])
            self.msg.set_text("Wi-Fi is turned off.")

    def _toggle(self, sw, _):
        on = sw.get_active()
        fc.in_thread(lambda: fc.set_wifi(on), lambda _r: self.scan() if on else self._synced(False))

    def scan(self, rescan=True):
        self.msg.set_text("Looking for networks…")
        fc.in_thread(lambda: fc.wifi_scan(rescan), self._found)

    def _found(self, nets):
        self._fill(nets)
        self.msg.set_text("" if nets else "No Wi-Fi networks found.")

    def _fill(self, nets):
        for c in self.list.get_children():
            self.list.remove(c)
        for n in nets:
            suffix = Gtk.Box(spacing=8)
            if n["secure"] and not n["active"]:
                suffix.pack_start(Gtk.Image.new_from_icon_name("changes-prevent-symbolic", Gtk.IconSize.MENU), False, False, 0)
            if n["active"]:
                suffix.pack_start(Gtk.Image.new_from_icon_name("object-select-symbolic", Gtk.IconSize.MENU), False, False, 0)
            r = make_row(n["ssid"], "Connected" if n["active"] else None, suffix, icon=signal_icon(n["signal"]),
                         activatable=not n["active"])
            r.net = n
            self.list.add(r)
        self.list.show_all()

    def _activate(self, _lb, row):
        n = getattr(row, "net", None)
        if n and not n["active"]:
            self._try(n["ssid"], None, n["secure"])

    def _try(self, ssid, pw, secure):
        self.msg.set_text(f"Connecting to {ssid}…")

        def done(res):
            ok, text = res
            if ok:
                self.msg.set_text(f"Connected to {ssid}.")
                self.scan(False)
            elif secure and pw is None or re.search(r"secret|password|key", text, re.I):
                self._ask_password(ssid)
            else:
                self.msg.set_text(text or "Could not connect.")
        fc.in_thread(lambda: fc.wifi_connect(ssid, pw), done)

    def _ask_password(self, ssid):
        dlg = Gtk.Dialog(title=f"Join “{ssid}”", transient_for=self.get_toplevel(), modal=True, use_header_bar=True)
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Join", Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.OK)
        dlg.get_widget_for_response(Gtk.ResponseType.OK).get_style_context().add_class("suggested-action")
        entry = Gtk.Entry(visibility=False, placeholder_text="Password", activates_default=True, margin=18, width_chars=28)
        dlg.get_content_area().add(entry)
        dlg.show_all()
        if dlg.run() == Gtk.ResponseType.OK and entry.get_text():
            pw = entry.get_text()
            dlg.destroy()
            self._try(ssid, pw, True)
        else:
            dlg.destroy()
            self.msg.set_text("")


def network_page():
    pg = Page()
    pg.append(WifiGroup())
    wired_lbl = dim_label("Checking…", xalign=1)
    wired = Group("Wired")
    wired.append(make_row("Ethernet", None, wired_lbl))
    pg.append(wired)
    fc.in_thread(lambda: fc.net_status()["wired"], wired_lbl.set_text)
    adv = Group()
    adv.append(link_row("Advanced network settings", "Static IP address, VPN and other connections",
                        lambda: spawn(["nm-connection-editor"])))
    connect_links(adv)
    pg.append(adv)
    return pg


def xrandr_outputs():
    out = fc.run(["xrandr", "--query"]).stdout
    res, cur = [], None
    for line in out.splitlines():
        m = re.match(r"^(\S+) (connected|disconnected)", line)
        if m:
            cur = {"name": m.group(1), "modes": [], "current": None} if m.group(2) == "connected" else None
            if cur:
                res.append(cur)
            continue
        m = re.match(r"^\s+(\d+x\d+)\s+(.*)", line)
        if m and cur and m.group(1) not in cur["modes"]:
            cur["modes"].append(m.group(1))
            if "*" in m.group(2):
                cur["current"] = m.group(1)
    return res


def display_page():
    pg = Page()
    screen = Group("Screen")
    if fc.has_backlight():
        s = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 5, 100, 1)
        s.set_value(fc.get_brightness()); s.set_draw_value(False); s.set_size_request(220, -1)
        s.connect("value-changed", lambda sc: fc.set_brightness(sc.get_value()))
        screen.append(make_row("Brightness", None, s))
    screen.append(switch_row("Night light", "night_light", fc.apply_night_light, "Warmer colours, easier on the eyes in the evening"))
    screen.append(choice_row("Turn screen off after", "screen_off", (
        (1, "1 minute"), (5, "5 minutes"), (10, "10 minutes"), (30, "30 minutes"), (0, "Never")), fc.apply_screen_off))
    pg.append(screen)

    outs = xrandr_outputs()
    disp = Group("Displays")
    if not outs:
        disp.append(make_row("No display information available"))
    for o in outs:
        combo = Gtk.ComboBoxText()
        for m in o["modes"]:
            combo.append_text(m)
        if o["current"] in o["modes"]:
            combo.set_active(o["modes"].index(o["current"]))

        def changed(c, name=o["name"]):
            mode = c.get_active_text()
            if not mode:
                return
            fc.run(["xrandr", "--output", name, "--mode", mode])
            path = os.path.join(fc.config_dir(), "display.sh")
            with open(path, "w") as f:
                f.write(f"#!/bin/sh\nxrandr --output {name} --mode {mode}\n")
            os.chmod(path, 0o755)
        combo.connect("changed", changed)
        disp.append(make_row("Resolution", o["name"], combo))
    pg.append(disp)
    pg.append(dim_label("Virtual machine? Resizing the VMware window adjusts the resolution automatically.", wrap=True))
    return pg


def sound_page():
    pg = Page()
    vol, muted = fc.get_volume()
    out = Group("Output")
    s = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
    s.set_value(vol); s.set_draw_value(False); s.set_size_request(240, -1)
    s.connect("value-changed", lambda sc: fc.set_volume(sc.get_value()))
    out.append(make_row("Volume", None, s))
    m = Gtk.Switch(active=muted)
    m.connect("notify::active", lambda *_: fc.toggle_mute())
    out.append(make_row("Mute", None, m))
    out.append(button_row("Test speakers", "Plays a short tone", "Play", lambda *_: spawn(
        ["speaker-test", "-t", "sine", "-f", "440", "-l", "1", "-c", "2"])))
    pg.append(out)
    inp = Group("Input")
    inp.append(button_row("Microphone", "Mute or unmute", "Mute / unmute", lambda *_: fc.run(
        ["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"])))
    pg.append(inp)
    more = Group()
    more.append(link_row("Mixer and devices", "Per-app volume, other speakers and microphones", lambda: spawn(["pavucontrol"])))
    connect_links(more)
    pg.append(more)
    return pg


def draw_preview(widget, cr, dark):
    """A tiny window in light or dark colours, the way GNOME shows its style choice."""
    w, h = widget.get_allocated_width(), widget.get_allocated_height()
    bg, bar, card, text = ((0.14, 0.14, 0.14), (0.18, 0.18, 0.19), (0.21, 0.21, 0.21), (0.85, 0.85, 0.85)) if dark else \
                          ((0.98, 0.98, 0.98), (0.92, 0.92, 0.92), (1.0, 1.0, 1.0), (0.45, 0.45, 0.45))
    r = 9
    cr.new_sub_path()
    cr.arc(w - r, r, r, -math.pi / 2, 0); cr.arc(w - r, h - r, r, 0, math.pi / 2)
    cr.arc(r, h - r, r, math.pi / 2, math.pi); cr.arc(r, r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()
    cr.clip_preserve()
    cr.set_source_rgb(*bg); cr.fill()
    cr.set_source_rgb(*bar); cr.rectangle(0, 0, w, 20); cr.fill()
    cr.set_source_rgb(*text)
    for i in range(3):
        cr.arc(w - 14 - i * 11, 10, 3, 0, 2 * math.pi); cr.fill()
    cr.set_source_rgb(*card); cr.rectangle(12, 32, w - 24, 20); cr.fill(); cr.rectangle(12, 58, w - 24, 20); cr.fill()
    cr.set_source_rgb(0.21, 0.52, 0.89); cr.rectangle(w - 44, 38, 24, 8); cr.fill()
    cr.set_source_rgb(*text); cr.rectangle(20, 39, 50, 5); cr.fill(); cr.rectangle(20, 65, 40, 5); cr.fill()
    return False


def shown_wallpaper(p):
    path = p["wallpaper"]
    if p.get("theme") == "dark" and path == fc.PREF_DEFAULTS["wallpaper"] and os.path.isfile(fc.DARK_WALLPAPER):
        path = fc.DARK_WALLPAPER
    return path


def appearance_page():
    pg = Page()

    # ---- style: Default / Dark
    preview = cls(Gtk.Image(), "wallpaper")

    def refresh_preview():
        pb = fc.pixbuf(shown_wallpaper(fc.load_prefs()), 280)
        if pb:
            preview.set_from_pixbuf(pb)

    style = Group("Style")
    cards = Gtk.Box(spacing=18, halign=Gtk.Align.CENTER, margin_top=14, margin_bottom=14)
    buttons = {}

    def pick(mode):
        fc.save_pref("theme", mode)
        fc.apply_appearance(fc.load_prefs())
        for m, b in buttons.items():
            ctx = b.get_style_context()
            ctx.add_class("picked") if m == mode else ctx.remove_class("picked")
        refresh_preview()
    for mode, label in (("light", "Default"), ("dark", "Dark")):
        b = cls(Gtk.Button(), "style-card")
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        da = Gtk.DrawingArea()
        da.set_size_request(150, 96)
        da.connect("draw", draw_preview, mode == "dark")
        v.pack_start(da, False, False, 0)
        v.pack_start(Gtk.Label(label=label), False, False, 0)
        b.add(v)
        b.connect("clicked", lambda _b, m=mode: pick(m))
        buttons[mode] = b
        cards.pack_start(b, False, False, 0)
    if fc.load_prefs()["theme"] in buttons:
        buttons[fc.load_prefs()["theme"]].get_style_context().add_class("picked")
    holder = Gtk.ListBoxRow(activatable=False, selectable=False)
    holder.add(cards)
    style.append(holder)
    pg.append(style)

    # ---- background
    bg = Group("Background")
    prev_row = Gtk.ListBoxRow(activatable=False, selectable=False)
    prev_row.add(Gtk.Box(halign=Gtk.Align.CENTER, margin_top=14, margin_bottom=14))
    prev_row.get_child().pack_start(preview, False, False, 0)
    bg.append(prev_row)
    refresh_preview()
    fb = Gtk.FileChooserButton(title="Choose wallpaper", action=Gtk.FileChooserAction.OPEN)
    filt = Gtk.FileFilter(); filt.set_name("Images"); filt.add_pixbuf_formats(); fb.add_filter(filt)
    fb.set_current_folder("/usr/share/backgrounds/fos")

    def picked(b):
        fc.save_pref("wallpaper", b.get_filename())
        fc.apply_wallpaper(fc.load_prefs())
        refresh_preview()
    fb.connect("file-set", picked)
    bg.append(make_row("Wallpaper", None, fb))
    bg.append(choice_row("Fit", "wallpaper_mode", (
        ("fill", "Fill screen"), ("max", "Fit inside"), ("scale", "Stretch"), ("center", "Centre")), fc.apply_wallpaper))

    def reset(*_):
        fc.save_pref("wallpaper", fc.PREF_DEFAULTS["wallpaper"])
        fc.apply_wallpaper(fc.load_prefs())
        fb.unselect_all()
        refresh_preview()
    bg.append(button_row("Default wallpaper", None, "Restore", reset))
    pg.append(bg)

    # ---- effects
    fx = fc.read_effects()

    def effect_combo(key, options):
        combo = Gtk.ComboBoxText()
        for v, t in options:
            combo.append(v, t)
        cur = fx.get(key, "auto")
        combo.set_active_id(cur if cur in [v for v, _t in options] else "auto")

        def changed(c):
            fc.write_effects(**{key: c.get_active_id()})
            subprocess.Popen(["fos-compositor", "restart"])
        combo.connect("changed", changed)
        return combo

    eff = Group("Effects", "Frosted glass is used for the dock, menus and launcher only; apps are never blurred. "
                           "Window open and close animations need OpenGL (in VMware: Accelerate 3D graphics).")
    eff.append(make_row("Window effects", "Automatic needs 1.5 GB of RAM and 3D graphics for frosted glass", effect_combo("blur", (
        ("auto", "Automatic"), ("on", "Frosted glass"), ("off", "Transparency only")))))
    eff.append(make_row("Animations", "Automatic backs off if the PC is slow", effect_combo("anim", (
        ("auto", "Automatic"), ("on", "Always"), ("off", "Off")))))
    pg.append(eff)
    return pg


def dock_page():
    pg = Page()
    dock = Group("Dock")
    dock.append(choice_row("Icon size", "dock_icon", ((32, "Small"), (40, "Medium"), (44, "Large"))))

    def reset(button):
        try:
            os.remove(os.path.join(fc.config_dir(), "dock.json"))
        except FileNotFoundError:
            pass
        button.set_label("Restored")
    dock.append(button_row("Default dock apps", "Put the dock back the way it came", "Restore", reset))
    pg.append(dock)
    clock = Group("Clock")
    clock.append(switch_row("24-hour clock", "clock_24h"))
    clock.append(switch_row("Show date", "clock_date"))
    clock.append(switch_row("Show seconds", "clock_seconds"))
    pg.append(clock)
    return pg


def mouse_page():
    pg = Page()
    mouse = Group("Mouse")
    mouse.append(slider_row("Pointer speed", "mouse_speed", -1, 1, 0.1, fc.apply_pointer))
    mouse.append(switch_row("Left-handed buttons", "left_handed", fc.apply_pointer, "Swap the left and right buttons"))
    pg.append(mouse)
    pad = Group("Touchpad")
    pad.append(switch_row("Natural scrolling", "natural_scroll", fc.apply_pointer, "Content follows your fingers"))
    pad.append(switch_row("Tap to click", "tap_click", fc.apply_pointer))
    pg.append(pad)
    return pg


def keyboard_page():
    pg = Page()
    now = None
    if "layout" not in fc.saved_prefs():     # show what the system is using (chosen during setup)
        m = re.search(r"layout:\s*(\S+)", fc.run(["setxkbmap", "-query"]).stdout)
        now = m.group(1).split(",")[0] if m else None
    lay = Group("Layout")
    lay.append(choice_row("Keyboard layout", "layout", (
        ("us", "English (US)"), ("gb", "English (UK)"), ("bd", "Bangla"), ("in", "Indian"), ("ara", "Arabic"),
        ("de", "German"), ("fr", "French"), ("es", "Spanish"), ("it", "Italian"), ("pt", "Portuguese"),
        ("br", "Portuguese (Brazil)"), ("ru", "Russian")), fc.apply_keyboard, now,
        "Non-Latin layouts keep English too: press Alt+Shift to switch"))
    pg.append(lay)
    typing = Group("Typing")
    typing.append(slider_row("Repeat delay", "key_delay", 200, 1000, 50, lambda q: fc.apply_keyboard(q, False), "Milliseconds before a held key repeats"))
    typing.append(slider_row("Repeat speed", "key_rate", 10, 60, 5, lambda q: fc.apply_keyboard(q, False)))
    entry = Gtk.Entry(placeholder_text="Type here to try it", width_chars=24)
    typing.append(make_row("Try it", None, entry))
    pg.append(typing)
    return pg


def datetime_page():
    pg = Page()
    combo = Gtk.ComboBoxText()
    msg = dim_label("", wrap=True)
    state = {"ready": False}

    def load():
        zones = fc.run(["timedatectl", "list-timezones"]).stdout.split()
        current = fc.run(["timedatectl", "show", "-p", "Timezone", "--value"]).stdout.strip()
        return zones, current

    def loaded(res):
        zones, current = res
        for z in zones:
            combo.append_text(z)
        if current in zones:
            combo.set_active(zones.index(current))
        state["ready"] = True

    def changed(c):
        zone = c.get_active_text()
        if not state["ready"] or not zone:
            return
        msg.set_text("Changing time zone…")
        fc.in_thread(lambda: fc.run(["timedatectl", "set-timezone", zone], timeout=90),
                     lambda r: msg.set_text("Time zone changed." if r.returncode == 0
                                            else r.stderr.strip() or "Could not change the time zone."))
    combo.connect("changed", changed)
    g = Group("Time zone")
    g.append(make_row("Time zone", None, combo))
    pg.append(g)
    pg.append(msg)
    fc.in_thread(load, loaded)
    return pg


def about_page():
    pg = Page()
    head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, halign=Gtk.Align.CENTER)
    head.pack_start(fc.image(f"{fc.APP_ICON_DIR}/feather-os.svg", 112), False, False, 0)
    head.pack_start(cls(Gtk.Label(label="Feather OS"), "page-title"), False, False, 0)
    head.pack_start(dim_label("Version 1.0 “Dune”", xalign=0.5), False, False, 0)
    pg.append(head)
    du = shutil.disk_usage("/")
    mem = fc.mem_total_mb()
    try:
        cpu = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "Unknown")
    except OSError:
        cpu = "Unknown"
    g = Group()
    for k, v in (("Device name", platform.node()), ("Operating system", "Feather OS 1.0 (based on Debian)"),
                 ("Memory", f"{mem} MB"), ("Processor", cpu),
                 ("Disk", f"{du.used // 2**30} GB used of {du.total // 2**30} GB"), ("Kernel", platform.release())):
        g.append(value_row(k, v))
    pg.append(g)
    return pg


# id, title, sidebar icon, page builder, extra search words
PAGES = (
    ("network", "Network", "network-wireless-symbolic", network_page, "wifi wi-fi wireless ethernet internet cable vpn"),
    ("display", "Display", "video-display-symbolic", display_page, "screen resolution brightness night light blank"),
    ("sound", "Sound", "audio-volume-high-symbolic", sound_page, "volume speakers microphone mute audio mixer"),
    ("appearance", "Appearance", "preferences-desktop-wallpaper-symbolic", appearance_page,
     "theme dark light style wallpaper background blur glass animations effects"),
    ("dock", "Dock & Clock", "view-app-grid-symbolic", dock_page, "dock icons apps clock time 24-hour date seconds"),
    ("mouse", "Mouse & Touchpad", "input-mouse-symbolic", mouse_page, "pointer scrolling tap click left-handed"),
    ("keyboard", "Keyboard", "input-keyboard-symbolic", keyboard_page, "layout language typing repeat"),
    ("datetime", "Date & Time", "preferences-system-time-symbolic", datetime_page, "time zone clock"),
    ("about", "About", "help-about-symbolic", about_page, "system info memory processor disk kernel version"),
)


# --------------------------------------------------------------------------------------------- window
class Settings(Gtk.Window):
    def __init__(self, start):
        super().__init__(title="Settings")
        self.set_name("fossettings")
        self.set_wmclass("fos-settings", "fos-settings")
        svg = f"{fc.APP_ICON_DIR}/fos-settings.svg"
        if os.path.exists(svg):
            try:
                self.set_icon_from_file(svg)
            except GLib.Error:
                pass
        disp = Gdk.Display.get_default()
        g = (disp.get_primary_monitor() or disp.get_monitor(0)).get_geometry()
        self.set_default_size(min(900, g.width - 40), min(640, g.height - 100))
        self.set_size_request(min(640, g.width - 20), min(420, g.height - 60))

        # style, light or dark with the theme
        self._css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), self._css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        Gtk.Settings.get_default().connect("notify::gtk-application-prefer-dark-theme", self._restyle)
        self._restyle()

        # one header bar over each pane
        self.side_head = Gtk.HeaderBar(show_close_button=False)
        self.side_head.set_name("fs-head-side")
        self.side_head.set_title("Settings")
        self.side_head.set_has_subtitle(False)
        self.search_btn = Gtk.ToggleButton(tooltip_text="Search (Ctrl+F)")
        self.search_btn.add(Gtk.Image.new_from_icon_name("system-search-symbolic", Gtk.IconSize.MENU))
        cls(self.search_btn, "flat")
        self.side_head.pack_start(self.search_btn)
        self.main_head = Gtk.HeaderBar(show_close_button=True)
        self.main_head.set_name("fs-head-main")
        self.main_head.set_has_subtitle(False)
        titlebar = Gtk.Box()
        titlebar.pack_start(self.side_head, False, False, 0)
        titlebar.pack_start(self.main_head, True, True, 0)
        self.set_titlebar(titlebar)

        # sidebar
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        side.set_name("fs-side")
        side.set_size_request(SIDE_W, -1)
        sizes = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        sizes.add_widget(self.side_head); sizes.add_widget(side)
        self.search = Gtk.SearchBar()
        self.search_entry = Gtk.SearchEntry(placeholder_text="Search settings")
        self.search.add(self.search_entry)
        self.search.connect_entry(self.search_entry)
        self.search_btn.bind_property("active", self.search, "search-mode-enabled", GObject.BindingFlags.BIDIRECTIONAL)
        self.search_entry.connect("search-changed", lambda *_: self.nav.invalidate_filter())
        self.search_entry.connect("activate", self._search_activate)
        side.pack_start(self.search, False, False, 0)
        self.nav = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.nav.set_name("fs-nav")
        self.nav.set_filter_func(self._nav_filter, None)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.add(self.nav)
        side.pack_start(scroll, True, True, 0)

        # content: one empty holder per page, filled the first time it is shown
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=110)
        self.holders, self.rows = {}, {}
        for pid, title, icon, builder, words in PAGES:
            holder = Gtk.Box()
            holder.show()
            holder.builder, holder.built = builder, False
            self.holders[pid] = holder
            self.stack.add_named(holder, pid)
            row = Gtk.ListBoxRow()
            row.pid, row.page_title, row.haystack = pid, title, f"{title} {words}".lower()
            box = cls(Gtk.Box(spacing=12), "nav-box")
            box.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON), False, False, 0)
            box.pack_start(Gtk.Label(label=title, xalign=0), True, True, 0)
            row.add(box)
            self.nav.add(row)
            self.rows[pid] = row
        self.nav.connect("row-selected", self._selected)

        body = Gtk.Box()
        body.pack_start(side, False, False, 0)
        body.pack_start(self.stack, True, True, 0)
        self.add(body)
        self.connect("key-press-event", self._key)
        self.connect("destroy", Gtk.main_quit)
        self.nav.select_row(self.rows.get(start) or self.rows["network"])

    def _restyle(self, *_):
        dark = bool(Gtk.Settings.get_default().get_property("gtk-application-prefer-dark-theme"))
        self._css.load_from_data(settings_css(dark))

    def _selected(self, _lb, row):
        if row is None:
            return
        holder = self.holders[row.pid]
        if not holder.built:
            holder.built = True
            page = holder.builder()
            holder.pack_start(page, True, True, 0)
            holder.show_all()
        self.stack.set_visible_child_name(row.pid)
        self.main_head.set_title(row.page_title)

    def _nav_filter(self, row, _data=None):
        q = self.search_entry.get_text().strip().lower()
        return not q or q in row.haystack

    def _search_activate(self, *_):
        for pid, _t, _i, _b, _w in PAGES:
            row = self.rows[pid]
            if row.get_child_visible() and self._nav_filter(row):
                self.nav.select_row(row)
                break

    def _key(self, _w, ev):
        if ev.state & Gdk.ModifierType.CONTROL_MASK and ev.keyval in (Gdk.KEY_f, Gdk.KEY_F):
            self.search_btn.set_active(not self.search_btn.get_active())
            if self.search_btn.get_active():
                self.search_entry.grab_focus()
            return True
        return False


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--page", default="network")
    ap.add_argument("--apply", action="store_true", help="re-apply saved preferences and exit")
    a = ap.parse_args()
    if a.apply:
        fc.apply_prefs()
        sys.exit(0)
    Settings(a.page).show_all()
    Gtk.main()

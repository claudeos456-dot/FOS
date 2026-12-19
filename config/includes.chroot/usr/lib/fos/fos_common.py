"""Helpers shared by the Feather OS shell, settings and setup assistant."""
import glob, json, os, re, subprocess, threading, time
import gi
gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GLib, GdkPixbuf

UI_DIR = "/usr/share/fos/ui"
APP_ICON_DIR = "/usr/share/icons/hicolor/scalable/apps"


def run(args, timeout=20, stdin=None):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, input=stdin)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(args, 1, "", str(e))


def pixbuf(path, size):
    try:
        return GdkPixbuf.Pixbuf.new_from_file_at_size(path, size, size)
    except GLib.Error:
        return None


def image(path, size):
    pb = pixbuf(path, size)
    return Gtk.Image.new_from_pixbuf(pb) if pb else Gtk.Image()


def in_thread(work, done=None):
    """Run work() off the UI thread; call done(result) back on it."""
    def target():
        res = work()
        if done:
            GLib.idle_add(lambda: (done(res), False)[1])
    threading.Thread(target=target, daemon=True).start()


# ------------------------------------------------------------------ network
def _split(line):
    parts, cur, esc = [], "", False
    for ch in line:
        if esc:
            cur += ch; esc = False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            parts.append(cur); cur = ""
        else:
            cur += ch
    parts.append(cur)
    return parts


def nmcli(*args, timeout=20):
    r = run(["nmcli", "-t", "--escape", "yes", *args], timeout=timeout)
    return [_split(l) for l in r.stdout.splitlines() if l], r


def wifi_enabled():
    return run(["nmcli", "radio", "wifi"]).stdout.strip() == "enabled"


def set_wifi(on):
    run(["nmcli", "radio", "wifi", "on" if on else "off"])


def wifi_scan(rescan=True):
    rows, _ = nmcli("-f", "IN-USE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list",
                    "--rescan", "yes" if rescan else "no", timeout=30)
    best = {}
    for r in rows:
        if len(r) < 4 or not r[1]:
            continue
        net = {"active": r[0] == "*", "ssid": r[1], "signal": int(r[2] or 0), "secure": r[3] not in ("", "--")}
        old = best.get(net["ssid"])
        if not old or net["active"] or (not old["active"] and net["signal"] > old["signal"]):
            best[net["ssid"]] = net
    return sorted(best.values(), key=lambda n: (not n["active"], -n["signal"]))


def wifi_connect(ssid, password=None):
    cmd = ["nmcli", "dev", "wifi", "connect", ssid]
    if password:
        cmd += ["password", password]
    r = run(cmd, timeout=60)
    return r.returncode == 0, (r.stderr or r.stdout).strip()


def net_status():
    """-> {'kind': 'wifi'|'ethernet'|'none', 'name': str, 'wired': str}"""
    rows, _ = nmcli("-f", "DEVICE,TYPE,STATE,CONNECTION", "dev")
    st = {"kind": "none", "name": "", "wired": "No cable"}
    for dev, typ, state, con in ((r + [""] * 4)[:4] for r in rows):
        if typ == "ethernet":
            st["wired"] = f"Connected ({dev})" if state == "connected" else \
                ("Connecting…" if state.startswith("connecting") else "No cable")
            if state == "connected" and st["kind"] == "none":
                st.update(kind="ethernet", name=con)
        elif typ == "wifi" and state == "connected":
            st.update(kind="wifi", name=con)   # Wi-Fi wins for the icon
    return st


class NetworkPanel(Gtk.Box):
    """Wi-Fi list + wired status. Used by Settings and the setup assistant."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        head = Gtk.Box(spacing=8)
        t = Gtk.Label(label="<b>Wi-Fi</b>", use_markup=True, xalign=0)
        self.switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self._sw_id = self.switch.connect("notify::active", self._toggle)
        refresh = Gtk.Button.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON)
        refresh.connect("clicked", lambda *_: self.scan())
        head.pack_start(t, True, True, 0)
        head.pack_end(self.switch, False, False, 0)
        head.pack_end(refresh, False, False, 4)
        self.pack_start(head, False, False, 0)
        self.wired = Gtk.Label(xalign=0)
        self.pack_start(self.wired, False, False, 0)
        self.list = Gtk.ListBox()
        self.list.connect("row-activated", self._activate)
        sc = Gtk.ScrolledWindow(min_content_height=170, shadow_type=Gtk.ShadowType.IN)
        sc.add(self.list)
        self.pack_start(sc, True, True, 0)
        self.msg = Gtk.Label(xalign=0, wrap=True)
        self.pack_start(self.msg, False, False, 0)
        self.sync()

    def sync(self):
        def work():
            return wifi_enabled(), net_status()
        def done(res):
            on, st = res
            self.switch.handler_block(self._sw_id)
            self.switch.set_active(on)
            self.switch.handler_unblock(self._sw_id)
            self.wired.set_markup(f"Wired: {GLib.markup_escape_text(st['wired'])}")
            if on:
                self.scan(False)
        in_thread(work, done)

    def _toggle(self, sw, _):
        in_thread(lambda: set_wifi(sw.get_active()), lambda _: self.scan() if sw.get_active() else None)

    def scan(self, rescan=True):
        self.msg.set_text("Looking for networks…")
        in_thread(lambda: wifi_scan(rescan), self._fill)

    def _fill(self, nets):
        for c in self.list.get_children():
            self.list.remove(c)
        for n in nets:
            row = Gtk.ListBoxRow()
            row.net = n
            box = Gtk.Box(spacing=8, margin=8)
            name = GLib.markup_escape_text(n["ssid"])
            box.pack_start(Gtk.Label(label=("<b>%s</b>" % name) if n["active"] else name, use_markup=True, xalign=0), True, True, 0)
            if n["active"]:
                box.pack_end(Gtk.Label(label="Connected"), False, False, 0)
            elif n["secure"]:
                box.pack_end(Gtk.Label(label="Secured"), False, False, 0)
            box.pack_end(Gtk.Label(label=f"{n['signal']}%"), False, False, 6)
            row.add(box)
            self.list.add(row)
        self.list.show_all()
        self.msg.set_text("" if nets else "No Wi-Fi networks found.")

    def _activate(self, _lb, row):
        n = row.net
        if n["active"]:
            return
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
        in_thread(lambda: wifi_connect(ssid, pw), done)

    def _ask_password(self, ssid):
        dlg = Gtk.Dialog(title=f"Join “{ssid}”", transient_for=self.get_toplevel(), modal=True)
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Join", Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.OK)
        entry = Gtk.Entry(visibility=False, placeholder_text="Wi-Fi password", activates_default=True, margin=12)
        dlg.get_content_area().add(entry)
        dlg.show_all()
        if dlg.run() == Gtk.ResponseType.OK and entry.get_text():
            pw = entry.get_text()
            dlg.destroy()
            self._try(ssid, pw, True)
        else:
            dlg.destroy()
            self.msg.set_text("")


# -------------------------------------------------------------------- audio
def get_volume():
    out = run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"]).stdout
    m = re.search(r"([0-9.]+)", out)
    return (int(float(m.group(1)) * 100) if m else 0), "[MUTED]" in out


def set_volume(pct):
    run(["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", f"{int(pct)}%"])


def toggle_mute():
    run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"])


# ---------------------------------------------------------------- hardware
def battery():
    """-> (percent, charging) or None on machines without a battery."""
    for d in sorted(glob.glob("/sys/class/power_supply/BAT*")):
        try:
            pct = int(open(d + "/capacity").read())
            st = open(d + "/status").read().strip()
            return pct, st in ("Charging", "Full")
        except (OSError, ValueError):
            continue
    return None


def has_backlight():
    return bool(glob.glob("/sys/class/backlight/*"))


def get_brightness():
    out = run(["brightnessctl", "-m"]).stdout.split(",")
    try:
        return int(out[3].rstrip("%"))
    except (IndexError, ValueError):
        return 100


def set_brightness(pct):
    run(["brightnessctl", "set", f"{max(5, int(pct))}%"])


def mem_total_mb():
    for line in open("/proc/meminfo"):
        if line.startswith("MemTotal"):
            return int(line.split()[1]) // 1024
    return 0


def config_dir():
    d = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "fos")
    os.makedirs(d, exist_ok=True)
    return d


# ----------------------------------------------------------- effects file
# ~/.config/fos/effects holds simple key=value lines: blur=auto|on|off, anim=auto|on|off
_fx_cache = (None, {})


def read_effects():
    """Cached by mtime, so asking on every popup costs one stat()."""
    global _fx_cache
    path = os.path.join(config_dir(), "effects")
    try:
        stamp = os.stat(path).st_mtime_ns
    except OSError:
        return {}
    if _fx_cache[0] == stamp:
        return _fx_cache[1]
    vals = {}
    try:
        with open(path) as f:
            for line in f:
                k, _, v = line.strip().partition("=")
                if k and v:
                    vals[k] = v
    except OSError:
        pass
    _fx_cache = (stamp, vals)
    return vals


def write_effects(**changes):
    vals = dict(read_effects())
    vals.update({k: v for k, v in changes.items() if v is not None})
    path = os.path.join(config_dir(), "effects")
    with open(path + ".tmp", "w") as f:
        for k, v in vals.items():
            f.write(f"{k}={v}\n")
    os.replace(path + ".tmp", path)


# ------------------------------------------------------------------ motion
# One small engine for every shell animation. It runs on the widget's frame clock (so it is in step with
# the screen and costs nothing while idle) and only animates properties the compositor handles on the GPU
# (window opacity and position); it never redraws widget contents per frame. If frames come in slowly it
# snaps to the end state and, after three such strikes, switches itself off for the session.
_SLOW_STRIKES = 0
SLOW_FRAME_US = 60000          # a frame slower than ~16 fps counts as slow


def ease_out(t):
    return 1.0 - (1.0 - t) ** 3


def ease_in(t):
    return t * t


def motion_enabled(widget, gpu_ok=True):
    """Animations need a compositor (opacity is its job). `gpu_ok` is False for effects that would be heavy
    on a CPU-only compositor, which then run only when the user chose anim=on."""
    mode = read_effects().get("anim", "auto")
    if mode == "off" or _SLOW_STRIKES >= 3:
        return False
    scr = widget.get_screen()
    if scr is None or not scr.is_composited():
        return False
    return gpu_ok or mode == "on"


class Anim:
    def __init__(self, widget, ms, step, done=None, ease=ease_out):
        self.w, self.ms, self.step, self.done, self.ease = widget, max(1, ms), step, done, ease
        self.t0 = self.last = None
        self.n = self.slow = 0
        self.seen_slow = False
        self.live = True
        self.id = widget.add_tick_callback(self._tick)

    def _tick(self, _w, clock):
        now = clock.get_frame_time()
        if self.t0 is None:
            self.t0 = self.last = now
        dt, self.last = now - self.last, now
        self.n += 1
        if self.n > 2 and dt > SLOW_FRAME_US:       # the first frames pay for mapping the window: not counted
            self.slow += 1
            self.seen_slow = True
            if self.slow >= 2:                       # clearly struggling: jump to the end now
                return self._finish()
        else:
            self.slow = 0
        t = (now - self.t0) / (self.ms * 1000.0)
        if t >= 1.0:
            return self._finish()
        self.step(self.ease(t))
        return GLib.SOURCE_CONTINUE

    def _finish(self):
        global _SLOW_STRIKES
        self.live = False
        if self.seen_slow or self.slow:
            _SLOW_STRIKES += 1                       # three slow animations in a session switch motion off
        self.step(1.0)
        if self.done:
            self.done()
        return GLib.SOURCE_REMOVE

    def cancel(self):
        if self.live:
            self.live = False
            self.w.remove_tick_callback(self.id)


def set_opacity_q(win, value):
    """Window opacity, skipping the X request when the (rounded) value has not changed."""
    value = round(max(0.0, min(1.0, value)), 2)
    if getattr(win, "_fos_op", None) != value:
        win._fos_op = value
        win.set_opacity(value)


def fade_window(win, start, end, ms, ease=ease_out, pos=None, rise=0, done=None):
    """Fade a top-level between two opacities; with pos=(x, y) and rise it also glides up into place."""
    last = {"dy": None}

    def step(t):
        set_opacity_q(win, start + (end - start) * t)
        if pos is not None and rise:
            dy = int(round(rise * (1.0 - t)))
            if dy != last["dy"]:
                last["dy"] = dy
                win.move(pos[0], pos[1] + dy)
    return Anim(win, ms, step, done, ease)


# ------------------------------------------------------------------- theme
# The "GNOME look" (flat libadwaita-style: light grey window, white boxed lists, blue accent, pill buttons)
# used by the setup assistant and the welcome window, and a dark GDM-style variant for the login screen.
# Drawn from scratch with GTK CSS: nothing of GNOME is installed or used.
THEME_CSS = b"""
* { font-family: Inter, "DejaVu Sans", sans-serif; }
window#fossetup, window#foswelcome { background-color: #fafafa; background-image: none; }
window#fossetup label, window#foswelcome label { color: rgba(0,0,0,0.80); }
window#fossetup label.title, window#foswelcome label.title { font-size: 28px; font-weight: 800; }
window#fossetup label.sub, window#foswelcome label.sub { color: rgba(0,0,0,0.58); font-size: 14px; }
window#fossetup label.cap, window#foswelcome label.cap { color: rgba(0,0,0,0.55); font-size: 12px; font-weight: 600; }
window#fossetup label.hint, window#foswelcome label.hint { color: rgba(0,0,0,0.55); font-size: 12px; }

/* ---- flat header: Back on the left, Next on the right */
#headerbar { background-color: #fafafa; padding: 10px 12px; }
#headerbar separator { background: none; }

/* ---- buttons */
window#fossetup button, window#foswelcome button { background-image: none; background-color: rgba(0,0,0,0.07);
        color: rgba(0,0,0,0.80); border: none; box-shadow: none; text-shadow: none; border-radius: 8px;
        padding: 7px 16px; min-height: 22px; font-weight: 600;
        transition: background-color 120ms ease-out; }
window#fossetup button:hover, window#foswelcome button:hover { background-color: rgba(0,0,0,0.11); }
window#fossetup button:active, window#foswelcome button:active { background-color: rgba(0,0,0,0.17); }
window#fossetup button:disabled, window#foswelcome button:disabled { opacity: 0.45; }
window#fossetup button label, window#foswelcome button label { color: inherit; }
window#fossetup button.suggested-action, window#foswelcome button.suggested-action { background-color: #3584e4; color: #ffffff; }
window#fossetup button.suggested-action:hover, window#foswelcome button.suggested-action:hover { background-color: #4a93ea; }
window#fossetup button.suggested-action:active, window#foswelcome button.suggested-action:active { background-color: #1c71d8; }
window#fossetup button.pill, window#foswelcome button.pill { border-radius: 99px; padding: 10px 34px; font-size: 15px; font-weight: 700; }
window#fossetup button.flat, window#foswelcome button.flat { background-color: transparent; }
window#fossetup button.flat:hover { background-color: rgba(0,0,0,0.08); }

/* ---- boxed lists (rows grouped in one white rounded card) */
.boxed { background-color: #ffffff; border-radius: 12px;
         box-shadow: 0 0 0 1px rgba(0,0,0,0.06), 0 1px 3px 1px rgba(0,0,0,0.07), 0 2px 6px 2px rgba(0,0,0,0.03); }
.boxed separator { background-color: rgba(0,0,0,0.09); min-height: 1px; }
.boxed .row { padding: 9px 14px; }
.boxed entry { background: none; background-image: none; border: none; box-shadow: none; padding: 2px 0 3px 0; min-height: 20px;
               color: rgba(0,0,0,0.88); transition: box-shadow 140ms ease-out; }
.boxed entry:focus { box-shadow: 0 2px 0 0 #3584e4; }
.boxed entry selection { background-color: #3584e4; color: #ffffff; }
.boxed combobox button { background: none; background-image: none; border: none; box-shadow: none; padding: 4px 6px; min-height: 22px; }
.boxed combobox button:hover { background-color: rgba(0,0,0,0.06); }
.boxed row { padding: 2px 0; }
.boxed row:selected { background-color: rgba(53,132,228,0.20); }
.boxed list, .boxed treeview { background: none; }
.boxed switch:checked { background-color: #3584e4; border-color: #3584e4; }
.boxed scrolledwindow { border-radius: 12px; }

/* ---- inline error banner */
.banner { background-color: rgba(224,27,36,0.12); border-radius: 8px; padding: 8px 12px; }
window#fossetup .banner label { color: #c01c28; font-weight: 600; font-size: 13px; }

/* ---- page indicator */
.step { background-color: rgba(0,0,0,0.18); border-radius: 4px; min-width: 8px; min-height: 8px;
        transition: background-color 200ms ease-out; }
.step.on { background-color: rgba(0,0,0,0.60); }

.ok-badge { background-color: #26a269; color: #ffffff; border-radius: 40px; min-width: 80px; min-height: 80px;
            font-size: 42px; font-weight: 700; }
window#fossetup label.ok-badge { color: #ffffff; }

/* ---- avatars: coloured disc with the first letter, like libadwaita's AdwAvatar */
.avatar { min-width: 64px; min-height: 64px; border-radius: 32px; color: #ffffff; font-size: 26px; font-weight: 700; }
.avatar.big { min-width: 96px; min-height: 96px; border-radius: 48px; font-size: 38px; box-shadow: 0 4px 12px rgba(0,0,0,0.35); }
window#fossetup label.avatar, window#fosgreeter label.avatar { color: #ffffff; }
.avatar-0 { background-image: linear-gradient(to bottom, #62a0ea, #1c71d8); }
.avatar-1 { background-image: linear-gradient(to bottom, #ffa348, #d4561a); }
.avatar-2 { background-image: linear-gradient(to bottom, #57e389, #26a269); }
.avatar-3 { background-image: linear-gradient(to bottom, #c061cb, #813d9c); }
.avatar-4 { background-image: linear-gradient(to bottom, #f66151, #c01c28); }
.avatar-5 { background-image: linear-gradient(to bottom, #5bc8d6, #1d8a99); }
"""

# Dark, GDM-like login screen: dimmed wallpaper, black top bar, round avatars, pill password field.
GREETER_CSS = b"""
window#fosgreeter { background-color: #1b1d23; background-image: url('/usr/share/backgrounds/fos/dune-dark.jpg');
                    background-size: cover; background-position: center; }
window#fosgreeter label { color: #ffffff; }
#topbar { background-color: rgba(0,0,0,0.88); padding: 2px 10px; }
#topbar label { font-size: 13px; font-weight: 700; }
#topbar button { background: none; background-image: none; border: none; box-shadow: none; color: #ffffff;
                 border-radius: 99px; min-width: 26px; min-height: 26px; padding: 0 8px; transition: background-color 140ms ease-out; }
#topbar button:hover { background-color: rgba(255,255,255,0.16); }
#topbar image { color: #ffffff; }
button.user-tile { background: none; background-image: none; border: none; box-shadow: none; border-radius: 16px;
                   padding: 14px 18px; transition: background-color 160ms ease-out; }
button.user-tile:hover { background-color: rgba(255,255,255,0.10); }
button.user-tile.sel { background-color: rgba(255,255,255,0.16); }
window#fosgreeter label.uname { font-size: 18px; font-weight: 700; }
window#fosgreeter label.ulogin { font-size: 12px; opacity: 0.65; }
#tiles, #tiles viewport, #tiles flowbox, #tiles flowboxchild { background: none; background-image: none; border: none; box-shadow: none; padding: 0; }
#tiles flowboxchild:focus { outline: none; }
#logincard { padding: 0; }
#logincard entry { background-image: none; background-color: rgba(255,255,255,0.14); color: #ffffff; caret-color: #ffffff;
                   border: 1px solid rgba(255,255,255,0.26); border-radius: 99px; padding: 9px 14px 9px 18px; min-height: 22px;
                   box-shadow: none; transition: border-color 140ms ease-out, background-color 140ms ease-out; }
#logincard entry:focus { border-color: rgba(255,255,255,0.85); background-color: rgba(255,255,255,0.20); }
#logincard entry image { color: #ffffff; }
#logincard entry selection { background-color: #3584e4; color: #ffffff; }
window#fosgreeter label.err { color: #ff8a72; font-size: 13px; font-weight: 600; }
.avatar { min-width: 64px; min-height: 64px; border-radius: 32px; color: #ffffff; font-size: 26px; font-weight: 700; }
.avatar.big { min-width: 96px; min-height: 96px; border-radius: 48px; font-size: 38px; box-shadow: 0 4px 14px rgba(0,0,0,0.45); }
.avatar-0 { background-image: linear-gradient(to bottom, #62a0ea, #1c71d8); }
.avatar-1 { background-image: linear-gradient(to bottom, #ffa348, #d4561a); }
.avatar-2 { background-image: linear-gradient(to bottom, #57e389, #26a269); }
.avatar-3 { background-image: linear-gradient(to bottom, #c061cb, #813d9c); }
.avatar-4 { background-image: linear-gradient(to bottom, #f66151, #c01c28); }
.avatar-5 { background-image: linear-gradient(to bottom, #5bc8d6, #1d8a99); }
"""


def load_theme(extra=b""):
    prov = Gtk.CssProvider()
    prov.load_from_data(THEME_CSS + extra)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def avatar_label(name, big=False):
    """Coloured disc with the first letter of `name`; the colour is stable for the same name."""
    lbl = Gtk.Label(label=(name.strip()[:1] or "?").upper())
    ctx = lbl.get_style_context()
    ctx.add_class("avatar")
    if big:
        ctx.add_class("big")
    ctx.add_class("avatar-%d" % (sum(name.encode()) % 6))
    return lbl


def set_avatar(lbl, name):
    ctx = lbl.get_style_context()
    for i in range(6):
        ctx.remove_class("avatar-%d" % i)
    ctx.add_class("avatar-%d" % (sum(name.encode()) % 6))
    lbl.set_text((name.strip()[:1] or "?").upper())


# ---------------------------------------------------------------- calendar
# Our own month view: Gtk.Calendar takes its day and month names from the system locale, which showed boxes when
# the installer picked a language the font cannot draw. This one is always English and costs a few labels.
CAL_CSS = b"""
.calbox label.cal-title { font-size: 14px; font-weight: 700; }
.calbox label.cal-wd { font-size: 11px; font-weight: 600; opacity: 0.55; }
.calbox label.cal-day, #fospanel .calbox label.cal-day { padding: 4px 0; border-radius: 7px; min-width: 30px; }
.calbox label.cal-dim, #fospanel .calbox label.cal-dim { opacity: 0.38; }
.calbox label.cal-wk, #fospanel .calbox label.cal-wk { opacity: 0.40; font-size: 11px; }
.calbox label.cal-today, #fospanel .calbox label.cal-today { background-color: #4f8cf0; color: #ffffff; font-weight: 700; opacity: 1; }
.calbox button, #fospanel .calbox button { background-image: none; background: none; border: none; box-shadow: none;
        min-width: 26px; min-height: 26px; padding: 0; border-radius: 13px; }
.calbox button:hover, #fospanel .calbox button:hover { background-color: rgba(120,130,150,0.22); }
"""
_cal_css_loaded = False


class EnglishCalendar(Gtk.Box):
    def __init__(self, week_numbers=False, margin=0):
        global _cal_css_loaded
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=margin)
        if not _cal_css_loaded:
            prov = Gtk.CssProvider(); prov.load_from_data(CAL_CSS)
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov,
                                                     Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            _cal_css_loaded = True
        self.get_style_context().add_class("calbox")
        self.week_numbers = week_numbers
        today = time.localtime()
        self.today = (today.tm_year, today.tm_mon, today.tm_mday)
        self.year, self.month = today.tm_year, today.tm_mon

        head = Gtk.Box(spacing=4)
        prev = Gtk.Button.new_from_icon_name("go-previous-symbolic", Gtk.IconSize.BUTTON)
        nxt = Gtk.Button.new_from_icon_name("go-next-symbolic", Gtk.IconSize.BUTTON)
        prev.connect("clicked", lambda *_: self.step(-1))
        nxt.connect("clicked", lambda *_: self.step(1))
        self.title = Gtk.Label()
        self.title.get_style_context().add_class("cal-title")
        title_btn = Gtk.Button(); title_btn.add(self.title)     # click the month name to jump back to today
        title_btn.set_tooltip_text("Go to today")
        title_btn.connect("clicked", lambda *_: self.show_month(*self.today[:2]))
        head.pack_start(prev, False, False, 0)
        head.pack_start(title_btn, True, True, 0)
        head.pack_end(nxt, False, False, 0)
        self.pack_start(head, False, False, 0)

        self.grid = Gtk.Grid(column_spacing=2, row_spacing=2, column_homogeneous=True)
        self.pack_start(self.grid, False, False, 0)
        self.show_month(self.year, self.month)

    def step(self, d):
        m = self.month - 1 + d
        self.show_month(self.year + m // 12, m % 12 + 1)

    def show_month(self, year, month):
        import calendar, datetime
        self.year, self.month = year, month
        self.title.set_text(f"{_MONTHS[month - 1]} {year}")
        for child in self.grid.get_children():
            self.grid.remove(child)
        off = 1 if self.week_numbers else 0
        for i, name in enumerate(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")):
            self._cell(name, i + off, 0, "cal-wd")
        weeks = calendar.Calendar(0).monthdatescalendar(year, month)
        while len(weeks) < 6:                       # constant height, so the popup does not jump between months
            last = weeks[-1][-1]
            weeks.append([last + datetime.timedelta(days=i + 1) for i in range(7)])
        for r, week in enumerate(weeks):
            if self.week_numbers:
                self._cell(str(week[0].isocalendar()[1]), 0, r + 1, "cal-wk")
            for c, day in enumerate(week):
                cls = ["cal-day"]
                if day.month != month:
                    cls.append("cal-dim")
                if (day.year, day.month, day.day) == self.today:
                    cls.append("cal-today")
                self._cell(str(day.day), c + off, r + 1, *cls)
        self.grid.show_all()

    def _cell(self, text, col, row, *classes):
        lbl = Gtk.Label(label=text, width_chars=3)
        ctx = lbl.get_style_context()
        for c in classes:
            ctx.add_class(c)
        self.grid.attach(lbl, col, row, 1, 1)


# -------------------------------------------------------------- preferences
PREF_DEFAULTS = {
    "clock_24h": True, "clock_date": False, "clock_seconds": False, "dock_icon": 40,
    "wallpaper": "/usr/share/backgrounds/fos/dune.jpg", "wallpaper_mode": "fill",
    "night_light": False, "screen_off": 10,
    "mouse_speed": 0.0, "natural_scroll": False, "left_handed": False, "tap_click": True,
    "key_delay": 500, "key_rate": 30, "layout": "us",
    "theme": "light",
}


def saved_prefs():
    """Only what the user has actually chosen in Settings."""
    try:
        with open(os.path.join(config_dir(), "settings.json")) as f:
            data = json.load(f)
        return {k: v for k, v in data.items() if k in PREF_DEFAULTS and (
            type(v) is type(PREF_DEFAULTS[k]) or (type(PREF_DEFAULTS[k]) is float and type(v) is int))}
    except (OSError, ValueError, AttributeError):
        return {}


def load_prefs():
    return {**PREF_DEFAULTS, **saved_prefs()}


def save_pref(key, value):
    prefs = saved_prefs()
    prefs[key] = value
    path = os.path.join(config_dir(), "settings.json")
    with open(path + ".tmp", "w") as f:
        json.dump(prefs, f, indent=1)
    os.replace(path + ".tmp", path)


_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December")


def fmt_time(fmt, t=None):
    """time.strftime with English day/month/AM-PM names whatever the system locale is. The installer can set a
    locale (e.g. Bengali) whose names the UI font cannot draw; digits and layout still follow strftime."""
    t = t or time.localtime()
    fmt = (fmt.replace("%A", _DAYS[t.tm_wday]).replace("%a", _DAYS[t.tm_wday][:3])
              .replace("%B", _MONTHS[t.tm_mon - 1]).replace("%b", _MONTHS[t.tm_mon - 1][:3])
              .replace("%p", "AM" if t.tm_hour < 12 else "PM"))
    return time.strftime(fmt, t)


def clock_format(p):
    t = ("%H:%M" if p["clock_24h"] else "%I:%M") + (":%S" if p["clock_seconds"] else "") + \
        ("" if p["clock_24h"] else " %p")
    return ("%a %d %b  " if p["clock_date"] else "") + t


DARK_WALLPAPER = "/usr/share/backgrounds/fos/dune-dark.jpg"


def apply_wallpaper(p):
    path = p["wallpaper"]
    if p.get("theme") == "dark" and path == PREF_DEFAULTS["wallpaper"] and os.path.isfile(DARK_WALLPAPER):
        path = DARK_WALLPAPER           # the default wallpaper has a night version; a wallpaper you chose stays as is
    if os.path.isfile(path):
        run(["feh", "--bg-" + p["wallpaper_mode"], path])


def apply_theme(p):
    """Light/dark for every GTK app: the per-user GTK setting (read by apps when they start) and, live, this process."""
    dark = p.get("theme") == "dark"
    try:
        d = os.path.join(os.path.expanduser("~"), ".config", "gtk-3.0")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "settings.ini"), "w") as f:
            f.write("[Settings]\ngtk-application-prefer-dark-theme=%d\n" % (1 if dark else 0))
        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", dark)
    except Exception:
        pass


def apply_openbox_theme(dark, reload=True):
    """Window title bars. Openbox looks for ~/.themes/FOS before /usr/share/themes/FOS, so in dark mode a symlink
    there swaps in the FOS-Dark theme, and removing it brings the light one back. The session script sets the
    link before Openbox starts, so at login nothing changes and nothing is reloaded."""
    link = os.path.join(os.path.expanduser("~"), ".themes", "FOS")
    want = "/usr/share/themes/FOS-Dark" if dark else None
    try:
        cur = os.readlink(link) if os.path.islink(link) else None
        if cur is None and os.path.lexists(link):
            return                      # a real folder the user made: leave it alone
        if cur == want:
            return
        if want:
            os.makedirs(os.path.dirname(link), exist_ok=True)
            tmp = link + ".tmp"
            if os.path.lexists(tmp):
                os.remove(tmp)
            os.symlink(want, tmp)
            os.replace(tmp, link)
        else:
            os.remove(link)
    except OSError:
        return
    if reload:
        run(["openbox", "--reconfigure"])


def apply_appearance(p):
    apply_theme(p)
    apply_openbox_theme(p.get("theme") == "dark")
    apply_wallpaper(p)


def apply_night_light(p):
    gamma = "1.0:0.88:0.72" if p["night_light"] else "1.0:1.0:1.0"
    for line in run(["xrandr", "--query"]).stdout.splitlines():
        if " connected" in line:
            run(["xrandr", "--output", line.split()[0], "--gamma", gamma])


def apply_screen_off(p):
    secs = str(p["screen_off"] * 60)
    if p["screen_off"]:
        run(["xset", "s", secs, secs])
        run(["xset", "+dpms"])
        run(["xset", "dpms", secs, secs, secs])
    else:
        run(["xset", "s", "off"])
        run(["xset", "-dpms"])


def apply_pointer(p):
    values = {"libinput Accel Speed": p["mouse_speed"],
              "libinput Natural Scrolling Enabled": int(p["natural_scroll"]),
              "libinput Left Handed Enabled": int(p["left_handed"]),
              "libinput Tapping Enabled": int(p["tap_click"])}
    for dev in run(["xinput", "list", "--id-only"]).stdout.split():
        have = run(["xinput", "list-props", dev]).stdout
        for prop, value in values.items():
            if prop + " (" in have:
                run(["xinput", "set-prop", dev, prop, str(value)])


def apply_keyboard(p, layout=True):
    run(["xset", "r", "rate", str(p["key_delay"]), str(p["key_rate"])])
    if layout:
        code = p["layout"]
        if code in ("bd", "ru", "in", "ara"):   # non-Latin: keep English too, Alt+Shift switches
            run(["setxkbmap", "-layout", "us," + code, "-option", "", "-option", "grp:alt_shift_toggle"])
        else:
            run(["setxkbmap", "-layout", code, "-option", ""])


def apply_prefs():
    """Re-apply the user's choices at login; anything never chosen keeps the system's own value."""
    changed = set(saved_prefs())
    p = load_prefs()
    if "theme" in changed:
        apply_theme(p)
        apply_openbox_theme(p.get("theme") == "dark")
    if changed & {"wallpaper", "wallpaper_mode", "theme"}:
        apply_wallpaper(p)
    if "night_light" in changed:
        apply_night_light(p)
    apply_screen_off(p)
    if changed & {"mouse_speed", "natural_scroll", "left_handed", "tap_click"}:
        apply_pointer(p)
    if changed & {"key_delay", "key_rate", "layout"}:
        apply_keyboard(p, "layout" in changed)


# ------------------------------------------------------------------ roomy dialogs (create / rename)
# (key, label, icon, extension, default name, file template, executable)
NEW_KINDS = [
    ("folder", "Folder", "folder", "", "New Folder", None, False),
    ("txt", "Text File", "text-x-generic", ".txt", "New Text File", "", False),
    ("md", "Markdown Note", "text-x-generic", ".md", "Untitled Note", "# {title}\n\n", False),
    ("py", "Python Script", "text-x-script", ".py", "script", "#!/usr/bin/env python3\n\n", True),
    ("sh", "Shell Script", "text-x-script", ".sh", "script", "#!/bin/sh\n\n", True),
    ("html", "Web Page", "text-html", ".html", "index",
     "<!DOCTYPE html>\n<html>\n<head>\n<meta charset=\"utf-8\">\n<title>{title}</title>\n</head>\n<body>\n\n</body>\n</html>\n", False),
    ("empty", "Empty File", "document-new", "", "New File", "", False),
]


def _roomy_dialog(parent, title, heading, sub, ok_label, width=540):
    dlg = Gtk.Dialog(title=title, transient_for=parent, modal=True)
    dlg.set_default_size(width, -1)
    dlg.set_position(Gtk.WindowPosition.CENTER_ON_PARENT if parent else Gtk.WindowPosition.CENTER)
    if parent is None:
        dlg.set_keep_above(True)
    dlg.add_button("Cancel", Gtk.ResponseType.CANCEL)
    ok = dlg.add_button(ok_label, Gtk.ResponseType.OK)
    ok.get_style_context().add_class("suggested-action")
    dlg.set_default_response(Gtk.ResponseType.OK)
    box = dlg.get_content_area()
    for side in ("top", "bottom", "start", "end"):
        getattr(box, f"set_margin_{side}")(22)
    box.set_spacing(14)
    h = Gtk.Label(xalign=0)
    h.set_markup(f"<span size='x-large' weight='bold'>{GLib.markup_escape_text(heading)}</span>")
    box.pack_start(h, False, False, 0)
    if sub:
        s = Gtk.Label(label=sub, xalign=0, wrap=True)
        s.get_style_context().add_class("dim-label")
        box.pack_start(s, False, False, 0)
    return dlg, box


def _bad_name(name):
    return (not name) or "/" in name or name in (".", "..")


def new_item_dialog(parent, dest_dir, kind="folder"):
    """Big 'Create New' box: pick Folder / Text / Markdown / Python / Shell / Web Page / Empty file, name it.
    Returns the created path or None."""
    where = dest_dir.replace(os.path.expanduser("~"), "~", 1)
    dlg, box = _roomy_dialog(parent, "Create New", "Create New", f"in {where}", "Create", 560)
    flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4, min_children_per_line=3,
                       column_spacing=8, row_spacing=8, homogeneous=True)
    box.pack_start(flow, False, False, 0)
    entry = Gtk.Entry(activates_default=True)
    err = Gtk.Label(xalign=0)
    err.get_style_context().add_class("error")
    state = {"kind": next(k for k in NEW_KINDS if k[0] == kind), "auto": True}
    group, buttons = None, {}

    def set_name(text):
        entry.set_text(text)
        entry.select_region(0, -1)
        state["auto"] = True

    def on_toggle(btn, k):
        if not btn.get_active():
            return
        old_default = state["kind"][4]
        state["kind"] = k
        if state["auto"] or entry.get_text() == old_default:
            set_name(k[4])
        entry.grab_focus()
        err.set_text("")

    for k in NEW_KINDS:
        btn = Gtk.RadioButton.new_from_widget(group) if group else Gtk.RadioButton()
        group = group or btn
        btn.set_mode(False)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        inner.set_margin_top(8); inner.set_margin_bottom(8)
        inner.pack_start(Gtk.Image.new_from_icon_name(k[2], Gtk.IconSize.DIALOG), False, False, 0)
        inner.pack_start(Gtk.Label(label=k[1]), False, False, 0)
        btn.add(inner)
        btn.connect("toggled", on_toggle, k)
        buttons[k[0]] = btn
        flow.add(btn)
    lbl = Gtk.Label(label="Name", xalign=0)
    box.pack_start(lbl, False, False, 0)
    box.pack_start(entry, False, False, 0)
    box.pack_start(err, False, False, 0)
    entry.connect("key-press-event", lambda *_: state.update(auto=False) and False)
    buttons[kind].set_active(True)
    set_name(state["kind"][4])
    box.show_all()
    result = None
    while dlg.run() == Gtk.ResponseType.OK:
        name = entry.get_text().strip()
        _k, _l, _i, ext, _d, tpl, exe = state["kind"]
        if _bad_name(name):
            err.set_text("Please enter a valid name (no “/”).")
            continue
        if ext and "." not in name[1:]:
            name += ext
        target = os.path.join(dest_dir, name)
        if os.path.lexists(target):
            err.set_text(f"“{name}” already exists here. Pick another name.")
            continue
        try:
            if state["kind"][0] == "folder":
                os.mkdir(target)
            else:
                with open(target, "w", encoding="utf-8") as f:
                    f.write((tpl or "").replace("{title}", os.path.splitext(name)[0]))
                if exe:
                    os.chmod(target, 0o755)
            result = target
            break
        except OSError as e:
            err.set_text(f"Could not create it: {e.strerror or e}")
    dlg.destroy()
    return result


def rename_dialog(parent, old_name, is_dir=False):
    """Roomy rename box. Returns the new name or None."""
    dlg, box = _roomy_dialog(parent, "Rename", "Rename", f"Choose a new name for “{old_name}”.", "Rename", 480)
    entry = Gtk.Entry(text=old_name, activates_default=True)
    err = Gtk.Label(xalign=0)
    err.get_style_context().add_class("error")
    box.pack_start(entry, False, False, 0)
    box.pack_start(err, False, False, 0)
    box.show_all()
    dot = old_name.rfind(".")
    entry.select_region(0, dot if (not is_dir and dot > 0) else -1)
    new = None
    while dlg.run() == Gtk.ResponseType.OK:
        text = entry.get_text().strip()
        if _bad_name(text):
            err.set_text("Please enter a valid name (no “/”).")
            continue
        new = text
        break
    dlg.destroy()
    return new

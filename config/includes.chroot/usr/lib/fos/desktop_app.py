"""Feather OS desktop: icons for ~/Desktop, right-click menu, create folders/files, drag and drop."""
import json, os, shutil, subprocess, sys
sys.path.insert(0, "/usr/lib/fos")
import gi
gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib, Gio, Pango
import fos_common as fc

CELL_W, CELL_H, MARGIN, DOCK_H = 96, 104, 18, 84
TARGETS = [Gtk.TargetEntry.new("text/uri-list", 0, 0)]
CSS = b"""
window#fos-desktop { background: transparent; }
.dt-item { border-radius: 8px; padding: 6px 2px; }
.dt-item.sel { background: alpha(#3584e4, 0.5); }
.dt-item.drop { background: alpha(#ffffff, 0.3); }
.dt-label { color: #ffffff; font-size: 12px; text-shadow: 0 1px 3px rgba(0,0,0,0.9); }
"""


def desktop_dir():
    d = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DESKTOP) or os.path.expanduser("~/Desktop")
    os.makedirs(d, exist_ok=True)
    return d


def icon_for(path, size=48):
    theme = Gtk.IconTheme.get_default()
    try:
        info = Gio.File.new_for_path(path).query_info("standard::icon", 0, None)
        ii = theme.lookup_by_gicon(info.get_icon(), size, Gtk.IconLookupFlags.FORCE_SIZE)
        if ii:
            return ii.load_icon()
    except GLib.Error:
        pass
    return theme.load_icon("text-x-generic", size, Gtk.IconLookupFlags.FORCE_SIZE)


def unique(dest_dir, name):
    base, ext = os.path.splitext(name)
    t, n = os.path.join(dest_dir, name), 1
    while os.path.lexists(t):
        t = os.path.join(dest_dir, f"{base} ({n}){ext}"); n += 1
    return t


class Item(Gtk.EventBox):
    def __init__(self, app, path):
        super().__init__()
        self.app, self.path = app, path
        self.name = os.path.basename(path)
        self.is_dir = os.path.isdir(path)
        self.set_size_request(CELL_W - 8, -1)
        self.set_visible_window(True)
        self.get_style_context().add_class("dt-item")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.pack_start(Gtk.Image.new_from_pixbuf(icon_for(path)), False, False, 0)
        lbl = Gtk.Label(label=self.name, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, justify=Gtk.Justification.CENTER,
                        lines=2, ellipsize=Pango.EllipsizeMode.END, max_width_chars=11)
        lbl.get_style_context().add_class("dt-label")
        box.pack_start(lbl, False, False, 0)
        self.add(box)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", self._press)
        self.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, TARGETS, Gdk.DragAction.MOVE | Gdk.DragAction.COPY)
        self.connect("drag-begin", lambda w, ctx: Gtk.drag_set_icon_pixbuf(ctx, icon_for(self.path, 48), 24, 24))
        self.connect("drag-data-get", self._drag_get)
        if self.is_dir:   # drop files onto a folder icon to move them inside
            self.drag_dest_set(Gtk.DestDefaults.MOTION | Gtk.DestDefaults.DROP, TARGETS, Gdk.DragAction.MOVE | Gdk.DragAction.COPY)
            self.connect("drag-motion", self._dmotion)
            self.connect("drag-leave", lambda *_: self.get_style_context().remove_class("drop"))
            self.connect("drag-data-received", self._dreceived)

    def set_selected(self, on):
        ctx = self.get_style_context()
        ctx.add_class("sel") if on else ctx.remove_class("sel")

    def _press(self, _w, ev):
        app = self.app
        if ev.button == 1:
            if ev.type == Gdk.EventType._2BUTTON_PRESS:
                app.open_path(self.path)
                return True
            if ev.state & Gdk.ModifierType.CONTROL_MASK:
                app.toggle(self)
            elif self not in app.selected:
                app.select_only(self)
            return False
        if ev.button == 3:
            if self not in app.selected:
                app.select_only(self)
            app.item_menu(ev)
            return True
        return False

    def _drag_get(self, _w, _ctx, data, _info, _t):
        items = self.app.selected if self in self.app.selected else [self]
        data.set_uris([Gio.File.new_for_path(i.path).get_uri() for i in items])

    def _dmotion(self, w, ctx, x, y, t):
        self.get_style_context().add_class("drop")
        Gdk.drag_status(ctx, Gdk.DragAction.MOVE, t)
        return True

    def _dreceived(self, w, ctx, x, y, data, _i, t):
        self.get_style_context().remove_class("drop")
        n = self.app.move_in(data.get_uris(), self.path, ctx.get_selected_action())
        Gtk.drag_finish(ctx, n > 0, False, t)


class Desktop(Gtk.Window):
    def __init__(self):
        super().__init__(title="Desktop")
        self.set_name("fos-desktop")
        self.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
        self.set_decorated(False); self.set_skip_taskbar_hint(True); self.set_app_paintable(True)
        scr = Gdk.Screen.get_default()
        if scr.get_rgba_visual():
            self.set_visual(scr.get_rgba_visual())
        prov = Gtk.CssProvider(); prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(scr, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        mon = Gdk.Display.get_default().get_primary_monitor() or Gdk.Display.get_default().get_monitor(0)
        g = mon.get_geometry()
        self.set_default_size(g.width, g.height); self.move(g.x, g.y)
        self.rows = max(1, (g.height - MARGIN - DOCK_H) // CELL_H)
        self.dir = desktop_dir()
        self.cfg = os.path.join(fc.config_dir(), "desktop-pos.json")
        try:
            self.pos = json.load(open(self.cfg))
        except (OSError, ValueError):
            self.pos = {}
        self.clip, self.clip_cut = [], False
        self.items, self.selected, self._tick = {}, [], 0
        self.fixed = Gtk.Fixed()
        self.add(self.fixed)
        ev = Gdk.EventMask.BUTTON_PRESS_MASK
        self.add_events(ev)
        self.connect("button-press-event", self._bg_press)
        self.drag_dest_set(Gtk.DestDefaults.MOTION | Gtk.DestDefaults.DROP, TARGETS, Gdk.DragAction.MOVE | Gdk.DragAction.COPY)
        self.connect("drag-motion", lambda w, c, x, y, t: (Gdk.drag_status(c, c.get_suggested_action(), t), True)[1])
        self.connect("drag-data-received", self._bg_drop)
        self.mon = Gio.File.new_for_path(self.dir).monitor_directory(Gio.FileMonitorFlags.NONE, None)
        self.mon.connect("changed", lambda *_: self._schedule())
        self.refresh()

    # ---- layout
    def _schedule(self):
        if not self._tick:
            self._tick = GLib.timeout_add(150, self._do_refresh)

    def _do_refresh(self):
        self._tick = 0
        self.refresh()
        return False

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.cfg), exist_ok=True)
            json.dump(self.pos, open(self.cfg, "w"))
        except OSError:
            pass

    def _cell_xy(self, col, row):
        return MARGIN + col * CELL_W, MARGIN + row * CELL_H

    def _free_cell(self, taken, want=None):
        cols = 200
        if want and tuple(want) not in taken:
            return tuple(want)
        start = (want[0] * self.rows + want[1]) if want else 0
        for i in range(start, cols * self.rows):
            c = (i // self.rows, i % self.rows)
            if c not in taken:
                return c
        return (0, 0)

    def refresh(self):
        keep = {i.name for i in self.selected}
        for c in self.fixed.get_children():
            self.fixed.remove(c)
        self.items, self.selected = {}, []
        try:
            names = [n for n in os.listdir(self.dir) if not n.startswith(".")]
        except OSError:
            names = []
        names.sort(key=lambda n: (not os.path.isdir(os.path.join(self.dir, n)), n.lower()))
        taken = {tuple(v) for n, v in self.pos.items() if n in names}
        for n in names:
            cell = tuple(self.pos[n]) if n in self.pos else self._free_cell(taken)
            self.pos[n] = list(cell); taken.add(cell)
        for n in names:
            it = Item(self, os.path.join(self.dir, n))
            self.items[n] = it
            self.fixed.put(it, *self._cell_xy(*self.pos[n]))
            if n in keep:
                self.selected.append(it); it.set_selected(True)
        self.pos = {n: v for n, v in self.pos.items() if n in names}
        self._save()
        self.fixed.show_all()

    # ---- selection
    def select_only(self, item):
        for i in self.selected:
            i.set_selected(False)
        self.selected = [item] if item else []
        if item:
            item.set_selected(True)

    def toggle(self, item):
        if item in self.selected:
            self.selected.remove(item); item.set_selected(False)
        else:
            self.selected.append(item); item.set_selected(True)

    def _bg_press(self, _w, ev):
        if ev.button == 1 and not (ev.state & Gdk.ModifierType.CONTROL_MASK):
            self.select_only(None)
        elif ev.button == 3:
            self.select_only(None)
            self.bg_menu(ev, int(ev.x_root), int(ev.y_root))
        return False

    # ---- actions
    def open_path(self, path):
        if os.path.isdir(path):
            subprocess.Popen(["fos-files", path], start_new_session=True)
        else:
            try:
                Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(path).get_uri(), None)
            except GLib.Error:
                pass

    def create(self, kind, at=None):
        path = fc.new_item_dialog(None, self.dir, kind)
        if path:
            if at:
                taken = {tuple(v) for v in self.pos.values()}
                self.pos[os.path.basename(path)] = list(self._free_cell(taken, at))
                self._save()
            self.refresh()

    def rename(self, item):
        new = fc.rename_dialog(None, item.name, item.is_dir)
        if new and new != item.name:
            dst = os.path.join(self.dir, new)
            if os.path.lexists(dst):
                return
            try:
                os.rename(item.path, dst)
                self.pos[new] = self.pos.pop(item.name, None) or self.pos.get(new, [0, 0])
            except OSError:
                pass
            self.refresh()

    def trash(self):
        for it in list(self.selected):
            try:
                Gio.File.new_for_path(it.path).trash(None)
            except GLib.Error:
                try:
                    shutil.rmtree(it.path) if os.path.isdir(it.path) else os.remove(it.path)
                except OSError:
                    pass
        self.refresh()

    def copy(self, cut):
        self.clip, self.clip_cut = [i.path for i in self.selected], cut

    def paste(self, dest=None):
        dest = dest or self.dir
        for src in self.clip:
            if not os.path.lexists(src):
                continue
            t = unique(dest, os.path.basename(src))
            try:
                if self.clip_cut:
                    shutil.move(src, t)
                elif os.path.isdir(src):
                    shutil.copytree(src, t, symlinks=True)
                else:
                    shutil.copy2(src, t)
            except OSError:
                pass
        if self.clip_cut:
            self.clip = []
        self.refresh()

    def move_in(self, uris, dest_dir, action):
        n = 0
        for u in uris:
            src = Gio.File.new_for_uri(u).get_path()
            if not src or not os.path.lexists(src) or os.path.abspath(src) == os.path.abspath(dest_dir):
                continue
            if os.path.abspath(dest_dir).startswith(os.path.abspath(src) + os.sep):
                continue
            t = unique(dest_dir, os.path.basename(src.rstrip("/")))
            try:
                if action == Gdk.DragAction.COPY:
                    shutil.copytree(src, t, symlinks=True) if os.path.isdir(src) else shutil.copy2(src, t)
                else:
                    shutil.move(src, t)
                n += 1
            except OSError:
                pass
        self.refresh()
        return n

    def _bg_drop(self, _w, ctx, x, y, data, _i, t):
        col = max(0, int((x - MARGIN) // CELL_W)); row = min(self.rows - 1, max(0, int((y - MARGIN) // CELL_H)))
        done = 0
        for u in data.get_uris():
            src = Gio.File.new_for_uri(u).get_path()
            if not src:
                continue
            name = os.path.basename(src.rstrip("/"))
            if os.path.dirname(src.rstrip("/")) == self.dir.rstrip("/"):   # rearrange on the desktop
                taken = {tuple(v) for n, v in self.pos.items() if n != name}
                self.pos[name] = list(self._free_cell(taken, (col, row))); done += 1
                col = col  # next dropped item lands in the next free cell
                row = min(self.rows - 1, row + 1)
            else:
                before = set(os.listdir(self.dir))
                if self.move_in([u], self.dir, ctx.get_selected_action()):
                    new = sorted(set(os.listdir(self.dir)) - before)
                    if new:
                        taken = {tuple(v) for v in self.pos.values()}
                        self.pos[new[0]] = list(self._free_cell(taken, (col, row)))
                    done += 1
                    row = min(self.rows - 1, row + 1)
        self._save(); self.refresh()
        Gtk.drag_finish(ctx, done > 0, False, t)

    # ---- menus
    def _menu(self, entries, ev):
        m = Gtk.Menu()
        for e in entries:
            if e is None:
                m.append(Gtk.SeparatorMenuItem()); continue
            label, cb, *rest = e
            mi = Gtk.MenuItem(label=label)
            mi.set_sensitive(rest[0] if rest else True)
            mi.connect("activate", lambda _m, cb=cb: cb())
            m.append(mi)
        m.show_all()
        m.popup_at_pointer(ev)

    def bg_menu(self, ev, rx, ry):
        col = max(0, int((ev.x - MARGIN) // CELL_W)); row = min(self.rows - 1, max(0, int((ev.y - MARGIN) // CELL_H)))
        at = (col, row)
        self._menu([
            ("New Folder…", lambda: self.create("folder", at)),
            ("New File…", lambda: self.create("txt", at)),
            None,
            ("Paste", self.paste, bool(self.clip)),
            None,
            ("Open Desktop in Files", lambda: self.open_path(self.dir)),
            ("Open Terminal Here", lambda: subprocess.Popen(["lxterminal", f"--working-directory={self.dir}"], start_new_session=True)),
            ("Change Wallpaper…", lambda: subprocess.Popen(["fos-settings"], start_new_session=True)),
            ("Clean Up Icons", self.clean_up),
            ("Refresh", self.refresh),
        ], ev)

    def item_menu(self, ev):
        one = len(self.selected) == 1
        it = self.selected[0]
        self._menu([
            ("Open", lambda: [self.open_path(i.path) for i in self.selected]),
            ("Open in Terminal", lambda: subprocess.Popen(["lxterminal", f"--working-directory={it.path}"], start_new_session=True),
             one and it.is_dir),
            None,
            ("Rename…", lambda: self.rename(it), one),
            ("Cut", lambda: self.copy(True)),
            ("Copy", lambda: self.copy(False)),
            ("Paste Into Folder", lambda: self.paste(it.path), bool(self.clip) and one and it.is_dir),
            None,
            ("Move to Trash", self.trash),
        ], ev)

    def clean_up(self):
        self.pos = {}
        self.refresh()


def main():
    Gtk.init([])
    if not Gdk.Screen.get_default().is_composited():
        return          # no compositor (very low RAM): the plain wallpaper stays
    win = Desktop()
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()

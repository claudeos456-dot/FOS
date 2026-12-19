"""Feather OS Files, GNOME-style (Nautilus-inspired).

A clean, calm, two-pane file manager matching Feather OS Settings:
- Flat libadwaita-like look (light #fafafa / dark #242424, #3584e4 accent, rounded header bars & sidebar rows)
- Drawn purely with GTK 3 and CSS; nothing from GNOME is installed or used.
- Lives in /usr/lib/fos so Python keeps it byte-compiled for instant startup.
"""
import argparse
import datetime
import mimetypes
import os
import shutil
import string
import subprocess
import sys
import threading
import urllib.parse

sys.path.insert(0, "/usr/lib/fos")
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib, Gio, Pango
import fos_common as fc

SIDE_W = 220
ICON_GRID = 56
ICON_LIST = 20
THUMB_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"}

_LIGHT = dict(
    win="#fafafa", side="#ebebeb", card="#ffffff",
    fg="rgba(0,0,0,0.82)", dim="rgba(0,0,0,0.55)",
    line="rgba(0,0,0,0.11)", hover="rgba(0,0,0,0.06)",
    sel="rgba(53,132,228,0.18)", sel_fg="#1c5db0",
    btn="rgba(0,0,0,0.07)", btnh="rgba(0,0,0,0.12)", btna="rgba(0,0,0,0.18)",
    field="rgba(0,0,0,0.06)", accent="#3584e4",
    banner="rgba(53,132,228,0.10)", toast="#2e2e32", toast_fg="#ffffff",
    danger="#e01b24",
)
_DARK = dict(
    win="#242424", side="#2e2e32", card="#303033",
    fg="#f2f2f2", dim="rgba(255,255,255,0.55)",
    line="rgba(255,255,255,0.12)", hover="rgba(255,255,255,0.07)",
    sel="rgba(53,132,228,0.32)", sel_fg="#99c1f1",
    btn="rgba(255,255,255,0.10)", btnh="rgba(255,255,255,0.16)", btna="rgba(255,255,255,0.24)",
    field="rgba(255,255,255,0.09)", accent="#3584e4",
    banner="rgba(53,132,228,0.18)", toast="#1a1a1d", toast_fg="#ffffff",
    danger="#f66151",
)

_CSS = string.Template("""
window#fosfiles { background-color: $win; background-image: none; color: $fg; }
window#fosfiles label { color: $fg; }
window#fosfiles label.dim { color: $dim; }
window#fosfiles image { color: $fg; }
window#fosfiles viewport, window#fosfiles scrolledwindow, window#fosfiles stack {
    background-color: transparent; background-image: none;
}

/* ---- header bars: flat, one per pane (mirrors Settings) */
window#fosfiles headerbar {
    background-image: none; border: none; box-shadow: none; min-height: 46px; padding: 0 6px;
}
window#fosfiles headerbar#ff-head-side {
    background-color: $side; border-right: 1px solid $line; border-top-left-radius: 8px;
}
window#fosfiles headerbar#ff-head-main {
    background-color: $win; border-bottom: 1px solid $line; border-top-right-radius: 8px;
}
window#fosfiles.maximized headerbar#ff-head-side,
window#fosfiles.fullscreen headerbar#ff-head-side { border-top-left-radius: 0; }
window#fosfiles.maximized headerbar#ff-head-main,
window#fosfiles.fullscreen headerbar#ff-head-main { border-top-right-radius: 0; }
window#fosfiles headerbar .title { font-weight: 700; font-size: 14px; color: $fg; }
window#fosfiles headerbar button.titlebutton {
    background-color: transparent; background-image: none; border: none; box-shadow: none;
    border-radius: 99px; min-width: 22px; min-height: 22px; padding: 4px; margin: 0 2px;
}
window#fosfiles headerbar button.titlebutton:hover { background-color: $btn; }
window#fosfiles headerbar button.titlebutton:active { background-color: $btna; }

/* ---- sidebar */
window#fosfiles #ff-side {
    background-color: $side; border-right: 1px solid $line; border-bottom-left-radius: 8px;
}
window#fosfiles.maximized #ff-side,
window#fosfiles.fullscreen #ff-side { border-bottom-left-radius: 0; }
window#fosfiles list#ff-nav { background-color: transparent; padding: 6px 0; }
window#fosfiles list#ff-nav row {
    background-color: transparent; background-image: none;
    border-radius: 8px; margin: 1px 8px; padding: 0;
    transition: background-color 110ms ease-out;
}
window#fosfiles list#ff-nav row:hover { background-color: $hover; }
window#fosfiles list#ff-nav row:selected,
window#fosfiles list#ff-nav row:selected:hover { background-color: $sel; }
window#fosfiles list#ff-nav row:selected label { color: $sel_fg; font-weight: 600; }
window#fosfiles list#ff-nav row:focus { outline: none; }
window#fosfiles .nav-box { padding: 7px 10px; }
window#fosfiles list#ff-nav separator { background-color: $line; min-height: 1px; margin: 5px 14px; }

/* ---- path bar (breadcrumb pill) */
window#fosfiles #ff-pathbox {
    background-color: $field; border-radius: 8px; padding: 2px 4px; min-height: 30px;
}
window#fosfiles #ff-pathbox button.crumb {
    background-color: transparent; background-image: none; border: none; box-shadow: none;
    border-radius: 6px; padding: 3px 8px; min-height: 22px; font-weight: 500;
}
window#fosfiles #ff-pathbox button.crumb:hover { background-color: $btnh; }
window#fosfiles #ff-pathbox button.crumb.current { font-weight: 700; }
window#fosfiles #ff-pathbox label.sep { color: $dim; padding: 0 1px; font-size: 13px; }

/* ---- buttons & inputs */
window#fosfiles button {
    background-image: none; background-color: $btn; color: $fg; border: none; box-shadow: none;
    text-shadow: none; border-radius: 8px; padding: 5px 10px; min-height: 24px; font-weight: 500;
    transition: background-color 110ms ease-out;
}
window#fosfiles button:hover { background-color: $btnh; }
window#fosfiles button:active, window#fosfiles button:checked { background-color: $btna; }
window#fosfiles button:disabled { opacity: 0.42; }
window#fosfiles button.flat { background-color: transparent; }
window#fosfiles button.flat:hover { background-color: $btn; }
window#fosfiles button.flat:checked { background-color: $sel; color: $sel_fg; }
window#fosfiles button.suggested-action { background-color: $accent; color: #ffffff; }
window#fosfiles button.suggested-action:hover { background-color: #4a93ea; }
window#fosfiles button.destructive-action { background-color: $danger; color: #ffffff; }
window#fosfiles button.pill { border-radius: 99px; padding: 5px 16px; }
window#fosfiles entry {
    background-image: none; background-color: $field; color: $fg; border: none; box-shadow: none;
    border-radius: 8px; padding: 5px 10px; min-height: 24px; caret-color: $fg;
}
window#fosfiles entry:focus { box-shadow: 0 0 0 2px rgba(53,132,228,0.55); }
window#fosfiles entry selection { background-color: $accent; color: #ffffff; }

/* ---- search bar */
window#fosfiles searchbar,
window#fosfiles searchbar > revealer > box {
    background-color: $win; background-image: none; border: none; box-shadow: none;
}
window#fosfiles searchbar > revealer > box {
    border-bottom: 1px solid $line; padding: 6px 12px;
}

/* ---- banner (Trash / Info) */
window#fosfiles #ff-banner {
    background-color: $banner; border-bottom: 1px solid $line; padding: 8px 14px;
}

/* ---- icon grid & list views */
window#fosfiles iconview {
    background-color: $win; color: $fg; padding: 10px;
}
window#fosfiles iconview:selected {
    background-color: $sel; color: $sel_fg; border-radius: 10px;
}
window#fosfiles treeview {
    background-color: $win; color: $fg;
}
window#fosfiles treeview:selected {
    background-color: $sel; color: $sel_fg;
}
window#fosfiles treeview header button {
    background-color: $win; border-radius: 0; border-bottom: 1px solid $line;
    padding: 6px 10px; font-size: 12px; font-weight: 600; color: $dim;
}

/* ---- status bar */
window#fosfiles #ff-status {
    background-color: $win; border-top: 1px solid $line; padding: 4px 12px;
    border-bottom-right-radius: 8px;
}
window#fosfiles #ff-status label { font-size: 12px; color: $dim; }

/* ---- toast notification */
window#fosfiles .toast {
    background-color: $toast; color: $toast_fg; border-radius: 99px;
    padding: 7px 16px; box-shadow: 0 4px 14px rgba(0,0,0,0.28);
}
window#fosfiles .toast label { color: $toast_fg; font-size: 13px; font-weight: 500; }
window#fosfiles .toast button {
    background-color: rgba(255,255,255,0.16); color: #ffffff; border-radius: 99px;
    padding: 2px 10px; min-height: 20px; font-size: 12px; font-weight: 600;
}
window#fosfiles .toast button:hover { background-color: rgba(255,255,255,0.26); }

/* ---- drag-and-drop highlight */
window#fosfiles .drop-target {
    background-color: $sel;
    box-shadow: inset 0 0 0 2px $accent;
    border-radius: 8px;
}

/* ---- empty state */
window#fosfiles label.empty-title { font-size: 18px; font-weight: 700; color: $dim; }
window#fosfiles label.empty-sub { font-size: 13px; color: $dim; }
""")


def files_css(dark):
    return _CSS.substitute(_DARK if dark else _LIGHT).encode()


# --------------------------------------------------------------------------------------------- helpers
def human_size(n):
    if n is None:
        return ""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0


def human_time(ts):
    if not ts:
        return ""
    dt = datetime.datetime.fromtimestamp(ts)
    today = datetime.date.today()
    if dt.date() == today:
        return dt.strftime("Today, %H:%M")
    if dt.date() == today - datetime.timedelta(days=1):
        return dt.strftime("Yesterday, %H:%M")
    if dt.year == today.year:
        return dt.strftime("%b %d, %H:%M")
    return dt.strftime("%b %d, %Y")


def guess_type(name, is_dir):
    if is_dir:
        return "Folder"
    mt, _ = mimetypes.guess_type(name)
    if not mt:
        ext = os.path.splitext(name)[1].lstrip(".").upper()
        return f"{ext} file" if ext else "File"
    main, sub = mt.split("/", 1)
    if main == "image":
        return f"{sub.upper()} image"
    if main == "video":
        return f"{sub.upper()} video"
    if main == "audio":
        return f"{sub.upper()} audio"
    if mt == "application/pdf":
        return "PDF document"
    if "zip" in sub or "tar" in sub or "compressed" in sub or "gzip" in sub or "xz" in sub:
        return "Archive"
    if main == "text":
        return "Text document"
    return sub.replace("x-", "").replace("-", " ").title()


def icon_name_for(name, is_dir):
    if is_dir:
        low = name.lower()
        return {
            "desktop": "user-desktop",
            "documents": "folder-documents",
            "downloads": "folder-download",
            "music": "folder-music",
            "pictures": "folder-pictures",
            "videos": "folder-videos",
        }.get(low, "folder")
    ext = os.path.splitext(name)[1].lower()
    if ext in THUMB_EXTS:
        return "image-x-generic"
    if ext in {".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v", ".flv"}:
        return "video-x-generic"
    if ext in {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".opus", ".aac"}:
        return "audio-x-generic"
    if ext in {".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar"}:
        return "package-x-generic"
    if ext == ".pdf":
        return "application-pdf"
    if ext in {".html", ".htm"}:
        return "text-html"
    if ext in {".py", ".sh", ".js", ".ts", ".c", ".cpp", ".h", ".rs", ".go", ".json", ".xml", ".css", ".yml", ".yaml"}:
        return "text-x-script"
    if ext in {".txt", ".md", ".log", ".ini", ".conf", ".csv"}:
        return "text-x-generic"
    return "text-x-generic"


def trash_dirs():
    base = os.path.join(os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")), "Trash")
    files = os.path.join(base, "files")
    info = os.path.join(base, "info")
    os.makedirs(files, exist_ok=True)
    os.makedirs(info, exist_ok=True)
    return files, info


def unique_dest(dest_dir, name):
    target = os.path.join(dest_dir, name)
    if not os.path.lexists(target):
        return target
    stem, ext = os.path.splitext(name)
    i = 2
    while True:
        cand = os.path.join(dest_dir, f"{stem} ({i}){ext}")
        if not os.path.lexists(cand):
            return cand
        i += 1


def move_to_trash(path):
    """Move a path to the freedesktop Trash. Returns (trash_file, trash_info) or raises."""
    files_dir, info_dir = trash_dirs()
    name = os.path.basename(path.rstrip("/"))
    dest = unique_dest(files_dir, name)
    tname = os.path.basename(dest)
    shutil.move(path, dest)
    info_path = os.path.join(info_dir, tname + ".trashinfo")
    ts = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    quoted = urllib.parse.quote(os.path.abspath(path), safe="/")
    with open(info_path, "w") as f:
        f.write(f"[Trash Info]\nPath={quoted}\nDeletionDate={ts}\n")
    return dest, info_path


def restore_from_trash(trash_path):
    """Restore an item from Trash using its .trashinfo file."""
    files_dir, info_dir = trash_dirs()
    tname = os.path.basename(trash_path)
    info_path = os.path.join(info_dir, tname + ".trashinfo")
    orig = None
    if os.path.isfile(info_path):
        try:
            with open(info_path) as f:
                for line in f:
                    if line.startswith("Path="):
                        orig = urllib.parse.unquote(line[5:].strip())
                        break
        except OSError:
            pass
    if not orig:
        orig = os.path.join(os.path.expanduser("~"), tname)
    parent = os.path.dirname(orig)
    os.makedirs(parent, exist_ok=True)
    dest = unique_dest(parent, os.path.basename(orig))
    shutil.move(trash_path, dest)
    try:
        if os.path.exists(info_path):
            os.remove(info_path)
    except OSError:
        pass
    return dest


def detected_drives():
    """Return list of (label, path) for removable/external mounted drives."""
    user = os.environ.get("USER", "")
    roots = [f"/media/{user}", f"/run/media/{user}", "/media", "/mnt"]
    seen = set()
    drives = []
    for root in roots:
        if not os.path.isdir(root):
            continue
        try:
            for entry in sorted(os.scandir(root), key=lambda e: e.name.lower()):
                if not entry.is_dir():
                    continue
                if root == "/media" and entry.name == user:
                    continue
                real = os.path.realpath(entry.path)
                if real in seen:
                    continue
                seen.add(real)
                drives.append((entry.name, entry.path))
        except OSError:
            continue
    return drives


def free_space_text(path):
    try:
        usage = shutil.disk_usage(path)
        return f"{human_size(usage.free)} free"
    except OSError:
        return ""


def recent_files(limit=60):
    """Collect recently modified non-hidden files inside Home (shallow & fast)."""
    home = os.path.expanduser("~")
    targets = [home] + [os.path.join(home, d) for d in ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music")]
    found = []
    seen = set()
    for base in targets:
        if not os.path.isdir(base):
            continue
        try:
            with os.scandir(base) as it:
                for entry in it:
                    if entry.name.startswith("."):
                        continue
                    try:
                        if entry.is_file(follow_symlinks=False):
                            if entry.path in seen:
                                continue
                            seen.add(entry.path)
                            st = entry.stat(follow_symlinks=False)
                            found.append((entry.name, entry.path, False, st.st_size, st.st_mtime))
                    except OSError:
                        continue
        except OSError:
            continue
    found.sort(key=lambda x: x[4], reverse=True)
    return found[:limit]


# --------------------------------------------------------------------------------------------- main window
class FilesWindow(Gtk.Window):
    def __init__(self, start_path=None):
        super().__init__(title="Files")
        self.set_name("fosfiles")
        self.set_wmclass("fos-files", "FosFiles")
        self.set_default_size(980, 640)
        self.set_size_request(680, 440)
        try:
            self.set_icon_name("fos-files")
        except Exception:
            pass

        self.home = os.path.expanduser("~")
        self.trash_files, self.trash_info = trash_dirs()
        self.current_path = start_path if (start_path and os.path.isdir(start_path)) else self.home
        self.mode = "dir"  # "dir", "recent", "trash"
        self.history = []
        self.hist_idx = -1
        self.show_hidden = False
        self.view_mode = "grid"  # "grid" or "list"
        self.sort_key = "name"   # "name", "mtime", "size", "type"
        self.sort_rev = False
        self.clipboard = []      # list of file paths
        self.clipboard_cut = False
        self.search_text = ""
        self._icon_cache = {}
        self._thumb_cache = {}
        self._load_gen = 0
        self._last_trashed = []  # [(trash_path, trash_info), ...] for one-click Undo
        self._toast_timer = None
        self._suppress_nav = False

        self.theme = Gtk.IconTheme.get_default()
        self._css_prov = Gtk.CssProvider()
        self._apply_palette()

        self._build_ui()
        self.connect("key-press-event", self._on_key)
        self.connect("window-state-event", self._on_win_state)

        self._nav_to(self.current_path, push=True)

    def _apply_palette(self):
        dark = fc.load_prefs().get("theme") == "dark"
        self._css_prov.load_from_data(files_css(dark))
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), self._css_prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    def _on_win_state(self, _w, ev):
        ctx = self.get_style_context()
        if ev.new_window_state & Gdk.WindowState.MAXIMIZED:
            ctx.add_class("maximized")
        else:
            ctx.remove_class("maximized")
        if ev.new_window_state & Gdk.WindowState.FULLSCREEN:
            ctx.add_class("fullscreen")
        else:
            ctx.remove_class("fullscreen")

    # ------------------------------------------------------------------ UI construction
    def _build_ui(self):
        # Split header bar (mirrors fos-settings)
        titlebox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.head_side = Gtk.HeaderBar(show_close_button=False)
        self.head_side.set_name("ff-head-side")
        self.head_side.set_size_request(SIDE_W, -1)
        self.head_side.set_title("Files")

        self.search_btn = Gtk.ToggleButton()
        self.search_btn.get_style_context().add_class("flat")
        self.search_btn.set_tooltip_text("Search (Ctrl+F)")
        self.search_btn.add(Gtk.Image.new_from_icon_name("edit-find-symbolic", Gtk.IconSize.BUTTON))
        self.search_btn.connect("toggled", self._on_search_toggled)
        self.head_side.pack_end(self.search_btn)

        self.head_main = Gtk.HeaderBar(show_close_button=True)
        self.head_main.set_name("ff-head-main")
        self.head_main.set_decoration_layout(":minimize,maximize,close")

        # Navigation buttons
        nav_box = Gtk.Box(spacing=2)
        self.btn_back = Gtk.Button.new_from_icon_name("go-previous-symbolic", Gtk.IconSize.BUTTON)
        self.btn_back.get_style_context().add_class("flat")
        self.btn_back.set_tooltip_text("Back (Alt+Left)")
        self.btn_back.connect("clicked", lambda *_: self._go_back())

        self.btn_fwd = Gtk.Button.new_from_icon_name("go-next-symbolic", Gtk.IconSize.BUTTON)
        self.btn_fwd.get_style_context().add_class("flat")
        self.btn_fwd.set_tooltip_text("Forward (Alt+Right)")
        self.btn_fwd.connect("clicked", lambda *_: self._go_fwd())
        nav_box.pack_start(self.btn_back, False, False, 0)
        nav_box.pack_start(self.btn_fwd, False, False, 0)
        self.head_main.pack_start(nav_box)

        # Center stack: clickable breadcrumb path bar vs editable location entry
        self.path_stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=120)
        self.path_stack.set_hexpand(True)

        self.crumb_box = Gtk.Box(spacing=0)
        self.crumb_box.set_name("ff-pathbox")
        self.path_stack.add_named(self.crumb_box, "crumbs")

        self.path_entry = Gtk.Entry()
        self.path_entry.set_placeholder_text("Enter a folder path…")
        self.path_entry.connect("activate", self._on_path_activate)
        self.path_entry.connect("key-press-event", self._on_path_key)
        self.path_stack.add_named(self.path_entry, "entry")

        self.head_main.set_custom_title(self.path_stack)

        # Right toolbar controls: New Folder, View Toggle, Menu
        self.btn_newfolder = Gtk.Button.new_from_icon_name("folder-new-symbolic", Gtk.IconSize.BUTTON)
        self.btn_newfolder.get_style_context().add_class("flat")
        self.btn_newfolder.set_tooltip_text("New Folder (Ctrl+Shift+N)")
        self.btn_newfolder.connect("clicked", lambda *_: self._prompt_new_folder())

        self.btn_view = Gtk.Button.new_from_icon_name("view-list-symbolic", Gtk.IconSize.BUTTON)
        self.btn_view.get_style_context().add_class("flat")
        self.btn_view.set_tooltip_text("Toggle Grid / List view (Ctrl+1 / Ctrl+2)")
        self.btn_view.connect("clicked", lambda *_: self._toggle_view())

        self.btn_menu = Gtk.MenuButton()
        self.btn_menu.get_style_context().add_class("flat")
        self.btn_menu.set_tooltip_text("View & Sort Options")
        self.btn_menu.add(Gtk.Image.new_from_icon_name("open-menu-symbolic", Gtk.IconSize.BUTTON))
        self.btn_menu.set_popover(self._build_options_popover())

        self.head_main.pack_end(self.btn_menu)
        self.head_main.pack_end(self.btn_view)
        self.head_main.pack_end(self.btn_newfolder)

        titlebox.pack_start(self.head_side, False, False, 0)
        titlebox.pack_start(self.head_main, True, True, 0)
        self.set_titlebar(titlebox)

        # Body: sidebar + main pane
        outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.add(outer)

        # Sidebar
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        side.set_name("ff-side")
        side.set_size_request(SIDE_W, -1)

        side_sc = Gtk.ScrolledWindow()
        side_sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.nav_list = Gtk.ListBox()
        self.nav_list.set_name("ff-nav")
        self.nav_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.nav_list.connect("row-selected", self._on_nav_selected)
        self.nav_list.connect("button-press-event", self._on_nav_button)
        side_sc.add(self.nav_list)
        side.pack_start(side_sc, True, True, 0)
        outer.pack_start(side, False, False, 0)

        self._populate_sidebar()

        # Main pane
        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.pack_start(main, True, True, 0)

        # Search bar
        self.search_bar = Gtk.SearchBar()
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Search files in this folder…")
        self.search_entry.set_width_chars(34)
        self.search_entry.connect("search-changed", self._on_search_changed)
        self.search_entry.connect("stop-search", lambda *_: self.search_btn.set_active(False))
        self.search_bar.add(self.search_entry)
        self.search_bar.connect_entry(self.search_entry)
        main.pack_start(self.search_bar, False, False, 0)

        # Contextual banner (e.g., Trash -> Empty Trash)
        self.banner = Gtk.Box(spacing=10)
        self.banner.set_name("ff-banner")
        self.banner_lbl = Gtk.Label(xalign=0)
        self.banner_btn = Gtk.Button(label="Empty Trash")
        self.banner_btn.get_style_context().add_class("destructive-action")
        self.banner_btn.get_style_context().add_class("pill")
        self.banner_btn.connect("clicked", lambda *_: self._empty_trash())
        self.banner.pack_start(self.banner_lbl, True, True, 0)
        self.banner.pack_end(self.banner_btn, False, False, 0)
        self.banner.set_no_show_all(True)
        main.pack_start(self.banner, False, False, 0)

        # Overlay for view + toast
        overlay = Gtk.Overlay()
        main.pack_start(overlay, True, True, 0)

        # Shared model: (name, full_path, is_dir, size_bytes, size_str, mtime, mtime_str, type_str, pixbuf)
        self.store = Gtk.ListStore(str, str, bool, object, str, float, str, str, GdkPixbuf.Pixbuf)

        self.view_stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=90)

        # Grid View (Nautilus-style)
        self.icon_view = Gtk.IconView(model=self.store)
        self.icon_view.set_pixbuf_column(8)
        self.icon_view.set_text_column(0)
        self.icon_view.set_item_width(116)
        self.icon_view.set_column_spacing(10)
        self.icon_view.set_row_spacing(10)
        self.icon_view.set_margin(12)
        self.icon_view.set_selection_mode(Gtk.SelectionMode.MULTIPLE)
        self.icon_view.connect("item-activated", self._on_icon_activated)
        self.icon_view.connect("button-press-event", self._on_view_button)
        self._enable_view_dnd(self.icon_view)
        sc_grid = Gtk.ScrolledWindow()
        sc_grid.add(self.icon_view)
        self.view_stack.add_named(sc_grid, "grid")

        # List View
        self.tree_view = Gtk.TreeView(model=self.store)
        self.tree_view.set_headers_visible(True)
        self.tree_view.set_rubber_banding(True)
        self.tree_view.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        self.tree_view.connect("row-activated", self._on_row_activated)
        self.tree_view.connect("button-press-event", self._on_view_button)
        self._enable_view_dnd(self.tree_view)

        col_name = Gtk.TreeViewColumn("Name")
        col_name.set_expand(True)
        col_name.set_resizable(True)
        col_name.set_clickable(True)
        col_name.connect("clicked", lambda *_: self._set_sort("name"))
        r_pix = Gtk.CellRendererPixbuf()
        r_pix.set_padding(4, 3)
        r_txt = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.END)
        r_txt.set_padding(4, 4)
        col_name.pack_start(r_pix, False)
        col_name.pack_start(r_txt, True)
        col_name.add_attribute(r_pix, "pixbuf", 8)
        col_name.add_attribute(r_txt, "text", 0)
        self.tree_view.append_column(col_name)

        for title, col_id, key, width, xalign in (
            ("Size", 4, "size", 96, 1.0),
            ("Modified", 6, "mtime", 150, 0.0),
            ("Type", 7, "type", 130, 0.0),
        ):
            col = Gtk.TreeViewColumn(title)
            col.set_min_width(width)
            col.set_clickable(True)
            col.connect("clicked", lambda _c, k=key: self._set_sort(k))
            r = Gtk.CellRendererText(xalign=xalign, ellipsize=Pango.EllipsizeMode.END)
            r.set_padding(6, 4)
            col.pack_start(r, True)
            col.add_attribute(r, "text", col_id)
            self.tree_view.append_column(col)

        sc_list = Gtk.ScrolledWindow()
        sc_list.add(self.tree_view)
        self.view_stack.add_named(sc_list, "list")

        # Empty state page
        empty_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        self.empty_icon = Gtk.Image.new_from_icon_name("folder-symbolic", Gtk.IconSize.DIALOG)
        self.empty_icon.set_pixel_size(64)
        self.empty_icon.set_opacity(0.35)
        self.empty_title = Gtk.Label(label="Folder is Empty")
        self.empty_title.get_style_context().add_class("empty-title")
        self.empty_sub = Gtk.Label(label="Press Ctrl+Shift+N to create a new folder.")
        self.empty_sub.get_style_context().add_class("empty-sub")
        empty_box.pack_start(self.empty_icon, False, False, 0)
        empty_box.pack_start(self.empty_title, False, False, 0)
        empty_box.pack_start(self.empty_sub, False, False, 0)
        self.view_stack.add_named(empty_box, "empty")

        overlay.add(self.view_stack)

        # Toast pill overlay
        self.toast_box = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER, valign=Gtk.Align.END, margin_bottom=16)
        self.toast_box.get_style_context().add_class("toast")
        self.toast_lbl = Gtk.Label()
        self.toast_undo_btn = Gtk.Button(label="Undo")
        self.toast_undo_btn.connect("clicked", lambda *_: self._undo_trash())
        self.toast_undo_btn.set_no_show_all(True)
        self.toast_box.pack_start(self.toast_lbl, False, False, 0)
        self.toast_box.pack_start(self.toast_undo_btn, False, False, 0)
        self.toast_box.set_no_show_all(True)
        overlay.add_overlay(self.toast_box)

        # Bottom status bar
        status = Gtk.Box(spacing=12)
        status.set_name("ff-status")
        self.lbl_count = Gtk.Label(xalign=0)
        self.lbl_free = Gtk.Label(xalign=1)
        status.pack_start(self.lbl_count, True, True, 0)
        status.pack_end(self.lbl_free, False, False, 0)
        main.pack_start(status, False, False, 0)

    def _build_options_popover(self):
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin=8)

        def add_btn(label, cb):
            b = Gtk.ModelButton(text=label)
            b.connect("clicked", lambda *_: (pop.popdown(), cb()))
            box.pack_start(b, False, False, 0)
            return b

        self.chk_hidden = Gtk.CheckButton(label="Show Hidden Files (Ctrl+H)", margin_start=6, margin_end=6, margin_top=2, margin_bottom=2)
        self.chk_hidden.set_active(self.show_hidden)
        self.chk_hidden.connect("toggled", self._on_hidden_toggled)
        box.pack_start(self.chk_hidden, False, False, 0)

        box.pack_start(Gtk.Separator(), False, False, 4)

        lbl_sort = Gtk.Label(label="Sort by", xalign=0, margin_start=8, margin_bottom=2)
        lbl_sort.get_style_context().add_class("dim")
        box.pack_start(lbl_sort, False, False, 0)

        add_btn("Name", lambda: self._set_sort("name"))
        add_btn("Last Modified", lambda: self._set_sort("mtime"))
        add_btn("Size", lambda: self._set_sort("size"))
        add_btn("Type", lambda: self._set_sort("type"))

        box.pack_start(Gtk.Separator(), False, False, 4)
        add_btn("Enter Location… (Ctrl+L)", self._start_path_edit)
        add_btn("Open Terminal Here", lambda: self._open_terminal(self.current_path))
        add_btn("Refresh (F5)", self.refresh)

        box.show_all()
        pop.add(box)
        return pop

    def _populate_sidebar(self):
        for child in self.nav_list.get_children():
            self.nav_list.remove(child)

        def add_row(label, icon_name, target, kind="dir"):
            row = Gtk.ListBoxRow()
            row.target = target
            row.kind = kind
            box = Gtk.Box(spacing=10)
            box.get_style_context().add_class("nav-box")
            img = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.MENU)
            lbl = Gtk.Label(label=label, xalign=0, ellipsize=Pango.EllipsizeMode.END)
            box.pack_start(img, False, False, 0)
            box.pack_start(lbl, True, True, 0)
            row.add(box)
            if kind in ("dir", "trash"):
                self._enable_widget_drop(row, target, is_trash=(kind == "trash"))
            self.nav_list.add(row)

        def add_sep():
            row = Gtk.ListBoxRow(selectable=False, activatable=False)
            row.add(Gtk.Separator())
            self.nav_list.add(row)

        add_row("Recent", "document-open-recent-symbolic", "recent", "recent")
        add_row("Home", "user-home-symbolic", self.home)
        for name, icon in (
            ("Desktop", "user-desktop-symbolic"),
            ("Documents", "folder-documents-symbolic"),
            ("Downloads", "folder-download-symbolic"),
            ("Music", "folder-music-symbolic"),
            ("Pictures", "folder-pictures-symbolic"),
            ("Videos", "folder-videos-symbolic"),
        ):
            p = os.path.join(self.home, name)
            if os.path.isdir(p):
                add_row(name, icon, p)

        add_sep()
        add_row("Trash", "user-trash-symbolic", self.trash_files, "trash")

        add_sep()
        add_row("File System", "drive-harddisk-symbolic", "/")
        for label, path in detected_drives():
            add_row(label, "drive-removable-media-symbolic", path)

        self.nav_list.show_all()

    def _sync_sidebar_selection(self):
        self._suppress_nav = True
        try:
            target = "recent" if self.mode == "recent" else (self.trash_files if self.mode == "trash" else os.path.abspath(self.current_path))
            matched = False
            for row in self.nav_list.get_children():
                if getattr(row, "target", None) == target:
                    self.nav_list.select_row(row)
                    matched = True
                    break
            if not matched:
                self.nav_list.unselect_all()
        finally:
            self._suppress_nav = False

    def _on_nav_selected(self, _lb, row):
        if self._suppress_nav or row is None:
            return
        kind = getattr(row, "kind", None)
        target = getattr(row, "target", None)
        if not target:
            return
        if kind == "recent":
            self._nav_to("recent", mode="recent", push=True)
        elif kind == "trash":
            self._nav_to(self.trash_files, mode="trash", push=True)
        else:
            self._nav_to(target, mode="dir", push=True)

    # ------------------------------------------------------------------ navigation & breadcrumbs
    def _nav_to(self, target, mode="dir", push=True):
        if mode == "dir":
            target = os.path.abspath(os.path.expanduser(target))
            if not os.path.isdir(target):
                self._show_toast(f"Folder not found: {target}")
                return
            self.current_path = target
        elif mode == "trash":
            self.current_path = self.trash_files
        self.mode = mode

        if push:
            key = (mode, self.current_path if mode != "recent" else "recent")
            if self.hist_idx < len(self.history) - 1:
                self.history = self.history[:self.hist_idx + 1]
            if not self.history or self.history[-1] != key:
                self.history.append(key)
                self.hist_idx = len(self.history) - 1

        self.btn_back.set_sensitive(self.hist_idx > 0)
        self.btn_fwd.set_sensitive(self.hist_idx < len(self.history) - 1)
        self.btn_newfolder.set_sensitive(mode == "dir")
        self.path_stack.set_visible_child_name("crumbs")
        self._update_breadcrumbs()
        self._sync_sidebar_selection()
        self.refresh()

    def _go_back(self):
        if self.hist_idx > 0:
            self.hist_idx -= 1
            mode, path = self.history[self.hist_idx]
            self._nav_to(path, mode=mode, push=False)

    def _go_fwd(self):
        if self.hist_idx < len(self.history) - 1:
            self.hist_idx += 1
            mode, path = self.history[self.hist_idx]
            self._nav_to(path, mode=mode, push=False)

    def _go_up(self):
        if self.mode != "dir":
            return
        parent = os.path.dirname(self.current_path.rstrip("/")) or "/"
        if parent != self.current_path:
            self._nav_to(parent, mode="dir", push=True)

    def _update_breadcrumbs(self):
        for child in self.crumb_box.get_children():
            self.crumb_box.remove(child)

        def add_crumb(label, path, is_last=False, clickable=True):
            btn = Gtk.Button(label=label)
            btn.get_style_context().add_class("crumb")
            if is_last:
                btn.get_style_context().add_class("current")
            if clickable and path:
                btn.connect("clicked", lambda *_, p=path: self._nav_to(p, mode="dir", push=True))
                self._enable_widget_drop(btn, path, is_trash=False)
            else:
                btn.set_sensitive(True)
            self.crumb_box.pack_start(btn, False, False, 0)
            if not is_last:
                sep = Gtk.Label(label="/")
                sep.get_style_context().add_class("sep")
                self.crumb_box.pack_start(sep, False, False, 0)

        if self.mode == "recent":
            add_crumb("Recent", None, is_last=True, clickable=False)
            self.set_title("Recent — Files")
        elif self.mode == "trash":
            add_crumb("Trash", None, is_last=True, clickable=False)
            self.set_title("Trash — Files")
        else:
            p = self.current_path
            if p == self.home:
                parts = [("Home", self.home)]
            elif p.startswith(self.home + "/"):
                rel = p[len(self.home) + 1:].split("/")
                parts = [("Home", self.home)]
                acc = self.home
                for seg in rel:
                    acc = os.path.join(acc, seg)
                    parts.append((seg, acc))
            elif p == "/":
                parts = [("/", "/")]
            else:
                segs = [s for s in p.split("/") if s]
                parts = [("/", "/")]
                acc = ""
                for seg in segs:
                    acc = acc + "/" + seg
                    parts.append((seg, acc))
            for i, (lbl, target) in enumerate(parts):
                add_crumb(lbl, target, is_last=(i == len(parts) - 1))
            self.set_title(f"{parts[-1][0]} — Files")

        self.crumb_box.show_all()

    def _start_path_edit(self):
        if self.mode == "dir":
            self.path_entry.set_text(self.current_path)
        else:
            self.path_entry.set_text(self.home)
        self.path_stack.set_visible_child_name("entry")
        self.path_entry.grab_focus()
        self.path_entry.select_region(0, -1)

    def _on_path_activate(self, entry):
        target = entry.get_text().strip()
        if target:
            self._nav_to(target, mode="dir", push=True)
        self.path_stack.set_visible_child_name("crumbs")

    def _on_path_key(self, _entry, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.path_stack.set_visible_child_name("crumbs")
            return True
        return False

    # ------------------------------------------------------------------ icons & thumbnails
    def _get_icon(self, name, is_dir, size):
        key = (icon_name_for(name, is_dir), size)
        pb = self._icon_cache.get(key)
        if pb is not None:
            return pb
        try:
            pb = self.theme.load_icon(key[0], size, Gtk.IconLookupFlags.FORCE_SIZE)
        except GLib.Error:
            try:
                pb = self.theme.load_icon("folder" if is_dir else "text-x-generic", size, Gtk.IconLookupFlags.FORCE_SIZE)
            except GLib.Error:
                pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, size, size)
                pb.fill(0x00000000)
        self._icon_cache[key] = pb
        return pb

    def _load_thumbs_async(self, gen, candidates, size):
        def worker():
            for path, row_idx in candidates:
                if gen != self._load_gen:
                    return
                cached = self._thumb_cache.get((path, size))
                if cached is not None:
                    pb = cached
                else:
                    try:
                        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, size, size, True)
                        if len(self._thumb_cache) > 250:
                            self._thumb_cache.clear()
                        self._thumb_cache[(path, size)] = pb
                    except GLib.Error:
                        continue
                def apply_pb(p=pb, idx=row_idx):
                    if gen != self._load_gen:
                        return False
                    try:
                        it = self.store.iter_nth_child(None, idx)
                        if it is not None and self.store.get_value(it, 1) == path:
                            self.store.set_value(it, 8, p)
                    except Exception:
                        pass
                    return False
                GLib.idle_add(apply_pb)

        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------------ directory loading
    def refresh(self):
        self._load_gen += 1
        gen = self._load_gen
        entries = []

        if self.mode == "recent":
            entries = recent_files()
        else:
            try:
                with os.scandir(self.current_path) as it:
                    for e in it:
                        if not self.show_hidden and e.name.startswith("."):
                            continue
                        try:
                            is_dir = e.is_dir(follow_symlinks=True)
                            st = e.stat(follow_symlinks=True)
                            entries.append((e.name, e.path, is_dir, st.st_size, st.st_mtime))
                        except OSError:
                            continue
            except PermissionError:
                self._show_toast("Permission denied for this folder.")
            except OSError as err:
                self._show_toast(f"Could not open folder: {err}")

        # Search filter
        q = self.search_text.strip().lower()
        if q:
            entries = [e for e in entries if q in e[0].lower()]

        # Sort: folders first, then selected sort key
        def sort_val(e):
            name, _path, is_dir, size, mtime = e
            if self.sort_key == "size":
                return (0 if is_dir else 1, size)
            if self.sort_key == "mtime":
                return (0 if is_dir else 1, mtime)
            if self.sort_key == "type":
                return (0 if is_dir else 1, guess_type(name, is_dir).lower(), name.lower())
            return (0 if is_dir else 1, name.lower())

        entries.sort(key=sort_val, reverse=self.sort_rev)
        if self.sort_rev:
            # Keep folders above files even when reversing secondary sort
            dirs = [e for e in entries if e[2]]
            files = [e for e in entries if not e[2]]
            entries = dirs + files

        self.store.clear()
        size = ICON_GRID if self.view_mode == "grid" else ICON_LIST
        thumb_jobs = []
        for idx, (name, path, is_dir, fsize, mtime) in enumerate(entries):
            pb = self._get_icon(name, is_dir, size)
            if not is_dir and os.path.splitext(name)[1].lower() in THUMB_EXTS and fsize < 25 * 1024 * 1024:
                cached = self._thumb_cache.get((path, size))
                if cached is not None:
                    pb = cached
                else:
                    thumb_jobs.append((path, idx))
            self.store.append([
                name, path, is_dir,
                0 if is_dir else fsize,
                "" if is_dir else human_size(fsize),
                float(mtime),
                human_time(mtime),
                guess_type(name, is_dir),
                pb,
            ])

        if thumb_jobs:
            self._load_thumbs_async(gen, thumb_jobs, size)

        # Update Trash banner
        if self.mode == "trash":
            self.banner_lbl.set_text(
                "Items in Trash can be restored or permanently deleted."
                if entries else "Trash is empty."
            )
            self.banner_btn.set_sensitive(bool(entries))
            self.banner.show_all()
        else:
            self.banner.hide()

        # Empty state vs view
        if not entries:
            if q:
                self.empty_icon.set_from_icon_name("edit-find-symbolic", Gtk.IconSize.DIALOG)
                self.empty_title.set_text("No Matching Files")
                self.empty_sub.set_text(f"Nothing matches “{self.search_text}”.")
            elif self.mode == "trash":
                self.empty_icon.set_from_icon_name("user-trash-symbolic", Gtk.IconSize.DIALOG)
                self.empty_title.set_text("Trash is Empty")
                self.empty_sub.set_text("Deleted files appear here before permanent removal.")
            else:
                self.empty_icon.set_from_icon_name("folder-symbolic", Gtk.IconSize.DIALOG)
                self.empty_title.set_text("Folder is Empty")
                self.empty_sub.set_text("Press Ctrl+Shift+N to create a new folder.")
            self.view_stack.set_visible_child_name("empty")
        else:
            self.view_stack.set_visible_child_name(self.view_mode)

        n = len(entries)
        self.lbl_count.set_text("1 item" if n == 1 else f"{n} items")
        self.lbl_free.set_text(free_space_text(self.home if self.mode == "recent" else self.current_path))

    # ------------------------------------------------------------------ view, sort, search
    def _toggle_view(self):
        self._set_view("list" if self.view_mode == "grid" else "grid")

    def _set_view(self, mode):
        if mode == self.view_mode:
            return
        self.view_mode = mode
        icon = "view-grid-symbolic" if mode == "list" else "view-list-symbolic"
        self.btn_view.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
        self.refresh()

    def _set_sort(self, key):
        if self.sort_key == key:
            self.sort_rev = not self.sort_rev
        else:
            self.sort_key = key
            self.sort_rev = (key == "mtime")
        self.refresh()

    def _on_hidden_toggled(self, chk):
        self.show_hidden = chk.get_active()
        self.refresh()

    def _on_search_toggled(self, btn):
        active = btn.get_active()
        self.search_bar.set_search_mode(active)
        if active:
            self.search_entry.grab_focus()
        else:
            self.search_entry.set_text("")
            self.search_text = ""
            self.refresh()

    def _on_search_changed(self, entry):
        self.search_text = entry.get_text()
        self.refresh()

    # ------------------------------------------------------------------ selection & activation
    def _selected_rows(self):
        if self.view_mode == "grid":
            paths = self.icon_view.get_selected_items()
            return [(self.store[p][0], self.store[p][1], self.store[p][2]) for p in paths]
        _model, paths = self.tree_view.get_selection().get_selected_rows()
        return [(self.store[p][0], self.store[p][1], self.store[p][2]) for p in paths]

    def _select_all(self):
        if self.view_mode == "grid":
            self.icon_view.select_all()
        else:
            self.tree_view.get_selection().select_all()

    def _on_icon_activated(self, _iv, tree_path):
        row = self.store[tree_path]
        self._open_item(row[1], row[2])

    def _on_row_activated(self, _tv, tree_path, _col):
        row = self.store[tree_path]
        self._open_item(row[1], row[2])

    def _open_item(self, path, is_dir):
        if self.mode == "trash":
            return
        if is_dir:
            self._nav_to(path, mode="dir", push=True)
        else:
            try:
                subprocess.Popen(["xdg-open", path], start_new_session=True)
            except OSError as err:
                self._show_toast(f"Could not open file: {err}")

    def _open_terminal(self, path):
        if not os.path.isdir(path):
            path = self.home
        try:
            subprocess.Popen(["lxterminal", f"--working-directory={path}"], start_new_session=True)
        except OSError:
            subprocess.Popen(["x-terminal-emulator"], cwd=path, start_new_session=True)

    # ------------------------------------------------------------------ context menu
    def _on_view_button(self, widget, ev):
        if ev.button != 3:
            return False
        if self.view_mode == "grid":
            tp = self.icon_view.get_path_at_pos(int(ev.x), int(ev.y))
            if tp is not None and not self.icon_view.path_is_selected(tp):
                self.icon_view.unselect_all()
                self.icon_view.select_path(tp)
        else:
            hit = self.tree_view.get_path_at_pos(int(ev.x), int(ev.y))
            if hit is not None:
                tp = hit[0]
                sel = self.tree_view.get_selection()
                if not sel.path_is_selected(tp):
                    sel.unselect_all()
                    sel.select_path(tp)

        selected = self._selected_rows()
        menu = Gtk.Menu()

        def item(label, cb, sensitive=True):
            mi = Gtk.MenuItem(label=label)
            mi.set_sensitive(sensitive)
            mi.connect("activate", lambda *_: cb())
            menu.append(mi)

        if selected:
            name, path, is_dir = selected[0]
            single = len(selected) == 1
            if self.mode == "trash":
                item("Restore", self._restore_selected)
                item("Delete Permanently…", self._delete_permanent_selected)
            else:
                if single:
                    item("Open", lambda: self._open_item(path, is_dir))
                    if is_dir:
                        item("Open in Terminal", lambda: self._open_terminal(path))
                    menu.append(Gtk.SeparatorMenuItem())
                    item("Rename… (F2)", self._prompt_rename)
                item("Cut (Ctrl+X)", lambda: self._set_clipboard(cut=True))
                item("Copy (Ctrl+C)", lambda: self._set_clipboard(cut=False))
                if single and is_dir:
                    item("Paste Into Folder", lambda: self._paste_into(path), sensitive=bool(self.clipboard))
                item("Copy to Desktop", lambda: self._copy_to_desktop([r[1] for r in selected]))
                if single:
                    item("Copy Path", lambda: self._copy_path_text(path))
                menu.append(Gtk.SeparatorMenuItem())
                item("Move to Trash (Delete)", self._trash_selected)
                item("Delete Permanently…", self._delete_permanent_selected)
            if single:
                menu.append(Gtk.SeparatorMenuItem())
                item("Properties", lambda: self._show_properties(path))
        else:
            if self.mode == "dir":
                item("New Folder… (Ctrl+Shift+N)", self._prompt_new_folder)
                item("New File…", self._prompt_new_file)
                item("Paste (Ctrl+V)", self._paste_clipboard, sensitive=bool(self.clipboard))
                menu.append(Gtk.SeparatorMenuItem())
            item("Select All (Ctrl+A)", self._select_all)
            item("Show Hidden Files" if not self.show_hidden else "Hide Hidden Files",
                 lambda: self.chk_hidden.set_active(not self.show_hidden))
            if self.mode == "dir":
                menu.append(Gtk.SeparatorMenuItem())
                item("Open Terminal Here", lambda: self._open_terminal(self.current_path))
            item("Refresh (F5)", self.refresh)

        menu.show_all()
        menu.popup_at_pointer(ev)
        return True

    # ------------------------------------------------------------------ file operations
    def _set_clipboard(self, cut=False):
        sel = self._selected_rows()
        if not sel:
            return
        self.clipboard = [s[1] for s in sel]
        self.clipboard_cut = cut
        verb = "Cut" if cut else "Copied"
        n = len(self.clipboard)
        self._show_toast(f"{verb} 1 item" if n == 1 else f"{verb} {n} items")

    def _paste_clipboard(self):
        if not self.clipboard or self.mode != "dir":
            return
        dest_dir = self.current_path
        items = list(self.clipboard)
        cut = self.clipboard_cut
        if cut:
            self.clipboard = []
            self.clipboard_cut = False

        def work():
            done, errors = 0, []
            for src in items:
                if not os.path.lexists(src):
                    continue
                target = unique_dest(dest_dir, os.path.basename(src.rstrip("/")))
                try:
                    if cut:
                        shutil.move(src, target)
                    elif os.path.isdir(src):
                        shutil.copytree(src, target, symlinks=True)
                    else:
                        shutil.copy2(src, target)
                    done += 1
                except OSError as err:
                    errors.append(str(err))
            return done, errors

        def finished(res):
            done, errors = res
            self.refresh()
            if errors:
                self._show_toast(f"Finished with {len(errors)} error(s).")
            elif done:
                self._show_toast(f"Moved {done} item(s)" if cut else f"Copied {done} item(s)")

        fc.in_thread(work, finished)

    def _paste_into(self, dest):
        old = self.current_path
        self.current_path = dest
        try:
            self._paste_clipboard()
        finally:
            self.current_path = old

    def _on_nav_button(self, lb, ev):
        if ev.button != 3:
            return False
        row = lb.get_row_at_y(int(ev.y))
        if row is None or not getattr(row, "target", None):
            return False
        menu = Gtk.Menu()

        def item(label, cb, sensitive=True):
            mi = Gtk.MenuItem(label=label)
            mi.set_sensitive(sensitive)
            mi.connect("activate", lambda *_: cb())
            menu.append(mi)

        if row.kind == "trash":
            item("Open", lambda: self._nav_to(row.target, "trash"))
            item("Empty Trash…", self._empty_trash)
        elif row.kind == "dir":
            item("Open", lambda: self._nav_to(row.target))
            item("Open in New Window", lambda: subprocess.Popen(["fos-files", row.target], start_new_session=True))
            item("Open Terminal Here", lambda: self._open_terminal(row.target))
        else:
            item("Open", lambda: self._nav_to(row.target, "recent"))
        menu.show_all()
        menu.popup_at_pointer(ev)
        return True

    def _prompt_new_folder(self):
        self._create_new("folder")

    def _prompt_new_file(self):
        self._create_new("txt")

    def _create_new(self, kind):
        if self.mode != "dir":
            return
        path = fc.new_item_dialog(self, self.current_path, kind)
        if path:
            self.refresh()
            self._show_toast(f"Created “{os.path.basename(path)}”")

    def _prompt_rename(self):
        sel = self._selected_rows()
        if len(sel) != 1 or self.mode == "trash":
            return
        old_name, old_path, is_dir = sel[0]
        new_name = fc.rename_dialog(self, old_name, is_dir)
        if new_name and new_name != old_name:
            new_path = os.path.join(os.path.dirname(old_path), new_name)
            if os.path.lexists(new_path):
                self._show_toast("An item with that name already exists.")
            else:
                try:
                    os.rename(old_path, new_path)
                    self.refresh()
                    self._show_toast(f"Renamed to “{new_name}”")
                except OSError as err:
                    self._show_toast(f"Rename failed: {err}")

    def _copy_to_desktop(self, paths):
        desk = os.path.join(self.home, "Desktop")
        os.makedirs(desk, exist_ok=True)
        for p in paths:
            t = unique_dest(desk, os.path.basename(p.rstrip("/")))
            try:
                shutil.copytree(p, t, symlinks=True) if os.path.isdir(p) else shutil.copy2(p, t)
            except OSError as err:
                self._show_toast(f"Could not copy: {err}")
                return
        self._show_toast("Copied to Desktop")

    def _copy_path_text(self, path):
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(path, -1)
        self._show_toast("Path copied")

    def _trash_selected(self):
        sel = self._selected_rows()
        if not sel:
            return
        trashed = []
        errors = 0
        for _name, path, _is_dir in sel:
            try:
                trashed.append(move_to_trash(path))
            except OSError:
                errors += 1
        self._last_trashed = trashed
        self.refresh()
        if errors:
            self._show_toast(f"Moved {len(trashed)} item(s) to Trash ({errors} failed)")
        elif len(trashed) == 1:
            self._show_toast("Moved to Trash", undo=True)
        else:
            self._show_toast(f"Moved {len(trashed)} items to Trash", undo=True)

    def _undo_trash(self):
        if not self._last_trashed:
            return
        items = self._last_trashed
        self._last_trashed = []
        for tpath, _tinfo in items:
            try:
                restore_from_trash(tpath)
            except OSError:
                pass
        self.toast_box.hide()
        self.refresh()
        self._show_toast("Restored from Trash")

    def _restore_selected(self):
        sel = self._selected_rows()
        if not sel:
            return
        for _name, path, _is_dir in sel:
            try:
                restore_from_trash(path)
            except OSError:
                pass
        self.refresh()
        self._show_toast("Restored item(s)")

    def _delete_permanent_selected(self):
        sel = self._selected_rows()
        if not sel:
            return
        msg = f"Permanently delete “{sel[0][0]}”?" if len(sel) == 1 else f"Permanently delete {len(sel)} items?"
        dlg = Gtk.MessageDialog(
            transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.NONE, text=msg,
        )
        dlg.format_secondary_text("This cannot be undone.")
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Delete", Gtk.ResponseType.OK)
        resp = dlg.run()
        dlg.destroy()
        if resp != Gtk.ResponseType.OK:
            return
        for _name, path, is_dir in sel:
            try:
                if is_dir and not os.path.islink(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
                if self.mode == "trash":
                    ip = os.path.join(self.trash_info, os.path.basename(path) + ".trashinfo")
                    if os.path.exists(ip):
                        os.remove(ip)
            except OSError:
                pass
        self.refresh()
        self._show_toast("Deleted permanently")

    def _empty_trash(self):
        dlg = Gtk.MessageDialog(
            transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.NONE, text="Empty Trash?",
        )
        dlg.format_secondary_text("All items in Trash will be permanently deleted.")
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Empty Trash", Gtk.ResponseType.OK)
        resp = dlg.run()
        dlg.destroy()
        if resp != Gtk.ResponseType.OK:
            return
        for d in (self.trash_files, self.trash_info):
            try:
                for name in os.listdir(d):
                    p = os.path.join(d, name)
                    if os.path.isdir(p) and not os.path.islink(p):
                        shutil.rmtree(p)
                    else:
                        os.remove(p)
            except OSError:
                pass
        self.refresh()
        self._show_toast("Trash emptied")

    def _show_properties(self, path):
        try:
            st = os.lstat(path)
        except OSError as err:
            self._show_toast(str(err))
            return
        is_dir = os.path.isdir(path)
        name = os.path.basename(path)
        dlg = Gtk.Dialog(title=f"{name} Properties", transient_for=self, modal=True)
        dlg.add_button("Close", Gtk.ResponseType.CLOSE)
        dlg.set_default_size(360, -1)
        grid = Gtk.Grid(column_spacing=14, row_spacing=8, margin=16)
        rows = [
            ("Name", name),
            ("Type", guess_type(name, is_dir)),
            ("Location", os.path.dirname(path)),
            ("Size", "Folder" if is_dir else f"{human_size(st.st_size)} ({st.st_size:,} bytes)"),
            ("Modified", human_time(st.st_mtime)),
        ]
        for i, (k, v) in enumerate(rows):
            kl = Gtk.Label(label=f"<b>{GLib.markup_escape_text(k)}</b>", use_markup=True, xalign=0)
            vl = Gtk.Label(label=v, xalign=0, selectable=True, wrap=True, max_width_chars=36)
            grid.attach(kl, 0, i, 1, 1)
            grid.attach(vl, 1, i, 1, 1)
        dlg.get_content_area().add(grid)
        dlg.show_all()
        dlg.run()
        dlg.destroy()

    # ------------------------------------------------------------------ drag and drop
    _DND_TARGETS = [Gtk.TargetEntry.new("text/uri-list", 0, 0)]

    def _enable_view_dnd(self, widget):
        actions = Gdk.DragAction.COPY | Gdk.DragAction.MOVE
        widget.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, self._DND_TARGETS, actions)
        widget.drag_dest_set(Gtk.DestDefaults.MOTION | Gtk.DestDefaults.DROP, self._DND_TARGETS, actions)
        widget.connect("drag-data-get", self._on_drag_data_get)
        widget.connect("drag-motion", self._on_view_drag_motion)
        widget.connect("drag-leave", self._on_view_drag_leave)
        widget.connect("drag-data-received", self._on_view_drag_received)

    def _enable_widget_drop(self, widget, dest_path, is_trash=False):
        actions = Gdk.DragAction.COPY | Gdk.DragAction.MOVE
        widget.drag_dest_set(Gtk.DestDefaults.ALL, self._DND_TARGETS, actions)
        widget.connect("drag-motion", self._on_target_drag_motion)
        widget.connect("drag-leave", self._on_target_drag_leave)
        widget.connect("drag-data-received", self._on_target_drag_received, dest_path, is_trash)

    def _on_drag_data_get(self, _widget, _ctx, sel_data, _info, _time):
        sel = self._selected_rows()
        if not sel:
            return
        uris = [Gio.File.new_for_path(s[1]).get_uri() for s in sel]
        sel_data.set_uris(uris)

    def _on_view_drag_motion(self, widget, ctx, x, y, time):
        if self.mode == "trash":
            Gdk.drag_status(ctx, 0, time)
            return False
        if widget is self.icon_view:
            tp = self.icon_view.get_path_at_pos(x, y)
            if tp is not None and self.store[tp][2]:
                self.icon_view.set_drag_dest_item(tp, Gtk.IconViewDropPosition.DROP_INTO)
            else:
                self.icon_view.set_drag_dest_item(None, Gtk.IconViewDropPosition.DROP_INTO)
        else:
            hit = self.tree_view.get_path_at_pos(x, y)
            if hit is not None and self.store[hit[0]][2]:
                self.tree_view.set_drag_dest_row(hit[0], Gtk.TreeViewDropPosition.INTO_OR_BEFORE)
            else:
                self.tree_view.set_drag_dest_row(None, Gtk.TreeViewDropPosition.INTO_OR_BEFORE)
        action = Gdk.DragAction.COPY if (ctx.get_suggested_action() == Gdk.DragAction.COPY) else Gdk.DragAction.MOVE
        Gdk.drag_status(ctx, action, time)
        return True

    def _on_view_drag_leave(self, widget, _ctx, _time):
        if widget is self.icon_view:
            self.icon_view.set_drag_dest_item(None, Gtk.IconViewDropPosition.DROP_INTO)
        else:
            self.tree_view.set_drag_dest_row(None, Gtk.TreeViewDropPosition.INTO_OR_BEFORE)

    def _on_view_drag_received(self, widget, ctx, x, y, sel_data, _info, time):
        uris = sel_data.get_uris() or []
        paths = [Gio.File.new_for_uri(u).get_path() for u in uris]
        paths = [os.path.abspath(p) for p in paths if p and os.path.lexists(p)]
        if not paths or self.mode == "trash":
            ctx.finish(False, False, time)
            return
        dest_dir = self.current_path if self.mode == "dir" else None
        if widget is self.icon_view:
            tp = self.icon_view.get_path_at_pos(x, y)
            if tp is not None and self.store[tp][2]:
                dest_dir = self.store[tp][1]
            self.icon_view.set_drag_dest_item(None, Gtk.IconViewDropPosition.DROP_INTO)
        else:
            hit = self.tree_view.get_path_at_pos(x, y)
            if hit is not None and self.store[hit[0]][2]:
                dest_dir = self.store[hit[0]][1]
            self.tree_view.set_drag_dest_row(None, Gtk.TreeViewDropPosition.INTO_OR_BEFORE)
        if not dest_dir or not os.path.isdir(dest_dir):
            ctx.finish(False, False, time)
            return
        copy = (ctx.get_selected_action() == Gdk.DragAction.COPY)
        self._transfer_paths(paths, dest_dir, copy=copy, is_trash=False)
        ctx.finish(True, not copy, time)

    def _on_target_drag_motion(self, widget, _ctx, _x, _y, _time):
        widget.get_style_context().add_class("drop-target")
        return True

    def _on_target_drag_leave(self, widget, _ctx, _time):
        widget.get_style_context().remove_class("drop-target")

    def _on_target_drag_received(self, widget, ctx, _x, _y, sel_data, _info, time, dest_path, is_trash):
        widget.get_style_context().remove_class("drop-target")
        uris = sel_data.get_uris() or []
        paths = [Gio.File.new_for_uri(u).get_path() for u in uris]
        paths = [os.path.abspath(p) for p in paths if p and os.path.lexists(p)]
        if not paths:
            ctx.finish(False, False, time)
            return
        copy = (ctx.get_selected_action() == Gdk.DragAction.COPY)
        self._transfer_paths(paths, dest_path, copy=copy, is_trash=is_trash)
        ctx.finish(True, (not copy and not is_trash), time)

    def _transfer_paths(self, paths, dest_dir, copy=False, is_trash=False):
        if is_trash:
            trashed, errors = [], 0
            for src in paths:
                try:
                    trashed.append(move_to_trash(src))
                except OSError:
                    errors += 1
            self._last_trashed = trashed
            self.refresh()
            if errors:
                self._show_toast(f"Moved {len(trashed)} item(s) to Trash ({errors} failed)")
            elif len(trashed) == 1:
                self._show_toast("Moved to Trash", undo=True)
            else:
                self._show_toast(f"Moved {len(trashed)} items to Trash", undo=True)
            return

        dest_real = os.path.realpath(dest_dir)

        def work():
            done, skipped, errors = 0, 0, []
            for src in paths:
                src_real = os.path.realpath(src)
                # Prevent moving/copying a folder into itself or its own descendant.
                if dest_real == src_real or dest_real.startswith(src_real + os.sep):
                    skipped += 1
                    continue
                # Skip no-op moves into the same parent folder.
                if not copy and os.path.realpath(os.path.dirname(src.rstrip("/"))) == dest_real:
                    skipped += 1
                    continue
                target = unique_dest(dest_dir, os.path.basename(src.rstrip("/")))
                try:
                    if copy:
                        if os.path.isdir(src):
                            shutil.copytree(src, target, symlinks=True)
                        else:
                            shutil.copy2(src, target)
                    else:
                        shutil.move(src, target)
                    done += 1
                except OSError as err:
                    errors.append(str(err))
            return done, skipped, errors

        def finished(res):
            done, _skipped, errors = res
            self.refresh()
            if errors:
                self._show_toast(f"Finished with {len(errors)} error(s).")
            elif done:
                verb = "Copied" if copy else "Moved"
                self._show_toast(f"{verb} 1 item" if done == 1 else f"{verb} {done} items")

        fc.in_thread(work, finished)

    # ------------------------------------------------------------------ toast
    def _show_toast(self, text, undo=False):
        self.toast_lbl.set_text(text)
        if undo:
            self.toast_undo_btn.show()
        else:
            self.toast_undo_btn.hide()
        self.toast_box.show()
        if self._toast_timer is not None:
            GLib.source_remove(self._toast_timer)
        self._toast_timer = GLib.timeout_add(3600, self._hide_toast)

    def _hide_toast(self):
        self.toast_box.hide()
        self._toast_timer = None
        return False

    # ------------------------------------------------------------------ keyboard shortcuts
    def _on_key(self, _w, ev):
        ctrl = bool(ev.state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(ev.state & Gdk.ModifierType.SHIFT_MASK)
        alt = bool(ev.state & Gdk.ModifierType.MOD1_MASK)
        kv = ev.keyval
        focused_entry = isinstance(self.get_focus(), Gtk.Entry)

        if ctrl and kv in (Gdk.KEY_f, Gdk.KEY_F):
            self.search_btn.set_active(True)
            return True
        if ctrl and kv in (Gdk.KEY_l, Gdk.KEY_L):
            self._start_path_edit()
            return True
        if ctrl and kv in (Gdk.KEY_h, Gdk.KEY_H):
            self.chk_hidden.set_active(not self.show_hidden)
            return True
        if ctrl and shift and kv in (Gdk.KEY_N, Gdk.KEY_n):
            self._prompt_new_folder()
            return True
        if ctrl and kv == Gdk.KEY_1:
            self._set_view("grid")
            return True
        if ctrl and kv == Gdk.KEY_2:
            self._set_view("list")
            return True
        if kv == Gdk.KEY_F5 or (ctrl and kv in (Gdk.KEY_r, Gdk.KEY_R)):
            self.refresh()
            return True
        if alt and kv == Gdk.KEY_Left:
            self._go_back()
            return True
        if alt and kv == Gdk.KEY_Right:
            self._go_fwd()
            return True
        if alt and kv == Gdk.KEY_Up:
            self._go_up()
            return True
        if focused_entry:
            return False
        if kv == Gdk.KEY_BackSpace:
            self._go_up()
            return True
        if kv == Gdk.KEY_F2:
            self._prompt_rename()
            return True
        if ctrl and kv in (Gdk.KEY_c, Gdk.KEY_C):
            self._set_clipboard(cut=False)
            return True
        if ctrl and kv in (Gdk.KEY_x, Gdk.KEY_X):
            self._set_clipboard(cut=True)
            return True
        if ctrl and kv in (Gdk.KEY_v, Gdk.KEY_V):
            self._paste_clipboard()
            return True
        if ctrl and kv in (Gdk.KEY_a, Gdk.KEY_A):
            self._select_all()
            return True
        if kv == Gdk.KEY_Delete:
            if shift or self.mode == "trash":
                self._delete_permanent_selected()
            else:
                self._trash_selected()
            return True
        return False


def main():
    parser = argparse.ArgumentParser(description="Feather OS Files")
    parser.add_argument("path", nargs="?", default=None, help="Initial folder to open")
    args = parser.parse_args()

    win = FilesWindow(start_path=args.path)
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()

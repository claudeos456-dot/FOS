# Feather OS  🪶

A light, calm Debian-based desktop with a translucent, macOS-style dock — built to run on
old PCs (designed for **256 MB RAM, 4 GB disk**) and in VMware from an ISO.

* **Base:** Debian 13 "trixie" (live-build), Openbox + picom, LightDM
* **Shell:** `fos-shell` — floating glass dock, app launcher, control centre (Wi-Fi, sound, brightness, power)
* **Browser:** Helium (Chromium-based, installed from its official apt repository at build time)
* **Network:** NetworkManager — Ethernet works automatically, Wi-Fi from the dock/Settings (firmware for Intel, Realtek, Atheros, Broadcom, Ralink included)
* **First-boot setup screen:** `fos-setup` creates your account, computer name, time zone, keyboard layout and Wi-Fi (glass card, scrolls on small screens)
* **Login screen:** `fos-greeter` (LightDM) shows a tile with the name of every user, then asks for the password; falls back to `lightdm-gtk-greeter` if it cannot start
* **Installer:** Calamares (the "Install to disk" button in the live session) — its user step is replaced by the first-boot screen
* **Low-RAM tuning:** zram swap, volatile journal, no docs/man pages, no recommended packages, blur turns off below 1.5 GB RAM and the compositor below ~700 MB, the app launcher loads on first use, English-only locales

## Build the ISO

**Option A — GitHub Actions (no Linux needed):** the ISO builds automatically on every push to `main`; or, open *Actions → Build Feather OS ISO → Run workflow*, download the ISO artifact.

**Option B — Debian/Ubuntu machine or VM:**
```bash
git clone https://github.com/claudeos456-dot/FOS && cd FOS
./build.sh            # produces feather-os-1.0-amd64.iso (needs ~10 GB free, ~30–60 min)
```

**Option C — Docker:** `docker run --rm --privileged -v "$PWD":/work -w /work debian:trixie bash -c "apt-get update && apt-get install -y sudo python3 python3-pil && ./build.sh"`

32-bit PCs: Debian 13 dropped i386. Build with `FOS_SUITE=bookworm FOS_ARCH=i386 ./build.sh` on a Debian 12 host
(and swap `grub-efi-amd64-bin` for nothing in `config/package-lists/fos.list.chroot`).

## Run in VMware
New VM → *Installer disc image file* → pick the ISO → guest OS **Linux / Debian 12 or 13 (64-bit)** →
Live desktop: 256 MB RAM target (untested on real hardware, check with `free -m`). The graphical installer (Calamares) needs more, about 512 MB, and a 4 GB disk. Boot: live desktop → **Install to disk** → reboot → the setup screen appears.

## Layout
| Path | What |
|---|---|
| `auto/`, `build.sh` | live-build configuration and one-command build |
| `config/package-lists/fos.list.chroot` | everything that goes on the ISO |
| `config/hooks/live/` | final tweaks inside the image |
| `config/includes.chroot/usr/bin/` | `fos-shell`, `fos-settings`, `fos-setup`, `fos-welcome`, `fos-calendar`, `fos-compositor` |
| `config/includes.chroot/usr/lib/fos/` | shared Python lib (incl. the glass theme), privileged setup helper, login screen (`fos-greeter`), session scripts |
| `config/includes.chroot/etc/xdg/` | Openbox, picom (blur + lite) configs |
| `tools/gen_assets.py`, `tools/make_wallpaper.py` | regenerate the logo/icons and the wallpaper |
| `docs/design-mockup.jpeg` | the original UI design this OS follows |

## Dock: pin and unpin apps
Right-click a dock icon → **Remove from Dock**. Apps that are running but not pinned appear after a divider at the
right of the dock; right-click them → **Keep in Dock**. In the app launcher, right-click any app → **Keep in Dock** /
**Remove from Dock**. The layout is saved per user in `~/.config/fos/dock.json` (delete that file to get the default dock back).

## Included apps
Helium, PCManFM, LXTerminal, Viewnior (pictures), Audacious (music), mpv (video), Settings, Calendar and the volume mixer.

## Settings
A GNOME-style window (sidebar of sections, header bar over each pane, rounded cards of rows, search with Ctrl+F; drawn
with plain GTK, nothing of GNOME is used). Network, Display (resolution, brightness, night light, screen-off time), Sound,
Appearance (Default/Dark style cards, wallpaper, window effects), Dock & Clock, Mouse & Touchpad, Keyboard, Date & Time and About.
Pages are built the first time you open them, and the code is in `usr/lib/fos/settings_app.py` (kept compiled), so Settings opens fast. Choices are saved in
`~/.config/fos/settings.json` and re-applied at login. What apps print when they start goes to `~/.cache/fos/apps.log`.

## Window buttons
Minimize / maximize / close come from the Openbox theme for normal apps. Helium draws its own title bar, so it follows
`gtk-decoration-layout` in `etc/gtk-3.0/settings.ini` (set to `:minimize,maximize,close`).

## Window effects and animations
Settings → Appearance → *Window effects*: Automatic / Frosted glass / Transparency only.
Frosted glass blurs the **shell only** (dock, popups, launcher, menus, tooltips); apps (files, terminal, browser, dialogs) are
never blurred. The file manager is solid; the terminal keeps its see-through background (`bgalpha` in `lxterminal.conf`).
Blur needs OpenGL; in VMware enable *Accelerate 3D graphics* for the smoothest result.
To check what the compositor is doing: `cat $XDG_RUNTIME_DIR/fos-picom` (which config is running) and `cat ~/.cache/fos/picom.log` (why a better one was refused).


Settings → Appearance → *Animations*: Automatic / Always / Off. What animates:

| Where | Effect | How it stays cheap |
|---|---|---|
| App windows (open, close, minimise, restore) | scale + fade, 0.11 s open / 0.07 s close | picom 12 on the GPU, only with Frosted glass (`picom-blur-anim.conf`) |
| Dock at login, popups (Wi-Fi, sound, calendar, control centre), app launcher | fade (+ short glide up) | window opacity/position only, run by the compositor; the app launcher fade needs GL unless *Always* is chosen |
| Dock buttons, menus, launcher icons | colour fade on hover | GTK CSS transitions, only while the pointer moves |
| Running-app dot | fades in/out; pulses while an app is starting | one 4×4 px widget |

Animations switch themselves off without a compositor (under ~700 MB RAM), and if frames arrive slowly three times in a
session the shell stops animating until the next login. The app launcher list is now built once and only rebuilt when apps
are installed or removed, so opening it is faster than before.
`fos-compositor` tries `picom-blur-anim.conf`, then `picom-blur.conf`, then `picom-lite.conf`, so an older picom still works.
Preferences live in `~/.config/fos/effects` (`blur=` and `anim=`).

## Dark mode
Settings → Appearance → Theme: Light / Dark. It restyles the dock, panels, launcher and menus immediately, switches every GTK app
(Adwaita dark, read when an app starts), the window title bars (Openbox theme `FOS-Dark`, swapped through a
`~/.themes/FOS` link), the browser (`--force-dark-mode`), and uses a night version of the default wallpaper
(`dune-dark.jpg`; a wallpaper you chose yourself is left alone). The setup assistant and login screen stay light.

## Speed on virtual machines and old PCs
Apps open fast because: apps are not blurred (less GPU work per frame), window animations are short, the process starts
before any dock feedback, the app launcher is built in the background after login (1.4 GB+ RAM), the dock apps and their libraries are read
into the disk cache a few seconds after login (`usr/lib/fos/fos-preload`, 1 GB+ RAM), shared Python code is byte-compiled at build
time, and Settings builds only the page you look at.

`fos-gl-check` tells whether OpenGL is real or software (llvmpipe, e.g. a VM without 3D acceleration). With software GL the
compositor uses the light config (no blur, rounded corners or shadows) and the browser runs without a GPU process; with a real
GPU the browser gets hardware video decoding. Fullscreen windows bypass the compositor. The browser starts through
`/usr/bin/helium` (installed from `usr/share/fos/helium-launcher` by hook `0060`), which adds fast-start flags.
In VMware, enabling *Accelerate 3D graphics* gives the best result.

## Installer
Calamares is styled to match the desktop (`branding/fos/stylesheet.qss`, light sidebar, blue accent, animated slideshow).
Its last step removes the live-only packages with `config/includes.chroot/etc/calamares/modules/packages.conf`, which only names
packages that exist on the image and uses `try_remove`, so a missing package can no longer fail the install with
"Package manager error, exit code 100".

## Status
First version, written without access to a build machine: expect to fix a package name or two on the first
`lb build`. Open an issue with `build.log` and it can be sorted quickly.

## GNOME-style look

Settings, the setup assistant, welcome window, login screen and Calamares installer use a flat, rounded, libadwaita-like
look (light `#fafafa` windows, white boxed lists, blue `#3584e4` accent, pill buttons, status-page headings).
It is drawn from scratch with GTK CSS / Qt stylesheets; nothing from GNOME is installed. The dock and
desktop shell keep their own glass design. Colours live in `fos_common.py` (`THEME_CSS`, `GREETER_CSS`) and
`usr/share/calamares/branding/fos/stylesheet.qss`.

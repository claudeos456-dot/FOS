# Feather OS 2.0 (Fedora 45, GNOME 51)

Feather OS rebuilt on Fedora. GNOME 51 runs underneath; the dock, launcher, popups and desktop icons on top are
Feather's own code (`rootfs/usr/share/gnome-shell/extensions/feather@featheros`). No third-party extensions.

**Status:** no ISO has been built from this source yet. The shell and apps were run on GNOME 46; GNOME 51 was
checked against its source only. Treat the first build as a test build and try it in a VM.

## Build

GitHub: push to a repository, open Actions, run **Build Feather OS ISO**, download the artifact.
The full edition may run out of disk space on GitHub's standard runners.

On Fedora 45:

    sudo setenforce 0 && sudo ./build.sh minimal && sudo setenforce 1
    sudo setenforce 0 && sudo ./build.sh full    && sudo setenforce 1

On another Linux with Docker (about 40 GB free):

    docker run --rm --privileged -v /dev:/dev -v "$PWD":/work -w /work fedora:45 bash ./build.sh minimal

The ISO and a list of package sizes appear in `out/`.

## Editions

| | Minimal | Full |
|---|---|---|
| Languages | English | every language Fedora packages, with input methods and spelling |
| Fonts | Noto Sans, Noto Mono, emoji, Inter, Adwaita | every `*-fonts` package |
| Docs, man pages, optional extras | removed | removed |

## Requirements

Targets, **not yet measured**:

| | Minimal | Full |
|---|---|---|
| RAM, installed system | 756 MB | 1 GB |
| Disk | 3 GB | 5 GB |

- **Install with at least 2 GB of RAM.** The live session and installer do not fit the targets. In a VM, lower
  the memory after installing; on a small real PC, install the disk elsewhere.
- At 756 MB expect the desktop to swap, and only a tab or two in Firefox.
- The full edition may not fit 5 GB with every font. Check the build's printed estimate.

How it saves space and memory: btrfs with zstd compression, a 400 MiB /boot, installer packages removed on the
first boot, compressed swap in RAM, several GNOME background services off (so file search is not indexed, and
smart card, mobile broadband, sharing and print notifications are off), and lighter Firefox settings.
Minimal also leaves out NVIDIA firmware and extra kernel modules.

## What changed from the Debian version

| Before | Now |
|---|---|
| Debian 13, Openbox, picom, X11 | Fedora 45, GNOME 51, Wayland |
| FOS Files and FOS Settings, plus GNOME's | GNOME Files and Settings only |
| Helium | Firefox |
| Feather's drawn app icons | each app's own icon |
| mpv with X11 video output | Videos (Showtime), GStreamer, VA-API drivers, OpenH264 |
| Calamares, custom setup and login | Fedora installer, GNOME Initial Setup, GDM (lists users by name) |

Desktop icons support open (double-click) and Move to Trash. Drag to arrange, rename and copy/paste on the
desktop are not there; use Files for those. No software store is included: use `sudo dnf install <name>`.

## Video

This is Fedora's stock setup. Fedora leaves out some patented codecs from its GPU drivers, so H.264/HEVC may be
decoded by the processor (notably on AMD). If video still stutters on real hardware, RPM Fusion's
`mesa-va-drivers-freeworld` (AMD) or `intel-media-driver` (Intel) add them. In a VM, turn on 3D acceleration.

## Keys

Super+Space launcher · Super+E files · Super+T terminal · Ctrl+Shift+Esc Task Manager · Super+I input language.
Right-click the Apps button for dock icon size and to turn frosted glass off (faster without a GPU).

## Windows and shortcuts

Drag a window to a side for half the screen, to a corner for a quarter, or to the top to maximize.
After snapping to a side, pick the window for the other side.

| Keys | Does |
|---|---|
| Super + arrows | Snap, maximize, restore, minimize |
| Super + Z | Snap layouts (halves, thirds, quarters) |
| Alt + Tab | Switch windows (Super + Tab switches apps) |
| Super + D | Show the desktop |
| Super + V | Clipboard history (kept in memory only) |
| Super + Shift + S | Screenshot |
| Super + Space | Launcher (also a calculator) |
| Super + E / T | Files / Terminal |
| Ctrl + Shift + Esc | Task Manager |

Dock: middle-click opens a new window, scroll switches between an app's windows.
Control Centre: dark mode, night light, do not disturb, power mode, screenshot.

# Feather OS, shared by both editions. Fedora 45 (GNOME 51). Built with livemedia-creator, see build.sh.
lang en_US.UTF-8
keyboard us
timezone UTC --utc
selinux --enforcing
# the firewall is set up with nftables in %post: firewalld alone costs tens of MB
firewall --disabled
network --bootproto=dhcp --device=link --activate
# no hash here: Fedora 45's chpasswd rejects placeholders such as "locked"
rootpw --lock
xconfig --startxonboot
bootloader --location=none
zerombr
clearpart --all
part / --size=@ROOT_MB@ --fstype=ext4
services --enabled=gdm,NetworkManager,livesys,livesys-late --disabled=sshd
shutdown

url --mirrorlist=https://mirrors.fedoraproject.org/mirrorlist?repo=fedora-45&arch=x86_64
repo --name=updates --mirrorlist=https://mirrors.fedoraproject.org/mirrorlist?repo=updates-released-f45&arch=x86_64
# Fedora's own source of the H.264 codec (built by Fedora, distributed by Cisco)
repo --name=cisco-openh264 --mirrorlist=https://mirrors.fedoraproject.org/mirrorlist?repo=fedora-cisco-openh264-45&arch=x86_64

%packages @PKG_OPTIONS@
@core
kernel
kernel-modules
dracut-live
dracut-config-generic
livesys-scripts
anaconda-live
anaconda-webui
# disk tools the installer needs; without them it crashes while scanning for disks
anaconda-install-env-deps
@anaconda-tools
isomd5sum
efibootmgr
grub2-efi-x64
grub2-efi-x64-cdboot
grub2-pc
grub2-pc-modules
grub2-tools
shim-x64

# GNOME 51 desktop, only what the desktop needs
gdm
gnome-shell
gnome-session-wayland-session
gnome-settings-daemon
gnome-control-center
gnome-initial-setup
gnome-keyring
gnome-keyring-pam
gnome-bluetooth
nautilus
xdg-desktop-portal
xdg-desktop-portal-gnome
xdg-desktop-portal-gtk
xdg-user-dirs
xdg-user-dirs-gtk
xorg-x11-server-Xwayland
polkit
upower
power-profiles-daemon
accountsservice
gvfs
gvfs-fuse
gvfs-mtp
adwaita-icon-theme
adwaita-sans-fonts
adwaita-mono-fonts
rsms-inter-fonts
python3-gobject
python3-cairo
gtk4
libadwaita
zram-generator
# unpacks the pointer theme during the build
tar
xz
plymouth
plymouth-scripts
plymouth-plugin-two-step
plymouth-theme-spinner
nftables
dconf

# apps: each shows its own icon in the dock
firefox
ptyxis
loupe
showtime
decibels
papers
gnome-text-editor

# video playback the Fedora way: GStreamer, VA-API drivers and OpenH264
mesa-dri-drivers
mesa-va-drivers
libva-intel-media-driver
pipewire
pipewire-alsa
pipewire-pulseaudio
pipewire-gstreamer
wireplumber
gstreamer1-plugins-base
gstreamer1-plugins-good
gstreamer1-plugins-bad-free
gstreamer1-plugin-libav
gstreamer1-plugin-openh264
mozilla-openh264

# network, Bluetooth, hardware
NetworkManager-wifi
wpa_supplicant
wireless-regdb
bluez
alsa-sof-firmware
linux-firmware
iwlwifi-dvm-firmware
iwlwifi-mvm-firmware
atheros-firmware
brcmfmac-firmware
realtek-firmware
mt7xxx-firmware
amd-gpu-firmware
intel-gpu-firmware
amd-ucode-firmware
microcode_ctl

# virtual machines
open-vm-tools-desktop
qemu-guest-agent
spice-vdagent

# neutral artwork instead of the Fedora logos
generic-logos
-fedora-logos
-gnome-tour
-gnome-software
-dracut-config-rescue
-@guest-desktop-agents
%end

# copy the Feather files into the image
%post --nochroot --erroronfail
cp -a --no-preserve=ownership "@SRC@/rootfs/." "$ANA_INSTALL_PATH/"
%end

%post --erroronfail --log=/root/feather-post.log
set -eux
chmod 755 /usr/bin/feather-* /usr/lib/featheros/slim /usr/lib/featheros/debloat /usr/lib/featheros/prune-firmware /usr/lib/featheros/settings-appearance

# name (ID stays "fedora" so dnf and the installer keep working)
cp --remove-destination /usr/lib/os-release /etc/os-release
sed -i -e 's/^NAME=.*/NAME="Feather OS"/' -e 's/^PRETTY_NAME=.*/PRETTY_NAME="Feather OS 2.0 (Fuji, @EDITION@)"/' \
       -e 's/^LOGO=.*/LOGO=feather-os/' /etc/os-release

# schemas for the desktop defaults and the Feather extension
glib-compile-schemas /usr/share/glib-2.0/schemas
dconf update
glib-compile-schemas --strict /usr/share/gnome-shell/extensions/feather@featheros/schemas
gtk-update-icon-cache -f /usr/share/icons/hicolor || true
python3 -m compileall -q /usr/lib/featheros

# live session: log straight into GNOME
echo 'livesys_session="gnome"' > /etc/sysconfig/livesys
systemctl set-default graphical.target

# Fedora's live image shows its own welcome window as well as Feather's: hide it
if [ -d /usr/share/anaconda/gnome ]; then
    printf '[Desktop Entry]\nType=Application\nName=Welcome\nHidden=true\nNoDisplay=true\n' \
        > /usr/share/anaconda/gnome/org.fedoraproject.welcome-screen.desktop
fi

# small disks: the installer's defaults (2 GiB /boot, 500 MiB EFI) do not fit
site=$(echo /usr/lib*/python3*/site-packages/pyanaconda)
platform=$site/modules/storage/platform.py
sed -i -e 's/size=Size("2GiB")/size=Size("400MiB")/' \
       -e 's/size=Size("500MiB"),/size=Size("100MiB"),/' \
       -e 's/max_size=Size("600MiB"),/max_size=Size("150MiB"),/' "$platform"
grep -q 'size=Size("400MiB")' "$platform"
grep -q 'size=Size("100MiB"),' "$platform"
# files are written compressed (btrfs zstd), so the space check must not count them at full size
space=$site/modules/payloads/source/live_os/initialization.py
sed -i 's/required_space = self._calculate_required_space()$/required_space = int(self._calculate_required_space() * 0.6)/' "$space"
grep -q '_calculate_required_space() \* 0.6' "$space"
# keep two kernels at most
grep -q '^installonly_limit' /etc/dnf/dnf.conf && sed -i 's/^installonly_limit.*/installonly_limit=2/' /etc/dnf/dnf.conf || echo 'installonly_limit=2' >> /etc/dnf/dnf.conf

# low memory: GNOME background parts a small PC can do without
mkdir -p /etc/systemd/user
for unit in localsearch-3.service org.gnome.SettingsDaemon.Smartcard.service \
            org.gnome.SettingsDaemon.PrintNotifications.service org.gnome.SettingsDaemon.Wwan.service \
            org.gnome.SettingsDaemon.Sharing.service org.gnome.SettingsDaemon.Wacom.service \
            org.gnome.SettingsDaemon.Datetime.service org.gnome.SettingsDaemon.UsbProtection.service \
            gnome-initial-setup-first-login.service; do
    ln -sf /dev/null "/etc/systemd/user/$unit"
done
systemctl enable feather-slim.service
systemctl enable feather-settings.service
systemctl --global enable feather-preload.timer

# background services a desktop PC does not need
systemctl disable NetworkManager-wait-online.service ModemManager.service 2>/dev/null || true
systemctl mask packagekit.service plocate-updatedb.timer dnf-makecache.timer 2>/dev/null || true

# firewall without the firewalld service
echo 'include "/etc/nftables/featheros.nft"' >> /etc/sysconfig/nftables.conf
systemctl enable nftables.service
systemctl disable firewalld.service 2>/dev/null || true
systemctl mask firewalld.service
# hardware monitors this desktop has no use for
systemctl mask switcheroo-control.service 2>/dev/null || true

# boot screen: the password box pictures come from the stock spinner theme
cp -n /usr/share/plymouth/themes/spinner/{bullet,capslock,entry,keyboard,keymap-render,lock}.png \
    /usr/share/plymouth/themes/feather/ 2>/dev/null || true
plymouth-set-default-theme feather

# dock options inside Settings > Appearance
/usr/lib/featheros/settings-appearance

# Glint pointers: kept packed in the source because the theme is mostly symbolic links
tar -xJf /usr/share/featheros/glint-cursors.tar.xz -C /usr/share/icons --no-same-owner
rm /usr/share/featheros/glint-cursors.tar.xz
mkdir -p /usr/share/icons/default
printf '[Icon Theme]\nInherits=Glint-Dark\n' > /usr/share/icons/default/index.theme

# Fedora extras nobody can open from Feather
/usr/lib/featheros/debloat

# stripping
# later installs and updates stay small too: no optional extras, no manuals
mkdir -p /etc/dnf/libdnf5.conf.d /etc/systemd/coredump.conf.d
printf '[main]\ninstall_weak_deps=False\ntsflags=nodocs\n' > /etc/dnf/libdnf5.conf.d/90-featheros.conf
# crash dumps can take gigabytes
printf '[Coredump]\nStorage=none\nProcessSizeMax=0\n' > /etc/systemd/coredump.conf.d/featheros.conf
rm -rf /usr/share/man/* /usr/share/info/* /usr/share/gtk-doc /usr/share/help /var/cache/dnf /var/cache/libdnf5
find /usr/share/doc -type f ! -iname '*copy*' ! -iname '*licen*' -delete
rpm -qa --qf '%{size} %{name}\n' | sort -rn > /root/feather-package-sizes.txt
rm -f /var/lib/systemd/random-seed
: > /etc/machine-id

# SELinux labels, last so every file is covered. The build host may have SELinux off,
# where nothing gets labelled and restorecon does nothing; setfiles still writes labels.
setfiles -F -e /proc -e /sys -e /dev /etc/selinux/targeted/contexts/files/file_contexts /
%end

%post --nochroot
du -sxm "$ANA_INSTALL_PATH" | cut -f1 > /tmp/feather-installed-mb
cp "$ANA_INSTALL_PATH/root/feather-package-sizes.txt" /tmp/feather-package-sizes.txt
%end

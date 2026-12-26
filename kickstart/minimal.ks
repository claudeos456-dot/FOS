# Minimal edition: English only, a handful of fonts.
%packages @PKG_OPTIONS@
google-noto-sans-vf-fonts
google-noto-sans-mono-vf-fonts
google-noto-color-emoji-fonts
glibc-langpack-en
%end

%post --erroronfail
# English only, so no input method service (keyboard layouts still work); it holds a lot of memory
mkdir -p /etc/systemd/user
ln -sf /dev/null /etc/systemd/user/org.freedesktop.IBus.session.GNOME.service
# drop translations that packages shipped outside the RPM language filter
# English is installed on its own; rpm refuses (harmlessly) if a package still needs every locale
rpm -e glibc-all-langpacks || echo 'glibc-all-langpacks is still required, keeping it'
find /usr/share/locale -mindepth 1 -maxdepth 1 -type d ! -name 'en*' -exec rm -rf {} +
%end

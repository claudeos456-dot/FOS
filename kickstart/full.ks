# Full edition: every font and language Fedora packages.
%packages @PKG_OPTIONS@
*-fonts
# old bitmap formats that conflict with their -opentype-fonts twins (also matched above)
-bitmap-console-fonts
-bitmap-fangsongti-fonts
-bitmap-fixed-fonts
-bitmap-lucida-typewriter-fonts
-ucs-miscfixed-fonts
kernel-modules-extra
nvidia-gpu-firmware
-texlive*
glibc-all-langpacks
langpacks-*
firefox-langpacks
# input methods
ibus
ibus-anthy
ibus-chewing
ibus-hangul
ibus-libpinyin
ibus-m17n
ibus-table-chinese-*
ibus-typing-booster
# spelling, hyphenation and autocorrect for all languages
hunspell-*
hyphen-*
autocorr-*
%end

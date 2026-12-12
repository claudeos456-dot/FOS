#!/usr/bin/env bash
# Build the Feather OS ISO.  Needs a Debian/Ubuntu host (or the Docker/GitHub Actions route in README.md).
#   ./build.sh                    # 64-bit, Debian 13 "trixie"
#   FOS_SUITE=bookworm FOS_ARCH=i386 ./build.sh   # 32-bit PCs (needs Debian 12 or older, see README)
set -euo pipefail
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || exec sudo -E "$0" "$@"

export FOS_SUITE="${FOS_SUITE:-trixie}" FOS_ARCH="${FOS_ARCH:-amd64}"

if ! command -v lb >/dev/null; then
  apt-get update
  apt-get install -y live-build debootstrap squashfs-tools xorriso mtools dosfstools \
      isolinux syslinux-common syslinux-utils grub-pc-bin grub-efi-amd64-bin grub-efi-amd64-signed shim-signed
fi

# regenerate logos/icons, then fill in any binary images missing from the repo (wallpaper, installer art)
python3 tools/gen_assets.py
python3 tools/fallback_assets.py

lb clean || true
lb config
lb build 2>&1 | tee build.log

iso=$(ls -1 *.iso | head -n1)
mv "$iso" "feather-os-1.0-${FOS_ARCH}.iso"
ls -lh feather-os-1.0-*.iso
echo "Done. Boot it in VMware: New VM -> Installer disc image file (ISO) -> Linux / Debian 12 or 13 64-bit."

#!/usr/bin/env bash
# Build a Feather OS live ISO on Fedora 45.
#   sudo ./build.sh minimal
#   sudo ./build.sh full
# On another system use the container route in README.md.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
edition=${1:-}
case "$edition" in
    minimal) root_mb=12288; limit=3072; name=Minimal; options="--excludedocs --exclude-weakdeps --inst-langs=en_US" ;;
    full)    root_mb=20480; limit=5120; name=Full;    options="--excludedocs --exclude-weakdeps" ;;
    *) echo "usage: $0 minimal|full" >&2; exit 2 ;;
esac
[ "$(id -u)" = 0 ] || { echo "run as root: sudo $0 $edition" >&2; exit 1; }
. /etc/os-release
[ "$ID" = fedora ] && [ "$VERSION_ID" = 45 ] || { echo "needs Fedora 45 (see the container route in README.md)" >&2; exit 1; }
if command -v getenforce >/dev/null && [ "$(getenforce)" = Enforcing ]; then
    echo "SELinux is enforcing; run 'setenforce 0' for the build, then turn it back on." >&2; exit 1
fi
command -v livemedia-creator >/dev/null && command -v ksflatten >/dev/null && \
    [ -x /usr/sbin/load_policy ] || \
    dnf install -y lorax lorax-lmc-novirt pykickstart anaconda-tui policycoreutils

work=$here/out/$edition
rm -rf "${here:?}/out/${edition:?}"      # only this edition's own build folder
mkdir -p "$work/ks" "$work/tmp"          # the large temporary image stays on the project's disk
# base + edition; the %include keeps one copy of the shared definition
for f in base "$edition"; do
    sed -e "s|@SRC@|$here|g" -e "s|@ROOT_MB@|$root_mb|g" -e "s|@PKG_OPTIONS@|$options|g" \
        -e "s|@EDITION@|$name|g" "$here/kickstart/$f.ks" > "$work/ks/$f.ks"
done
printf '%%include base.ks\n%%include %s.ks\n' "$edition" > "$work/ks/all.ks"
(cd "$work/ks" && ksflatten --version F45 -c all.ks -o flat.ks)

rm -f /tmp/feather-installed-mb
livemedia-creator --make-iso --no-virt --ks "$work/ks/flat.ks" --releasever 45 \
    --project "Feather OS" --volid "FEATHER45_${edition^^}" --iso-only \
    --iso-name "feather-os-2.0-$edition-x86_64.iso" --resultdir "$work/iso" \
    --compression xz --tmp "$work/tmp" --logfile "$work/logs/livemedia.log"

iso=$(find "$work/iso" -name '*.iso' | head -n1)
mv "$iso" "$here/out/"
echo
echo "ISO:            $here/out/$(basename "$iso") ($(du -h "$here/out/$(basename "$iso")" | cut -f1))"
if [ -r /tmp/feather-installed-mb ]; then
    used=$(cat /tmp/feather-installed-mb)
    cp /tmp/feather-package-sizes.txt "$here/out/$edition-package-sizes.txt"
    packed=$((used * 6 / 10 + 500))      # btrfs compression (about 0.6) plus /boot and EFI
    echo "Unpacked image: $used MB. Estimated on disk after install: $packed MB (target $limit MB)"
    [ "$packed" -le "$limit" ] || echo "WARNING: likely over the $edition disk target; see out/$edition-package-sizes.txt"
fi

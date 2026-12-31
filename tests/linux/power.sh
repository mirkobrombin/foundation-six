#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Runs power.c on SIX with a disk that writes everything down, after build.sh, takes the power away at moments by
# chance, and looks at each of these disks with SIX. What a program waited for has to be there, and the disk is whole.
# It needs f2fs-tools and bwrap.
#   tests/linux/power.sh KEYS [SEED [MOMENTS [STEPS]]]
set -eu
keys=$1 seed=${2:-1} moments=${3:-12} steps=${4:-300}
cd "$(dirname "$0")/../.."
work=$PWD/build/power
rm -rf "$work"
mkdir -p "$work/disk/root/data" "$work/disk/root/bin" "$work/box" "$work/pack" "$work/over"
cc -O1 -static -Wall -Wextra -o "$work/disk/root/bin/power" tests/linux/power.c
cage() { bwrap --unshare-user --uid 0 --gid 0 --dev-bind / / "$@"; }
truncate -s 128M "$work/image"
mkfs.f2fs -q -O extra_attr,inode_checksum,sb_checksum "$work/image" > /dev/null
cage sload.f2fs -P -f "$work/disk" -t / "$work/image" > "$work/sload"
cp build/bundle/personality "$work/box/"
echo /root > "$work/box/disk"
(cd "$work/over" && find . | cage cpio -o -H newc --quiet) > "$work/box/root.cpio"
pack() {
    printf '/bin/power\n%s\n' "$2" > "$work/box/start"
    [ -z "${3:-}" ] || echo "$3" >> "$work/box/start"
    (cd "$work/box" && printf 'disk\npersonality\nroot.cpio\nstart\n' | cpio -o -H newc --quiet) > "$work/pack/box"
    system/make.sh "$work/$1.cpio" "$keys" system/disk.services "$work/pack/box"
}
pack write "$steps" "$seed"
pack show show
cp --sparse=always "$work/image" "$work/first"
truncate -s 0 "$work/log"
BUNDLE=$work/write.cpio ./run.sh -blockdev "driver=file,filename=$work/image,node-name=plain" \
    -blockdev "driver=file,filename=$work/log,node-name=log" \
    -blockdev "driver=blklogwrites,file=plain,log=log,node-name=disk,log-super-update-interval=1" \
    -device virtio-blk-pci,drive=disk,iommu_platform=on,disable-legacy=on | tr -d '\r' > "$work/said" || true
if ! grep -q '^power: all written' "$work/said"; then
    tail -n 20 "$work/said"
    echo "power: WRONG, not all was written"
    exit 1
fi
wrong=0
for number in $(seq "$moments"); do
    python3 tests/linux/power.py cut "$work/first" "$work/log" "$work/cut" "$seed" "$number"
    disk=$work/cut.$number
    READONLY=off system/run.sh "$work/show.cpio" "$disk" | tr -d '\r' > "$work/shown.$number" || true
    python3 tests/linux/power.py judge "$work/log" "$work/said" "$seed" "$number" "$work/shown.$number" || wrong=1
    if grep '^files:\|still has bytes' "$work/shown.$number"; then wrong=1; fi
    if ! fsck.f2fs --dry-run "$disk" > "$work/check" 2>&1 || grep -qi '\[Fail\]' "$work/check"; then
        cp "$work/check" "$work/check.$number"
        echo "moment $number: WRONG, the disk is damaged"
        wrong=1
        continue
    fi
    rm "$disk"
done
if [ "$wrong" = 0 ]; then
    echo "power: $moments moments, and all that was kept is there"
    [ -n "${KEEP:-}" ] || rm -r "$work"
else
    echo "power: WRONG"
    exit 1
fi

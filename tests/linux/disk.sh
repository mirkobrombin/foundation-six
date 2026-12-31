#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Runs disk.c and room.c on this Linux and on SIX, where the files come from a disk with F2FS, after build.sh. Both have to say the
# same, also after SIX began anew with that disk. It needs f2fs-tools and bwrap, and a static shell.
#   tests/linux/disk.sh SHELL KEYS
set -eu
shell=$(realpath "$1") keys=$2
cd "$(dirname "$0")/../.."
work=$PWD/build/linuxdisk
[ ! -e "$work" ] || chmod -R u+rwX "$work"
rm -rf "$work"
mkdir -p "$work/disk/root/data/many" "$work/disk/root/data/folder/deep/er" "$work/disk/root/bin" "$work/disk/root/tmp" \
    "$work/over/data" "$work/box"
cc -O1 -static -o "$work/disk/root/bin/disk" tests/linux/disk.c
cc -O1 -static -o "$work/disk/root/bin/room" tests/linux/room.c
cp "$shell" "$work/disk/root/bin/sh"
data=$work/disk/root/data
echo "a few words" > "$data/small"
: > "$data/empty"
printf '#!/bin/sh\necho "script $0 $# $2"\nexit 7\n' > "$data/script"
seq 700000 > "$data/large"
head -c 1048576 "$data/large" > "$data/even"
head -c 1044480 "$data/large" > "$data/exact"
head -c 200000 /dev/zero > "$data/zeros"
truncate -s 3000000 "$data/holes"
echo end >> "$data/holes"
echo "one of two names" > "$data/twin"
ln "$data/twin" "$data/folder/other-twin"
echo other > "$data/other"
ln -s ../small "$data/folder/up"
ln -s /data/folder "$data/link"
ln -s nowhere "$data/nowhere"
ln -s "$(printf 'x%.0s' $(seq 250))/$(printf 'y%.0s' $(seq 250))" "$data/long"
echo deep > "$data/folder/deep/er/file"
for number in $(seq 3000); do echo "$number" > "$data/many/a file with the number $number"; done
echo "on the disk" > "$data/both"
chmod 4755 "$data/script"
chmod 1777 "$data/folder"
chmod 600 "$data/other"
# The tool for the disk forgets parts of a second.
find "$data" -exec touch -h -d '2020-02-03 04:05:06 UTC' {} +
# What is in the archive wins, and a folder there gets what the disk has in it.
echo "in the archive" > "$work/over/data/both"
# Files with several names, whose bytes come with only one of them in an archive of GNU cpio.
seq 5000 > "$work/over/data/three"
ln "$work/over/data/three" "$work/over/data/one of three"
ln "$work/over/data/three" "$work/over/data/two of three"
: > "$work/over/data/nothing"
ln "$work/over/data/nothing" "$work/over/data/nothing again"
find "$work/over/data" -exec touch -d '2021-02-03 04:05:06 UTC' {} +
cage() { bwrap --unshare-user --uid 0 --gid 0 --dev-bind / / "$@"; }
truncate -s 1200M "$work/image"
mkfs.f2fs -q -O extra_attr,inode_checksum,sb_checksum "$work/image" > /dev/null
cage sload.f2fs -P -f "$work/disk" -t / "$work/image" > "$work/sload"
cp build/bundle/personality "$work/box/"
echo /bin/disk > "$work/box/start"
echo /root > "$work/box/disk"
(cd "$work/over" && find . | cage cpio -o -H newc --quiet) > "$work/box/root.cpio"
mkdir "$work/pack"
# Runs what the archive names on SIX. The files stay for the next time.
six() {
    (cd "$work/box" && printf 'disk\npersonality\nroot.cpio\nstart\n' | cpio -o -H newc --quiet) > "$work/pack/box"
    system/make.sh "$work/bundle.cpio" "$keys" system/disk.services "$work/pack/box"
    READONLY=off system/run.sh "$work/bundle.cpio" "$work/image" | tr -d '\r' > "$work/said$1" || true
    # A service that ends leaves nothing, and no change fails.
    if grep '^files:\|still has bytes' "$work/said$1"; then
        echo "disk: WRONG, the files of the machine complain"
        exit 1
    fi
    if ! fsck.f2fs --dry-run "$work/image" > "$work/check$1" 2>&1 || grep -qi '\[Fail\]' "$work/check$1"; then
        tail -n 30 "$work/check$1"
        echo "disk: WRONG, the disk is damaged"
        exit 1
    fi
    sed -n '/^\/data \|^room: /,/^linux: the first process/p' "$work/said$1"
}
linux() {
    code=0
    bwrap --unshare-all --die-with-parent --uid 0 --gid 0 --cap-add ALL --bind "$work/disk/root" / --dev /dev \
        --proc /proc "$@" || code=$?
    echo "linux: the first process ended with $code"
}
six 1 > "$work/six"
printf '/bin/disk\nagain\n' > "$work/box/start"
six 2 >> "$work/six"
# More than there is memory for.
echo /bin/room > "$work/box/start"
six 3 >> "$work/six"
cp -a "$work/over/data/." "$data/"
touch -r "$work/over/data" "$data"
linux /bin/disk > "$work/linux"
linux /bin/disk again >> "$work/linux"
linux /bin/room >> "$work/linux"
if diff "$work/linux" "$work/six" > "$work/diff"; then
    echo "disk: the same on both, $(wc -l < "$work/linux") lines"
    chmod -R u+rwX "$work"
    rm -r "$work"
else
    head -n 20 "$work/diff"
    echo "disk: WRONG, < is Linux and > is SIX"
    exit 1
fi

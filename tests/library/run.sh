#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Runs two ordinary programs and one that does COUNT things by chance on Linux and on SIX in a virtual machine, and
# compares what they said, after tests/library/build.sh. It needs f2fs-tools, and this folder has to be on F2FS,
# because the sizes and times of folders differ between the file systems of Linux.
#   tests/library/run.sh KEYS SEED COUNT
set -eu
keys=$(realpath "$1") seed=$2 count=$3
cd "$(dirname "$0")/../.."
work=$PWD/build/library/run
[ ! -d "$work" ] || chmod -R u+rwx "$work"
rm -rf "$work"
mkdir -p "$work/usual" "$work/library" "$work/chatter"
if [ "$(stat -f -c %T "$work")" != f2fs ]; then
    echo "$work is not on F2FS"
    exit 2
fi

place=iommu_platform=on,disable-legacy=on
[ "${FENCE:-intel}" = none ] && place=disable-legacy=on
# A network of its own, from which nothing leaves the machine.
card="-netdev user,id=net,restrict=on -device virtio-net-pci,netdev=net,$place"

inet="inet  inet  64   0     5 door gate:net"

# start NAME WORDS...: runs a program on SIX. What all said is in the file `output` then.
start() {
    name=$1
    shift
    words=
    for word in "$@"; do words="$words word:$word"; done
    cat > "$work/services" <<END
disk  disk  64   0     5 board door
files files 288  16386 5 gate:disk door clock keep:641
net   net   16   0     5 board door
$inet
names names 16   0     5 door gate:inet
$name $name 1024 -     0 change:files clock+ gate:inet+ gate:names+$words
END
    system/make.sh "$work/bundle.cpio" "$keys" "$work/services"
    rm -f "$work/disk"
    truncate -s 300M "$work/disk"
    # As most systems make it today. The sizes of folders depend on it.
    mkfs.f2fs -q -O extra_attr,inode_checksum,sb_checksum "$work/disk" > /dev/null
    READONLY=off LIMIT=${LIMIT:-60} system/run.sh "$work/bundle.cpio" "$work/disk" $card | tr -d '\r' > "$work/output"
}

# compare NAME WORDS...: what the program said on Linux is in NAME.linux, and what it says on SIX has to be the same.
compare() {
    start "$@"
    # Each program begins with the word BEGIN and ends with the word END. The services speak in between.
    sed -n '/^BEGIN$/,/^END$/p' "$work/output" | grep -av '^disk: \|^files: \|^net: \|^inet: \|^names: ' > "$work/$name.six"
    sed -n '/^BEGIN$/,/^END$/p' "$work/$name.linux" > "$work/expected"
    lines=$(wc -l < "$work/expected")
    if [ "$lines" -gt 2 ] && cmp "$work/expected" "$work/$name.six"; then
        # What is wrong after the end, such as memory that nobody gave back.
        if grep -a "panic\|stopped: " "$work/output" "$work/$name.linux"; then exit 1; fi
        echo "$name: ok, $lines lines"
    else
        echo "$name: wrong"
        diff "$work/expected" "$work/$name.six" | head -40
        exit 1
    fi
}

(cd "$work/usual" && umask 022 && "$work/../usual" > "$work/usual.linux" 2>&1)
(cd "$work/library" && unshare -r "$work/../test" "$seed" "$count" < /dev/null > "$work/library.linux" 2>&1)
(cd "$work/chatter" && umask 022 && "$work/../chatter" > "$work/chatter.linux" 2>&1)
compare usual
compare chatter
compare library "$seed" "$count"

# The service for the network fails every 300 milliseconds. All that wait hear of it, and the port stays open.
inet="inet  frail 128  300   1000 file:inet door+ gate:net+"
start chatter survive
sed -n '/^BEGIN$/,/^END$/p' "$work/output" | grep -a '^answered\|^whole\|^heard\|^left\|panic'
heard=$(sed -n 's/^heard \([0-9]*\) ms.*/\1/p' "$work/output")
falls=$(grep -ac 'inet ended' "$work/output" || true)
if [ "$falls" -gt 10 ] && [ "${heard:-0}" -gt 2000 ] && grep -aq 'whole [1-9][0-9]*, broken [1-9][0-9]*, late 0$' "$work/output" &&
    grep -aq 'left: 0 0 0 0 0$' "$work/output"; then
    echo "chatter: ok, the network failed $falls times"
else
    echo "chatter: wrong, the network failed $falls times"
    exit 1
fi

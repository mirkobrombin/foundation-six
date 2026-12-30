#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Runs an ordinary program and one that does COUNT things by chance on Linux and on SIX in a virtual machine, and
# compares what they said, after tests/library/build.sh. It needs f2fs-tools, and this folder has to be on F2FS,
# because the sizes and times of folders differ between the file systems of Linux.
#   tests/library/run.sh KEYS SEED COUNT
set -eu
keys=$(realpath "$1") seed=$2 count=$3
cd "$(dirname "$0")/../.."
work=$PWD/build/library/run
[ ! -d "$work" ] || chmod -R u+rwx "$work"
rm -rf "$work"
mkdir -p "$work/usual" "$work/library"
if [ "$(stat -f -c %T "$work")" != f2fs ]; then
    echo "$work is not on F2FS"
    exit 2
fi

# compare NAME WORDS...: what the program said on Linux is in NAME.linux, and what it says on SIX has to be the same.
compare() {
    name=$1
    shift
    words=
    for word in "$@"; do words="$words word:$word"; done
    cat > "$work/services" <<END
disk  disk  64   0     5 board door
files files 288  16386 5 gate:disk door clock keep:641
$name $name 1024 -     0 change:files clock+$words
END
    system/make.sh "$work/bundle.cpio" "$keys" "$work/services"
    rm -f "$work/disk"
    truncate -s 300M "$work/disk"
    # As most systems make it today. The sizes of folders depend on it.
    mkfs.f2fs -q -O extra_attr,inode_checksum,sb_checksum "$work/disk" > /dev/null
    READONLY=off LIMIT=${LIMIT:-60} system/run.sh "$work/bundle.cpio" "$work/disk" | tr -d '\r' > "$work/output"
    # Each program begins with the word BEGIN and ends with the word END. The services speak in between.
    sed -n '/^BEGIN$/,/^END$/p' "$work/output" | grep -av '^disk: \|^files: ' > "$work/$name.six"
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
compare usual
compare library "$seed" "$count"

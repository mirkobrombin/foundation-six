#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Does the same things by chance on Linux and on SIX in a virtual machine, and compares what they answered, after
# tests/library/build.sh. It needs f2fs-tools.
#   tests/library/run.sh KEYS SEED COUNT
set -eu
keys=$(realpath "$1") seed=$2 count=$3
cd "$(dirname "$0")/../.."
work=$PWD/build/library/run
[ ! -d "$work" ] || chmod -R u+rwx "$work"
rm -rf "$work"
mkdir -p "$work/first" "$work/linux"
(cd "$work/first" && "$work/../test" 1 0 < /dev/null > /dev/null 2>&1) || true
(cd "$work/linux" && unshare -r "$work/../test" "$seed" "$count" < "$work/input" > "$work/on-linux" 2>&1)
cat > "$work/services" <<END
disk    disk    64   0     5 board door
files   files   288  16386 5 gate:disk door clock keep:641
library library 1024 -     0 change:files clock+ word:$seed word:$count
END
system/make.sh "$work/bundle.cpio" "$keys" "$work/services"
truncate -s 300M "$work/disk"
mkfs.f2fs -q "$work/disk" > /dev/null
READONLY=off LIMIT=${LIMIT:-60} system/run.sh "$work/bundle.cpio" "$work/disk" > "$work/output"
# What the test says begins with this line, and END is the last one.
tr -d '\r' < "$work/output" | sed -n '/^printed first/,/^END$/p' > "$work/on-six"
if cmp "$work/on-linux" "$work/on-six"; then echo "ok, $(wc -l < "$work/on-six") lines"; else
    diff "$work/on-linux" "$work/on-six" | head -40
    exit 1
fi

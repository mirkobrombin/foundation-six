#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Makes the disk with F2FS for the tests of programs with the runtime, after build.sh. It needs f2fs-tools.
set -eu
cd "$(dirname "$0")/../.."
rm -rf build/native/tree build/native/disk
mkdir -p build/native/tree/bin build/native/tree/folder/below
cp build/bundle/native build/native/tree/bin/
printf 'first line\nsecond line\n' > build/native/tree/text
seq 200000 > build/native/tree/numbers
python3 tests/native/numbers.py > build/native/tree/reals
ln -s text build/native/tree/link
ln -s back build/native/tree/around
ln -s around build/native/tree/back
truncate -s 128M build/native/disk
mkfs.f2fs -q build/native/disk > /dev/null
sload.f2fs -f build/native/tree -t / build/native/disk > /dev/null

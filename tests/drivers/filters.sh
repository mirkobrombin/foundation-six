#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Runs filters.c on this Linux and on SIX, after build.sh. Both have to say the same.
set -eu
cd "$(dirname "$0")/../.."
work=build/drivers/filters
mkdir -p $work/root/tmp $work/box
cc -O1 -static -pthread -o $work/root/filters tests/drivers/filters.c
(cd $work/root && ./filters) > $work/linux
(cd $work/root && find . | sort | cpio -o -H newc --quiet) > $work/box/root.cpio
cp build/bundle/personality $work/box/
cp build/bundle/linux $work/box/first
echo /filters > $work/box/start
(cd $work/box && printf 'first\npersonality\nroot.cpio\nstart\n' | cpio -o -H newc --quiet) > $work/bundle.cpio
BUNDLE=$PWD/$work/bundle.cpio ./run.sh | tr -d '\r' | grep -av '^linux: \|^six\|^SIX' > $work/six || true
diff $work/linux $work/six && echo "the same on both"

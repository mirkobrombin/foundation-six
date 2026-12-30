#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Runs filters.c, or another test named without its ending, on this Linux and on SIX, after build.sh.
# Both have to say the same.
set -eu
cd "$(dirname "$0")/../.."
name=${1:-filters}
work=build/drivers/$name
source=tests/drivers/$name.c
[ -e "$source" ] || source=tests/linux/$name.c
mkdir -p $work/root/tmp $work/box
cc -O1 -static -pthread -o $work/root/$name "$source"
(cd $work/root && ./$name) > $work/linux
(cd $work/root && find . | sort | cpio -o -H newc --quiet) > $work/box/root.cpio
cp build/bundle/personality $work/box/
cp build/bundle/linux $work/box/first
echo /$name > $work/box/start
(cd $work/box && printf 'first\npersonality\nroot.cpio\nstart\n' | cpio -o -H newc --quiet) > $work/bundle.cpio
BUNDLE=$PWD/$work/bundle.cpio ./run.sh | tr -d '\r' | grep -av '^linux: \|^six\|^SIX\|^page fault of the core\|^first ended\|^no program is left' > $work/six || true
diff $work/linux $work/six && echo "the same on both"

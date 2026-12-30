#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Runs the program on Linux and on SIX in a virtual machine and compares what they said, after tests/curves/build.sh.
#   tests/curves/run.sh KEYS
set -eu
keys=$(realpath "$1")
cd "$(dirname "$0")/../.."
work=build/curves
build/curves/test > "$work/expected"
echo 'curves curves 64 - 0' > "$work/services"
system/make.sh "$work/bundle.cpio" "$keys" "$work/services"
truncate -s 1M "$work/disk"
system/run.sh "$work/bundle.cpio" "$work/disk" | tr -d '\r' > "$work/output"
sed -n '/^BEGIN$/,/^END$/p' "$work/output" > "$work/said"
[ "$(wc -l < "$work/expected")" = 31 ] && cmp "$work/expected" "$work/said" && ! grep -a panic "$work/output" ||
    { diff "$work/expected" "$work/said" || tail -20 "$work/output"; exit 1; }
echo "curves: ok, 29 functions"

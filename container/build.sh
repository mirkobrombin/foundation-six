#!/usr/bin/env bash
# SPDX-License-Identifier: MPL-2.0
# Builds the Linux of a container: a program for Linux that has nothing but drivers. Its sources come from kernel.org and
# stay apart from this repository.
#   build.sh SOURCE OUTPUT [JOBS]
# SOURCE is an unpacked linux-7.3.11. The program becomes OUTPUT/linux.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
source=$(cd "$1" && pwd)
mkdir -p "$2"
output=$(cd "$2" && pwd)
jobs=${3:-2}

[ "$(make -s -C "$source" kernelversion)" = 7.3.11 ] || { echo "build.sh: this is not Linux 7.3.11" >&2; exit 1; }

part=$source/arch/um/drivers
mkdir -p "$part/six"
for file in Makefile six.h six_kern.c six_user.c; do
    cmp -s "$here/$file" "$part/six/$file" || cp "$here/$file" "$part/six/$file"
done
grep -q '^obj-y += six/$' "$part/Makefile" || sed -i '/^obj-y := /a obj-y += six/' "$part/Makefile"

make -s -C "$source" ARCH=um O="$output" KCONFIG_ALLCONFIG="$here/config" allnoconfig
while IFS='=' read -r name value; do
    [ -z "$name" ] || grep -q "^$name=$value$" "$output/.config" || { echo "build.sh: $name is missing" >&2; exit 1; }
done < "$here/config"
# The usual place of the program lies where a part of SIX is in every program for Linux.
make -s -j"$jobs" -C "$source" ARCH=um O="$output" START=0x10000000 linux
strip -o "$output/linux.small" "$output/linux"

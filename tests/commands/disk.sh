#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Makes the disk with the commands and the cases, after tests/commands/build.sh. It needs f2fs-tools.
#   tests/commands/disk.sh CASES [ZONE FILE]
# Some cases ask for files of the next hour, so the machine starts with the time of the record:
#   system/run.sh build/commands/bundle.cpio build/commands/disk -rtc base="$(date -u -r CASES +%FT%T)"
set -eu
cases=$(realpath "$1") zone=${2:-/usr/share/zoneinfo/Europe/Rome}
cd "$(dirname "$0")/../.."
tree=build/commands/tree disk=build/commands/disk
rm -rf "$tree" "$disk"
mkdir -p "$tree/bin" "$tree/etc" "$tree/usr/share/zoneinfo/Europe"
cp build/commands/bin/* "$tree/bin/"
if [ -d build/commands/tools ]; then
    mkdir -p "$tree/usr/bin"
    cp build/commands/tools/* "$tree/usr/bin/"
fi
cp "$cases" "$tree/cases"
cp "$zone" "$tree/usr/share/zoneinfo/Europe/Rome"
printf 'root:x:0:0::/:/bin/sh\nada:x:1000:1000::/:/bin/sh\n' > "$tree/etc/passwd"
printf 'root:x:0:\nada:x:1000:\n' > "$tree/etc/group"
truncate -s 1G "$disk"
mkfs.f2fs -q "$disk" > /dev/null
sload.f2fs -f "$tree" -t / "$disk" > /dev/null

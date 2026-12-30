#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Makes the disk for the test of the compositor, with the keymap and other files on it. It needs f2fs-tools.
#   tests/compositor/disk.sh DISK [FILE...]
set -eu
disk=$(realpath "$1") tree=$(realpath "$(dirname "$0")/../..")/build/compositor/tree
rm -rf "$tree" "$disk"
mkdir -p "$tree"
shift
[ $# = 0 ] || cp "$@" "$tree/"
cd "$(dirname "$0")/../.."
cp desktop/keys/us.xkb "$tree/"
truncate -s 300M "$disk"
mkfs.f2fs -q -O extra_attr,inode_checksum,sb_checksum "$disk" > /dev/null
sload.f2fs -f "$tree" -t / "$disk" > /dev/null

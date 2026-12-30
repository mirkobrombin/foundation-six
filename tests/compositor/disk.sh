#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Makes the disk for the test of the compositor, with the keymap on it. It needs f2fs-tools.
#   tests/compositor/disk.sh DISK
set -eu
disk=$(realpath "$1")
cd "$(dirname "$0")/../.."
tree=build/compositor/tree
rm -rf "$tree" "$disk"
mkdir -p "$tree"
cp desktop/keys/us.xkb "$tree/"
truncate -s 300M "$disk"
mkfs.f2fs -q -O extra_attr,inode_checksum,sb_checksum "$disk" > /dev/null
sload.f2fs -f "$tree" -t / "$disk" > /dev/null

#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Starts a packed system in a virtual machine with a disk, and shows its serial line.
#   system/run.sh BUNDLE DISK [more arguments for QEMU]
# FENCE, PROCESSORS, MEMORY, ACCEL, and LIMIT mean the same as for run.sh.
bundle=$(realpath "$1") disk=$(realpath "$2")
shift 2
place=iommu_platform=on,disable-legacy=on
[ "${FENCE:-intel}" = none ] && place=disable-legacy=on
BUNDLE=$bundle exec "$(dirname "$0")/../run.sh" \
    -drive "file=$disk,if=none,id=disk,format=raw,cache=unsafe,readonly=${READONLY:-on}" \
    -device "virtio-blk-pci,drive=disk,$place" "$@"

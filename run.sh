#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Starts what build.sh made in a virtual machine and shows its serial line. Ends with 0 when the
# core ended by itself. ACCEL=tcg runs without the help of the
# processor, MEMORY sets its megabytes, PROCESSORS how many it has.
cd "$(dirname "$0")"
accel=${ACCEL:-kvm}
[ "$accel" = kvm ] && cpu=host || cpu=max
timeout "${LIMIT:-60}" qemu-system-x86_64 -machine q35 -accel "$accel" -cpu "$cpu" -m "${MEMORY:-256}" -smp "${PROCESSORS:-4}" \
    -kernel build/six -initrd build/bundle.cpio -nodefaults -display none -serial stdio \
    -no-reboot -device isa-debug-exit,iobase=0xf4,iosize=4 "$@"
[ $? = 1 ]

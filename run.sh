#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Starts what build.sh made in a virtual machine and shows its serial line. Ends with 0 when the
# core ended by itself. ACCEL=tcg runs without the help of the
# processor, MEMORY sets its megabytes, PROCESSORS how many it has. FENCE is what stands around its
# devices: intel, amd, or none. COARSE=1 takes the precise timer of the processors away.
cd "$(dirname "$0")"
accel=${ACCEL:-kvm}
[ "$accel" = kvm ] && cpu=host || cpu=max
[ -n "${COARSE:-}" ] && cpu=$cpu,tsc-deadline=off
chip=on
case ${FENCE:-intel} in
    intel) fence='-device intel-iommu,intremap=on'; chip=split ;;
    amd) fence='-device amd-iommu,intremap=on,xtsup=on,dma-remap=on'; chip=split ;;
    none) fence= ;;
esac
timeout "${LIMIT:-60}" qemu-system-x86_64 -machine "q35,kernel-irqchip=$chip" $fence \
    -device edu,dma_mask=0xffffffffff -accel "$accel" -cpu "$cpu" -m "${MEMORY:-256}" -smp "${PROCESSORS:-4}" \
    -kernel build/six -initrd "${BUNDLE:-build/bundle.cpio}" -nodefaults -display none -serial stdio \
    -no-reboot -device isa-debug-exit,iobase=0xf4,iosize=4 "$@"
[ $? = 1 ]

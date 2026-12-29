#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Makes one file for the firmware of a PC out of the loader, the core, and an archive of first programs.
#   boot/build.sh ARCHIVE OUTPUT.efi [KEY.pem CERTIFICATE.pem]
# With a key it is signed for Secure Boot. build.sh and linux/build.sh come first.
set -eu
bundle=$(realpath "$1") output=$(realpath -m "$2") key=${3:+$(realpath "$3")} proof=${4:+$(realpath "$4")}
cd "$(dirname "$0")/.."
compiler=${FOUNDATIONC:-foundationc}
if [ ! -e build/boot2 ] || [ -n "$(find boot -newer build/boot2 -type f | head -1)" ]; then
    "$compiler" package resolve boot --target freestanding > /dev/null
    for place in 1 2; do
        sed "s/PLACE/0x${place}0000000/g" boot/boot.ld > build/boot$place.ld
        "$compiler" build-image boot -o build/boot$place --script build/boot$place.ld --pic \
            --triple x86_64-unknown-none-elf --native boot/start.S
        rm build/boot$place.ld
    done
fi
build/tool efi "$output" build/boot1 build/boot2 build/six "$bundle"
if [ -n "$key" ]; then sbsign --key "$key" --cert "$proof" --output "$output" "$output"; fi

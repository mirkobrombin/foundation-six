#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# start.sh KERNEL FILES [WORDS]: starts a Linux kernel with its first files as a guest of SIX. The settings are those
# of run.sh. The processor has to help with guests in guests, or ACCEL=tcg does without.
set -e
cd "$(dirname "$0")/../.."
made=build/host.$$
mkdir -p "$made"
trap 'rm -r "$made"' EXIT
cp build/bundle/host "$made/first"
cp "$1" "$made/kernel"
cp "$2" "$made/files"
printf '%s\0' "${3:-console=ttyS0 earlyprintk=serial panic=-1 reboot=k acpi=off}" > "$made/words"
(cd "$made" && printf '%s\n' first kernel files words | cpio -o -H newc --quiet) > "$made/bundle"
MEMORY=${MEMORY:-1024} BUNDLE=$made/bundle ./run.sh

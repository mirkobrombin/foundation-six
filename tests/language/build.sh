#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the test programs of the language that have an expected output, for SIX, and a system that runs them, after
# build.sh. A program that cannot be built yet is named, with what is missing. The disk comes from
# tests/commands/disk.sh with build/language/cases. Some programs start commands: USERLAND is the folder of the userland
# where they come from, and without it these programs go wrong. Others use the network, so the machine needs a card:
#   system/run.sh build/commands/bundle.cpio build/commands/disk -netdev user,id=net,restrict=on \
#       -device virtio-net-pci,netdev=net,iommu_platform=on,disable-legacy=on
#   tests/language/build.sh KEYS FOLDER [NAME...]
set -eu
keys=$(realpath "$1") folder=$(realpath "$2")
shift 2
cd "$(dirname "$0")/../.."
compiler=${FOUNDATIONC:-foundationc}
[ $# != 0 ] || set -- $(cd "$folder" && for file in *.out; do echo "${file%.out}"; done)
rm -rf build/commands/bin build/commands/tools build/language
mkdir -p build/commands/bin build/commands/tools build/language/log build/language/sysroot
# The runtime with what the cases of this folder ask for.
"$compiler" package resolve tests/language/driver --target freestanding > /dev/null
"$compiler" build-image tests/language/driver -o build/language/sysroot/foundation-runtime.bc \
    --triple x86_64-unknown-none-elf
cp runtime/program.ld build/language/sysroot/
export compiler folder
printf '%s\n' "$@" | xargs -P "${JOBS:-2}" -n 1 sh -c '
    "$compiler" build "$folder/$1.fn" --target six --sysroot build/language/sysroot -o "build/commands/bin/$1" \
        > "build/language/log/$1" 2>&1 || true' build
"$compiler" build tests/language/helper.fn --target six --sysroot build/language/sysroot -o build/commands/tools/helper
[ -z "${USERLAND:-}" ] || sh userland/build.sh "$USERLAND" build/commands/tools cat false head sleep true wc
python3 tests/language/cases.py "$folder" build/language/cases build/commands/bin
"$compiler" package resolve tests/commands --target six > /dev/null
"$compiler" build tests/commands --target six --sysroot build/sysroot -o build/bundle/commands
system/make.sh build/commands/bundle.cpio "$keys" tests/language/language.services

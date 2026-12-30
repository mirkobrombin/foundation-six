#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the runtime for programs with the target six into build/sysroot, which the compiler gets as --sysroot.
set -eu
cd "$(dirname "$0")/.."
compiler=${FOUNDATIONC:-foundationc}
for project in start load runtime; do
    "$compiler" package resolve "$project" --target freestanding > /dev/null
done
mkdir -p build/sysroot
"$compiler" build-image runtime -o build/sysroot/foundation-runtime.bc --triple x86_64-unknown-none-elf
cp runtime/program.ld build/sysroot/

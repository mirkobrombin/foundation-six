#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the tests for programs with the runtime, and a system that runs them, after build.sh. The disk comes from
# disk.sh.
#   tests/native/build.sh KEYS
set -eu
keys=$(realpath "$1")
cd "$(dirname "$0")/../.."
compiler=${FOUNDATIONC:-foundationc}
for project in start load runtime tests/native; do
    "$compiler" package resolve "$project" --target freestanding > /dev/null
done
"$compiler" build-image tests/native -o build/bundle/native --script runtime/program.ld \
    --triple x86_64-unknown-none-elf
mkdir -p build/native
system/make.sh build/native/bundle.cpio "$keys" tests/native/native.services

#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the program that runs the services on Linux.
set -eu
cd "$(dirname "$0")/.."
compiler=${FOUNDATIONC:-foundationc}
mkdir -p build
"$compiler" package resolve linux/tool --target freestanding > /dev/null
"$compiler" build-image linux/tool -o build/${OUT:-tool} --script linux/program.ld --triple x86_64-unknown-none-elf

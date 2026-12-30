#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds a program that runs the services on Linux: `tool` for files, `net` for the network.
set -eu
cd "$(dirname "$0")/.."
compiler=${FOUNDATIONC:-foundationc}
what=${WHAT:-tool}
mkdir -p build
"$compiler" package resolve "linux/$what" --target freestanding > /dev/null
"$compiler" build-image "linux/$what" -o "build/${OUT:-$what}" --script linux/program.ld --triple x86_64-unknown-none-elf

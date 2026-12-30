#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the program that compares library/ with the runtime for Linux, for both systems, after build.sh.
# FOUNDATIONC names a compiler that knows the target six.
#   tests/library/build.sh
set -eu
cd "$(dirname "$0")/../.."
compiler=${FOUNDATIONC:-foundationc}
runtime/build.sh
for system in linux six; do
    copy=build/library/$system
    rm -rf "$copy"
    mkdir -p "$copy"
    cp -r tests/library/source "$copy/"
    cp "tests/library/$system/given.fn" "$copy/source/"
    sed "s/^target linux$/target $system/" tests/library/foundation.package > "$copy/foundation.package"
    "$compiler" package resolve "$copy" --target "$system" > /dev/null
done
"$compiler" build build/library/linux --target linux -o build/library/test
"$compiler" build build/library/six --target six --sysroot build/sysroot -o build/bundle/library

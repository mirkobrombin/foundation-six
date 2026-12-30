#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the program that compares the functions of std.math for both systems, after build.sh.
# FOUNDATIONC names a compiler that knows the target six.
#   tests/curves/build.sh
set -eu
cd "$(dirname "$0")/../.."
compiler=${FOUNDATIONC:-foundationc}
runtime/build.sh
for system in linux six; do
    copy=build/curves/$system
    rm -rf "$copy"
    mkdir -p "$copy"
    cp -r tests/curves/source "$copy/"
    cp "tests/curves/$system/curves.fn" "$copy/source/"
    sed "s/^target linux$/target $system/" tests/curves/foundation.package > "$copy/foundation.package"
    [ $system = six ] || echo "dependency science.math 0.1.0 path ../../../science" >> "$copy/foundation.package"
    "$compiler" package resolve "$copy" --target "$system" > /dev/null
done
"$compiler" build build/curves/linux --target linux -o build/curves/test
"$compiler" build build/curves/six --target six --sysroot build/sysroot -o build/bundle/curves

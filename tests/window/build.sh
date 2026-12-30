#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the program with a window for SIX, and the same drawing for Linux, after build.sh.
# FOUNDATIONC names a compiler that knows the target six.
#   tests/window/build.sh DRAWING
# DRAWING is a folder with the packages browser.fonts, browser.raster, browser.shapes and those that they need.
set -eu
drawing=$(realpath "$1")
cd "$(dirname "$0")/../.."
compiler=${FOUNDATIONC:-foundationc}
runtime/build.sh
for system in linux six; do
    copy=build/window/$system
    rm -rf "$copy"
    mkdir -p "$copy"
    cp -r tests/window/source "$copy/"
    cp "tests/window/$system/main.fn" "$copy/source/"
    sed "s/^target linux$/target $system/" tests/window/foundation.package > "$copy/foundation.package"
    for name in encoding fonts raster shapes; do
        echo "dependency browser.$name 0.1.0 path $(realpath --relative-to="$copy" "$drawing/$name")" >> "$copy/foundation.package"
    done
    [ $system = linux ] || echo "dependency six.glass 0.1.0 path ../../../glass" >> "$copy/foundation.package"
    "$compiler" package resolve "$copy" --target "$system" > /dev/null
done
"$compiler" build build/window/linux --target linux -o build/window/draw
"$compiler" build build/window/six --target six --sysroot build/sysroot -o build/bundle/window

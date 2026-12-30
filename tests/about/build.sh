#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the program `about` for SIX, and the same drawing for Linux, after build.sh and tests/compositor/build.sh.
# FOUNDATIONC names a compiler that knows the target six.
#   tests/about/build.sh DRAWING
# DRAWING is a folder with the packages browser.fonts, browser.raster, browser.shapes and those that they need.
set -eu
drawing=$(realpath "$1")
cd "$(dirname "$0")/../.."
compiler=${FOUNDATIONC:-foundationc}
rm -rf build/about
mkdir -p build/about/six build/about/linux/source
cp -r programs/about/source build/about/six/
cp programs/about/source/card.fn tests/about/source/main.fn build/about/linux/source/
sed 's|path ../../|path ../../../|' programs/about/foundation.package > build/about/six/foundation.package
cp tests/about/foundation.package build/about/linux/
cp -r frame build/about/
for copy in build/about/frame build/about/linux build/about/six; do
    for name in encoding fonts raster shapes; do
        echo "dependency browser.$name 0.1.0 path $(realpath --relative-to="$copy" "$drawing/$name")" >> "$copy/foundation.package"
    done
done
for system in linux six; do
    echo "dependency six.frame 0.1.0 path ../frame" >> "build/about/$system/foundation.package"
    "$compiler" package resolve "build/about/$system" --target "$system" > /dev/null
done
"$compiler" build build/about/linux --target linux -o build/about/draw
"$compiler" build build/about/six --target six --sysroot build/sysroot -o build/bundle/about

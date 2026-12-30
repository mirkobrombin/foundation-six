#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds a form of foundation.ui for SIX, and the same drawing for Linux, after build.sh and tests/compositor/build.sh.
# FOUNDATIONC names a compiler that knows the target six and has foundation.ui of 1.8.
#   tests/interface/build.sh DRAWING
# DRAWING is a folder with the packages browser.fonts, browser.raster, browser.shapes and those that they need.
set -eu
drawing=$(realpath "$1")
cd "$(dirname "$0")/../.."
compiler=${FOUNDATIONC:-foundationc}
work=build/interface
rm -rf $work
for system in linux six; do
    mkdir -p $work/$system/form
    cp -r frame interface $work/$system/
    cp -r tests/interface/$system $work/$system/form/source
    for copy in $work/$system/*; do
        [ $copy != $work/$system/form ] || printf 'format foundation.package/v1\nname form\nversion 0.1.0\nsdk ^1.7.0\nsource source\ntarget %s\ndependency six.interface 0.1.0 path ../interface\ndependency six.frame 0.1.0 path ../frame\n' $system > $copy/foundation.package
        [ $copy != $work/$system/interface ] || echo "dependency six.frame 0.1.0 path ../frame" >> $copy/foundation.package
        for name in encoding fonts raster shapes; do
            echo "dependency browser.$name 0.1.0 path $(realpath --relative-to=$copy "$drawing/$name")" >> $copy/foundation.package
        done
    done
done
cp tests/interface/six/form.fn $work/linux/form/source/
# The window itself is only on SIX.
rm $work/linux/interface/source/run.fn
for name in call window; do
    echo "dependency six.$name 0.1.0 path ../../../../$name" >> $work/six/interface/foundation.package
done
for system in linux six; do "$compiler" package resolve $work/$system/form --target $system > /dev/null; done
"$compiler" build $work/linux/form --target linux -o $work/draw
"$compiler" build $work/six/form --target six --sysroot build/sysroot -o build/bundle/form

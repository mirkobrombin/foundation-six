#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the programs that compare library/ with the runtime for Linux, for both systems, after build.sh.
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
    for name in usual chatter; do
        ordinary=build/library/$name-$system
        rm -rf "$ordinary"
        cp -r "tests/library/$name" "$ordinary"
        sed -i "s/^target linux$/target $system/" "$ordinary/foundation.package"
    done
    for project in "$copy" build/library/usual-$system build/library/chatter-$system; do
        "$compiler" package resolve "$project" --target "$system" > /dev/null
    done
done
"$compiler" build build/library/linux --target linux -o build/library/test
"$compiler" build build/library/six --target six --sysroot build/sysroot -o build/bundle/library
for name in usual chatter; do
    "$compiler" build "build/library/$name-linux" --target linux -o "build/library/$name"
    "$compiler" build "build/library/$name-six" --target six --sysroot build/sysroot -o "build/bundle/$name"
done

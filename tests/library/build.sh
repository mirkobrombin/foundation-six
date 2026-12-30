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
    usual=build/library/usual-$system
    rm -rf "$usual"
    cp -r tests/library/usual "$usual"
    sed -i "s/^target linux$/target $system/" "$usual/foundation.package"
    for project in "$copy" "$usual"; do "$compiler" package resolve "$project" --target "$system" > /dev/null; done
done
"$compiler" build build/library/linux --target linux -o build/library/test
"$compiler" build build/library/six --target six --sysroot build/sysroot -o build/bundle/library
"$compiler" build build/library/usual-linux --target linux -o build/library/usual
"$compiler" build build/library/usual-six --target six --sysroot build/sysroot -o build/bundle/usual

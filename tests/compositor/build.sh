#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the compositor and the program with windows for its test, after build.sh.
# FOUNDATIONC names a compiler that knows the target six.
set -eu
cd "$(dirname "$0")/../.."
compiler=${FOUNDATIONC:-foundationc}
runtime/build.sh
for project in programs/compositor tests/compositor; do
    "$compiler" package resolve "$project" --target six > /dev/null
done
"$compiler" build programs/compositor --target six --sysroot build/sysroot -o build/bundle/compositor
"$compiler" build tests/compositor --target six --sysroot build/sysroot -o build/bundle/panes

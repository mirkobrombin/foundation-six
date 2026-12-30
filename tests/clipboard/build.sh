#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the program with a window for watch.py, after build.sh and tests/compositor/build.sh.
# FOUNDATIONC names a compiler that knows the target six.
set -eu
cd "$(dirname "$0")/../.."
compiler=${FOUNDATIONC:-foundationc}
"$compiler" package resolve tests/clipboard --target six > /dev/null
"$compiler" build tests/clipboard --target six --sysroot build/sysroot -o build/bundle/clip

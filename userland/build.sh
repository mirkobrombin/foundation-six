#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds commands of the userland for SIX, without Linux below them. FOUNDATIONC names a compiler that knows the
# target six.
#   userland/build.sh USERLAND OUTPUT NAME...
# The folder build/sysroot gets the runtime that every such program is linked with.
set -eu
here=$(realpath "$(dirname "$0")")
compiler=${FOUNDATIONC:-foundationc}
userland=$(realpath "$1") output=$2
shift 2
"$here/../runtime/build.sh"
mkdir -p "$output" "$here/../build"
sources=$here/../build/userland
sh "$here/prepare.sh" "$userland" "$sources"
for name in "$@"; do
    "$compiler" package resolve "$sources/programs/$name" --target six > /dev/null
    "$compiler" build "$sources/programs/$name" --target six --sysroot "$here/../build/sysroot" -o "$output/$name"
done

#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the test programs of the language that have an expected output, for SIX, and a system that runs them, after
# build.sh. A program that cannot be built yet is named, with what is missing. The disk comes from
# tests/commands/disk.sh with build/language/cases.
#   tests/language/build.sh KEYS FOLDER [NAME...]
set -eu
keys=$(realpath "$1") folder=$(realpath "$2")
shift 2
cd "$(dirname "$0")/../.."
compiler=${FOUNDATIONC:-foundationc}
[ $# != 0 ] || set -- $(cd "$folder" && for file in *.out; do echo "${file%.out}"; done)
rm -rf build/commands/bin build/language
mkdir -p build/commands/bin build/language/log
export compiler folder
printf '%s\n' "$@" | xargs -P "${JOBS:-2}" -n 1 sh -c '
    "$compiler" build "$folder/$1.fn" --target six --sysroot build/sysroot -o "build/commands/bin/$1" \
        > "build/language/log/$1" 2>&1 || true' build
python3 tests/language/cases.py "$folder" build/language/cases build/commands/bin
"$compiler" package resolve tests/commands --target six > /dev/null
"$compiler" build tests/commands --target six --sysroot build/sysroot -o build/bundle/commands
system/make.sh build/commands/bundle.cpio "$keys" tests/commands/commands.services

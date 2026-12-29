#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the core and the first programs into build/, or only what changed since the last time.
# FOUNDATIONC names the compiler, KEEP=1 keeps what the last build left.
set -eu
cd "$(dirname "$0")"
compiler=${FOUNDATIONC:-foundationc}
mkdir -p build/bundle

# The programs lock the text of the package that they share.
lock() {
    if [ -n "$(find call -newer "$1/foundation.lock" -type f | head -1)" ]
    then "$compiler" package resolve "$1" --target freestanding > /dev/null
    fi
}

# image NAME OUTPUT PROJECT SCRIPT INPUTS -- ARGUMENTS
image() {
    output=$1 project=$2 script=$3
    shift 3
    if [ -e "$output" ] && [ -z "$(find "$project" call "$script" -newer "$output" -type f | head -1)" ]
    then return
    fi
    "$compiler" build-image "$project" -o "$output" --script "$script" \
        --triple x86_64-unknown-none-elf "$@"
    echo "built $output"
}

programs='ask answer many'
jobs=
for program in $programs; do
    lock "programs/$program"
    image "build/bundle/$program" "programs/$program" programs/program.ld &
    jobs="$jobs $!"
done
image build/six core core/core.ld --kernel --native core/start.S
for job in $jobs; do wait "$job"; done
(cd build/bundle && printf '%s\n' $programs | cpio -o -H newc --quiet --reproducible) > build/bundle.cpio

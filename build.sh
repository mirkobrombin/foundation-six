#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the core and the first programs into build/, or only what changed since the last time.
# FOUNDATIONC names the compiler, KEEP=1 keeps what the last build left.
set -eu
cd "$(dirname "$0")"
compiler=${FOUNDATIONC:-foundationc}
mkdir -p build/bundle

shared='archive call load'

# Everybody locks the text of the packages that they share.
lock() {
    if [ ! -e "$1/foundation.lock" ] ||
        [ -n "$(find $shared "$1/foundation.package" -newer "$1/foundation.lock" -type f | head -1)" ]
    then
        "$compiler" package resolve "$1" --target freestanding > /dev/null
        touch "$1/foundation.lock"
    fi
}

# image OUTPUT PROJECT SCRIPT ARGUMENTS
image() {
    output=$1 project=$2 script=$3
    shift 3
    if [ -e "$output" ] && [ -z "$(find "$project" $shared "$script" -newer "$output" -type f | head -1)" ]
    then return
    fi
    "$compiler" build-image "$project" -o "$output" --script "$script" \
        --triple x86_64-unknown-none-elf "$@"
    echo "built $output"
}

lock load
programs='first ask answer many rules stray device'
jobs=
# all PROGRAM...
all() {
    for program in "$@"; do
        lock "programs/$program"
        image "build/bundle/$program" "programs/$program" programs/program.ld &
        jobs="$jobs $!"
    done
}
all $programs
lock core
image build/six core core/core.ld --kernel --native core/start.S
shared="$shared blocks erofs f2fs files lz4 paths pci queue release sign store sums tables tree
    verity virtio"
all disk files look sinit frail
for job in $jobs; do wait "$job"; done
(cd build/bundle && printf '%s\n' $programs | cpio -o -H newc --quiet --reproducible) > build/bundle.cpio

#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the core and the first programs into build/, or only what changed since the last time.
# FOUNDATIONC names the compiler, KEEP=1 keeps what the last build left.
set -eu
cd "$(dirname "$0")"
compiler=${FOUNDATIONC:-foundationc}
mkdir -p build/bundle

# The folder of a project and those of the packages that it needs.
needs() {
    echo "$1"
    sed -n 's/^dependency .* path //p' "$1/foundation.package" | while read -r path; do
        needs "$(realpath --relative-to=. "$1/$path")"
    done
}

# newer FILE FOLDERS: whether something in the folders changed after the file was made
newer() {
    [ ! -e "$1" ] || [ -n "$(find $2 -newer "$1" -type f ! -name foundation.lock | head -1)" ]
}

# A project locks the text of the packages that it needs, and those lock their own first.
lock() {
    for folder in $(needs "$1" | tac | awk '!seen[$0]++'); do
        if grep -q '^dependency ' "$folder/foundation.package" &&
            newer "$folder/foundation.lock" "$(needs "$folder" | sort -u)"
        then
            "$compiler" package resolve "$folder" --target freestanding > /dev/null
            touch "$folder/foundation.lock"
        fi
    done
}

# image OUTPUT PROJECT SCRIPT ARGUMENTS
image() {
    output=$1 project=$2 script=$3
    shift 3
    newer "$output" "$(needs "$project" | sort -u) $script" || return 0
    "$compiler" build-image "$project" -o "$output" --script "$script" \
        --triple x86_64-unknown-none-elf "$@"
    echo "built $output"
}

programs='first ask answer many rules stray device'
services='disk files look sinit linux'
jobs=
for program in $programs $services; do lock "programs/$program"; done
lock personality
lock core
for program in $programs $services; do
    image "build/bundle/$program" "programs/$program" programs/program.ld &
    jobs="$jobs $!"
done
image build/bundle/personality personality personality/personality.ld --kernel --native personality/entry.S &
jobs="$jobs $!"
image build/six core core/core.ld --kernel --native core/start.S
shared="$shared blocks erofs f2fs files links lz4 paths pci queue release ring sign store sums tables tree
    verity virtio"
all disk files look sinit frail net wire
for job in $jobs; do wait "$job"; done
(cd build/bundle && printf '%s\n' $programs | cpio -o -H newc --quiet --reproducible) > build/bundle.cpio

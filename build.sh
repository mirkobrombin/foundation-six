#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds the core and the first programs into build/, or only what changed since the last time. Another
# compiler builds everything anew.
# FOUNDATIONC names the compiler, KEEP=1 keeps what the last build left. JOBS says how many images are made at the
# same time, all of them without it.
set -eu
cd "$(dirname "$0")"
compiler=${FOUNDATIONC:-foundationc}
mkdir -p build/bundle

# For each project its own folder and those of the packages that it needs, read once from all of them.
closures=$(find . -path ./build -prune -o -name foundation.package -print | xargs awk '
    function clean(path,  parts, count, i, kept, n, result) {
        count = split(path, parts, "/"); n = 0
        for (i = 1; i <= count; i++) {
            if (parts[i] == "..") n--
            else if (parts[i] != "." && parts[i] != "") kept[++n] = parts[i]
        }
        result = kept[1]
        for (i = 2; i <= n; i++) result = result "/" kept[i]
        return result
    }
    function add(folder,  i, list, count) {
        if (seen[project, folder]++) return
        count = split(uses[folder], list, " ")
        for (i = 1; i <= count; i++) add(list[i])
        text = text " " folder
    }
    FNR == 1 { folder = clean(substr(FILENAME, 1, length(FILENAME) - 19)); all[folder] }
    /^dependency / { uses[folder] = uses[folder] " " clean(folder "/" $NF) }
    END { for (project in all) { text = ""; add(project); print project ":" text } }')

# Those that a project needs, each after those that it needs itself.
needs() { echo "$closures" | sed -n "s|^$1: ||p"; }

# newer FILE FOLDERS: whether something in the folders changed after the file was made
newer() {
    [ ! -e "$1" ] || [ -n "$(find $2 -newer "$1" -type f ! -name foundation.lock | head -1)" ]
}

# A project locks the text of the packages that it needs, and those lock their own first.
lock() {
    for folder in $(needs "$1"); do
        if grep -q '^dependency ' "$folder/foundation.package" &&
            newer "$folder/foundation.lock" "$(needs "$folder")"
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
    newer "$output" "$(needs "$project") $script" || return 0
    "$compiler" build-image "$project" -o "$output" --script "$script" \
        --triple x86_64-unknown-none-elf "$@"
    echo "built $output"
}

programs='first ask answer many rules stray device guest'
services='cover slots screen input disk nvme bulk cage files look change sinit frail net inet names wire talk pair linux paint hear host'
made=$(ls -lL "$(command -v "$compiler")")
if [ "$made" != "$(cat build/compiler 2> /dev/null)" ]; then
    rm -f build/six build/bundle/personality
    for program in $programs $services; do rm -f "build/bundle/$program"; done
    echo "$made" > build/compiler
fi
jobs=
# Waits for the oldest job when there are as many as allowed.
room() {
    set -- $jobs
    [ $# -ge "${JOBS:-100}" ] || return 0
    wait "$1"
    shift
    jobs="$*"
}

for program in $programs $services; do lock "programs/$program"; done
lock personality
lock core
for program in $programs $services; do
    room
    image "build/bundle/$program" "programs/$program" programs/program.ld &
    jobs="$jobs $!"
done
room
image build/bundle/personality personality personality/personality.ld --kernel \
    --native personality/entry.S --native personality/shared.S &
jobs="$jobs $!"
room
image build/six core core/core.ld --kernel --native core/start.S
for job in $jobs; do wait "$job"; done
(cd build/bundle && printf '%s\n' $programs | cpio -o -H newc --quiet --reproducible) > build/bundle.cpio

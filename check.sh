#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds from nothing, holds the build to the limits, and starts the machine BOOTS times (50).
# Every start has to say the same lines, apart from those with speeds. Programs run at the same
# time, so only the lines of one program have an order.
set -eu
cd "$(dirname "$0")"
failed=0

# The processor time of all that ran so far, in seconds. It counts the work of a build, whatever else the
# computer is doing. Processors that share a core with somebody still make it longer.
# A shell only knows the time of its own children, so this must not run in a shell of its own.
used() {
    times > "$clock"
    spent=$(tail -1 "$clock" | tr 'ms' '  ' | awk '{ print $1 * 60 + $2 + $3 * 60 + $4 }')
}
clock=$(mktemp); trap 'rm -f "$clock"' EXIT

within() {
    most=$(awk -v name="$1" '$1 == name { print $2 }' limits)
    if awk -v found="$2" -v most="$most" 'BEGIN { exit !(found > 0 && found <= most) }'
    then echo "ok    $1 $2, at most $most"
    else echo "LIMIT $1 $2, at most $most"; failed=1
    fi
}

between() { awk -v from="$1" -v to="$2" 'BEGIN { printf "%.1f", to - from }'; }

rm -rf build
used; from=$spent; ./build.sh > /dev/null; used
within clean-build-seconds "$(between "$from" "$spent")"
touch core/source/process/calls.fn
used; from=$spent; ./build.sh > /dev/null; used
within one-change-seconds "$(between "$from" "$spent")"
within build-folder-bytes "$(du -sb build | cut -f1)"
within core-bytes "$(stat -c %s build/six)"
within core-lines "$(cat $(find core -name '*.fn') | wc -l)"
within core-assembly-lines "$(wc -l < core/start.S)"
echo "      blocks of unsafe in the core: $(cat $(find core -name '*.fn') | grep -c 'unsafe {')"

# The addresses of code change with each build.
sorted() { sed '/^speed: /d; s/, by the code at .*//' "$1" | sort -s -t: -k1,1; }

# What a machine says whose devices have another fence, or none. The model of the unit of AMD in QEMU
# leaves the address out when it tells what it refused.
sorted expected.txt > build/expected.intel
sed 's/with its address/without its address/' expected.txt > build/expected.text
sorted build/expected.text > build/expected.amd
sed '/^device: refused/d; s/^device: could not leave.*/device: nothing holds it back on this machine/' \
    expected.txt > build/expected.text
echo 'this machine has no fence around devices: a driver can reach all memory' >> build/expected.text
sorted build/expected.text > build/expected.none

# start NAME SETTINGS: one start whose text goes to build/said.NAME
start() {
    name=$1; shift
    fence=intel
    for setting in "$@"; do case $setting in FENCE=*) fence=${setting#FENCE=} ;; esac; done
    if ! env "$@" ./run.sh > "build/said.$name" 2> "build/errors.$name" ||
        ! sorted "build/said.$name" | cmp -s - "build/expected.$fence"
    then
        echo "WRONG start $name:"; cat "build/said.$name" "build/errors.$name"; failed=1
        return 1
    fi
}

good=0
boots=${BOOTS:-50}
for number in $(seq "$boots"); do
    if start "$number"; then good=$((good + 1)); fi
done
echo "$good of $boots starts said the expected text"
start small MEMORY=80 && echo "ok    80 MB of memory"
start large MEMORY=6144 && echo "ok    6 GB of memory"
for count in 1 2 3 8 16; do
    start "on$count" PROCESSORS=$count && echo "ok    $count processors"
done
for fence in amd none; do
    for count in 1 4; do
        start "$fence$count" FENCE=$fence PROCESSORS=$count && echo "ok    fence $fence, $count processors"
    done
done
for count in 1 4; do
    start "coarse$count" COARSE=1 PROCESSORS=$count && echo "ok    without the precise timer, $count processors"
done
start plain ACCEL=tcg && echo "ok    without the help of the processor"
grep -h '^speed: ' "build/said.$boots"
exit $failed

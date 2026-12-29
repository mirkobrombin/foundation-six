#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds from nothing, holds the build to the limits, and starts the machine BOOTS times (50).
# Every start has to say the same lines, apart from those with speeds. Programs run at the same
# time, so only the lines of one program have an order.
set -eu
cd "$(dirname "$0")"
failed=0

now() { date +%s%N; }

within() {
    most=$(awk -v name="$1" '$1 == name { print $2 }' limits)
    if awk -v found="$2" -v most="$most" 'BEGIN { exit !(found <= most) }'
    then echo "ok    $1 $2, at most $most"
    else echo "LIMIT $1 $2, at most $most"; failed=1
    fi
}

seconds() { awk -v from="$1" -v to="$2" 'BEGIN { printf "%.1f", (to - from) / 1e9 }'; }

rm -rf build
from=$(now); ./build.sh > /dev/null; to=$(now)
within clean-build-seconds "$(seconds "$from" "$to")"
touch core/source/process/calls.fn
from=$(now); ./build.sh > /dev/null; to=$(now)
within one-change-seconds "$(seconds "$from" "$to")"
within build-folder-bytes "$(du -sb build | cut -f1)"
within core-bytes "$(stat -c %s build/six)"
within core-lines "$(cat $(find core -name '*.fn') | wc -l)"
within core-assembly-lines "$(wc -l < core/start.S)"
echo "      blocks of unsafe in the core: $(cat $(find core -name '*.fn') | grep -c 'unsafe {')"

sorted() { grep -v '^speed: ' "$1" | sort -s -t: -k1,1; }
sorted expected.txt > build/expected

# start NAME SETTINGS: one start whose text goes to build/said.NAME
start() {
    name=$1; shift
    if ! env "$@" ./run.sh > "build/said.$name" 2> "build/errors.$name" ||
        ! sorted "build/said.$name" | cmp -s - build/expected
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
start plain ACCEL=tcg && echo "ok    without the help of the processor"
grep -h '^speed: ' "build/said.$boots"
exit $failed

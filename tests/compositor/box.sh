#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Packs a program for Linux that has a window, and all that it needs, for the service `linux` of system/client.services.
#   tests/compositor/box.sh ROOT OUTPUT PROGRAM [WORD...]
# ROOT is a folder of a system for Linux with the libraries, PROGRAM a file outside of it. MORE has more variables for it.
set -eu
root=$(realpath "$1") output=$(realpath "$2") program=$(realpath "$3")
shift 3
cd "$(dirname "$0")/../.."
work=build/box
rm -rf "$work"
mkdir -p "$work/tree/bin" "$work/tree/lib64" "$work/tree/run" "$work/tree/tmp"
cp "$program" "$work/tree/bin/"
where=lib/x86_64-linux-gnu
mkdir -p "$work/tree/$where"
# All libraries that one of them names, until nothing new comes.
names=$(objdump -p "$program" | awk '$1 == "NEEDED" { print $2 }')
while [ -n "$names" ]; do
    next=
    for name in $names; do
        [ -e "$work/tree/$where/$name" ] && continue
        cp -L "$root/usr/$where/$name" "$work/tree/$where/"
        next="$next $(objdump -p "$work/tree/$where/$name" | awk '$1 == "NEEDED" { print $2 }')"
    done
    names=$(echo $next)
done
cp -L "$root/usr/$where/ld-linux-x86-64.so.2" "$work/tree/lib64/"
(cd "$work/tree" && find . | sort | cpio -o -H newc --quiet) > "$work/root.cpio"
rm -r "$work/tree"
printf '/bin/%s\n' "$(basename "$program")" > "$work/start"
for word in "$@"; do printf '%s\n' "$word" >> "$work/start"; done
printf 'XDG_RUNTIME_DIR=/run\nWAYLAND_DISPLAY=wayland-0\n%s' "${MORE:-}" > "$work/variables"
printf '/run/wayland-0 /desktop\n' > "$work/outside"
cp build/bundle/personality "$work/"
(cd "$work" && printf 'outside\npersonality\nroot.cpio\nstart\nvariables\n' | cpio -o -H newc --quiet) > "$output"
rm -r "$work"

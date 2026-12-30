#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Packs a program for Linux that has a window, and all that it needs, for the service `linux` of system/client.services.
#   tests/compositor/box.sh ROOT OUTPUT PROGRAM [WORD...]
# ROOT is a folder of a system for Linux with the libraries, or several with : between them, and PROGRAM a file. MORE has more
# variables for it, FILES what else it needs from ROOT, such as usr/share/fonts, and OVER a folder with files that go over them.
# PROGRAMS are more programs that go beside the first one. With TREE, the files stay there as well,
# with the words and the variables beside it.
set -eu
roots=$(echo "$1" | tr : ' ') output=$(realpath "$2") program=$(realpath "$3")
shift 3
cd "$(dirname "$0")/../.."
work=build/box
rm -rf "$work"
mkdir -p "$work/tree/bin" "$work/tree/lib64" "$work/tree/run" "$work/tree/tmp"
cp "$program" ${PROGRAMS:-} "$work/tree/bin/"
where=lib/x86_64-linux-gnu
mkdir -p "$work/tree/$where" "$work/tree/usr"
ln -s "../lib" "$work/tree/usr/lib"
for root in $roots; do
    for file in ${FILES:-}; do
        [ -e "$root/$file" ] || continue
        mkdir -p "$work/tree/$(dirname "$file")"
        cp -RL "$root/$file" "$work/tree/$(dirname "$file")/"
    done
done
[ -z "${OVER:-}" ] || cp -RL "$OVER/." "$work/tree/"
# The first of the folders that has a library.
find_library() {
    for root in $roots; do
        [ ! -e "$root/usr/$where/$1" ] || { echo "$root/usr/$where/$1"; return; }
    done
    echo "box.sh: no library $1" >&2
    return 1
}
# All libraries that one of them names, until nothing new comes.
names=$(for one in "$program" ${PROGRAMS:-}; do objdump -p "$one"; done | awk '$1 == "NEEDED" { print $2 }')
while [ -n "$names" ]; do
    next=
    for name in $names; do
        [ -e "$work/tree/$where/$name" ] && continue
        from=$(find_library "$name")
        cp -L "$from" "$work/tree/$where/"
        next="$next $(objdump -p "$work/tree/$where/$name" | awk '$1 == "NEEDED" { print $2 }')"
    done
    names=$(echo $next)
done
from=$(find_library ld-linux-x86-64.so.2)
cp -L "$from" "$work/tree/lib64/"
(cd "$work/tree" && find . | sort | cpio -o -H newc --quiet) > "$work/root.cpio"
printf '/bin/%s\n' "$(basename "$program")" > "$work/start"
for word in "$@"; do printf '%s\n' "$word" >> "$work/start"; done
printf 'XDG_RUNTIME_DIR=/run\nWAYLAND_DISPLAY=wayland-0\n%s' "${MORE:-}" > "$work/variables"
if [ -n "${TREE:-}" ]; then
    rm -rf "$TREE"
    cp -R "$work/tree" "$TREE"
    cp "$work/start" "$TREE.start"
    cp "$work/variables" "$TREE.variables"
fi
rm -r "$work/tree"
printf '/run/wayland-0 /desktop\n' > "$work/outside"
cp build/bundle/personality "$work/"
(cd "$work" && printf 'outside\npersonality\nroot.cpio\nstart\nvariables\n' | cpio -o -H newc --quiet) > "$output"
rm -r "$work"

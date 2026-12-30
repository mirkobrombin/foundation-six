#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Packs the GNOME Text Editor for editor.py, as box.sh does.
#   tests/compositor/editor.sh ROOT OUTPUT TREE
# ROOT is a folder of a system for Linux with the editor, or several with : between them. It needs glib-compile-schemas.
set -eu
output=$(realpath "$2") tree=$(realpath "$3")
cd "$(dirname "$0")/../.."
over=build/editor
rm -rf "$over"
mkdir -p "$over/etc/fonts" "$over/root/.config/gtk-4.0" "$over/usr/share/glib-2.0/schemas" "$over/all"
editor=
for root in $(echo "$1" | tr : ' '); do
    cp "$root"/usr/share/glib-2.0/schemas/*.xml "$over/all/"
    [ -n "$editor" ] || [ ! -e "$root/usr/bin/gnome-text-editor" ] || editor=$root/usr/bin/gnome-text-editor
done
glib-compile-schemas --targetdir="$over/usr/share/glib-2.0/schemas" "$over/all"
rm -r "$over/all"
echo 'root:x:0:0:root:/root:/bin/sh' > "$over/etc/passwd"
echo 'root:x:0:' > "$over/etc/group"
cp tests/compositor/editor/fonts.conf "$over/etc/fonts/"
cp tests/compositor/editor/settings.ini "$over/root/.config/gtk-4.0/"
icons=usr/share/icons
# Afterwards the text that the editor wrote is on the serial line.
words="cd; printf 'one\\ntwo\\n' > note.txt; gnome-text-editor note.txt 2> /dev/null; echo \"code \$?\"; cat note.txt"
OVER=$over TREE=$tree PROGRAMS="$editor /usr/bin/cat" \
    MORE="$(cat tests/compositor/editor/variables)${MORE:+
$MORE}" \
    FILES="usr/share/fonts/truetype/dejavu $icons/Adwaita/symbolic $icons/Adwaita/scalable $icons/Adwaita/index.theme
        $icons/hicolor/index.theme $icons/hicolor/symbolic usr/share/mime usr/share/gtksourceview-5 usr/share/X11/xkb
        usr/lib/locale/C.utf8" \
    tests/compositor/box.sh "$1" "$output" /usr/bin/bash -c "$words"

#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Packs the programs for clipboard.py: two that copy and paste, and a shell that starts them.
#   tests/compositor/clipboard.sh ROOT OUTPUT WL-COPY WL-PASTE
# ROOT is a folder of a system for Linux with /bin/dash, cat, cksum, and the libraries. The two programs come from wl-clipboard.
set -eu
# One line, because each line of a box is a word.
script='say() { echo "clipboard: $*"; }'
script="$script"'; echo "the first words" | wl-copy --type text/plain; say "$(wl-paste --type text/plain)"'
script="$script"'; echo "other words" | wl-copy --type text/plain; say "$(wl-paste --type text/plain)"'
script="$script"'; file=/lib/x86_64-linux-gnu/libc.so.6; wl-copy --type application/x < $file'
script="$script"'; say "$(cksum < $file)"; say "$(wl-paste --type application/x | cksum)"'
script="$script"'; wl-copy --clear; wl-paste 2> /dev/null || say empty'
PROGRAMS="$(realpath "$3") $(realpath "$4") $1/bin/cat $1/usr/bin/cksum" MORE='PATH=/bin
' exec "$(dirname "$0")/box.sh" "$1" "$2" "$1/bin/dash" -c "$script"

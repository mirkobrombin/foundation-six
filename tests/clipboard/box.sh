#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Packs the programs for watch.py: two that copy and paste, and a shell that starts them.
#   tests/clipboard/box.sh ROOT OUTPUT WL-COPY WL-PASTE
# ROOT is a folder of a system for Linux with /bin/dash, cat, cksum, sleep, printf, and the libraries. The two programs come from
# wl-clipboard.
set -eu
# One line, because each line of a box is a word.
script='say() { echo "linux: $*"; }; paste() { wl-paste --no-newline --type text/plain 2> /dev/null; }'
# Waits until somebody copied a text that begins with a word.
script="$script"'; until_is() { while :; do case "$(paste | head -c 20)" in "$1"*) return;; esac; sleep 0.2; done; }'
script="$script"'; until_is words; say "$(paste)"; printf "words of Linux" | wl-copy --type text/plain'
script="$script"'; until_is 0; say "$(paste | cksum)"; paste > /all; say "$(cksum < /all)"; printf end >> /all; wl-copy --type text/plain < /all'
script="$script"'; until_is goodbye; printf "goodbye from Linux" | wl-copy --type text/plain; say ok; cat'
PROGRAMS="$(realpath "$3") $(realpath "$4") $1/bin/cat $1/usr/bin/cksum $1/usr/bin/head $1/usr/bin/sleep" MORE='PATH=/bin
' exec "$(dirname "$0")/../compositor/box.sh" "$1" "$2" "$1/bin/dash" -c "$script"

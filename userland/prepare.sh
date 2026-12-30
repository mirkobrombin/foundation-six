#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Copies the commands of the userland to a folder and gives them the layer for SIX in place of the one for Linux.
#   userland/prepare.sh USERLAND FOLDER
set -eu
from=$(realpath "$1") to=$2
here=$(realpath "$(dirname "$0")")
rm -rf "$to"
mkdir -p "$to"
for part in base core kernel numbers programs regex text foundation.workspace; do cp -r "$from/$part" "$to/"; done
rm "$to/kernel/src/system_linux.fn"
cp "$here"/*_six.fn "$to/kernel/src/"
find "$to" -name foundation.package -exec sed -i 's/^target linux$/target six/' {} +

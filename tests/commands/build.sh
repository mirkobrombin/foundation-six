#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Builds commands of the userland for SIX and a system that repeats the cases of record.py with them, after build.sh.
# The disk comes from disk.sh. FOUNDATIONC names a compiler that knows the target six.
#   tests/commands/build.sh KEYS USERLAND NAME...
set -eu
keys=$(realpath "$1") userland=$(realpath "$2")
shift 2
cd "$(dirname "$0")/../.."
compiler=${FOUNDATIONC:-foundationc}
rm -rf build/commands/bin build/commands/tools
sh userland/build.sh "$userland" build/commands/bin "$@"
"$compiler" package resolve tests/commands --target six > /dev/null
"$compiler" build tests/commands --target six --sysroot build/sysroot -o build/bundle/commands
system/make.sh build/commands/bundle.cpio "$keys" tests/commands/commands.services

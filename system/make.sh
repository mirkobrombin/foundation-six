#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Packs and signs a system for the first program sinit, after build.sh.
#   system/make.sh OUTPUT KEYS SERVICES [FILE...]
# KEYS is a folder with a key for tests. It is made when it is missing. SERVICES is the list of services.
set -eu
output=$(realpath "$1") keys=$2 services=$(realpath "$3")
shift 3
name=${SYSTEM:-six.test} release=${RELEASE:-test-1} sequence=${SEQUENCE:-1}
work=$output.work
bundle=$(dirname "$0")/../build/bundle
rm -rf "$work"
mkdir -p "$work/system" "$keys"
[ -e "$keys/key.pem" ] || openssl genpkey -algorithm ed25519 -out "$keys/key.pem"
cp "$services" "$work/system/services"
for program in $(awk '!/^#/ && NF { print $2 }' "$services" | sort -u); do
    cp "$bundle/$program" "$work/system/"
done
for program in $(grep -v '^#' "$services" | grep -o 'file:[^ +]*' | sort -u | cut -d : -f 2); do
    [ -e "$bundle/$program" ] && cp "$bundle/$program" "$work/system/"
done
for file in "$@"; do cp "$file" "$work/system/"; done
pack() { (cd "$1" && find . -type f -printf '%P\n' | sort | cpio -o -H newc --quiet --reproducible); }
pack "$work/system" > "$work/payload"
rm -r "$work/system"
sum=$(sha256sum < "$work/payload" | cut -d ' ' -f 1)
size=$(stat -c %s "$work/payload")
mkdir "$work/start"
printf '{"algorithm":"ed25519","minimum_sequence":1,"payload_sha256":"%s","payload_size":%s,"release_id":"%s","sequence":%s,"system_id":"%s","version":1}\n' \
    "$sum" "$size" "$release" "$sequence" "$name" > "$work/start/release.json"
openssl pkeyutl -sign -inkey "$keys/key.pem" -rawin -in "$work/start/release.json" \
    -out "$work/start/release.sig"
openssl pkey -in "$keys/key.pem" -pubout -outform DER | tail -c 32 > "$work/start/release.key"
printf %s "$name" > "$work/start/release.system"
mv "$work/payload" "$work/start/system"
cp "$bundle/sinit" "$work/start/first"
pack "$work/start" > "$output"
rm -r "$work"

#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Copies and pastes between a window of SIX and two programs for Linux that nobody changed, `wl-copy` and `wl-paste`.

    tests/clipboard/watch.py BUNDLE DISK [more arguments for QEMU]

BUNDLE has system/clipboard.services and the box of box.sh, and DISK is the one of tests/compositor/disk.sh.
"""
import os
import subprocess
import sys

root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(root, "tests"))
from machine import Screen  # noqa: E402

bundle, disk = map(os.path.abspath, sys.argv[1:3])
os.chdir(root)
os.makedirs("build/clipboard", exist_ok=True)
lines = []
for line in range(50000):
    number = str(line)
    lines.append(number + "".join(chr(97 + (line + at) % 26) for at in range(len(number), 37)) + "è\n")
long = "".join(lines).encode()
# The size of a page more or less does not matter, but every byte does.
total = " ".join(subprocess.run(["cksum"], input=long, check=True, capture_output=True).stdout.decode().split())
wanted = ["linux: words of a window", "clip: words of Linux", "clip: the long text is there", f"linux: {total}",
          f"linux: {total}", "clip: the long text came back", "clip: goodbye from Linux", "clip: ok"]
screen = Screen(bundle, disk, "build/clipboard", sys.argv[3:])
for line in wanted:
    said = screen.until(line.split()[0])
    while said == "linux: ok":
        said = screen.until(line.split()[0])
    if said != line:
        screen.machine.kill()
        sys.exit(f"clipboard: {said!r} and not {line!r}")
    print(said, flush=True)
screen.machine.kill()
print("clipboard: ok")

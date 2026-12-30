#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Copies and pastes between two programs for Linux that nobody changed, `wl-copy` and `wl-paste`, on the desktop of SIX.

    tests/compositor/clipboard.py BUNDLE DISK [more arguments for QEMU]

BUNDLE has system/client.services and the box of clipboard.sh, and DISK is the one of disk.sh.
"""
import os
import re
import sys

root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(root, "tests"))
from machine import Screen  # noqa: E402

bundle, disk = map(os.path.abspath, sys.argv[1:3])
os.chdir(root)
os.makedirs("build/compositor", exist_ok=True)
screen = Screen(bundle, disk, "build/compositor", sys.argv[3:])
said = [screen.until("clipboard:") for _ in range(5)]
screen.machine.kill()
if said[:2] != ["clipboard: the first words", "clipboard: other words"]:
    sys.exit("clipboard: the words are wrong")
if not re.fullmatch(r"clipboard: \d+ \d{7,}", said[2]) or said[2] != said[3]:
    sys.exit("clipboard: the file is wrong")
if said[4] != "clipboard: empty":
    sys.exit("clipboard: it is not empty in the end")
print("clipboard: ok")

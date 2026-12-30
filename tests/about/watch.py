#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Uses the program `about` on SIX, and compares the screen with the same drawing on Linux, point by point.

    tests/about/watch.py BUNDLE DISK FONT RELEASE [more arguments for QEMU]

BUNDLE has system/about.services and was signed for RELEASE, which the window has to show. DISK is the one of
tests/compositor/disk.sh with the font as /font.ttf.
"""
import os
import subprocess
import sys

root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(root, "tests"))
from machine import Pane, Screen  # noqa: E402

bundle, disk, font = map(os.path.abspath, sys.argv[1:4])
release = sys.argv[4]
os.chdir(root)
work = "build/about"
wide, high, margin = 420, 300, 24


def look(what, active=True, close=False):
    pane.look(what, subprocess.run([work + "/draw", font, release, str(int(active)), str(int(close))], check=True,
                                   capture_output=True, text=True).stdout)


screen = Screen(bundle, disk, work, sys.argv[5:])
pane = Pane(screen, wide, high, margin)
if screen.until("about:") != f"about: shows {release}":
    sys.exit("watch: the window has another release")
look("the window")
pane.point(400, 20)
look("the pointer on the button", close=True)
# Down on the button and up beside it closes nothing.
screen.button(True)
pane.point(200, 150)
screen.button(False)
look("the pointer beside it")
x, y = pane.corner[0] + 50, pane.corner[1] + 20
pane.move(x, y)
screen.button(True)
for step in range(1, 11):
    pane.move(x + step * 17, y + step * 11)
screen.button(False)
pane.corner = pane.corner[0] + 170, pane.corner[1] + 110
look("the window went along")
pane.move(5, 5)
screen.click()
look("another place has the keys", active=False)
pane.point(200, 200)
screen.click()
look("the window has the keys again")
if os.environ.get("KEY"):
    # The program ends, and the machine with it, before the key goes up.
    screen.send({"type": "key", "data": {"down": True, "key": {"type": "qcode", "data": "esc"}}})
else:
    pane.point(400, 20)
    screen.click()
if "about: ok" not in screen.end():
    sys.exit("watch: the program did not end")
if pane.wrong:
    sys.exit(f"watch: {pane.wrong} looks are wrong")
print("watch: ok")

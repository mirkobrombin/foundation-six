#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Uses the form of tests/interface on SIX, and compares the screen with the same drawing on Linux, point by point.

    tests/interface/watch.py BUNDLE DISK PLAIN BOLD [more arguments for QEMU]

BUNDLE has system/form.services. DISK is the one of tests/compositor/disk.sh with the fonts as /plain.ttf and /bold.ttf.
"""
import os
import subprocess
import sys

root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(root, "tests"))
from machine import Pane, Screen  # noqa: E402

bundle, disk, plain, bold = map(os.path.abspath, sys.argv[1:5])
os.chdir(root)
work = "build/interface"
# What happened to the window until now, as tests/interface/linux/main.fn has it.
deeds = ["on"]
codes = {"backspace": 14, "tab": 15, "ret": 28, "shift": 42, "spc": 57, "a": 30, "b": 48, "c": 46, "v": 47, "ctrl": 29,
         "home": 102, "right": 106}


def look(what):
    """Everything that moves comes to its end before the picture."""
    deeds.append("time:1200")
    pane.look(what, subprocess.run([work + "/draw", plain, bold, *deeds], check=True, capture_output=True, text=True).stdout)


def point(x, y):
    deeds.append(f"{x},{y}")
    pane.point(x, y)


def button(down):
    deeds.append("down" if down else "up")
    screen.button(down)


def click(x, y):
    point(x, y)
    button(True)
    button(False)


def press(*keys):
    deeds.extend(f"+{codes[key]}" for key in keys)
    deeds.extend(f"-{codes[key]}" for key in reversed(keys))
    screen.press(*keys)


screen = Screen(bundle, disk, work, sys.argv[5:])
pane = Pane(screen, 720, 600, 24)
screen.until("form: begins")
look("the form")
point(176, 126)
look("the pointer on a button")
click(176, 126)
look("a press on it")
click(300, 186)
look("a switch")
point(205, 304)
button(True)
for x in range(200, 100, -10):
    point(x, 304)
button(False)
look("a bar that is dragged")
click(100, 430)
press("home")
press("shift", "right")
press("ctrl", "c")
press("right")
press("b")
press("ctrl", "v")
look("letters in a field, and a copy of one")
press("tab")
look("the next one has the keys")
click(500, 64)
click(180, 366)
point(400, 500)
deeds.append("wheel:3840")
screen.turn(1)
look("the wheel")
point(706, 20)
look("the pointer on the button that closes")
screen.click()
said = screen.end()
if "form: ok" not in said:
    sys.exit("watch: the program did not end")
if "form: 2 false true AbAda " not in said:
    sys.exit("watch: the program has other values")
if pane.wrong:
    sys.exit(f"watch: {pane.wrong} looks are wrong")
print("watch: ok")

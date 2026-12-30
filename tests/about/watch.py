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
import time

root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(root, "tests"))
from machine import Screen  # noqa: E402

bundle, disk, font = map(os.path.abspath, sys.argv[1:4])
release = sys.argv[4]
os.chdir(root)
work = "build/about"
wide, high, margin = 420, 300, 24
across, down = wide + 2 * margin, high + 2 * margin
background = 0x26, 0x2C, 0x3C
# The arrow of the desktop covers so many points, which are not compared.
arrow = 12, 19
wrong = 0


def card(active, close):
    """The points of the window with its shadow, as (red, green, blue, cover)."""
    text = subprocess.run([work + "/draw", font, release, str(int(active)), str(int(close))], check=True,
                          capture_output=True, text=True).stdout
    points = []
    for line in text.splitlines():
        count, color = map(int, line.split())
        points += [tuple(color.to_bytes(4, "little"))] * count
    if len(points) != across * down:
        sys.exit("watch: the drawing has another size")
    return points


def look(what, active=True, close=False):
    """Waits until the screen shows the window. Where it lets the background through, a point may differ by one."""
    global wrong
    points = card(active, close)
    wanted = bytearray(bytes(background) * (screen.width * screen.height))
    for at, (*color, cover) in enumerate(points):
        x, y = corner[0] - margin + at % across, corner[1] - margin + at // across
        if 0 <= x < screen.width and 0 <= y < screen.height:
            place = (y * screen.width + x) * 3
            wanted[place:place + 3] = bytes(min(255, own + round(below * (255 - cover) / 255))
                                            for own, below in zip(color, background))
    last = time.monotonic() + float(os.environ.get("PATIENCE", "20"))
    while True:
        got = screen.shoot()
        bad = []
        for at in range(0, len(got or b""), 3):
            if got[at:at + 3] == wanted[at:at + 3]:
                continue
            y, x = divmod(at // 3, screen.width)
            if 0 <= x - pointer[0] < arrow[0] and 0 <= y - pointer[1] < arrow[1]:
                continue
            place = (y - corner[1] + margin) * across + x - corner[0] + margin
            isHalf = 0 <= place < len(points) and points[place][3] not in (0, 255)
            if not isHalf or max(abs(one - two) for one, two in zip(got[at:at + 3], wanted[at:at + 3])) > 1:
                bad.append((x, y))
        if got and not bad:
            print(f"watch: {what}: every point is right")
            return
        if time.monotonic() > last:
            wrong += 1
            print(f"watch: {what}: {len(bad)} points are wrong, the first at {bad[:1]}")
            os.replace(work + "/now.ppm", f"{work}/wrong{wrong}.ppm")
            return
        time.sleep(0.1)


def move(x, y):
    global pointer
    pointer = x, y
    screen.move(x, y)


screen = Screen(bundle, disk, work, sys.argv[5:])
pointer = 0, 0
# The desktop puts the first window a little above the middle.
corner = (screen.width - wide) // 2 - 64, (screen.height - high) // 2 - 64
if screen.until("about:") != f"about: shows {release}":
    sys.exit("watch: the window has another release")
look("the window")
move(corner[0] + 400, corner[1] + 20)
look("the pointer on the button", close=True)
# Down on the button and up beside it closes nothing.
screen.button(True)
move(corner[0] + 200, corner[1] + 150)
screen.button(False)
look("the pointer beside it")
x, y = corner[0] + 50, corner[1] + 20
move(x, y)
screen.button(True)
for step in range(1, 11):
    move(x + step * 17, y + step * 11)
screen.button(False)
corner = corner[0] + 170, corner[1] + 110
look("the window went along")
move(5, 5)
screen.click()
look("another place has the keys", active=False)
move(corner[0] + 200, corner[1] + 200)
screen.click()
look("the window has the keys again")
if os.environ.get("KEY"):
    # The program ends, and the machine with it, before the key goes up.
    screen.send({"type": "key", "data": {"down": True, "key": {"type": "qcode", "data": "esc"}}})
else:
    move(corner[0] + 400, corner[1] + 20)
    screen.click()
if "about: ok" not in screen.end():
    sys.exit("watch: the program did not end")
if wrong:
    sys.exit(f"watch: {wrong} looks are wrong")
print("watch: ok")

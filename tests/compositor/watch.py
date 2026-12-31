#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Uses the windows of the program `panes` on SIX with a pointer and keys, and looks at every pixel of the screen.

    tests/compositor/watch.py BUNDLE DISK [more arguments for QEMU]

DISK is the one of disk.sh, where the compositor finds the keymap and makes its socket. Windows begin where the compositor says, come to the front
when somebody presses on them, go along with the pointer, and leave nothing behind. With system/frailpanes.services the
screen fails all the time, and has to show the same afterwards.
"""
import os
import subprocess
import sys
import time

root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(root, "tests"))
from machine import Monitor  # noqa: E402

bundle, disk = map(os.path.abspath, sys.argv[1:3])
os.chdir(root)
work = "build/compositor"
os.makedirs(work, exist_ok=True)
door, view = work + "/monitor", work + "/view"
for path in door, view:
    if os.path.exists(path):
        os.remove(path)
place = "" if os.environ.get("FENCE") == "none" else ",iommu_platform=on"
machine = subprocess.Popen(["system/run.sh", bundle, disk,
                            "-device", f"virtio-gpu-pci,id=card{place}",
                            "-device", f"virtio-keyboard-pci{place}", "-device", f"virtio-tablet-pci{place}",
                            "-vnc", f"unix:{view},display=card",
                            "-qmp", f"unix:{door},server=on,wait=off", *sys.argv[3:]],
                           env={**os.environ, "READONLY": "off"}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
monitor = Monitor(door)
background = bytes((0x26, 0x2C, 0x3C))
# The arrow of the desktop covers so many pixels, which are not compared.
arrow = 12, 19
wrong = looks = 0


heard = []
begun = 0


def until(word):
    """The next line that begins with a word. Two programs speak at once, so those of the other one stay for later."""
    global begun
    for at, line in enumerate(heard):
        if line.startswith(word):
            return heard.pop(at)
    for line in machine.stdout:
        line = line.decode(errors="replace").rstrip()
        print(line, flush=True)
        begun += line.startswith("screen:")
        if "panic" in line:
            sys.exit("watch: a program failed")
        if line.startswith(word):
            return line
        heard.append(line)
    sys.exit(f"watch: the machine ended before `{word}`")


def send(*events):
    said = monitor.ask("input-send-event", events=list(events))
    if "error" in said:
        sys.exit(f"watch: {said['error']['desc']}")


def move(x, y):
    """Puts the pointer on a pixel. The tablet has 32768 places in each direction."""
    global pointer
    pointer = x, y
    send(*({"type": "abs", "data": {"axis": axis, "value": (2 * at + 1) * 32768 // (2 * size)}}
           for axis, at, size in (("x", x, width), ("y", y, height))))


def button(down):
    send({"type": "btn", "data": {"down": down, "button": "left"}})


def press(name):
    for down in True, False:
        send({"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": name}}})


def expected():
    lines = [bytearray(background * width) for _ in range(height)]
    for pane in order:
        left, top = places[pane]
        wide, high = 400 - pane * 60, 300 - pane * 40
        for y in range(high):
            if not 0 <= top + y < height:
                continue
            line = bytearray()
            for x in range(max(0, -left), min(wide, width - left)):
                line += bytes((x & 255, y & 255, pane * 70 + 40))
            at = max(left, 0) * 3
            lines[top + y][at:at + len(line)] = line
    return lines


def look(what):
    """Waits until the screen is as it has to be."""
    global wrong, looks
    wanted, looks = expected(), looks + 1
    last = time.monotonic() + float(os.environ.get("PATIENCE", "20"))
    while True:
        shot = work + "/shot.ppm"
        said = monitor.ask("screendump", filename=shot, device="card")
        if "error" in said:
            sys.exit(f"watch: {said['error']['desc']}")
        with open(shot, "rb") as file:
            kind, size, depth, pixels = file.read().split(b"\n", 3)
        bad = []
        if size != b"%d %d" % (width, height):
            bad = [(0, 0)]
        else:
            for y in range(height):
                line, good = pixels[y * width * 3:(y + 1) * width * 3], wanted[y]
                if line != good:
                    bad += [(x, y) for x in range(width) if line[x * 3:x * 3 + 3] != good[x * 3:x * 3 + 3] and not (
                        0 <= x - pointer[0] < arrow[0] and 0 <= y - pointer[1] < arrow[1])]
        if not bad:
            print(f"watch: {what}: every pixel is right")
            return
        if time.monotonic() > last:
            wrong += 1
            print(f"watch: {what}: {len(bad)} pixels are wrong, the first at {bad[0]}")
            if os.environ.get("KEEP"):
                os.rename(shot, f"{work}/wrong{looks}.ppm")
            return
        time.sleep(0.1)


with open("desktop/keys/us.xkb", "rb") as file:
    keymap = file.read() + b"\0"
total = 0
for byte in keymap:
    total = (total * 31 + byte) & 0xFFFFFFFF
width, height = map(int, until("compositor: begins").split()[3:])
# The pointer begins in the middle.
pointer, order = (width // 2, height // 2), [0, 1, 2]
places = {}
for pane in order:
    # In the middle, each a little lower than the one before.
    places[pane] = tuple(max((size - own) // 2 + pane * 32 - 64, 0)
                         for size, own in ((width, 400 - pane * 60), (height, 300 - pane * 40)))
said = until("panes: keymap")
if said.split()[2:] != [str(len(keymap)), str(total)]:
    sys.exit("watch: the keymap is another one")
until("panes: keys for 2")
look("three windows")
# On the first window, beside the others.
x, y = places[0][0] + 5, places[0][1] + 7
move(x, y)
button(True)
until("panes: button on 0")
until("panes: keys for 0")
order = [1, 2, 0]
look("another window in front")
for step in range(1, 21):
    move(x + step * 13, y + step * 9)
button(False)
places[0] = places[0][0] + 260, places[0][1] + 180
look("the window went along")
press("a")
until("panes: key 30 on 0")
move(places[1][0] + 3, places[1][1] + 3)
button(True)
until("panes: keys for 1")
button(False)
order = [2, 0, 1]
look("the second window in front")
press("q")
until("panes: keys for 0")
order = [2, 0]
look("the second window is gone")
press("q")
until("panes: keys for 2")
order = [2]
look("one window is left")
press("q")
until("panes: ok")
machine.wait()
print(f"watch: {looks} looks, {wrong} wrong, the screen began {begun} times")
sys.exit(1 if wrong else 0)

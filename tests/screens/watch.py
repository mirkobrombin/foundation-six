#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Starts a system with a screen and looks at it when the program `paint` asks for that.

    tests/screens/watch.py BUNDLE DISK [more arguments for QEMU]

Every pixel is compared with what `paint` says that it drew. A look counts only when it was over before the program
went on, and there have to be three. SCREENS=2 gives the card a second screen, CARD names another kind of card.
"""
import os
import subprocess
import sys
import time

root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(root, "tests"))
from machine import Monitor, Window  # noqa: E402

bundle, disk = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
os.chdir(root)
# A socket has a short name, so it is one from here.
work = "build/screens"
os.makedirs(work, exist_ok=True)
door = work + "/monitor"
views = [work + "/view", work + "/second"]


def pattern(width, height, number):
    """All pixels of a pattern of `paint`, line for line as red, green, and blue."""
    lines = []
    for y in range(height):
        line = bytearray(width * 3)
        line[0::3] = bytes((x // 256 * 16 + y // 256 * 64 + number * 13) & 255 for x in range(width))
        line[1::3] = bytes([(y + number * 11) & 255]) * width
        line[2::3] = bytes((x + number * 37) & 255 for x in range(width))
        lines.append(line)
    return lines


def expected(numbers):
    width, height, number, x, y, wide, high, other = numbers
    lines = pattern(width, height, number)
    if wide and high:
        inner = pattern(width, height, other)
        for line in range(y, y + high):
            lines[line][x * 3:(x + wide) * 3] = inner[line][x * 3:(x + wide) * 3]
    return lines


def compare(shot, numbers):
    """What is wrong with a picture of the screen, or nothing."""
    with open(shot, "rb") as file:
        kind, size, depth, pixels = file.read().split(b"\n", 3)
    width, height = map(int, size.split())
    if (kind, depth) != (b"P6", b"255") or [width, height] != numbers[:2]:
        return f"the screen has {width} times {height} pixels"
    lines = expected(numbers)
    wrong = 0
    first = None
    for y in range(height):
        seen = pixels[y * width * 3:(y + 1) * width * 3]
        if seen == lines[y]:
            continue
        for x in range(width):
            if seen[x * 3:x * 3 + 3] != lines[y][x * 3:x * 3 + 3]:
                wrong += 1
                first = first or (x, y, tuple(seen[x * 3:x * 3 + 3]), tuple(lines[y][x * 3:x * 3 + 3]))
    if wrong:
        return f"{wrong} pixels are wrong, the first at {first[0]} {first[1]}: {first[2]} and not {first[3]}"
    return None


place = "" if os.environ.get("FENCE") == "none" else ",iommu_platform=on"
card = os.environ.get("CARD", "virtio-gpu-pci")
for path in door, *views:
    if os.path.exists(path):
        os.remove(path)
screens = int(os.environ.get("SCREENS", "1"))
heads = [part for number in range(screens)
         for part in ("-vnc", f"unix:{views[number]},id=view{number},display=card,head={number}")]
machine = subprocess.Popen(["system/run.sh", bundle, disk,
                            "-device", f"{card},id=card,max_outputs={screens}{place}",
                            "-qmp", f"unix:{door},server=on,wait=off",
                            *heads, *sys.argv[3:]],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
monitor = Monitor(door)
looks = []
isOver = False
begun = 0
windows = {0: Window(views[0])}
pointer = None
for line in machine.stdout:
    line = line.decode(errors="replace").rstrip()
    print(line, flush=True)
    if line.startswith("paint: look "):
        began = time.monotonic()
        screen, *numbers, patience = map(int, line.split()[2:])
        shot = f"{work}/shot{len(looks)}.ppm"
        said = monitor.ask("screendump", filename=shot, device="card", head=screen)
        # The pictures are compared at the end, so that this side is not late the next time.
        isLate = time.monotonic() - began > patience / 1000 * 0.8
        problem = said["error"]["desc"] if "error" in said else None
        looks.append((numbers, shot, problem))
        if isLate:
            # A busy computer proves nothing about the machine in it.
            print("watch: that look came too late and does not count")
            looks.pop()
    elif line.startswith("paint: resize "):
        screen, *size = map(int, line.split()[2:])
        if screen not in windows:
            windows[screen] = Window(views[screen])
        windows[screen].resize(*size)
    elif line == "paint: that look does not count":
        if not isLate:
            looks.pop()
    elif line.startswith("paint: pointer "):
        pointer = list(map(int, line.split()[2:]))
    elif line == "paint: begins":
        begun += 1
    elif line == "paint: ok":
        isOver = True
machine.wait()
failed = 0
for numbers, shot, problem in looks:
    problem = problem or compare(shot, numbers)
    if problem:
        failed += 1
        print("watch:", *numbers, problem)
    if not os.environ.get("KEEP"):
        os.remove(shot)
if pointer:
    x, y, side, number = pointer
    lines = pattern(side, side, number)
    # The window has blue, green, red, and a byte that says nothing. Every pixel has to be seen.
    wanted = b"".join(bytes((line[at + 2], line[at + 1], line[at])) for line in lines for at in range(0, side * 3, 3))
    alike = [shape for shape in windows[0].pointers
             if shape[:4] == (x, y, side, side) and shape[5] == b"\xff" * len(shape[5]) and
             b"".join(shape[4][at:at + 3] for at in range(0, len(shape[4]), 4)) == wanted]
    if not alike:
        failed += 1
        print(f"watch: the pointer has other pixels, {[shape[:4] for shape in windows[0].pointers]}")
    else:
        print(f"watch: the pointer has its {side * side} pixels")
# With LOST=3 three clients have to begin and fail before the one that counts, or the test proves nothing.
lost = int(os.environ.get("LOST", "0"))
if lost and begun != lost:
    failed += 1
    print(f"watch: {begun} clients began and failed, and not {lost}")
print(f"watch: {len(looks)} looks, {failed} wrong")
sys.exit(0 if isOver and not failed and len(looks) >= 3 else 1)

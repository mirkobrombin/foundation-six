#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Looks at the window of `weston-simple-shm`, a program for Linux that nobody changed, on the desktop of SIX.

    tests/compositor/circles.py BUNDLE DISK PICTURE [more arguments for QEMU]

BUNDLE has system/client.services and the box of box.sh, DISK is the one of disk.sh. The program draws rings and stripes that
move with the time that the desktop tells it, so one pixel says the time, and all others have to fit to it. PICTURE gets the
last picture of the screen.
"""
import os
import subprocess
import sys
import time

root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(root, "tests"))
from machine import Monitor  # noqa: E402

bundle, disk, picture = map(os.path.abspath, sys.argv[1:4])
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
                            "-qmp", f"unix:{door},server=on,wait=off", *sys.argv[4:]],
                           env={**os.environ, "READONLY": "off"}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
background = bytes((0x26, 0x2C, 0x3C))
arrow = 12, 19
own, border, factor = 250, 20, 0x80401
backward = pow(factor, -1, 1 << 24)

for line in machine.stdout:
    line = line.decode(errors="replace").rstrip()
    print(line, flush=True)
    if line.startswith("compositor: begins"):
        width, height = map(int, line.split()[3:])
        break
else:
    sys.exit("circles: the desktop did not begin")
monitor = Monitor(door)
left, top = ((size - own) // 2 - 64 for size in (width, height))


def shoot():
    monitor.ask("screendump", filename=picture, device="card")
    with open(picture, "rb") as file:
        kind, size, depth, pixels = file.read().split(b"\n", 3)
    return pixels if size == b"%d %d" % (width, height) else None


def window(begun):
    """The window at a time, of which only the 16ths and what is above them count."""
    middle = border + (own - border * 2) // 2
    outer = middle - 8
    inner = outer - 32
    rows = []
    for y in range(own):
        row = bytearray(b"\xff" * own * 3)
        if border <= y < own - border:
            for x in range(border, own - border):
                far = (x - middle) ** 2 + (y - middle) ** 2
                if far < inner * inner:
                    value = far // 32 + begun // 4
                elif far < outer * outer:
                    value = y + begun // 2
                else:
                    value = x + begun
                row[x * 3:x * 3 + 3] = (value * factor & 0xFFFFFF).to_bytes(3, "big")
        rows.append(bytes(row))
    return rows


def compare(pixels):
    """Gives how many pixels are wrong, and the time in the window."""
    at = ((top + border) * width + left + border) * 3
    begun = (int.from_bytes(pixels[at:at + 3], "big") * backward - border) % (1 << 24)
    rows = window(begun)
    bad = 0
    for y in range(height):
        good = bytearray(background * width)
        if top <= y < top + own:
            good[left * 3:(left + own) * 3] = rows[y - top]
        line = pixels[y * width * 3:(y + 1) * width * 3]
        if line != good:
            bad += sum(line[x * 3:x * 3 + 3] != good[x * 3:x * 3 + 3] and not (
                           0 <= x - width // 2 < arrow[0] and 0 <= y - height // 2 < arrow[1])
                       for x in range(width))
    return bad, begun


last = time.monotonic() + float(os.environ.get("PATIENCE", "20"))
times, bad = [], None
while len(times) < 5 and time.monotonic() < last:
    pixels = shoot()
    if pixels:
        bad, begun = compare(pixels)
        if bad == 0 and begun not in times:
            print(f"circles: every pixel is right at {begun * 16} ms", flush=True)
            times.append(begun)
    time.sleep(0.2)
monitor.ask("quit")
print(machine.stdout.read().decode(errors="replace").rstrip())
machine.wait()
if len(times) < 5 or times != sorted(times):
    sys.exit(f"circles: {len(times)} good pictures, the last one has {bad} wrong pixels")
print("circles: ok")

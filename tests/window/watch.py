#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Types and moves the pointer in the program `window` on SIX, and compares the screen with the same drawing on Linux.

    tests/window/watch.py BUNDLE DISK FONT SEED ROUNDS [more arguments for QEMU]

DISK has the font as /font.ttf. After each round of events by chance every pixel of the screen has to become the same as
on Linux, and has to stay so. With SIZES=1 the screen changes its size in every third round. FRAIL=1 is for
system/frailwindow.services, where the services fail all the time: the pixels need not stay then, and what is lost
while nobody listens is sent again. So only the pointer moves.
"""
import os
import random
import subprocess
import sys
import time

root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(root, "tests"))
from machine import Monitor, Window  # noqa: E402

bundle, disk, font = map(os.path.abspath, sys.argv[1:4])
chance, rounds = random.Random(int(sys.argv[4])), int(sys.argv[5])
os.chdir(root)
work = "build/window"
door = work + "/monitor"
view = work + "/view"
for path in door, view:
    if os.path.exists(path):
        os.remove(path)
sizes, frail = bool(os.environ.get("SIZES")), bool(os.environ.get("FRAIL"))
# Only keys whose code in an event is known here, and the key that takes a letter away.
keys = {name: 16 + at for at, name in enumerate("qwertyuiop....asdfghjkl.....zxcvbnm") if name != "."}
keys.update(spc=57, backspace=14)
place = "" if os.environ.get("FENCE") == "none" else ",iommu_platform=on"
machine = subprocess.Popen(["system/run.sh", bundle, disk,
                            "-device", f"virtio-gpu-pci,id=card{place}",
                            "-device", f"virtio-keyboard-pci{place}", "-device", f"virtio-tablet-pci{place}",
                            "-vnc", f"unix:{view},display=card",
                            "-qmp", f"unix:{door},server=on,wait=off", *sys.argv[6:]],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
monitor = Monitor(door)


begun = {"screen:": 0, "input:": 0}


def until(word):
    """Reads what the machine says up to a line that begins with a word."""
    for line in machine.stdout:
        line = line.decode(errors="replace").rstrip()
        print(line, flush=True)
        for service in begun:
            begun[service] += line.startswith(service)
        if line.startswith(word):
            return line
    sys.exit(f"watch: the machine ended before `{word}`")


def send(events):
    said = monitor.ask("input-send-event", events=events)
    if "error" in said:
        sys.exit(f"watch: {said['error']['desc']}")


def press(name):
    for down in True, False:
        send([{"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": name}}}])


def drawn(steps):
    """The pixels that Linux draws after the steps, as red, green, and blue."""
    text = subprocess.run([work + "/draw", font, str(width), str(height), *map(str, steps), "look"],
                          check=True, capture_output=True, text=True).stdout.split("\n")
    pixels = bytearray()
    for line in text[:text.index("end")]:
        count, color = map(int, line.split())
        pixels += color.to_bytes(4, "little")[:3] * count
    return bytes(pixels)


def seen():
    shot = work + "/shot.ppm"
    said = monitor.ask("screendump", filename=shot, device="card")
    if "error" in said:
        sys.exit(f"watch: {said['error']['desc']}")
    with open(shot, "rb") as file:
        kind, size, depth, pixels = file.read().split(b"\n", 3)
    # While the screen goes to another size, or its service begins anew, it shows something else.
    return pixels if (kind, depth, size) == (b"P6", b"255", b"%d %d" % (width, height)) else b""


width, height = map(int, until("window: begins").split()[3:])
steps, wrong, compared = [], 0, 0
window = Window(view) if sizes else None
for turn in range(rounds + 1):
    before = len(steps)
    for _ in range(chance.randrange(1, 12) if turn else 0):
        if not frail and chance.random() < 0.7:
            name = chance.choice(list(keys) + ["backspace"] * 3)
            press(name)
            steps += [1, keys[name], 1, 1, keys[name], 0]
        else:
            x, y = chance.randrange(32768), chance.randrange(32768)
            send([{"type": "abs", "data": {"axis": axis, "value": value}} for axis, value in (("x", x), ("y", y))])
            steps += [3, 0, x, 3, 1, y]
    if sizes and turn % 3 == 2:
        width, height = chance.randrange(80, 200) * 8, chance.randrange(300, 1000)
        window.resize(width, height)
    wanted = drawn(steps)
    compared += len(wanted) // 3
    last = time.monotonic() + float(os.environ.get("PATIENCE", "20"))
    # The events are on their way for a moment. What they leave can be what was there before, such as after a letter
    # that is taken away again, and then the right picture goes once more. Only one of those in between may follow it.
    onTheWay = None
    while True:
        while (now := seen()) != wanted and time.monotonic() < last:
            if frail and steps:
                send([{"type": "abs", "data": {"axis": axis, "value": value}} for axis, value in (("x", x), ("y", y))])
            time.sleep(0.05)
        time.sleep(0.1)
        if now != wanted or frail or (now := seen()) == wanted:
            break
        onTheWay = onTheWay or [drawn(steps[:at]) for at in range(before, len(steps), 3)]
        if now not in onTheWay:
            break
        print(f"watch: round {turn}: a picture from in between")
    if now != wanted:
        wrong += 1
        bad = [at // 3 for at in range(0, len(wanted), 3) if now[at:at + 3] != wanted[at:at + 3]]
        first = bad[0] if bad else 0
        print(f"watch: round {turn}: {len(bad)} pixels are wrong, the first at {first % width} {first // width}")
        if os.environ.get("KEEP"):
            for name, pixels in ("wanted", wanted), ("seen", now):
                with open(f"{work}/{name}.ppm", "wb") as file:
                    file.write(b"P6\n%d %d\n255\n" % (width, height) + pixels)
            break
try:
    # A service that fails often rests for up to five seconds before it begins again, and nobody hears a key meanwhile.
    for _ in range(60 if frail else 1):
        press("f10")
        time.sleep(0.2)
except (OSError, ValueError):
    print("watch: the machine ended")
until("window: ok")
machine.wait()
print(f"watch: {turn + 1} rounds, {wrong} wrong, {compared} pixels in all")
if frail:
    print(f"watch: the screen began {begun['screen:']} times, and the input {begun['input:']} times")
# Services that did not fail prove nothing.
sys.exit(1 if wrong or frail and min(begun.values()) < 5 else 0)

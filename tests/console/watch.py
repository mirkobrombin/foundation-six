#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Reads the messages of the core from the screen that the firmware left, and looks at how a driver takes it over.

    tests/console/watch.py FILE.efi PICTURE [ROUNDS]

FILE.efi has system/cover.services. While its program waits, every letter on the screen is read with the shapes in
core/source/machine/letters.fn, and the lines have to be the last ones of the serial line. Then the program covers the screen
while threads on other processors speak, and in the end every dot has the color of the program. PICTURE gets the screen with
the messages. FIRMWARE is a folder with OVMF_CODE_4M.fd and OVMF_VARS_4M.fd, and SCREEN another card with a picture memory.
"""
import os
import re
import shutil
import subprocess
import sys
import time

root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(root, "tests"))
from machine import Monitor  # noqa: E402

file, picture = map(os.path.abspath, sys.argv[1:3])
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 1
os.chdir(root)
work = "build/console"
os.makedirs(work, exist_ok=True)
firmware = os.environ.get("FIRMWARE", "/usr/share/OVMF")
cover = bytes((0x30, 0x50, 0x80))

with open("core/source/machine/letters.fn") as source:
    numbers = [int(one, 16) for one in re.findall(r"0x([0-9a-f]{8})\b", source.read())]
shapes = {b"".join(numbers[at * 4 + part].to_bytes(4, "little") for part in range(4)): chr(32 + at) for at in range(95)}
assert len(numbers) == 380


def shoot(monitor):
    said = monitor.ask("screendump", filename=os.path.abspath(work + "/shot"), device="card")
    if "error" in said:
        sys.exit(f"watch: {said['error']['desc']}")
    with open(work + "/shot", "rb") as shot:
        data = shot.read()
    kind, size, depth, pixels = data.split(b"\n", 3)
    return data, *map(int, size.split()), pixels


def scale_of(width, height):
    return 2 if width >= 1280 and height >= 768 else 1


def read(width, height, pixels):
    """The lines of text on the screen, with a ? for what is no letter."""
    scale = scale_of(width, height)
    lines = []
    for top in range(0, height - 16 * scale + 1, 16 * scale):
        rows = [pixels[(top + y * scale) * width * 3:][:width * 3] for y in range(16)]
        line = ""
        for left in range(0, width - 8 * scale + 1, 8 * scale):
            shape = bytes(sum(128 >> x for x in range(8) if row[(left + x * scale) * 3]) for row in rows)
            line += shapes.get(shape, "?")
        lines.append(line.rstrip())
    return lines


def turn(number):
    door, disk, settings = work + "/monitor", work + "/disk", work + "/settings"
    if os.path.exists(door):
        os.remove(door)
    with open(disk, "wb") as made:
        made.truncate(48 << 20)
    for words in (["mformat", "-i", disk, "::"], ["mmd", "-i", disk, "::/EFI", "::/EFI/BOOT"],
                  ["mcopy", "-i", disk, file, "::/EFI/BOOT/BOOTX64.EFI"]):
        subprocess.run(words, check=True)
    shutil.copy(firmware + "/OVMF_VARS_4M.fd", settings)
    machine = subprocess.Popen(
        ["timeout", "60", "qemu-system-x86_64", "-machine", "q35,kernel-irqchip=split", "-device", "intel-iommu,intremap=on",
         "-accel", os.environ.get("ACCEL", "kvm"), "-cpu", os.environ.get("CPU", "host"), "-m", "512", "-smp", "4",
         "-drive", f"if=pflash,format=raw,unit=0,file={firmware}/OVMF_CODE_4M.fd,readonly=on",
         "-drive", f"if=pflash,format=raw,unit=1,file={settings}", "-drive", f"file={disk},format=raw,if=none,id=esp",
         "-device", "ide-hd,drive=esp,bootindex=1", "-device", os.environ.get("SCREEN", "VGA") + ",id=card", "-nodefaults",
         "-display", "none", "-serial", "stdio", "-no-reboot", "-device", "isa-debug-exit,iobase=0xf4,iosize=4",
         "-qmp", f"unix:{door},server=on,wait=off"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    said = []

    def until(word):
        for line in machine.stdout:
            said.append(re.sub(r"\x1b\[[0-9;=?]*[a-zA-Z]", "", line.decode(errors="replace")).strip("\r\n"))
            if said[-1].startswith(word):
                return
        sys.exit("watch: the machine ended before `" + word + "`:\n" + "\n".join(said[-12:]))

    until("cover: waits")
    monitor = Monitor(door)
    time.sleep(1)
    data, width, height, pixels = shoot(monitor)
    shutil.copy(work + "/shot", picture)
    lines = [line for line in read(width, height, pixels) if line]
    if number == 0:
        print("\n".join(lines))
    # The text of the serial line, cut like the screen. The firmware wrote before the core did.
    columns = width // (8 * scale_of(width, height))
    cut = [line[at:at + columns].rstrip() for line in said for at in range(0, len(line), columns)]
    if len(lines) < 4 or cut[-len(lines):] != lines:
        sys.exit("watch: the screen does not show the last lines, but\n" + "\n".join(cut[-len(lines):]))
    until("cover: no dot changed")
    time.sleep(0.5)
    data, width, height, pixels = shoot(monitor)
    wrong = sum(pixels[at:at + 3] != cover for at in range(0, len(pixels), 3))
    machine.stdout.read()
    machine.wait()
    noise = sum(line.startswith("cover: these") for line in said)
    print(f"watch: round {number}: {len(lines)} lines are right, {noise} lines meanwhile, {wrong} dots are wrong", flush=True)
    return wrong


wrong = sum(turn(number) for number in range(rounds))
sys.exit(1 if wrong else 0)

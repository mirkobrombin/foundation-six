#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Uses the GNOME Text Editor, a program for Linux that nobody changed, on the desktop of SIX as on that of a Linux.

    tests/compositor/editor.py linux TREE FOLDER
    tests/compositor/editor.py six BUNDLE DISK FOLDER [more arguments for QEMU]

The same keys and clicks go to both, and after each step the window has to look the same, point by point. The first form
starts the files of TREE (editor.sh) under labwc without a screen and leaves its pictures in FOLDER, and the second one
compares. RUN is a folder with a short name for its socket. labwc shows no wallpaper, so the round corners of a window,
where the shadow shows what is below, do not count, and neither does the pointer. In the end the text that the editor
wrote has to be the same.
"""
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time

root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(root, "tests"))
from machine import Screen  # noqa: E402

width, height = Screen.width, Screen.height
wide, high, corner = 700, 520, 15
arrow = 12, 19
under = 46, 47

# What the window shows and does. The places count from its corner.
steps = [
    ("begins", []),
    ("typed", [("type", "Hello SIX, 123 (ok)!"), ("key", "ret"), ("type", "Second line.")]),
    ("copied", [("key", "ctrl-a"), ("key", "ctrl-c"), ("key", "ctrl-end"), ("key", "ret"), ("key", "ctrl-v")]),
    ("menu", [("click", 600, 23)]),
    ("menu-gone", [("move", 300, 300), ("key", "esc")]),
    ("word", [("move", 60, 86), ("double", 60, 86)]),
    ("changed", [("type", "Other")]),
    ("undone", [("key", "ctrl-z")]),
    ("find", [("key", "ctrl-f"), ("type", "SIX")]),
    ("find-gone", [("key", "esc"), ("key", "ctrl-home")]),
    ("large", [("click", 640, 23), ("move", 700, 300)]),
    ("small", [("click", width - 60, 23)]),
    ("saved", [("key", "ctrl-s")]),
    ("scrolled", [("key", "ctrl-end")] + [("key", "ret")] * 30 + [("type", "End")]),
    ("question", [("click", 677, 23)]),
]
# The button of the question that throws away what was not saved.
discard = 350, 360


class Pointer:
    """One pointer for labwc that stays. A program can miss a click of a pointer that comes only for it."""

    registry, done, maker, own = 2, 3, 4, 5

    def __init__(self, path):
        self.line = socket.socket(socket.AF_UNIX)
        self.line.connect(path)
        self.ask(1, 1, struct.pack("=I", self.registry))
        self.ask(1, 0, struct.pack("=I", self.done))
        wanted, kept, name = b"zwlr_virtual_pointer_manager_v1", b"", None
        while True:
            kept += self.line.recv(65536)
            while len(kept) >= 8 and len(kept) >= struct.unpack_from("=H", kept, 6)[0]:
                at, code, size = struct.unpack_from("=IHH", kept)
                if at == self.registry and code == 0 and kept[16:16 + len(wanted)] == wanted:
                    name = kept[8:12]
                if at == self.done:
                    if name is None:
                        sys.exit("editor: labwc knows no pointers of programs")
                    text = struct.pack("=I", len(wanted) + 1) + wanted + bytes(4 - len(wanted) % 4)
                    self.ask(self.registry, 0, name + text + struct.pack("=II", 1, self.maker))
                    self.ask(self.maker, 0, struct.pack("=II", 0, self.own))
                    return
                kept = kept[size:]

    def ask(self, object_, code, words):
        self.line.sendall(struct.pack("=IHH", object_, code, 8 + len(words)) + words)

    def move(self, x, y):
        self.ask(self.own, 1, struct.pack("=IIIII", self.time(), x, y, width, height))
        self.ask(self.own, 4, b"")

    def click(self):
        for down in 1, 0:
            self.ask(self.own, 2, struct.pack("=III", self.time(), 272, down))
            self.ask(self.own, 4, b"")
            time.sleep(0.015)

    @staticmethod
    def time():
        return int(time.monotonic() * 1000) & 0xFFFFFFFF


class Linux:
    """The program under labwc, with tools that press keys and move the pointer."""

    def __init__(self, tree, folder):
        self.folder = folder
        self.run = tempfile.mkdtemp(prefix="run", dir=os.environ.get("RUN"))
        self.live = os.path.join(folder, "live")
        shutil.rmtree(self.live, ignore_errors=True)
        shutil.copytree(tree, self.live, symlinks=True)
        self.home = {**os.environ, "XDG_RUNTIME_DIR": self.run, "XDG_CONFIG_HOME": self.run, "WLR_BACKENDS": "headless",
                     "WLR_RENDERER": "pixman", "WLR_LIBINPUT_NO_DEVICES": "1"}
        with open(os.path.join(folder, "labwc.log"), "w") as log:
            self.desktop = subprocess.Popen(["labwc"], env=self.home, stdout=log, stderr=log)
        while not os.path.exists(os.path.join(self.run, "wayland-0")):
            if self.desktop.poll() is not None:
                sys.exit("editor: labwc did not begin, see labwc.log")
            time.sleep(0.05)
        self.home["WAYLAND_DISPLAY"] = "wayland-0"
        self.do("wlr-randr", "--output", "HEADLESS-1", "--custom-mode", f"{width}x{height}")
        self.mouse = Pointer(os.path.join(self.run, "wayland-0"))
        early = os.path.join(root, "tests/compositor/early.py")
        doors = [os.path.join(self.run, name) for name in ("wayland-0", "early")]
        self.between = subprocess.Popen([sys.executable, early, *doors])
        with open(tree + ".variables") as file:
            given = [line.split("=", 1) for line in file.read().splitlines() if "=" in line]
        words = ["bwrap", "--unshare-user", "--uid", "0", "--gid", "0", "--bind", self.live, "/", "--dev", "/dev",
                 "--proc", "/proc", "--bind", self.run, "/run", "--clearenv"]
        for name, value in [*given, ("XDG_RUNTIME_DIR", "/run"), ("WAYLAND_DISPLAY", "early")]:
            words += ["--setenv", name, value]
        with open(tree + ".start") as file:
            words += file.read().splitlines()
        self.program = subprocess.Popen(words, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.pointer = 0, 0
        self.corner = None

    def do(self, *words):
        subprocess.run(words, env=self.home, check=True, stdout=subprocess.DEVNULL)

    def type(self, text):
        self.do("wtype", "-s", "200", "-d", "15", text)

    def key(self, name):
        *held, last = name.split("-")
        # A program needs a moment until it knows the keyboard that `wtype` brings along.
        words = ["-s", "200"]
        for one in held:
            words += ["-M", one]
        words += ["-k", {"ret": "Return", "esc": "Escape", "end": "End", "home": "Home"}.get(last, last)]
        for one in held:
            words += ["-m", one]
        self.do("wtype", *words)

    def move(self, x, y):
        self.mouse.move(x, y)
        self.pointer = x, y

    def click(self):
        self.mouse.click()

    def shoot(self):
        path = os.path.join(self.folder, "now.ppm")
        self.do("grim", "-t", "ppm", path)
        with open(path, "rb") as file:
            return file.read().split(b"\n", 3)[3]

    def end(self):
        try:
            text = self.program.communicate(timeout=30)[0].decode()
        except subprocess.TimeoutExpired:
            sys.exit("editor: the program does not end")
        finally:
            for one in self.program, self.between, self.desktop:
                one.terminate()
                one.wait()
        shutil.rmtree(self.live)
        shutil.rmtree(self.run)
        return text


class Six(Screen):
    """The program in a virtual machine with SIX."""

    def __init__(self, *words):
        super().__init__(*words)
        self.pointer = 0, 0
        self.corner = None

    def key(self, name):
        self.press(*name.split("-"))

    def move(self, x, y):
        super().move(x, y)
        self.pointer = x, y


def do(side, step):
    kind, *words = step
    if kind in ("type", "key"):
        getattr(side, kind)(*words)
        return
    left, top = (0, 0) if side.isLarge else side.corner
    side.move(left + words[0], top + words[1])
    for _ in range({"move": 0, "click": 1, "double": 2}[kind]):
        side.click()


def window(side, pixels):
    """The lines of the window, without what does not count."""
    left, top = (0, 0) if side.isLarge else side.corner
    across, down = (width, height) if side.isLarge else (wide, high)
    lines = []
    for y in range(down):
        from_ = ((top + y) * width + left) * 3
        line = bytearray(pixels[from_:from_ + across * 3])
        if not side.isLarge and (y < corner or y >= down - corner):
            line[:corner * 3] = line[-corner * 3:] = bytes(corner * 3)
        lines.append(line)
    # When GTK draws only what changed, it leaves parts of the line below the header white, on Linux too (early.py). Which
    # ones depends on the moment, so this line does not count.
    if not side.isLarge:
        for y in under:
            lines[y][:] = bytes(wide * 3)
    x, y = side.pointer[0] - left, side.pointer[1] - top
    # Both sides have the pointer at the same place of the window.
    for row in range(max(y, 0), min(y + arrow[1], down)):
        if x + arrow[0] > 0 and x < across:
            first, last = max(x, 0) * 3, min(x + arrow[0], across) * 3
            lines[row][first:last] = bytes(last - first)
    return lines


def find(side):
    """Waits for the window, which is white in its middle, and finds its corner."""
    last = time.monotonic() + 60
    while time.monotonic() < last:
        time.sleep(0.3)
        pixels = side.shoot()
        if not pixels:
            continue
        white = [y for y in range(height) if pixels[(y * width + width // 2 - 60) * 3:][:30] == b"\xff" * 30]
        if len(white) < high // 2:
            continue
        # A line below the middle: the first and the last white point are its sides.
        line = pixels[white[len(white) // 2] * width * 3:][:width * 3]
        left = next(x for x in range(width) if line[x * 3:x * 3 + 30] == b"\xff" * 30)
        side.corner = left, white[-1] + 1 - high
        return
    sys.exit("editor: no window comes")


def wait_still(side):
    before, since = None, time.monotonic()
    while time.monotonic() - since < 1.2:
        now = side.shoot()
        if now != before:
            before, since = now, time.monotonic()
        time.sleep(0.2)
    return before


def main():
    is_linux = sys.argv[1] == "linux"
    folder = os.path.abspath(sys.argv[3 if is_linux else 4])
    if is_linux:
        side = Linux(os.path.abspath(sys.argv[2]), folder)
    else:
        side = Six(sys.argv[2], sys.argv[3], folder, sys.argv[5:])
    side.isLarge = False
    find(side)
    # Each desktop begins with the pointer somewhere else.
    side.move(0, 0)
    wrong = 0
    for name, what in steps:
        for one in what:
            do(side, one)
            # From here on the places count from the corner of the screen.
            side.isLarge = name == "large"
        path = os.path.join(folder, name + ".window")
        if is_linux:
            lines = window(side, wait_still(side))
            with open(path, "wb") as file:
                file.write(b"".join(lines))
            continue
        with open(path, "rb") as file:
            wanted = file.read()
        last = time.monotonic() + float(os.environ.get("PATIENCE", "10"))
        bad = 1
        while bad and time.monotonic() < last:
            time.sleep(0.2)
            pixels = side.shoot()
            if pixels:
                got = b"".join(window(side, pixels))
                bad = 0 if got == wanted else sum(got[at:at + 3] != wanted[at:at + 3] for at in range(0, len(got), 3))
        print(f"editor: {name}: " + (f"{bad} points are wrong" if bad else "every point is right"), flush=True)
        if bad:
            wrong += 1
            os.replace(os.path.join(folder, "now.ppm"), os.path.join(folder, name + ".wrong.ppm"))
    # Nothing is kept of what was not saved, and the editor ends.
    do(side, ("click", *discard))
    text = side.end()
    path = os.path.join(folder, "text")
    if is_linux:
        with open(path, "w") as file:
            file.write(text)
        return
    print(text.rstrip())
    with open(path) as file:
        wanted = file.read()
    if wanted not in text:
        sys.exit("editor: the text is not the one that Linux wrote")
    if wrong:
        sys.exit(f"editor: {wrong} steps look different")
    print("editor: ok")


main()

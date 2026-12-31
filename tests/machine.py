# SPDX-License-Identifier: MPL-2.0
"""A virtual machine as its tests see it from outside: its monitor, a window that shows its screen, and one with a desktop."""
import json
import os
import socket
import struct
import subprocess
import sys
import threading
import time


class Monitor:
    """The machine from outside (QMP)."""

    def __init__(self, path):
        self.socket = socket.socket(socket.AF_UNIX)
        for _ in range(200):
            try:
                self.socket.connect(path)
                break
            except OSError:
                time.sleep(0.02)
        self.text = self.socket.makefile("rw")
        json.loads(self.text.readline())
        self.ask("qmp_capabilities")

    def ask(self, what, **arguments):
        self.text.write(json.dumps({"execute": what, "arguments": arguments}) + "\n")
        self.text.flush()
        while True:
            answer = json.loads(self.text.readline())
            if "return" in answer or "error" in answer:
                return answer


def stop(machine, monitor):
    """Takes the power from a machine. The shell that began it would leave it running when only that is killed."""
    try:
        monitor.ask("quit")
    except (OSError, ValueError):
        pass
    machine.wait()


class Window:
    """A window that shows the first screen, over the protocol of remote screens (RFC 6143)."""

    def __init__(self, path):
        self.socket = socket.socket(socket.AF_UNIX)
        self.socket.connect(path)
        self.take(12)
        self.socket.sendall(b"RFB 003.008\n")
        self.take(self.take(1)[0])
        # Nobody has to say who they are.
        self.socket.sendall(b"\x01")
        self.take(4)
        self.socket.sendall(b"\x01")
        head = self.take(24)
        self.take(struct.unpack(">I", head[20:])[0])
        # Whole pictures, screens that change their size, the lights of the keyboard, and the pointer.
        self.socket.sendall(struct.pack(">BxHiiii", 2, 4, 0, -308, -261, -239))
        self.socket.sendall(struct.pack(">BBHHHH", 3, 0, 0, 0, 1, 1))
        self.lights = []
        self.pointers = []
        threading.Thread(target=self.read, daemon=True).start()

    def take(self, size):
        text = b""
        while len(text) < size:
            part = self.socket.recv(size - len(text))
            if not part:
                raise EOFError("the window is closed")
            text += part
        return text

    def read(self):
        """Reads whatever comes, and keeps the lights in the order in which they came."""
        try:
            while True:
                kind = self.take(1)[0]
                if kind == 3:
                    self.take(struct.unpack(">3xI", self.take(7))[0])
                    continue
                if kind != 0:
                    continue
                for _ in range(struct.unpack(">xH", self.take(3))[0]):
                    x, y, width, height, form = struct.unpack(">HHHHi", self.take(12))
                    if form == 0:
                        self.take(width * height * 4)
                    elif form == -308:
                        self.take(16 * self.take(4)[0])
                    elif form == -261:
                        self.lights.append(self.take(1)[0])
                    elif form == -239:
                        # The point that it shows at, the size, four bytes for each pixel, and which ones are seen.
                        self.pointers.append((x, y, width, height, self.take(width * height * 4),
                                              self.take((width + 7) // 8 * height)))
                self.socket.sendall(struct.pack(">BBHHHH", 3, 1, 0, 0, 1, 1))
        except (EOFError, OSError):
            pass

    def resize(self, width, height):
        self.socket.sendall(struct.pack(">BxHHBxIHHHHI", 251, width, height, 1, 0, 0, 0, width, height, 0))


class Screen:
    """SIX in a virtual machine with a screen of 1280 to 800 points, a keyboard, and a tablet, until its desktop begins."""

    width, height = 1280, 800
    # The keys that need another one, on a keyboard of the USA, and those with a name of their own.
    shifted = {"(": "9", ")": "0", "!": "1", "+": "equal"}
    names = {" ": "spc", ",": "comma", ".": "dot"}

    def __init__(self, bundle, disk, folder, more=()):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.folder, self.said = folder, []
        door, view = os.path.join(folder, "monitor"), os.path.join(folder, "view")
        for path in door, view:
            if os.path.exists(path):
                os.remove(path)
        place = "" if os.environ.get("FENCE") == "none" else ",iommu_platform=on"
        self.machine = subprocess.Popen(
            [os.path.join(root, "system/run.sh"), bundle, disk, "-device", f"virtio-gpu-pci,id=card{place}",
             "-device", f"virtio-keyboard-pci{place}", "-device", f"virtio-tablet-pci{place}",
             "-vnc", f"unix:{view},display=card", "-qmp", f"unix:{door},server=on,wait=off", *more],
            env={**os.environ, "READONLY": "off"}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.until("compositor: begins")
        self.monitor = Monitor(door)

    def until(self, word):
        """The next line that begins with a word. Several programs speak at once, so the other lines stay for later."""
        for at, line in enumerate(self.said):
            if line.startswith(word):
                return self.said.pop(at)
        for line in self.machine.stdout:
            line = line.decode(errors="replace").rstrip()
            print(line, flush=True)
            if line.startswith(word):
                return line
            self.said.append(line)
        sys.exit(f"the machine ended before `{word}`")

    def ask(self, what, **arguments):
        """Asks the machine from outside. When it is gone, its last lines say why."""
        try:
            return self.monitor.ask(what, **arguments)
        except (OSError, ValueError):
            sys.exit(f"the machine ended before `{what}`: {self.end()}\nits code is {self.machine.returncode}")

    def send(self, *events):
        said = self.ask("input-send-event", events=list(events))
        if "error" in said:
            sys.exit(said["error"]["desc"])
        time.sleep(0.015)

    def press(self, *codes):
        """Presses keys one after the other, and lets them go."""
        for down, order in (True, codes), (False, reversed(codes)):
            for code in order:
                self.send({"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": code}}})

    def type(self, text):
        for letter in text:
            plain = self.shifted.get(letter, letter.lower())
            held = ["shift"] if letter in self.shifted or letter.isupper() else []
            self.press(*held, self.names.get(plain, plain))

    def move(self, x, y):
        """Puts the pointer on a point. The tablet has 32768 places in each direction."""
        self.send(*({"type": "abs", "data": {"axis": axis, "value": (2 * at + 1) * 32768 // (2 * size)}}
                    for axis, at, size in (("x", x, self.width), ("y", y, self.height))))

    def button(self, down):
        self.send({"type": "btn", "data": {"down": down, "button": "left"}})

    def click(self):
        self.button(True)
        self.button(False)

    def turn(self, steps):
        """Turns the wheel down by so many steps."""
        for _ in range(steps):
            for down in True, False:
                self.send({"type": "btn", "data": {"down": down, "button": "wheel-down"}})

    def stop(self):
        stop(self.machine, self.monitor)

    def shoot(self):
        """The points of the screen as red, green, and blue, or nothing while there is none."""
        path = os.path.join(self.folder, "now.ppm")
        if "error" in self.ask("screendump", filename=path, device="card"):
            return None
        with open(path, "rb") as file:
            kind, size, depth, points = file.read().split(b"\n", 3)
        return points if size == b"%d %d" % (self.width, self.height) else None

    def end(self):
        """What the machine still says until it ends."""
        text = self.machine.stdout.read().decode(errors="replace").replace("\r", "")
        self.machine.wait()
        return "\n".join(self.said) + text


class Pane:
    """A window of SIX on a screen, that is compared with pictures of it. They have a margin around the window, and each
    line of them is a stretch of one color, with its length and the color as a number."""

    background = 0x26, 0x2C, 0x3C
    # The arrow of the desktop covers so many points, which are not compared.
    arrow = 12, 19

    def __init__(self, screen, wide, high, margin):
        self.screen, self.margin, self.wrong = screen, margin, 0
        self.across, self.down = wide + 2 * margin, high + 2 * margin
        # The desktop puts the first window a little above the middle.
        self.corner = max(0, (screen.width - wide) // 2 - 64), max(0, (screen.height - high) // 2 - 64)
        # Where the desktop puts the pointer when it begins.
        self.pointer = screen.width // 2, screen.height // 2

    def move(self, x, y):
        """Puts the pointer on a point of the screen."""
        self.pointer = x, y
        self.screen.move(x, y)

    def point(self, x, y):
        """Puts the pointer on a point of the window."""
        self.move(self.corner[0] + x, self.corner[1] + y)

    def look(self, what, picture):
        """Waits until the screen shows the window. Where it lets the background through, a point may differ by one."""
        points = []
        for line in picture.splitlines():
            count, color = map(int, line.split())
            points += [tuple(color.to_bytes(4, "little"))] * count
        if len(points) != self.across * self.down:
            sys.exit("watch: the drawing has another size")
        screen, left, top = self.screen, self.corner[0] - self.margin, self.corner[1] - self.margin
        wanted = bytearray(bytes(self.background) * (screen.width * screen.height))
        for at, (*color, cover) in enumerate(points):
            x, y = left + at % self.across, top + at // self.across
            if 0 <= x < screen.width and 0 <= y < screen.height:
                place = (y * screen.width + x) * 3
                wanted[place:place + 3] = bytes(min(255, own + round(below * (255 - cover) / 255))
                                                for own, below in zip(color, self.background))
        last = time.monotonic() + float(os.environ.get("PATIENCE", "20"))
        while True:
            got = screen.shoot()
            bad = []
            for at in range(0, len(got or b""), 3):
                if got[at:at + 3] == wanted[at:at + 3]:
                    continue
                y, x = divmod(at // 3, screen.width)
                if 0 <= x - self.pointer[0] < self.arrow[0] and 0 <= y - self.pointer[1] < self.arrow[1]:
                    continue
                isIn = 0 <= x - left < self.across and 0 <= y - top < self.down
                isHalf = isIn and points[(y - top) * self.across + x - left][3] not in (0, 255)
                if not isHalf or max(abs(one - two) for one, two in zip(got[at:at + 3], wanted[at:at + 3])) > 1:
                    bad.append((x, y))
            if got and not bad:
                print(f"watch: {what}: every point is right", flush=True)
                return
            if time.monotonic() > last:
                self.wrong += 1
                print(f"watch: {what}: {len(bad)} points are wrong, the first at {bad[:1]}", flush=True)
                os.replace(os.path.join(screen.folder, "now.ppm"), os.path.join(screen.folder, f"wrong{self.wrong}.ppm"))
                return
            time.sleep(0.1)

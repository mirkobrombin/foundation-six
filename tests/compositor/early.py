#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Stands between a program and a Wayland desktop, and gives each picture back as soon as the program commits it.

    tests/compositor/early.py DOOR SOCKET

DOOR is the socket of the desktop, SOCKET the one for the program. A desktop may copy a picture at once, as SIX does, or
keep it for a while, as labwc does. A program then draws only what changed, or all of it, and the points can differ. With
this between them, a program on Linux takes the same way as on SIX.
"""
import array
import os
import socket
import struct
import sys
import threading


class Line:
    def __init__(self, program, desktop):
        self.program, self.desktop = program, desktop
        # One message for the program at a time.
        self.lock = threading.Lock()
        self.registries, self.makers, self.surfaces = set(), set(), set()
        # The picture that each surface shows next, and all pictures that were ever shown.
        self.next, self.buffers = {}, set()

    def asked(self, message):
        """Learns from a message of the program. Gives the picture to give back now, or 0."""
        at, word = struct.unpack_from("=II", message)
        code = word & 0xffff
        first = struct.unpack_from("=I", message, 8)[0] if len(message) >= 12 else 0
        if at == 1 and code == 1:
            self.registries.add(first)
        elif at in self.registries and code == 0:
            size = struct.unpack_from("=I", message, 12)[0]
            if message[16:16 + size - 1] == b"wl_compositor":
                self.makers.add(struct.unpack_from("=I", message, len(message) - 4)[0])
        elif at in self.makers and code == 0:
            self.surfaces.add(first)
        elif at in self.surfaces:
            if code == 0:
                self.surfaces.discard(at)
                self.next.pop(at, None)
            elif code == 1:
                self.next[at] = first
                self.buffers.add(first)
            elif code == 6:
                return self.next.pop(at, 0)
        elif at in self.buffers and code == 0:
            self.buffers.discard(at)
        return 0

    def carry(self, from_, to, is_program):
        # Handles go on with the first whole message after them.
        kept, handles = b"", array.array("i")
        while True:
            try:
                data, more, _, _ = from_.recvmsg(65536, socket.CMSG_SPACE(4 * 253))
            except OSError:
                data = b""
            if not data:
                break
            for level, kind, words in more:
                if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                    handles.frombytes(words[:len(words) // 4 * 4])
            kept += data
            sent, back = b"", []
            while len(kept) >= 8:
                at, word = struct.unpack_from("=II", kept)
                size = word >> 16
                if size < 8 or len(kept) < size:
                    break
                message, kept = kept[:size], kept[size:]
                if is_program:
                    back.append(self.asked(message))
                elif at in self.buffers:
                    # The only event of a picture: the program has it already.
                    continue
                sent += message
            if not sent:
                continue
            try:
                self.send(to, sent, handles, not is_program)
                for one in back:
                    if one:
                        self.send(self.program, struct.pack("=II", one, 8 << 16), (), True)
            except OSError:
                break
            for one in handles:
                os.close(one)
            handles = array.array("i")
        for one in from_, to:
            try:
                one.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def send(self, to, data, handles, is_shared):
        if is_shared:
            self.lock.acquire()
        try:
            more = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", handles))] if len(handles) else []
            count = to.sendmsg([data], more)
            to.sendall(data[count:])
        finally:
            if is_shared:
                self.lock.release()


def main():
    door = socket.socket(socket.AF_UNIX)
    door.bind(sys.argv[2])
    door.listen()
    while True:
        program = door.accept()[0]
        desktop = socket.socket(socket.AF_UNIX)
        desktop.connect(sys.argv[1])
        line = Line(program, desktop)
        for words in (program, desktop, True), (desktop, program, False):
            threading.Thread(target=line.carry, args=words, daemon=True).start()


main()

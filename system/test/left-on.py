# SPDX-License-Identifier: MPL-2.0
# Writes into the registers of a fence before a machine starts, as a firmware that leaves it on would, then lets the
# machine run. The machine waits for it: run.sh -S -gdb unix:SOCKET,server=on,wait=off
#   left-on.py SOCKET ADDRESS:VALUE:SIZE...
import socket, sys, time
s = socket.socket(socket.AF_UNIX)
for _ in range(100):
    try: s.connect(sys.argv[1]); break
    except OSError: time.sleep(0.1)
def send(text):
    s.sendall(b"$" + text.encode() + b"#%02x" % (sum(text.encode()) & 255))
    data = b""
    while b"#" not in data or len(data) < data.index(b"#") + 3: data += s.recv(4096)
    s.sendall(b"+"); return data
print(send("qSupported"), send("Qqemu.PhyMemMode:1"))
for word in sys.argv[2:]:
    at, value, size = word.split(":")
    print(word, send("M%x,%x:%s" % (int(at, 16), int(size), int(value, 16).to_bytes(int(size), "little").hex())))
print("status", send("m%x,4" % (int(sys.argv[2].split(":")[0], 16) & ~0xfff | 0x1c)))
s.sendall(b"$D#44"); time.sleep(0.5)

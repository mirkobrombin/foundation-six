# SPDX-License-Identifier: MPL-2.0
# Big programs for Linux with shared libraries, each with a small job. Says the same on Linux and on SIX.
export HOME=/tmp LC_ALL=C
mkdir -p /tmp/w; cd /tmp/w
say() { echo "== $*"; }
say perl; perl -e 'my %h; $h{$_ % 7} += $_ for 1..1000; print join(",", map {"$_=$h{$_}"} sort keys %h), "\n"; open(my $p, "-|", "echo from a child") or die; print <$p>; close $p; my $k = fork(); if (!$k) { exit 3 } waitpid($k, 0); print $? >> 8, "\n"'
say python; python3 - <<'P'
import hashlib, json, mmap, os, select, signal, socket, struct, subprocess, sys, tempfile, threading, time
print(hashlib.sha256(b"six" * 100000).hexdigest())
found = []
def work(k):
    for _ in range(200): found.append(k)
threads = [threading.Thread(target=work, args=(k,)) for k in range(8)]
[t.start() for t in threads]; [t.join() for t in threads]
print(len(found), sorted(set(found)))
a, b = socket.socketpair(); a.sendall(b"through a socket"); print(b.recv(100))
socket.send_fds(a, [b"x"], [os.open("/etc/words", os.O_RDONLY)]); m, fds, f, w = socket.recv_fds(b, 10, 4); print(m, os.read(fds[0], 100))
print(subprocess.run(["sh", "-c", "cat; exit 5"], input=b"in and out", capture_output=True))
print(subprocess.run("exit 3", shell=True).returncode)
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "a"); open(p, "w").write("hello\n" * 3)
    with open(p, "r+b") as f:
        m = mmap.mmap(f.fileno(), 0); m[0:5] = b"HELLO"; m.flush(); m.close()
    print(open(p).read().split(), os.stat(p).st_size); os.utime(p, (1, 2)); print(os.stat(p).st_mtime); os.rename(p, p + "b"); print(os.listdir(d))
signal.signal(signal.SIGALRM, lambda n, f: print("alarm")); signal.setitimer(signal.ITIMER_REAL, 0.05); signal.pause()
import multiprocessing
with multiprocessing.get_context("fork").Pool(3) as pool: print(pool.map(abs, range(-5, 5)))
import asyncio
async def main():
    async def one(k): await asyncio.sleep(0.01 * k); return k
    print(await asyncio.gather(*[one(k) for k in range(5)]))
    p = await asyncio.create_subprocess_exec("echo", "from asyncio", stdout=asyncio.subprocess.PIPE); print(await p.communicate(), p.returncode)
    async def serve(r, w): w.write((await r.readline()).upper()); await w.drain(); w.close()
    s = await asyncio.start_unix_server(serve, "/tmp/w/sock"); r, w = await asyncio.open_unix_connection("/tmp/w/sock"); w.write(b"asked\n"); print(await r.readline()); w.close(); s.close()
asyncio.run(main())
import sqlite3
base = sqlite3.connect("/tmp/w/base"); base.execute("create table t(a, b)")
base.executemany("insert into t values(?, ?)", [(k, str(k * k)) for k in range(1000)]); base.commit()
print(base.execute("select count(*), sum(a), max(b) from t").fetchone()); base.close()
P
say git; git init -q -b main r 2>&1; cd r; for i in 1 2 3; do echo "line $i" >> f; git add f; git write-tree; done; git ls-files -s; git fsck 2>&1; cd ..
say gcc; printf '#include <stdio.h>\n#include <math.h>\nint main(void) { double s = 0; for (int i = 1; i < 1000; i++) s += sqrt(i); printf("%%.6f\\n", s); return 4; }\n' > a.c; gcc -O2 a.c -o a -lm && ./a; echo "code $?"
say make; printf 'all: x y\n\t@echo all of them\nx y:\n\t@echo $@ > $@; echo made $@\n' > Makefile; make -j2 --output-sync 2>&1 | sort; make 2>&1 | tail -1
say tar; mkdir -p t/u; echo one > t/a; echo two > t/u/b; ln -sf a t/l; tar cJf t.xz t; rm -r t; tar xJf t.xz; find t | sort; cat t/l t/u/b
say awk; seq 1 1000 | awk '{ s += $1 * $1 } END { print s }'; seq 1 100000 | sort -rn --parallel=2 | head -2; printf 'b\na\n' > p1; printf 'a\nb\n' > p2; diff p1 p2; patch -s p1 -i <(diff p1 p2); cat p1
say end
